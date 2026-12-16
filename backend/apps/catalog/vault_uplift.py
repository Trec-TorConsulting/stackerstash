"""Non-AI weekly vault uplift + open-market spot/melt helpers."""

from __future__ import annotations

import math
from datetime import datetime, timezone as dt_timezone
from typing import Any

from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import Workspace
from apps.catalog.collection_learning import lookup_identity_from_learnings
from apps.catalog.collection_models import CollectionPack
from apps.catalog.models import CollectionItem, ItemPhoto


def metals_market_open(now: datetime | None = None) -> bool:
    """Simple UTC metals window: Mon–Fri 13:00–21:00 UTC (approx COMEX day)."""
    now = now or timezone.now()
    if timezone.is_naive(now):
        now = timezone.make_aware(now, dt_timezone.utc)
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
    # Prefer least-recently uplifted, then bucket by uuid ordinal % 7 == weekday
    ranked = sorted(
        active,
        key=lambda ws: (
            ws.last_uplifted_at or datetime(1970, 1, 1, tzinfo=dt_timezone.utc),
            str(ws.id),
        ),
    )
    bucket = [ws for ws in ranked if (ws.id.int % 7) == weekday]
    chosen = (bucket or ranked)[:n]
    return chosen


def uplift_workspace(workspace: Workspace) -> dict[str, Any]:
    """Fill AUTO/empty identity from static/learnings; flag evidence gaps; no AI."""
    updated = 0
    flags: list[dict[str, Any]] = []
    items = CollectionItem.objects.filter(workspace=workspace).exclude(
        status=CollectionItem.Status.SOLD
    )
    for item in items.iterator():
        fields: list[str] = []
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
            if pack and not (item.series or "").strip():
                item.series = pack.name[:120]
                fields.append("series")
            # Near-canonical USER title normalize when close
            if pack and item.title and pack.name:
                if _near_match(item.title, pack.name) and item.title != pack.name:
                    # Only normalize when not a certified grade lock signal
                    if not (item.grade and len(item.grade) > 1 and item.category == CollectionItem.Category.SLAB):
                        item.title = pack.name[:200]
                        fields.append("title")

        # Evidence flags — never invent data
        photos = list(ItemPhoto.objects.filter(item=item).values_list("label", flat=True))
        labels = {str(p).upper() for p in photos}
        if "REVERSE" not in labels and "SLAB_BACK" not in labels and item.category in {
            CollectionItem.Category.COIN,
            CollectionItem.Category.SLAB,
            CollectionItem.Category.PAPER,
            CollectionItem.Category.CARD,
        }:
            flags.append({"item_id": str(item.id), "flag": "missing_reverse_photo"})
        if item.purchase_price is None:
            flags.append({"item_id": str(item.id), "flag": "missing_purchase_price"})

        if fields:
            item.save(update_fields=list(set(fields)))
            updated += 1

        # Stale melt refresh via non-AI helper
        try:
            from apps.valuation.services import refresh_item_melt_from_latest_spot

            if item.melt_weight_complete():
                refresh_item_melt_from_latest_spot(item)
        except Exception:
            pass

    workspace.last_uplifted_at = timezone.now()
    workspace.save(update_fields=["last_uplifted_at"])
    return {"workspace_id": str(workspace.id), "items_updated": updated, "flags": flags}


def _near_match(a: str, b: str, threshold: float = 0.82) -> bool:
    a_t = set(a.lower().split())
    b_t = set(b.lower().split())
    if not a_t or not b_t:
        return False
    return len(a_t & b_t) / max(len(a_t | b_t), 1) >= threshold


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
    # Melt recompute for items with complete weight
    count = 0
    try:
        from apps.valuation.services import refresh_item_melt_from_latest_spot

        for item in CollectionItem.objects.exclude(status=CollectionItem.Status.SOLD).iterator():
            if item.melt_weight_complete():
                refresh_item_melt_from_latest_spot(item)
                count += 1
    except Exception:
        pass
    return {"skipped": False, "melt_refreshed": count}
