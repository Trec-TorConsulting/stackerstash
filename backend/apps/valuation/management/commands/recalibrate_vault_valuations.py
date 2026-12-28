from __future__ import annotations

import json
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections, transaction
from django.utils import timezone

from apps.accounts.models import ProviderCredential, Workspace, resolve_workspace_secret
from apps.catalog.fractional_metal import apply_fractional_specs_to_item
from apps.catalog.hydration import (
    build_query_for_item,
    enrich_item_from_new_corpus_fields,
    hydrate_from_static_match,
    hydrate_item_from_sources,
)
from apps.catalog.models import CollectionItem, compute_fine_troy_oz
from apps.catalog.reference_catalog import match_static_reference
from apps.catalog.reference_data.banknote_guru import analyze_us_serial
from apps.catalog.weight_and_metal import (
    apply_stamped_weight_and_metal_to_item,
    normalize_item_physical_specs,
    weight_to_grams,
    weights_contradict,
)
from apps.valuation.local_pricing import lookup_local_price
from apps.valuation.models import ValuationHistory
from apps.valuation.narrative import finalize_narrative
from apps.valuation.providers import (
    lookup_bullion_dealer_benchmark,
    lookup_cert_metadata,
    lookup_fractional_metal_benchmark,
    lookup_goldback_exchange_benchmark,
    lookup_numista_specs,
)
from apps.valuation.services import (
    _narrative_quotes,
    get_latest_spot_map,
    reconcile_item_valuation,
)
from apps.vision.services import inspect_item_weight_and_specs_from_photos

_EMPTY_SPEC_TEXT_FIELDS = (
    "country",
    "year",
    "mint_mark",
    "mint_or_refiner",
    "denomination",
    "series",
    "variety",
    "cert_number",
    "composition",
    "edge_type",
    "designer",
)
_EMPTY_SPEC_NUM_FIELDS = ("mintage", "diameter_mm", "thickness_mm")
_COIN_COMPLETENESS_FIELDS = (
    "mintage",
    "composition",
    "gross_weight_grams",
    "diameter_mm",
    "thickness_mm",
    "edge_type",
    "designer",
)


def _resolve_workspace(selector: str | None) -> Workspace | None:
    if not selector:
        return None
    raw = str(selector).strip()
    try:
        parsed_uuid = uuid.UUID(raw)
    except ValueError:
        parsed_uuid = None
    if parsed_uuid is not None:
        ws = Workspace.objects.filter(id=parsed_uuid).first()
        if ws is not None:
            return ws
    ws = Workspace.objects.filter(slug=raw).first()
    if ws is None:
        raise CommandError(f"Workspace not found: {selector}")
    return ws


def _compute_melt_unit(item: CollectionItem, spots: dict[str, Decimal]) -> Decimal:
    if item.metal_type == CollectionItem.MetalType.NONE:
        return Decimal("0.00")
    spot = spots.get(item.metal_type)
    if spot is None:
        return Decimal("0.00")
    fine = item.fine_troy_oz or Decimal("0")
    if fine <= Decimal("0"):
        return Decimal("0.00")
    return (fine * spot).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _norm_specs(item: CollectionItem) -> bool:
    """Apply physical-spec normalization and stamped overrides, tracking any field change."""
    before = (
        item.metal_type,
        item.weight_value,
        item.weight_unit,
        item.purity,
        item.gross_weight_grams,
        item.category,
        item.fine_troy_oz,
    )
    apply_fractional_specs_to_item(item)
    apply_stamped_weight_and_metal_to_item(item)
    normalize_item_physical_specs(item)
    item.fine_troy_oz = compute_fine_troy_oz(
        item.weight_value,
        item.weight_unit,
        item.purity,
        item.metal_type,
    )
    after = (
        item.metal_type,
        item.weight_value,
        item.weight_unit,
        item.purity,
        item.gross_weight_grams,
        item.category,
        item.fine_troy_oz,
    )
    return before != after


def _apply_photo_inspection(item: CollectionItem) -> dict[str, Any] | None:
    """Inspect photos via multimodal AI and apply non-USER verified weight/metal/specs."""
    res = inspect_item_weight_and_specs_from_photos(item, item.workspace)
    if not res:
        return None

    prov = dict(item.specs_provenance) if isinstance(item.specs_provenance, dict) else {}
    attrs = dict(item.attributes) if isinstance(item.attributes, dict) else {}

    def _set_unlocked(field: str, val: Any, tag: str = "VISION_PHOTO") -> None:
        if prov.get(field) == "USER":
            return
        if val in (None, "", []):
            return
        setattr(item, field, val)
        prov[field] = tag

    # Fix misclassified CARD on bullion/coin items
    res_cat = res.get("category") or ""
    if (
        res_cat
        and item.category == CollectionItem.Category.CARD
        and not str(attrs.get("card_game") or "").strip()
        and res_cat != CollectionItem.Category.CARD
    ):
        _set_unlocked("category", res_cat)

    conf = res.get("weight_confidence") or "LOW"
    corrected_title = str(res.get("corrected_title") or "").strip()
    is_slabbed = item.grading_service != CollectionItem.GradingService.NONE
    if corrected_title and conf == "HIGH":
        if prov.get("title") != "USER" and corrected_title != item.title:
            _set_unlocked("title", corrected_title)
        for id_field in ("series", "denomination", "year", "mint_mark"):
            cand = str(res.get(id_field) or "").strip()
            if cand and prov.get(id_field) != "USER" and cand != str(getattr(item, id_field, "") or "").strip():
                _set_unlocked(id_field, cand)
        cert_cand = str(res.get("cert_number") or "").strip()
        if (
            is_slabbed
            and cert_cand
            and prov.get("cert_number") != "USER"
            and cert_cand.lower() != str(item.cert_number or "").strip().lower()
            and not CollectionItem.objects.filter(
                workspace=item.workspace, cert_number__iexact=cert_cand
            )
            .exclude(pk=item.pk)
            .exists()
        ):
            _set_unlocked("cert_number", cert_cand)

    res_metal = res.get("metal_type") or ""
    res_wt = res.get("weight_value")
    res_unit = res.get("weight_unit") or "OZ_T"
    res_purity = res.get("purity")
    res_gross = res.get("gross_weight_grams")

    if (
        res_purity is not None
        and res_purity < Decimal("0.98")
        and res_unit == "OZ_T"
        and res_gross is not None
        and res_gross > Decimal("0")
    ):
        res_wt = res_gross
        res_unit = "G"

    if conf in {"HIGH", "MEDIUM"}:
        if res_metal and prov.get("metal_type") != "USER":
            if item.metal_type in {"", CollectionItem.MetalType.NONE} or conf == "HIGH":
                _set_unlocked("metal_type", res_metal)

        eff_metal = str(item.metal_type or CollectionItem.MetalType.NONE).upper()
        if eff_metal == CollectionItem.MetalType.NONE:
            if prov.get("weight_value") != "USER":
                item.weight_value = Decimal("0.000000")
                prov["weight_value"] = "VISION_PHOTO"
            if res_gross is not None and prov.get("gross_weight_grams") != "USER":
                if not item.gross_weight_grams or conf == "HIGH":
                    item.gross_weight_grams = res_gross
                    prov["gross_weight_grams"] = "VISION_PHOTO"
        elif res_wt is not None and res_wt > Decimal("0"):
            cur_g = weight_to_grams(item.weight_value, item.weight_unit)
            new_g = weight_to_grams(res_wt, res_unit)
            contradictory = (
                cur_g is None
                or cur_g <= Decimal("0")
                or (conf == "HIGH" and new_g is not None and weights_contradict(cur_g, new_g, tolerance=Decimal("0.15")))
            )
            if contradictory:
                _set_unlocked("weight_value", res_wt)
                _set_unlocked("weight_unit", res_unit)
            if res_purity is not None and (not item.purity or item.purity <= Decimal("0") or conf == "HIGH"):
                _set_unlocked("purity", res_purity)
            if res_gross is not None and (
                not item.gross_weight_grams
                or item.gross_weight_grams <= Decimal("0")
                or (conf == "HIGH" and weights_contradict(item.gross_weight_grams, res_gross, tolerance=Decimal("0.20")))
            ):
                _set_unlocked("gross_weight_grams", res_gross)

    # Backfill empty descriptive/catalog specs (never overwriting populated values)
    for field in _EMPTY_SPEC_TEXT_FIELDS:
        if field == "cert_number" and not is_slabbed:
            continue
        cur = str(getattr(item, field, "") or "").strip()
        cand = str(res.get(field) or "").strip()
        if not cur and cand:
            if field == "cert_number" and (
                CollectionItem.objects.filter(workspace=item.workspace, cert_number__iexact=cand)
                .exclude(pk=item.pk)
                .exists()
            ):
                continue
            _set_unlocked(field, cand)
    for field in _EMPTY_SPEC_NUM_FIELDS:
        cur = getattr(item, field, None)
        cand = res.get(field)
        if not cur and cand is not None:
            _set_unlocked(field, cand)

    if (
        item.grading_service == CollectionItem.GradingService.NONE
        and item.category in {"COIN", "PAPER", "FLIPPER", "ROUND", "CARD"}
    ):
        if not str(item.estimated_grade or "").strip() and res.get("estimated_grade"):
            _set_unlocked("estimated_grade", res["estimated_grade"])
        if not str(item.estimated_grade_range or "").strip() and res.get("estimated_grade_range"):
            item.estimated_grade_range = res["estimated_grade_range"]
        if not str(item.estimated_grade_rationale or "").strip() and res.get("estimated_grade_rationale"):
            item.estimated_grade_rationale = res["estimated_grade_rationale"]

    item.specs_provenance = prov
    return res


def _apply_hydration(
    item: CollectionItem,
    *,
    pcgs_token: str,
    numista_key: str,
) -> None:
    """Hydrate missing factual specs from static reference, serial analysis, PCGS, and Numista."""
    query = build_query_for_item(item)
    match = match_static_reference(
        query,
        {
            "year": item.year,
            "catalog_number": item.friedberg_number or item.pick_number,
            "serial_number": item.serial_number,
            "set_code": (item.attributes or {}).get("set_code") if isinstance(item.attributes, dict) else "",
            "card_number": (item.attributes or {}).get("card_number") if isinstance(item.attributes, dict) else "",
        },
    )
    hydrate_from_static_match(item, match, save=False)
    enrich_item_from_new_corpus_fields(item, save=False)

    if item.category == CollectionItem.Category.PAPER and item.serial_number:
        analysis = analyze_us_serial(item.serial_number)
        if analysis:
            paper_specs: dict[str, Any] = {
                "fancy_serial_tags": analysis.get("patterns") or [],
                "serial_analysis": analysis,
            }
            if item.friedberg_number:
                paper_specs["friedberg_number"] = item.friedberg_number
            hydrate_item_from_sources(item, [("STATIC", paper_specs)], save=False)

    candidates: list[tuple[str, dict[str, Any]]] = []
    if item.grading_service == CollectionItem.GradingService.PCGS and item.cert_number and pcgs_token:
        cert_res = lookup_cert_metadata(
            item.grading_service,
            item.cert_number,
            pcgs_token=pcgs_token,
            workspace=item.workspace,
        )
        if cert_res and cert_res.get("specs"):
            candidates.append((cert_res.get("source", "PCGS"), cert_res["specs"]))

    missing_coin_spec = any(
        getattr(item, f, None) in (None, "", [], {}) for f in _COIN_COMPLETENESS_FIELDS
    )
    if (
        missing_coin_spec
        and numista_key
        and item.category in {"COIN", "SLAB", "FLIPPER"}
    ):
        nm_res = lookup_numista_specs(
            item.title,
            year=item.year,
            country=item.country,
            denomination=item.denomination,
            api_key=numista_key,
            workspace=item.workspace,
        )
        if nm_res and nm_res.get("specs"):
            candidates.append(("NUMISTA", nm_res["specs"]))

    if candidates:
        hydrate_item_from_sources(item, candidates, save=False)


def _snapshot_item_state(item: CollectionItem) -> tuple[Any, ...]:
    return (
        item.category,
        item.title,
        item.country,
        item.year,
        item.mint_mark,
        item.mint_or_refiner,
        item.denomination,
        item.series,
        item.variety,
        item.cert_number,
        item.metal_type,
        item.weight_value,
        item.weight_unit,
        item.purity,
        item.fine_troy_oz,
        item.gross_weight_grams,
        item.composition,
        item.mintage,
        item.diameter_mm,
        item.thickness_mm,
        item.edge_type,
        item.designer,
        item.estimated_grade,
        item.estimated_grade_range,
        item.estimated_grade_rationale,
        item.collectibility_tier,
        item.hold_outlook,
        tuple(item.valuation_drivers or []),
        item.melt_value_unit,
        item.market_value_unit,
        item.market_value_low,
        item.market_value_high,
        item.valuation_source,
    )


def _recalibrate_item(
    item: CollectionItem,
    spots: dict[str, Decimal],
    *,
    apply_changes: bool,
    inspect_photos: bool = False,
    skip_photo_complete: bool = False,
    hydrate: bool = False,
    pcgs_token: str = "",
    numista_key: str = "",
    defer_save: bool = False,
) -> tuple[str, dict[str, Any] | None, Any | None]:
    prov = dict(item.specs_provenance) if isinstance(item.specs_provenance, dict) else {}
    old_state = _snapshot_item_state(item)
    old_market = item.market_value_unit
    old_low = item.market_value_low
    old_high = item.market_value_high
    old_source = item.valuation_source
    old_melt = item.melt_value_unit

    already_photo_inspected = "VISION_PHOTO" in prov.values()
    run_photo = inspect_photos and not (skip_photo_complete and already_photo_inspected)
    photo_res = _apply_photo_inspection(item) if run_photo else None
    if hydrate:
        _apply_hydration(item, pcgs_token=pcgs_token, numista_key=numista_key)

    _norm_specs(item)
    new_melt = _compute_melt_unit(item, spots)
    item.melt_value_unit = new_melt

    if prov.get("market_value_unit") == "USER":
        spec_changed = _snapshot_item_state(item) != old_state
        persist_locked = (lambda: item.save()) if (apply_changes and spec_changed) else None
        if persist_locked is not None and not defer_save:
            persist_locked()
            persist_locked = None
        return (
            "SKIPPED_USER_LOCKED",
            {
                "id": item.id,
                "title": item.title,
                "old_market": str(old_market),
                "new_market": str(old_market),
                "old_source": old_source,
                "new_source": old_source,
                "spec_changed": spec_changed,
                "photo_inspected": photo_res is not None,
            },
            persist_locked,
        )

    is_card = bool(item.category == CollectionItem.Category.CARD or item.is_card_item)
    local_price_res = lookup_local_price(item, spots)
    bullion_bench = (
        None
        if is_card
        else lookup_bullion_dealer_benchmark(
            item.title,
            item.metal_type,
            item.melt_value_unit,
        )
    )
    goldback_bench = (
        None
        if is_card
        else lookup_goldback_exchange_benchmark(
            item.title,
            item.series,
            item.denomination,
            item.melt_value_unit,
        )
    )
    fractional_bench = (
        None
        if is_card
        else lookup_fractional_metal_benchmark(
            item.title,
            item.series,
            item.denomination,
            item.notes,
            item.metal_type,
            item.fine_troy_oz or Decimal("0"),
            item.melt_value_unit,
            attributes=dict(item.attributes or {}),
        )
    )
    existing_ai_val = (
        old_market
        if old_source == CollectionItem.ValuationSource.AI_ESTIMATE and old_market > Decimal("0")
        else None
    )

    reconciled = reconcile_item_valuation(
        item,
        local_price_res=local_price_res,
        bullion_bench=bullion_bench,
        goldback_bench=goldback_bench,
        fractional_bench=fractional_bench,
        ai_val=existing_ai_val,
        is_card=is_card,
    )

    new_market = reconciled["market_value_unit"]
    new_low = reconciled["market_value_low"]
    new_high = reconciled["market_value_high"]
    new_source = reconciled["valuation_source"]
    new_conf = reconciled["valuation_confidence"]
    new_est = bool(reconciled["is_estimate"])

    if new_market is not None and new_source is not None:
        if new_melt > Decimal("0") and new_market < new_melt:
            new_market = new_melt
        if new_low is None:
            new_low = new_market
        if new_high is None:
            new_high = new_market
        if new_melt > Decimal("0") and new_low < new_melt:
            new_low = new_melt
        new_low = min(new_low, new_market)
        new_high = max(new_high, new_market)

    market_changed = (
        new_market is not None
        and new_source is not None
        and (
            new_market != old_market
            or new_low != old_low
            or new_high != old_high
            or new_source != old_source
        )
    )

    if new_market is not None and new_source is not None:
        item.market_value_unit = new_market
        item.market_value_low = new_low
        item.market_value_high = new_high
        item.valuation_source = new_source
        item.valuation_confidence = new_conf
        item.is_estimate = new_est
        if market_changed:
            item.valued_at = timezone.now()

    tier, drivers, hold_outlook = finalize_narrative(
        item,
        melt=item.melt_value_unit,
        market=item.market_value_unit if item.market_value_unit > 0 else None,
        market_quotes=_narrative_quotes(
            None, None, None, None, None, None, None, None,
            bullion_bench, goldback_bench, fractional_bench, local_price_res,
        ),
        ai_raw=photo_res,
        base_drivers=reconciled["valuation_drivers"],
    )
    if prov.get("collectibility_tier") != "USER" and (not item.collectibility_tier or market_changed):
        item.collectibility_tier = tier
    if not str(item.hold_outlook or "").strip() or market_changed:
        item.hold_outlook = hold_outlook
    if not (item.valuation_drivers or []) or market_changed:
        item.valuation_drivers = drivers

    new_state = _snapshot_item_state(item)
    any_changed = new_state != old_state
    spec_changed = new_state[:29] != old_state[:29]
    if not any_changed:
        return "UNCHANGED", None, None

    def _persist() -> None:
        with transaction.atomic():
            item.save()
            if market_changed and new_source is not None:
                ValuationHistory.objects.create(
                    item=item,
                    melt_value_unit=item.melt_value_unit,
                    market_value_unit=item.market_value_unit,
                    source=new_source,
                    is_estimate=item.is_estimate,
                    raw_payload={
                        "recalibrated": True,
                        "old_market": str(old_market),
                        "old_source": old_source,
                        "spec_changed": spec_changed,
                        "photo_inspected": photo_res is not None,
                        "weight_evidence": (photo_res or {}).get("weight_evidence") or "",
                        "local_price": json.loads(json.dumps(local_price_res, default=str)) if local_price_res else None,
                    },
                )

    persist_fn = _persist if apply_changes else None
    if persist_fn is not None and not defer_save:
        persist_fn()
        persist_fn = None

    return (
        "UPDATED",
        {
            "id": item.id,
            "title": item.title,
            "old_market": str(old_market),
            "new_market": str(item.market_value_unit),
            "old_source": old_source,
            "new_source": item.valuation_source,
            "old_melt": str(old_melt),
            "new_melt": str(item.melt_value_unit),
            "spec_changed": spec_changed,
            "photo_inspected": photo_res is not None,
        },
        persist_fn,
    )


class Command(BaseCommand):
    help = "Recalibrate vault item physical specs, photo weights, completeness specs, and deterministic valuations."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--workspace",
            default=None,
            help="Optional workspace slug or UUID to scope recalibration.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Preview adjustments without modifying the database (default unless --apply is set).",
        )
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Persist normalized specs, photo weights, completeness fields, and recalibrated valuations.",
        )
        parser.add_argument(
            "--inspect-photos",
            action="store_true",
            help="Inspect item photos via multimodal AI to verify stamped weights, metal, purity, and specs.",
        )
        parser.add_argument(
            "--skip-photo-complete",
            action="store_true",
            help="With --inspect-photos, skip vision calls for items that already have VISION_PHOTO provenance.",
        )
        parser.add_argument(
            "--hydrate",
            action="store_true",
            help="Run static reference, PCGS/Numista BYOK, serial analysis, and narrative hydration.",
        )
        parser.add_argument(
            "--sleep",
            type=float,
            default=None,
            help="Seconds to pause between items (default 0.3 when --inspect-photos is enabled, else 0.0).",
        )
        parser.add_argument(
            "--offset",
            type=int,
            default=0,
            help="Optional item offset to start from.",
        )
        parser.add_argument(
            "--limit",
            type=int,
            default=0,
            help="Optional max number of items to process (0 = all).",
        )
        parser.add_argument(
            "--workers",
            type=int,
            default=1,
            help="Number of concurrent worker threads for photo/API recalibration (default 1).",
        )

    def handle(self, *args, **options) -> None:
        workspace = _resolve_workspace(options.get("workspace"))
        dry_run = bool(options.get("dry_run")) or not bool(options.get("apply"))
        apply_changes = bool(options.get("apply")) and not bool(options.get("dry_run"))
        inspect_photos = bool(options.get("inspect_photos"))
        skip_photo_complete = bool(options.get("skip_photo_complete"))
        hydrate = bool(options.get("hydrate"))
        sleep_opt = options.get("sleep")
        sleep_secs = float(sleep_opt) if sleep_opt is not None else (0.3 if inspect_photos else 0.0)
        offset = max(0, int(options.get("offset") or 0))
        limit = max(0, int(options.get("limit") or 0))
        workers = max(1, min(8, int(options.get("workers") or 1)))

        qs = (
            CollectionItem.objects.select_related("workspace")
            .prefetch_related("photos")
            .exclude(status=CollectionItem.Status.SOLD)
            .order_by("created_at", "id")
        )
        if workspace is not None:
            qs = qs.filter(workspace=workspace)
        if offset:
            qs = qs[offset:]
        if limit:
            qs = qs[:limit]
        items = list(qs)

        spots = get_latest_spot_map()
        creds_cache: dict[str, tuple[str, str]] = {}

        if hydrate:
            for item in items:
                key = str(item.workspace_id)
                if key not in creds_cache:
                    creds_cache[key] = (
                        resolve_workspace_secret(item.workspace, ProviderCredential.Provider.PCGS),
                        resolve_workspace_secret(item.workspace, ProviderCredential.Provider.NUMISTA_KEY),
                    )

        scanned = 0
        updated = 0
        skipped_user_locked = 0
        unchanged = 0
        photo_inspected_count = 0
        changes: list[dict[str, Any]] = []
        total = len(items)
        stats_lock = threading.Lock()

        def _process_one(item: CollectionItem, *, defer_save: bool) -> tuple[str, dict[str, Any] | None, Any | None]:
            try:
                pcgs_tok, numista_tok = creds_cache.get(str(item.workspace_id), ("", "")) if hydrate else ("", "")
                res = _recalibrate_item(
                    item,
                    spots,
                    apply_changes=apply_changes,
                    inspect_photos=inspect_photos,
                    skip_photo_complete=skip_photo_complete,
                    hydrate=hydrate,
                    pcgs_token=pcgs_tok,
                    numista_key=numista_tok,
                    defer_save=defer_save,
                )
                if sleep_secs > 0 and (res[1] or {}).get("photo_inspected"):
                    time.sleep(sleep_secs)
                return res
            finally:
                if defer_save:
                    close_old_connections()

        def _record_result(done_idx: int, status_flag: str, detail: dict[str, Any] | None, persist_fn: Any | None) -> None:
            nonlocal scanned, updated, skipped_user_locked, unchanged, photo_inspected_count
            if persist_fn is not None:
                persist_fn()
            with stats_lock:
                scanned += 1
                if detail and detail.get("photo_inspected"):
                    photo_inspected_count += 1
                if status_flag == "UPDATED":
                    updated += 1
                    if detail:
                        changes.append(detail)
                elif status_flag == "SKIPPED_USER_LOCKED":
                    skipped_user_locked += 1
                    if detail and detail.get("spec_changed"):
                        changes.append(detail)
                else:
                    unchanged += 1

                if done_idx % 10 == 0 or done_idx == total:
                    sys.stderr.write(
                        f"[recalibrate] {done_idx}/{total} scanned (updated={updated}, photo_inspected={photo_inspected_count}, unchanged={unchanged})\n"
                    )
                    sys.stderr.flush()

        if workers > 1 and total > 1:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = [pool.submit(_process_one, item, defer_save=True) for item in items]
                for done_idx, fut in enumerate(as_completed(futures), start=1):
                    status_flag, detail, persist_fn = fut.result()
                    _record_result(done_idx, status_flag, detail, persist_fn)
        else:
            for done_idx, item in enumerate(items, start=1):
                status_flag, detail, persist_fn = _process_one(item, defer_save=False)
                _record_result(done_idx, status_flag, detail, persist_fn)

        summary = {
            "workspace": workspace.slug if workspace is not None else "ALL",
            "mode": "dry-run" if dry_run else "apply",
            "inspect_photos": inspect_photos,
            "hydrate": hydrate,
            "scanned": scanned,
            "updated": updated,
            "photo_inspected": photo_inspected_count,
            "skipped_user_locked": skipped_user_locked,
            "unchanged": unchanged,
            "changes": changes[:50],
        }
        self.stdout.write(json.dumps(summary, indent=2, default=str))
