"""Non-AI KB/static/pricing vault review, delta propagation, and open-market melt helpers."""

from __future__ import annotations

import hashlib
import logging
import math
from datetime import UTC, datetime
from typing import Any

from django.core.cache import cache
from django.db.models import Max, Q
from django.utils import timezone

from apps.accounts.models import Workspace
from apps.catalog.collection_learning import lookup_identity_from_learnings
from apps.catalog.collection_models import CollectionLearning, CollectionPack
from apps.catalog.locks import is_field_locked, is_item_locked
from apps.catalog.models import CollectionItem, ItemPhoto, VaultReviewRun
from apps.catalog.reference_models import ReferenceSyncLog
from apps.valuation.models import LocalPriceEntry

logger = logging.getLogger(__name__)

_KB_REV_CACHE_KEY = "kb:revision:current"


def compute_kb_revision(*, use_cache: bool = True) -> str:
    """Compute a deterministic revision watermark across static syncs, learnings, and local pricing."""
    if use_cache:
        try:
            cached = cache.get(_KB_REV_CACHE_KEY)
            if isinstance(cached, str) and cached:
                return cached
        except Exception as exc:
            logger.debug("KB revision cache read skipped: %s", exc)

    parts: list[str] = []
    for tier in (
        ReferenceSyncLog.SyncTier.SEED,
        ReferenceSyncLog.SyncTier.WEEKLY,
        ReferenceSyncLog.SyncTier.DAILY,
        ReferenceSyncLog.SyncTier.PRICING,
    ):
        row = (
            ReferenceSyncLog.objects.filter(
                sync_tier=tier,
                status__in=[ReferenceSyncLog.Status.SUCCESS, ReferenceSyncLog.Status.PARTIAL],
            )
            .order_by("-completed_at", "-started_at")
            .values_list("id", "completed_at", "records_upserted")
            .first()
        )
        parts.append(f"{tier}:{row}")

    learn_max = CollectionLearning.objects.aggregate(m=Max("updated_at")).get("m")
    pack_max = CollectionPack.objects.aggregate(m=Max("updated_at")).get("m")
    price_max = LocalPriceEntry.objects.aggregate(m=Max("updated_at")).get("m")
    parts.extend([f"learn:{learn_max}", f"pack:{pack_max}", f"price:{price_max}"])

    rev = hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:24]
    try:
        cache.set(_KB_REV_CACHE_KEY, rev, 3600)
    except Exception as exc:
        logger.debug("KB revision cache write skipped: %s", exc)
    return rev


def bump_kb_revision() -> str:
    """Invalidate cached KB revision and recompute."""
    try:
        cache.delete(_KB_REV_CACHE_KEY)
    except Exception as exc:
        logger.debug("KB revision cache delete skipped: %s", exc)
    return compute_kb_revision(use_cache=False)


def metals_market_open(now: datetime | None = None) -> bool:
    """Simple UTC metals window: Mon–Fri 13:00–21:00 UTC (approx COMEX day)."""
    now = now or timezone.now()
    if timezone.is_naive(now):
        now = timezone.make_aware(now, UTC)
    if now.weekday() >= 5:
        return False
    return 13 <= now.hour < 21


def select_vaults_for_nightly_uplift(*, now: datetime | None = None) -> list[Workspace]:
    """Rotate ~1/7 of active vaults per night by stable weekday bucket + last_uplifted_at."""
    now = now or timezone.now()
    weekday = now.weekday()  # 0=Mon … 6=Sun
    active = list(
        Workspace.objects.filter(
            Q(items__isnull=False) | Q(memberships__isnull=False)
        )
        .distinct()
        .order_by("id")
    )
    if not active:
        return []
    n = max(1, math.ceil(len(active) / 7))
    ranked = sorted(
        active,
        key=lambda ws: (
            ws.last_uplifted_at or datetime(1970, 1, 1, tzinfo=UTC),
            str(ws.id),
        ),
    )
    bucket = [ws for ws in ranked if (ws.id.int % 7) == weekday]
    return (bucket or ranked)[:n]


def _select_active_workspaces() -> list[Workspace]:
    return list(
        Workspace.objects.filter(Q(items__isnull=False) | Q(memberships__isnull=False))
        .distinct()
        .order_by("last_reviewed_at", "created_at")
    )


def uplift_workspace(
    workspace: Workspace,
    *,
    trigger: str = VaultReviewRun.Trigger.DAILY_REVIEW,
    run_image_cleanup: bool = False,
    dry_run: bool = False,
    max_photos: int = 50,
    kb_version: str | None = None,
) -> dict[str, Any]:
    """Run deterministic non-AI KB/static/pricing propagation and optional CV image cleanup."""
    from apps.catalog.fractional_metal import apply_fractional_specs_to_item
    from apps.catalog.hydration import (
        build_query_for_item,
        enrich_item_from_new_corpus_fields,
        hydrate_from_static_match,
    )
    from apps.catalog.image_cleanup import (
        IMAGE_CLEANUP_PIPELINE_VERSION,
        evaluate_and_clean_photo,
    )
    from apps.catalog.reference_catalog import match_static_reference
    from apps.catalog.us_circulating import apply_emerging_liberty_specs_to_item
    from apps.catalog.weight_and_metal import normalize_item_physical_specs
    from apps.valuation.local_pricing import lookup_local_price
    from apps.valuation.services import get_latest_spot_map, refresh_item_melt_from_latest_spot

    rev = kb_version or compute_kb_revision()
    items_scanned = 0
    updated = 0
    skipped_locked = 0
    photos_scanned = 0
    photos_cleaned = 0
    photos_flagged = 0
    flags: list[dict[str, Any]] = []
    spots = get_latest_spot_map()

    items = CollectionItem.objects.filter(workspace=workspace).exclude(
        status=CollectionItem.Status.SOLD
    )
    for item in items.iterator():
        items_scanned += 1
        item_photos = list(ItemPhoto.objects.filter(item=item).order_by("sort_order", "created_at"))
        labels = {str(p.label).upper() for p in item_photos}
        if item.category in {
            CollectionItem.Category.COIN,
            CollectionItem.Category.SLAB,
            CollectionItem.Category.PAPER,
            CollectionItem.Category.CARD,
        }:
            if "OBVERSE" not in labels and "SLAB_FRONT" not in labels:
                flags.append({"item_id": str(item.id), "title": item.title, "flag": "missing_obverse_photo"})
            if "REVERSE" not in labels and "SLAB_BACK" not in labels:
                flags.append({"item_id": str(item.id), "title": item.title, "flag": "missing_reverse_photo"})
        if item.purchase_price is None:
            flags.append({"item_id": str(item.id), "title": item.title, "flag": "missing_purchase_price"})

        for p in item_photos:
            notes_joined = " ".join(str(n) for n in (p.verification_notes or [])).lower()
            if any(tok in notes_joined for tok in ("glare", "blur", "dark", "exposure", "clipped")):
                flags.append({"item_id": str(item.id), "title": item.title, "flag": "glare_or_blur"})
                break

        if is_item_locked(item):
            skipped_locked += 1
            if not dry_run:
                try:
                    if item.melt_weight_complete():
                        refresh_item_melt_from_latest_spot(item, spots)
                except Exception as exc:
                    logger.debug("Locked melt refresh skipped for %s: %s", item.id, exc)
            continue

        item_changed = False
        query = build_query_for_item(item)
        static_match = match_static_reference(
            query,
            {
                "year": item.year,
                "catalog_number": item.friedberg_number or item.pick_number,
                "serial_number": item.serial_number,
            },
        )
        hyd_res = hydrate_from_static_match(item, static_match, save=False)
        if hyd_res.get("updated_fields"):
            item_changed = True

        identity = {
            "category": item.category,
            "series": item.series,
            "year": item.year,
            "mint_mark": item.mint_mark,
            "denomination": getattr(item, "denomination", None),
            "card_number": getattr(item, "card_number", None),
            "set_code": getattr(item, "set_code", None),
        }
        learned = lookup_identity_from_learnings(identity)
        if learned and learned.get("set_key"):
            pack = CollectionPack.objects.filter(set_key=learned["set_key"]).first()
            if pack and not (item.series or "").strip() and not is_field_locked(item, "series"):
                item.series = pack.name[:120]
                item_changed = True
            if (
                pack
                and item.title
                and pack.name
                and not is_field_locked(item, "title")
                and _near_match(item.title, pack.name)
                and item.title != pack.name
            ):
                if not (item.grade and len(item.grade) > 1 and item.category == CollectionItem.Category.SLAB):
                    item.title = pack.name[:200]
                    item_changed = True

        if apply_emerging_liberty_specs_to_item(item):
            item_changed = True
        else:
            if normalize_item_physical_specs(item):
                item_changed = True
            if apply_fractional_specs_to_item(item):
                item_changed = True

        corpus_res = enrich_item_from_new_corpus_fields(item, save=False)
        if corpus_res.get("updated_fields"):
            item_changed = True

        if not is_field_locked(item, "market_value_unit"):
            try:
                lp = lookup_local_price(item, spots)
                if lp and lp.get("market_value") is not None:
                    new_mv = lp["market_value"]
                    if item.market_value_unit != new_mv:
                        item.market_value_unit = new_mv
                        item.valuation_source = CollectionItem.ValuationSource.LOCAL_GUIDE
                        item.valued_at = timezone.now()
                        item_changed = True
            except Exception as exc:
                logger.debug("Local price lookup skipped for %s: %s", item.id, exc)

        if item_changed and not dry_run:
            item.save()
            updated += 1
        elif item_changed and dry_run:
            updated += 1

        if not dry_run:
            try:
                if item.melt_weight_complete():
                    refresh_item_melt_from_latest_spot(item, spots)
            except Exception as exc:
                logger.debug("Melt refresh skipped for %s: %s", item.id, exc)

        if run_image_cleanup and photos_scanned < max_photos:
            for photo in item_photos:
                if photos_scanned >= max_photos:
                    break
                if photo.cleanup_pipeline_version >= IMAGE_CLEANUP_PIPELINE_VERSION:
                    continue
                photos_scanned += 1
                clean_res = evaluate_and_clean_photo(photo, dry_run=dry_run)
                if clean_res.get("cleaned"):
                    photos_cleaned += 1
                if clean_res.get("warnings"):
                    photos_flagged += 1
                    flags.append({"item_id": str(item.id), "title": item.title, "flag": "glare_or_blur"})

    now = timezone.now()
    if not dry_run:
        VaultReviewRun.objects.create(
            workspace=workspace,
            trigger=trigger,
            kb_version=rev,
            completed_at=now,
            items_scanned=items_scanned,
            items_updated=updated,
            items_skipped_locked=skipped_locked,
            photos_scanned=photos_scanned,
            photos_cleaned=photos_cleaned,
            photos_flagged=photos_flagged,
            flags=flags[:200],
        )
        workspace.last_uplifted_at = now
        workspace.last_kb_synced_version = rev
        workspace.last_kb_synced_at = now
        workspace.last_reviewed_at = now
        workspace.save(
            update_fields=[
                "last_uplifted_at",
                "last_kb_synced_version",
                "last_kb_synced_at",
                "last_reviewed_at",
            ]
        )
    return {
        "workspace_id": str(workspace.id),
        "kb_version": rev,
        "items_scanned": items_scanned,
        "items_updated": updated,
        "items_skipped_locked": skipped_locked,
        "photos_scanned": photos_scanned,
        "photos_cleaned": photos_cleaned,
        "photos_flagged": photos_flagged,
        "flags": flags,
        "dry_run": dry_run,
    }


def _near_match(a: str, b: str, threshold: float = 0.82) -> bool:
    a_t = set(a.lower().split())
    b_t = set(b.lower().split())
    if not a_t or not b_t:
        return False
    return len(a_t & b_t) / max(len(a_t | b_t), 1) >= threshold


def run_hourly_kb_delta_check(*, batch_size: int = 50, dry_run: bool = False) -> dict[str, Any]:
    """Check current KB revision and propagate updates deterministically to outdated vaults."""
    rev = compute_kb_revision()
    outdated = [
        ws
        for ws in _select_active_workspaces()
        if ws.last_kb_synced_version != rev
    ][:batch_size]
    if not outdated:
        return {"kb_version": rev, "workspaces_updated": 0, "results": []}
    results = [
        uplift_workspace(
            ws,
            trigger=VaultReviewRun.Trigger.HOURLY_DELTA,
            run_image_cleanup=False,
            dry_run=dry_run,
            kb_version=rev,
        )
        for ws in outdated
    ]
    return {"kb_version": rev, "workspaces_updated": len(results), "results": results}


def run_daily_vault_review_and_cleanup(
    *,
    max_photos_per_run: int = 50,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Post-04:15 UTC daily deterministic vault review, CV image cleanup, and backup pruning."""
    from apps.catalog.image_cleanup import prune_expired_photo_backups

    rev = compute_kb_revision()
    remaining_photos = max_photos_per_run
    reviews: list[dict[str, Any]] = []
    for ws in _select_active_workspaces():
        res = uplift_workspace(
            ws,
            trigger=VaultReviewRun.Trigger.DAILY_REVIEW,
            run_image_cleanup=remaining_photos > 0,
            dry_run=dry_run,
            max_photos=max(0, remaining_photos),
            kb_version=rev,
        )
        remaining_photos = max(0, remaining_photos - int(res.get("photos_scanned") or 0))
        reviews.append(res)
    pruned = prune_expired_photo_backups(dry_run=dry_run)
    return {"kb_version": rev, "reviewed": reviews, "backups_pruned": pruned}


def run_nightly_uplift_batch() -> dict[str, Any]:
    if metals_market_open():
        return {"skipped": True, "reason": "market_open"}
    results = []
    for ws in select_vaults_for_nightly_uplift():
        results.append(uplift_workspace(ws))
    return {"skipped": False, "uplifted": results}


def run_hourly_spot_melt_if_open() -> dict[str, Any]:
    if not metals_market_open():
        return {"skipped": True, "reason": "market_closed"}
    from apps.valuation.services import refresh_spot_prices

    refresh_spot_prices()
    count = 0
    try:
        from apps.valuation.services import refresh_item_melt_from_latest_spot

        for item in CollectionItem.objects.exclude(status=CollectionItem.Status.SOLD).iterator():
            if item.melt_weight_complete():
                refresh_item_melt_from_latest_spot(item)
                count += 1
    except Exception as exc:
        logger.debug("Open-market melt refresh skipped: %s", exc)
    return {"skipped": False, "melt_refreshed": count}
