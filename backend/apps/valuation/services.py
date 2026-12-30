from __future__ import annotations

import logging
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.accounts.models import ProviderCredential, Workspace, resolve_workspace_secret
from apps.catalog.models import CollectionItem

from .fx import get_fx_payload, get_fx_rate
from .models import AppraisalJob, SpotPriceSnapshot, ValuationHistory
from .providers import (
    fetch_spot_prices_from_gold_api,
    lookup_bullion_dealer_benchmark,
    lookup_cert_metadata,
    lookup_collectr_price,
    lookup_ebay_sold_comps,
    lookup_fractional_metal_benchmark,
    lookup_goldback_exchange_benchmark,
    lookup_greysheet,
    lookup_numismedia,
    lookup_numista_specs,
    lookup_pricecharting_card,
    lookup_scryfall_card,
    lookup_tcgdex_card,
    lookup_tcgplayer_price,
    lookup_zero_key_public_comps,
)
from .valuation_math import (
    VALUATION_MODE_LIQUIDATION,
    VALUATION_MODE_RETAIL,
    VALUATION_MODES,
    liquidation_value_unit,
    normalize_currency,
    quantize_money,
    valuation_unit_usd,
)

logger = logging.getLogger(__name__)


def get_latest_spot_map() -> dict[str, Decimal]:
    """Return latest USD/troy-oz spot price per metal type."""
    latest: dict[str, Decimal] = {}
    for metal_type, _ in CollectionItem.MetalType.choices:
        if metal_type == CollectionItem.MetalType.NONE:
            continue
        snap = SpotPriceSnapshot.objects.filter(metal_type=metal_type).first()
        if snap:
            latest[metal_type] = snap.price_usd_per_troy_oz
    return latest


def refresh_item_melt_from_latest_spot(
    item: CollectionItem, spot_map: dict[str, Decimal] | None = None
) -> CollectionItem:
    """Recompute item.melt_value_unit from latest spot prices."""
    spots = spot_map if spot_map is not None else get_latest_spot_map()
    if item.metal_type != CollectionItem.MetalType.NONE and item.metal_type in spots:
        melt = (item.fine_troy_oz * spots[item.metal_type]).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        item.melt_value_unit = melt
        if melt > Decimal("0.00") and (
            item.valuation_source == CollectionItem.ValuationSource.SPOT_MELT
            or item.market_value_unit == Decimal("0.00")
        ):
            item.market_value_unit = melt
            item.valuation_source = CollectionItem.ValuationSource.SPOT_MELT
            item.is_estimate = False
            item.valued_at = timezone.now()
        item.save(
            update_fields=[
                "melt_value_unit",
                "market_value_unit",
                "valuation_source",
                "is_estimate",
                "valued_at",
            ]
        )
    return item


_SPOT_FETCH_COOLDOWN_KEY = "valuation:spot_fetch_cooldown"
_SPOT_FETCH_COOLDOWN_SECONDS = 30


def refresh_spot_prices(workspace: Workspace | None = None) -> dict[str, Decimal]:
    """Fetch live spot prices outside DB transaction, store snapshots, and bulk-update melt values."""
    from django.core.cache import cache

    fetched: dict[str, Decimal] | None = None
    has_snapshots = SpotPriceSnapshot.objects.exists()
    if (not has_snapshots or cache.add(_SPOT_FETCH_COOLDOWN_KEY, True, timeout=_SPOT_FETCH_COOLDOWN_SECONDS)):
        try:
            fetched = fetch_spot_prices_from_gold_api()
        except Exception as exc:
            logger.warning("Spot fetch failed: %s", exc)
            cache.delete(_SPOT_FETCH_COOLDOWN_KEY)

    with transaction.atomic():
        if fetched:
            SpotPriceSnapshot.objects.bulk_create(
                [
                    SpotPriceSnapshot(
                        metal_type=metal_type,
                        price_usd_per_troy_oz=price,
                        source="gold-api.com",
                    )
                    for metal_type, price in fetched.items()
                ]
            )
        spots = get_latest_spot_map()
        bullion_qs = CollectionItem.objects.exclude(metal_type=CollectionItem.MetalType.NONE)
        if workspace is not None:
            bullion_qs = bullion_qs.filter(workspace=workspace)
        changed: list[CollectionItem] = []
        now = timezone.now()
        for item in bullion_qs.iterator(chunk_size=200):
            if item.metal_type not in spots:
                continue
            old_melt = item.melt_value_unit
            old_market = item.market_value_unit
            melt = (item.fine_troy_oz * spots[item.metal_type]).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            prov = dict(item.specs_provenance or {})
            user_locked = prov.get("market_value_unit") == "USER"
            item_changed = False
            if melt != old_melt:
                item.melt_value_unit = melt
                item_changed = True
            if not user_locked:
                if item.valuation_source == CollectionItem.ValuationSource.LOCAL_GUIDE:
                    from apps.valuation.local_pricing import lookup_local_price

                    lp = lookup_local_price(item, spots)
                    if lp and lp.get("market_value"):
                        new_mkt = Decimal(str(lp["market_value"])).quantize(Decimal("0.01"))
                        new_lo = Decimal(str(lp["low_usd"])).quantize(Decimal("0.01"))
                        new_hi = Decimal(str(lp["high_usd"])).quantize(Decimal("0.01"))
                        if (new_mkt, new_lo, new_hi) != (item.market_value_unit, item.market_value_low, item.market_value_high):
                            item.market_value_unit = new_mkt
                            item.market_value_low = new_lo
                            item.market_value_high = new_hi
                            item.valued_at = now
                            item_changed = True
                elif (item.fine_troy_oz or Decimal("0")) > Decimal("0") and melt > Decimal("0.00") and (
                    item.valuation_source == CollectionItem.ValuationSource.SPOT_MELT
                    or old_market == Decimal("0.00")
                ):
                    item.market_value_unit = melt
                    item.valuation_source = CollectionItem.ValuationSource.SPOT_MELT
                    item.is_estimate = False
                    item.valued_at = now
                    item_changed = True

            # Always preserve melt <= low <= market <= high on changed items
            eff_melt = item.melt_value_unit or Decimal("0.00")
            eff_mkt = item.market_value_unit or Decimal("0.00")
            if eff_melt > Decimal("0.00") and eff_mkt > Decimal("0.00") and eff_mkt < eff_melt:
                item.market_value_unit = eff_melt
                eff_mkt = eff_melt
                item_changed = True
            if item.market_value_low is not None:
                floor_lo = max(eff_melt, Decimal("0.00"))
                if item.market_value_low < floor_lo or item.market_value_low > eff_mkt:
                    item.market_value_low = max(floor_lo, min(item.market_value_low, eff_mkt))
                    item_changed = True
            if item.market_value_high is not None and item.market_value_high < eff_mkt:
                item.market_value_high = eff_mkt
                item_changed = True

            if item_changed:
                changed.append(item)
        if changed:
            CollectionItem.objects.bulk_update(
                changed,
                [
                    "melt_value_unit",
                    "market_value_unit",
                    "market_value_low",
                    "market_value_high",
                    "valuation_source",
                    "is_estimate",
                    "valued_at",
                    "updated_at",
                ],
                batch_size=200,
            )
    return spots


def convert_to_usd(amount: Decimal | float | int | str, currency: str) -> Decimal | None:
    """Convert foreign currency to USD using synced StaticMarketBaseline FX rates with static fallback.
    Returns None for unsupported currencies rather than treating foreign amounts as USD.
    """
    amt = Decimal(str(amount))
    cur = (currency or "USD").upper().strip()
    if cur == "USD":
        return amt.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    rate: Decimal | None = None
    try:
        from apps.catalog.models import StaticMarketBaseline

        bl = StaticMarketBaseline.objects.filter(
            metric_kind=StaticMarketBaseline.MetricKind.FX_RATE,
            symbol=cur,
        ).first()
        if bl and bl.value > 0:
            rate = bl.value
    except Exception as exc:
        logger.debug("FX baseline lookup failed: %s", exc)

    if rate is None:
        # Static fallback rates (EUR, GBP, CAD, AUD, JPY, CHF per 1 USD)
        fallback_rates: dict[str, Decimal] = {
            "EUR": Decimal("0.92"),
            "GBP": Decimal("0.79"),
            "CAD": Decimal("1.36"),
            "AUD": Decimal("1.52"),
            "JPY": Decimal("155.00"),
            "CHF": Decimal("0.89"),
        }
        rate = fallback_rates.get(cur)

    if rate and rate > 0:
        return (amt / rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    logger.warning("Unsupported currency %r in convert_to_usd; skipping conversion.", cur)
    return None


def compute_grading_roi_usd(
    raw_market_val: Decimal | float | int | str,
    graded_market_val: Decimal | float | int | str,
    service: str = "PCGS",
    tier: str = "ECONOMY",
    shipping_buffer: Decimal | float | int | str | None = None,
) -> Decimal:
    """Compute deterministic grading ROI: graded_val - raw_val - (tier_fee + shipping_buffer)."""
    raw_v = Decimal(str(raw_market_val))
    graded_v = Decimal(str(graded_market_val))
    svc = (service or "PCGS").upper().strip()
    tier_name = (tier or "ECONOMY").upper().strip()

    fee_usd = Decimal("25.00")
    ship_usd = Decimal("15.00")

    try:
        from apps.catalog.models import StaticGradingReference

        ref = (
            StaticGradingReference.objects.filter(
                record_kind=StaticGradingReference.RecordKind.FEE_SCHEDULE,
                grading_service=svc,
            )
            .filter(ref_key__icontains=tier_name.lower())
            .first()
        )
        if not ref:
            ref = StaticGradingReference.objects.filter(
                record_kind=StaticGradingReference.RecordKind.FEE_SCHEDULE,
                grading_service=svc,
            ).first()
        if ref:
            if ref.fee_usd is not None:
                fee_usd = ref.fee_usd
            ship_usd = ref.shipping_buffer_usd  # non-nullable column
    except Exception as exc:
        logger.debug("Fee schedule lookup failed: %s", exc)

    if shipping_buffer is not None:
        ship_usd = Decimal(str(shipping_buffer))

    total_cost = fee_usd + ship_usd
    upside = graded_v - raw_v - total_cost
    return upside.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _get_workspace_secret(workspace: Workspace, provider: str) -> str:
    return resolve_workspace_secret(workspace, provider)


def _merge_enriched_specs(
    item: CollectionItem,
    spec_candidates: list[tuple[str, dict[str, Any]]],
) -> None:
    """Populate empty or non-USER specs in priority order without overwriting user edits."""
    from apps.catalog.hydration import hydrate_item_from_sources

    hydrate_item_from_sources(item, spec_candidates, save=False)

_HYPE_TOKENS = {"rare", "look", "l@@k", "wow", "nr", "estate", "unsearched", "must", "see"}
_PRESERVE_ACRONYMS = {
    "PCGS", "NGC", "PMG", "CACG", "ANACS", "ICG", "SEGS", "ASE", "AGE", "VAM",
    "EPQ", "PPQ", "DCAM", "UCAM", "DMPL", "PL", "BU", "UNC", "USD", "US", "USA",
}


def _clean_item_title(raw_title: str) -> str:
    """Deterministically normalize messy auction/CSV titles into clean collector Title Case."""
    text = re.sub(r"[!]+", " ", (raw_title or "").strip())
    text = re.sub(r"\s+", " ", text).strip(" -|,;:")
    if not text:
        return raw_title
    cleaned_words: list[str] = []
    for word in text.split(" "):
        stripped = word.strip(".,;:()[]{}")
        if stripped.lower() in _HYPE_TOKENS:
            continue
        upper = stripped.upper()
        if upper in _PRESERVE_ACRONYMS or re.match(r"^(MS|AU|XF|VF|F|VG|G|PR|PF)\d{1,2}\+?$", upper):
            cleaned_words.append(upper if stripped == word else word.replace(stripped, upper))
        elif re.match(r"^\d{4}-[A-Z]{1,2}$", upper):
            cleaned_words.append(upper)
        elif word.isupper() or word.islower():
            cleaned_words.append(word.capitalize())
        else:
            cleaned_words.append(word)
    result = " ".join(cleaned_words).strip()
    return (result or text)[:200]


def _update_job_step(job: AppraisalJob | None, step: str, state: str) -> None:
    if job is None:
        return
    steps = dict(job.steps or {})
    steps[step] = state
    job.steps = steps
    job.save(update_fields=["steps"])


_THEME_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "and",
        "or",
        "of",
        "with",
        "gold",
        "silver",
        "round",
        "coin",
        "fine",
        "pure",
        "oz",
        "ozt",
        "gram",
        "grams",
        "micro",
        "capsule",
        "bullion",
        "design",
        "leaf",
    }
)


def _theme_tokens(*parts: str | None) -> set[str]:
    tokens: set[str] = set()
    for part in parts:
        if not part:
            continue
        for raw in re.findall(r"[a-z0-9]+", part.lower()):
            if len(raw) < 3 or raw in _THEME_STOPWORDS:
                continue
            tokens.add(raw)
    return tokens


def lookup_vault_like_item_anchor(item: CollectionItem) -> dict[str, Any] | None:
    """
    Soft-anchor appraisal to the median market value of similar vault peers.
    - Raw numismatic coins (`COIN`/`FLIPPER` with series or year): match metal, weight, series, year, mint_mark, grade_bucket.
    - Bullion rounds/bars without year/series: match metal, fine_troy_oz within ~5%, and theme/fractional key.
    - Graded slabs (including `metal_type == NONE`): match series (or normalized title), year, mint_mark,
      grading_service, canonical grade, variety, error_type, and privy mark (never cert_number).
    """
    fine = item.fine_troy_oz or Decimal("0")
    is_slab = bool(
        item.category == CollectionItem.Category.SLAB
        or (item.grading_service and item.grading_service != CollectionItem.GradingService.NONE)
    )
    if not is_slab and (item.metal_type in {"", CollectionItem.MetalType.NONE} or fine <= Decimal("0")):
        return None
    if not is_slab and item.category not in {
        CollectionItem.Category.ROUND,
        CollectionItem.Category.COIN,
        CollectionItem.Category.OTHER,
        CollectionItem.Category.FLIPPER,
    }:
        return None

    from apps.catalog.canonical_identity import normalize_grade_code
    from apps.catalog.reference_data.value_drivers import detect_value_drivers
    from apps.valuation.local_pricing import normalize_grade_bucket

    attrs = item.attributes if isinstance(item.attributes, dict) else {}
    self_key = str(attrs.get("fractional_metal_key") or "")
    self_tokens = _theme_tokens(item.title, item.series, item.denomination, item.notes)
    if not self_key and not self_tokens:
        return None

    categories = (
        [CollectionItem.Category.SLAB, CollectionItem.Category.COIN]
        if is_slab
        else [
            CollectionItem.Category.ROUND,
            CollectionItem.Category.COIN,
            CollectionItem.Category.OTHER,
            CollectionItem.Category.FLIPPER,
        ]
    )
    peers_qs = CollectionItem.objects.filter(
        workspace_id=item.workspace_id,
        metal_type=item.metal_type,
        category__in=categories,
        market_value_unit__gt=Decimal("0"),
    )
    if fine > Decimal("0"):
        lo = (fine * Decimal("0.95")).quantize(Decimal("0.000001"))
        hi = (fine * Decimal("1.05")).quantize(Decimal("0.000001"))
        peers_qs = peers_qs.filter(fine_troy_oz__gte=lo, fine_troy_oz__lte=hi)
    peers = peers_qs.exclude(pk=item.pk).order_by("-valued_at", "-updated_at")[:25]

    self_drivers = detect_value_drivers(
        f"{item.title} {item.series} {item.notes}",
        variety=item.variety or "",
        error_type=item.error_type or "",
        slab_designation=str(attrs.get("slab_designation") or ""),
        grading_service=item.grading_service or "",
    )
    self_grade = normalize_grade_code(item.grade or "")
    self_grade_bucket = normalize_grade_bucket(item.grade or item.estimated_grade or "")
    self_series = (item.series or "").strip().lower()
    self_year = (item.year or "").strip()
    self_mm = (item.mint_mark or "").strip().upper()
    is_numismatic_raw = (
        not is_slab
        and item.category in {CollectionItem.Category.COIN, CollectionItem.Category.FLIPPER}
        and bool(self_series or self_year)
    )

    matched: list[Decimal] = []
    for peer in peers:
        if is_slab:
            if (peer.grading_service or "NONE") != (item.grading_service or "NONE"):
                continue
            if normalize_grade_code(peer.grade or "") != self_grade:
                continue
            if (peer.year or "").strip() != self_year:
                continue
            if (peer.mint_mark or "").strip().upper() != self_mm:
                continue
            peer_series = (peer.series or "").strip().lower()
            if self_series or peer_series:
                if peer_series != self_series:
                    continue
            else:
                if (peer.title or "").strip().lower() != (item.title or "").strip().lower():
                    continue
            if (peer.variety or "").strip().lower() != (item.variety or "").strip().lower():
                continue
            if (peer.error_type or "").strip().lower() != (item.error_type or "").strip().lower():
                continue
            peer_attrs = peer.attributes if isinstance(peer.attributes, dict) else {}
            peer_drivers = detect_value_drivers(
                f"{peer.title} {peer.series} {peer.notes}",
                variety=peer.variety or "",
                error_type=peer.error_type or "",
                slab_designation=str(peer_attrs.get("slab_designation") or ""),
                grading_service=peer.grading_service or "",
            )
            if peer_drivers["privy_code"] != self_drivers["privy_code"]:
                continue
            matched.append(peer.market_value_unit)
            continue

        if is_numismatic_raw:
            if (peer.series or "").strip().lower() != self_series:
                continue
            if (peer.year or "").strip() != self_year:
                continue
            if (peer.mint_mark or "").strip().upper() != self_mm:
                continue
            peer_bucket = normalize_grade_bucket(peer.grade or peer.estimated_grade or "")
            if self_grade_bucket != "ANY" and peer_bucket != "ANY" and peer_bucket != self_grade_bucket:
                continue
            matched.append(peer.market_value_unit)
            continue

        peer_attrs = peer.attributes if isinstance(peer.attributes, dict) else {}
        peer_key = str(peer_attrs.get("fractional_metal_key") or "")
        if self_key and peer_key and self_key == peer_key:
            matched.append(peer.market_value_unit)
            continue
        peer_tokens = _theme_tokens(peer.title, peer.series, peer.denomination, peer.notes)
        if self_tokens and peer_tokens and len(self_tokens & peer_tokens) >= 1:
            matched.append(peer.market_value_unit)

    if not matched:
        return None

    matched.sort()
    mid_i = len(matched) // 2
    if len(matched) % 2:
        median = matched[mid_i]
    else:
        median = ((matched[mid_i - 1] + matched[mid_i]) / Decimal("2")).quantize(Decimal("0.01"))
    # Allow mark/condition noise: max($3, 15% of median)
    slack = max(Decimal("3.00"), (median * Decimal("0.15")).quantize(Decimal("0.01")))
    melt_floor = item.melt_value_unit or Decimal("0.00")
    low_usd = max(Decimal("0.00"), melt_floor, (median - slack).quantize(Decimal("0.01")))
    return {
        "median_usd": median,
        "count": len(matched),
        "low_usd": low_usd,
        "high_usd": (median + slack).quantize(Decimal("0.01")),
        "slack_usd": slack,
    }


def reconcile_item_valuation(
    item: CollectionItem,
    results: dict[str, Any] | None = None,
    *,
    cert_res: dict[str, Any] | None = None,
    gs_res: dict[str, Any] | None = None,
    nm_res: dict[str, Any] | None = None,
    card_guide_res: dict[str, Any] | None = None,
    pc_res: dict[str, Any] | None = None,
    comps_res: dict[str, Any] | None = None,
    local_price_res: dict[str, Any] | None = None,
    ai_val: Decimal | None = None,
    ai_raw: dict[str, Any] | None = None,
    bullion_bench: dict[str, Any] | None = None,
    goldback_bench: dict[str, Any] | None = None,
    fractional_bench: dict[str, Any] | None = None,
    like_item_anchor: dict[str, Any] | None = None,
    is_card: bool = False,
) -> dict[str, Any]:
    """Reconcile multi-source valuation quotes, enforcing quote hierarchy, blended comps uplift, and melt floor."""
    if results is not None:
        cert_res = cert_res or results.get("cert")
        gs_res = gs_res or results.get("greysheet")
        nm_res = nm_res or results.get("numismedia")
        card_guide_res = card_guide_res or results.get("card_guide")
        pc_res = pc_res or results.get("pricecharting")
        comps_res = comps_res or results.get("comps")
        local_price_res = local_price_res or results.get("local_price")
        if ai_val is None and "ai" in results:
            ai_tuple = results.get("ai")
            ai_val, ai_raw = ai_tuple if isinstance(ai_tuple, tuple) else (ai_tuple, {})
        bullion_bench = bullion_bench or results.get("bullion_bench")
        goldback_bench = goldback_bench or results.get("goldback_bench")
        fractional_bench = fractional_bench or results.get("fractional_bench")
        like_item_anchor = like_item_anchor or results.get("like_item_anchor")

    # Tier 3 fallback: If no comps from official API or zero-key, harvest search-grounded comps
    if comps_res is None and ai_raw and ai_raw.get("grounded_comps"):
        comps_res = ai_raw.get("grounded_comps")

    sources_payload: dict[str, Any] = {}
    if not is_card and item.metal_type not in {"", CollectionItem.MetalType.NONE}:
        sources_payload["SPOT_MELT"] = {
            "value": str(item.melt_value_unit),
            "status": "OK" if item.melt_value_unit > 0 else "N/A",
        }

    # Quote candidate ranking:
    # 10: Official Cert API (PCGS, PSA, PMG, etc.)
    # 20: Blended Real-World Comps (COMPS with sold + ask average)
    # 30: Condition-adjusted / Realized Sold Comps (unblended exact sold)
    # 40: Condition-adjusted Price Guides (Greysheet, NumisMedia, PriceCharting, Card Guides)
    # 50: Multimodal AI Estimate
    # 60: Active Asking Comps (unblended active ask)
    candidate_quotes: list[tuple[int, str, Decimal]] = []

    if cert_res and cert_res.get("market_value"):
        v = Decimal(str(cert_res["market_value"])).quantize(Decimal("0.01"))
        sources_payload["PCGS"] = {"value": str(v), "status": "OK"}
        candidate_quotes.append((10, CollectionItem.ValuationSource.PCGS, v))
    elif cert_res:
        sources_payload[cert_res["source"]] = {
            "value": None,
            "status": "LINK_ONLY",
            "verification_url": cert_res.get("verification_url"),
        }

    if comps_res and comps_res.get("median"):
        v = Decimal(str(comps_res["median"])).quantize(Decimal("0.01"))
        comp_key = comps_res.get("source") or "COMPS"
        is_blended = bool(comps_res.get("is_blended", False))
        is_ask = bool(comps_res.get("is_ask", False))
        if comp_key in ("SEARCH_GROUNDING", "SEARCH_GROUNDING_COMPS"):
            comp_status = "SEARCH_GROUNDING"
        elif comp_key == "ZERO_KEY_COMPS":
            comp_status = "ZERO_KEY"
        elif is_blended:
            comp_status = "BLENDED_COMPS"
        elif is_ask:
            comp_status = "ACTIVE_ASK"
        else:
            comp_status = "OK"

        sources_payload[comp_key] = {
            "value": str(v),
            "low": str(comps_res["low"]),
            "high": str(comps_res["high"]),
            "count": comps_res["count"],
            "is_ask": is_ask,
            "is_blended": is_blended,
            "sold": comps_res.get("sold"),
            "active_ask": comps_res.get("active_ask"),
            "status": comp_status,
        }
        if is_blended:
            candidate_quotes.append((20, CollectionItem.ValuationSource.COMPS, v))
        elif not is_ask:
            candidate_quotes.append((30, CollectionItem.ValuationSource.COMPS, v))
        else:
            candidate_quotes.append((60, CollectionItem.ValuationSource.COMPS, v))

    if gs_res and gs_res.get("market_value"):
        v = Decimal(str(gs_res["market_value"])).quantize(Decimal("0.01"))
        sources_payload["GREYSHEET"] = {"value": str(v), "status": "OK"}
        candidate_quotes.append((40, CollectionItem.ValuationSource.GREYSHEET, v))

    if nm_res and nm_res.get("market_value"):
        v = Decimal(str(nm_res["market_value"])).quantize(Decimal("0.01"))
        sources_payload["NUMISMEDIA"] = {"value": str(v), "status": "OK"}
        candidate_quotes.append((40, CollectionItem.ValuationSource.NUMISMEDIA, v))

    if card_guide_res and card_guide_res.get("market_value"):
        v = Decimal(str(card_guide_res["market_value"])).quantize(Decimal("0.01"))
        sources_payload[card_guide_res.get("source") or "CARD_GUIDE"] = {
            "value": str(v),
            "low": card_guide_res.get("low_usd"),
            "high": card_guide_res.get("high_usd"),
            "status": "OK",
        }
        candidate_quotes.append((40, CollectionItem.ValuationSource.COMPS, v))

    if pc_res and pc_res.get("market_value"):
        v = Decimal(str(pc_res["market_value"])).quantize(Decimal("0.01"))
        sources_payload["PRICECHARTING"] = {"value": str(v), "status": "OK"}
        candidate_quotes.append((40, CollectionItem.ValuationSource.COMPS, v))

    if local_price_res and local_price_res.get("market_value"):
        v = Decimal(str(local_price_res["market_value"])).quantize(Decimal("0.01"))
        sources_payload["LOCAL_PRICE_REGISTRY"] = {
            "value": str(v),
            "low": local_price_res.get("low_usd"),
            "high": local_price_res.get("high_usd"),
            "entry_source": local_price_res.get("entry_source"),
            "canonical_key": local_price_res.get("canonical_key"),
            "as_of_date": local_price_res.get("as_of_date"),
            "status": "OK" if local_price_res.get("is_live_synced") else "CURATED",
        }
        candidate_quotes.append((45, CollectionItem.ValuationSource.LOCAL_GUIDE, v))

    if ai_val is not None:
        ai_dict = ai_raw or {}
        sources_payload["AI_ESTIMATE"] = {
            "value": str(ai_val),
            "low": ai_dict.get("low_usd"),
            "high": ai_dict.get("high_usd"),
            "photo_inspected": ai_dict.get("photo_inspected", False),
            "status": "OK",
        }
        candidate_quotes.append((50, CollectionItem.ValuationSource.AI_ESTIMATE, ai_val))

    # Sort candidate quotes by priority rank
    quotes: list[tuple[str, Decimal]] = [
        (src, val) for _, src, val in sorted(candidate_quotes, key=lambda x: x[0])
    ]

    if bullion_bench:
        sources_payload["BULLION_BENCHMARK"] = {
            "value": bullion_bench["low_usd"],
            "low": bullion_bench["low_usd"],
            "high": bullion_bench["high_usd"],
            "status": "BENCHMARK",
        }

    from apps.catalog.canonical_identity import normalize_grade_code
    from apps.catalog.reference_data.value_drivers import detect_valuation_anomalies, detect_value_drivers

    item_attrs = item.attributes if isinstance(item.attributes, dict) else {}
    slab_desig = str(item_attrs.get("slab_designation") or "")
    value_drivers_meta = detect_value_drivers(
        f"{item.title} {item.series} {item.notes}",
        variety=str(item.variety or ""),
        error_type=str(item.error_type or ""),
        slab_designation=slab_desig,
        grading_service=str(item.grading_service or ""),
    )
    anomaly_meta = detect_valuation_anomalies(
        title=str(item.title or ""),
        series=str(item.series or ""),
        year=str(item.year or ""),
        grading_service=str(item.grading_service or ""),
        grade=str(item.grade or item.estimated_grade or ""),
        metal_type=str(item.metal_type or ""),
    )
    bullion_grounded = False
    if bullion_bench:
        has_sold_comps = bool(
            comps_res
            and comps_res.get("count", 0) >= 1
            and not comps_res.get("is_ask")
        )
        has_price_guide = bool(
            (cert_res and cert_res.get("market_value"))
            or (gs_res and gs_res.get("market_value"))
            or (nm_res and nm_res.get("market_value"))
        )
        if not has_sold_comps and not has_price_guide:
            bench_low = Decimal(str(bullion_bench["low_usd"])).quantize(Decimal("0.01"))
            bench_high = Decimal(str(bullion_bench["high_usd"])).quantize(Decimal("0.01"))
            bench_mid = ((bench_low + bench_high) / Decimal("2")).quantize(Decimal("0.01"))
            from apps.catalog.reference_data.grading import parse_details_grade

            grading_tier = value_drivers_meta["grading_tier"]
            canon_grade = normalize_grade_code(str(item.grade or ""))
            details_info = parse_details_grade(str(item.grade or ""), slab_desig)
            has_details_flag = bool(
                getattr(item, "is_details_grade", False)
                or (getattr(item, "surface_problems", None) or [])
                or details_info["is_details_grade"]
            )
            is_straight_grade_70 = (
                not has_details_flag
                and grading_tier == "TIER_1"
                and canon_grade.startswith(("MS70", "PF70", "PR70", "SP70"))
            )
            is_special_finish = bool(
                re.search(
                    r"\b(?:PROOF|REVERSE\s+PROOF|ENHANCED|BURNISHED|W75|V75|PRIVY|SPECIAL)\b",
                    f"{item.title} {item.variety} {slab_desig}",
                    re.I,
                )
            )
            if not quotes:
                target_val = bench_high if is_straight_grade_70 else bench_mid
                quotes.append((CollectionItem.ValuationSource.AI_ESTIMATE, target_val))
                bullion_grounded = True
            elif quotes[0][0] == CollectionItem.ValuationSource.AI_ESTIMATE:
                ai_quote = quotes[0][1]
                # All sovereign bullion strikes (including Tier-1 PF67/MS68 below 70) have at least dealer low floor
                if ai_quote < bench_low:
                    ai_quote = bench_mid if (grading_tier in {"RAW", "TIER_3"} and not value_drivers_meta["has_numismatic_premium_driver"]) else bench_low
                    quotes[0] = (CollectionItem.ValuationSource.AI_ESTIMATE, ai_quote)
                    bullion_grounded = True
                if (
                    grading_tier in {"RAW", "TIER_3"}
                    and not value_drivers_meta["has_numismatic_premium_driver"]
                    and not item.is_key_date
                    and not is_special_finish
                ):
                    bullion_ceiling = (bench_high * Decimal("1.10")).quantize(Decimal("0.01"))
                    if quotes[0][1] < bench_low or quotes[0][1] > bullion_ceiling:
                        quotes[0] = (CollectionItem.ValuationSource.AI_ESTIMATE, bench_mid)
                        bullion_grounded = True
                elif is_straight_grade_70:
                    if quotes[0][1] < bench_high:
                        quotes[0] = (CollectionItem.ValuationSource.AI_ESTIMATE, bench_high)
                        bullion_grounded = True
            elif quotes[0][0] == CollectionItem.ValuationSource.LOCAL_GUIDE and grading_tier == "TIER_1":
                if quotes[0][1] < bench_low:
                    quotes[0] = (CollectionItem.ValuationSource.LOCAL_GUIDE, bench_low)
                    bullion_grounded = True

    # Cap Tier-3 OTHER slabs (no verified Tier-1 comps/guide) to raw/circulating baseline
    tier3_capped = False
    if (
        value_drivers_meta["grading_tier"] == "TIER_3"
        and quotes
        and quotes[0][0] == CollectionItem.ValuationSource.AI_ESTIMATE
        and not (
            (cert_res and cert_res.get("market_value"))
            or (gs_res and gs_res.get("market_value"))
            or (nm_res and nm_res.get("market_value"))
            or (comps_res and comps_res.get("count", 0) >= 1 and not comps_res.get("is_ask"))
        )
    ):
        cap_ceiling = (
            Decimal(str(local_price_res["high_usd"]))
            if local_price_res and local_price_res.get("high_usd")
            else (
                Decimal(str(bullion_bench["high_usd"]))
                if bullion_bench
                else None
            )
        )
        if cap_ceiling and quotes[0][1] > cap_ceiling:
            target_mid = (
                Decimal(str(local_price_res["market_value"]))
                if local_price_res and local_price_res.get("market_value")
                else cap_ceiling
            )
            quotes[0] = (CollectionItem.ValuationSource.AI_ESTIMATE, target_mid.quantize(Decimal("0.01")))
            tier3_capped = True
    if (
        anomaly_meta.get("impossible_ms70")
        and quotes
        and quotes[0][0] == CollectionItem.ValuationSource.AI_ESTIMATE
        and quotes[0][1] > Decimal("5.00")
        and not (
            (cert_res and cert_res.get("market_value"))
            or (gs_res and gs_res.get("market_value"))
            or (nm_res and nm_res.get("market_value"))
        )
    ):
        fallback_cap = (
            Decimal(str(local_price_res["market_value"]))
            if local_price_res and local_price_res.get("market_value")
            else Decimal("2.50")
        )
        quotes[0] = (CollectionItem.ValuationSource.AI_ESTIMATE, fallback_cap.quantize(Decimal("0.01")))
        tier3_capped = True

    goldback_grounded = False
    if goldback_bench:
        sources_payload["GOLDBACK_EXCHANGE"] = {
            "value": goldback_bench["mid_usd"],
            "low": goldback_bench["low_usd"],
            "high": goldback_bench["high_usd"],
            "denomination": goldback_bench["denomination"],
            "status": "BENCHMARK",
        }
        # Ground unverified AI estimates for Goldbacks when no realized comps or price guide exist
        if (
            quotes
            and quotes[0][0] == CollectionItem.ValuationSource.AI_ESTIMATE
            and item.melt_value_unit
            and item.melt_value_unit > Decimal("0.00")
        ):
            ai_quote = quotes[0][1]
            gb_min = (item.melt_value_unit * Decimal("1.50")).quantize(Decimal("0.01"))
            gb_max = (item.melt_value_unit * Decimal("3.00")).quantize(Decimal("0.01"))
            if ai_quote < gb_min or ai_quote > gb_max:
                quotes[0] = (CollectionItem.ValuationSource.AI_ESTIMATE, Decimal(goldback_bench["mid_usd"]))
                goldback_grounded = True

    fractional_grounded = False
    if fractional_bench:
        sources_payload["FRACTIONAL_METAL_BENCHMARK"] = {
            "value": fractional_bench["mid_usd"],
            "low": fractional_bench["low_usd"],
            "high": fractional_bench["high_usd"],
            "fractional_key": fractional_bench.get("fractional_key"),
            "status": "BENCHMARK",
        }
        # Ground unconstrained AI for micro/fractional metals when no guide/sold comps win
        has_sold_comps = bool(
            comps_res
            and comps_res.get("count", 0) >= 1
            and not comps_res.get("is_ask")
        )
        has_price_guide = bool(
            (cert_res and cert_res.get("market_value"))
            or (gs_res and gs_res.get("market_value"))
            or (nm_res and nm_res.get("market_value"))
        )
        if (
            quotes
            and quotes[0][0] == CollectionItem.ValuationSource.AI_ESTIMATE
            and not has_sold_comps
            and not has_price_guide
            and item.melt_value_unit
            and item.melt_value_unit > Decimal("0.00")
        ):
            ai_quote = quotes[0][1]
            frac_low = Decimal(str(fractional_bench["low_usd"]))
            frac_high = Decimal(str(fractional_bench["high_usd"]))
            if ai_quote < frac_low or ai_quote > frac_high:
                quotes[0] = (
                    CollectionItem.ValuationSource.AI_ESTIMATE,
                    Decimal(str(fractional_bench["mid_usd"])),
                )
                fractional_grounded = True

    like_item_grounded = False
    if like_item_anchor and quotes:
        sources_payload["VAULT_LIKE_ITEM"] = {
            "value": str(like_item_anchor["median_usd"]),
            "low": str(like_item_anchor["low_usd"]),
            "high": str(like_item_anchor["high_usd"]),
            "count": like_item_anchor["count"],
            "status": "ANCHOR",
        }
        # Soft-clamp only ungrounded AI estimates when no local registry, hard guide, or sold comps exist
        has_sold_comps = bool(
            comps_res
            and comps_res.get("count", 0) >= 1
            and not comps_res.get("is_ask")
        )
        has_price_guide = bool(
            (cert_res and cert_res.get("market_value"))
            or (gs_res and gs_res.get("market_value"))
            or (nm_res and nm_res.get("market_value"))
            or (local_price_res and local_price_res.get("market_value"))
        )
        if not has_sold_comps and not has_price_guide and quotes[0][0] == CollectionItem.ValuationSource.AI_ESTIMATE:
            primary_src, primary_quote = quotes[0]
            peer_low = Decimal(str(like_item_anchor["low_usd"]))
            peer_high = Decimal(str(like_item_anchor["high_usd"]))
            peer_mid = Decimal(str(like_item_anchor["median_usd"]))
            if primary_quote < peer_low or primary_quote > peer_high:
                clamped = min(max(primary_quote, peer_low), peer_high)
                # If still wildly off (e.g. $60 vs $3 peers), snap toward median
                if clamped < peer_low or clamped > peer_high or abs(primary_quote - peer_mid) > (
                    like_item_anchor["slack_usd"] * Decimal("2")
                ):
                    clamped = peer_mid
                quotes[0] = (primary_src, clamped.quantize(Decimal("0.01")))
                like_item_grounded = True

    # 3. Reconcile primary market value & enforce melt-floor invariant
    melt_val = item.melt_value_unit or Decimal("0.00")
    primary_source, primary_val = quotes[0] if quotes else (None, None)

    final_val: Decimal | None = None
    final_source: str | None = None
    is_estimate = False

    if primary_val is not None and primary_val >= melt_val:
        final_val = primary_val
        final_source = primary_source
        is_estimate = primary_source in {
            CollectionItem.ValuationSource.AI_ESTIMATE,
            CollectionItem.ValuationSource.COMPS,
        }
    elif melt_val > Decimal("0.00") and item.metal_type not in {"", CollectionItem.MetalType.NONE}:
        final_val = melt_val
        final_source = CollectionItem.ValuationSource.SPOT_MELT
        is_estimate = False

    # 4. Compute Low / High range
    low_val: Decimal | None = None
    high_val: Decimal | None = None
    if comps_res and comps_res.get("low") and comps_res.get("high"):
        low_val = Decimal(str(comps_res["low"]))
        high_val = Decimal(str(comps_res["high"]))
    elif local_price_res and (
        final_source == CollectionItem.ValuationSource.LOCAL_GUIDE or tier3_capped
    ):
        low_val = Decimal(str(local_price_res["low_usd"]))
        high_val = Decimal(str(local_price_res["high_usd"]))
    elif goldback_bench and goldback_grounded:
        low_val = Decimal(goldback_bench["low_usd"])
        high_val = Decimal(goldback_bench["high_usd"])
    elif fractional_bench and fractional_grounded:
        low_val = Decimal(str(fractional_bench["low_usd"]))
        high_val = Decimal(str(fractional_bench["high_usd"]))
    elif like_item_anchor and like_item_grounded:
        low_val = Decimal(str(like_item_anchor["low_usd"]))
        high_val = Decimal(str(like_item_anchor["high_usd"]))
    elif bullion_bench and bullion_grounded:
        low_val = Decimal(str(bullion_bench["low_usd"]))
        high_val = max(Decimal(str(bullion_bench["high_usd"])), final_val or Decimal("0.00"))
    elif ai_raw and ai_raw.get("low_usd") and ai_raw.get("high_usd"):
        low_val = Decimal(str(ai_raw["low_usd"]))
        high_val = Decimal(str(ai_raw["high_usd"]))
    elif final_val is not None and final_val > 0:
        low_val = (final_val * Decimal("0.90")).quantize(Decimal("0.01"))
        high_val = (final_val * Decimal("1.10")).quantize(Decimal("0.01"))

    if melt_val > Decimal("0.00") and low_val is not None and low_val < melt_val:
        low_val = melt_val
    if final_val is not None and low_val is not None and low_val > final_val:
        low_val = final_val
    if final_val is not None and high_val is not None and high_val < final_val:
        high_val = final_val

    # 5. Confidence scoring (exclude VAULT_LIKE_ITEM peer consistency check from inflating HIGH)
    eval_sources = [
        k
        for k, s in sources_payload.items()
        if k != "VAULT_LIKE_ITEM"
        and isinstance(s, dict)
        and s.get("status") not in {"NOT_CONFIGURED", "N/A", "LINK_ONLY"}
        and s.get("value") is not None
        and Decimal(str(s["value"])) > Decimal("0.00")
    ]
    eval_sources_count = len(eval_sources)

    has_guide = any(
        s in {
            CollectionItem.ValuationSource.PCGS,
            CollectionItem.ValuationSource.GREYSHEET,
            CollectionItem.ValuationSource.NUMISMEDIA,
            CollectionItem.ValuationSource.LOCAL_GUIDE,
        }
        for s, _ in quotes
    )
    comps_count = comps_res.get("count", 0) if comps_res else 0
    has_bench = bool(bullion_bench or goldback_bench or fractional_bench)
    is_ask_only_comps = bool(comps_res and comps_res.get("is_ask") and not comps_res.get("sold"))

    if (has_guide or has_bench) and (comps_res and comps_count >= 3):
        confidence = CollectionItem.ValuationConfidence.HIGH
    elif has_guide and len(quotes) >= 2:
        confidence = CollectionItem.ValuationConfidence.HIGH
    elif eval_sources_count >= 3 and not is_ask_only_comps:
        confidence = CollectionItem.ValuationConfidence.HIGH
    elif eval_sources_count >= 2 and not (is_ask_only_comps and not has_guide and not ai_val):
        confidence = CollectionItem.ValuationConfidence.MEDIUM
    elif has_guide or (comps_res and comps_count >= 3) or (
        ai_val is not None and (ai_raw or {}).get("photo_inspected")
    ):
        confidence = CollectionItem.ValuationConfidence.MEDIUM
    else:
        confidence = CollectionItem.ValuationConfidence.LOW

    # 6. Explainability drivers & Collectibility thesis
    drivers: list[str] = []
    if eval_sources_count >= 2:
        drivers.append(
            f"Multi-source consensus: Synthesized {eval_sources_count} independent sources with {confidence} confidence."
        )
    if melt_val > Decimal("0.00"):
        drivers.append(f"Live metal melt floor: ${melt_val:.2f} ({item.fine_troy_oz:.4f} fine ozt).")
    if primary_val is not None and melt_val > primary_val:
        drivers.append(
            f"melt_floor_applied: Spot metal value (${melt_val:.2f}) exceeds guide/comp (${primary_val:.2f}); clamped to melt."
        )
    if cert_res and cert_res.get("market_value"):
        drivers.append(f"PCGS cert #{item.cert_number} price guide: ${cert_res["market_value"]}.")
    if gs_res and gs_res.get("market_value"):
        drivers.append(f"Greysheet CDN valuation: ${gs_res["market_value"]}.")
    if nm_res and nm_res.get("market_value"):
        v_nm = nm_res["market_value"]
        drivers.append(f"NumisMedia FMV: ${v_nm}.")
    if local_price_res and local_price_res.get("market_value"):
        drivers.append(
            f"Local Pricing Registry ({local_price_res.get('entry_source')} / {local_price_res.get('canonical_key')}): "
            f"${local_price_res['low_usd']}–${local_price_res['high_usd']} (mid ${local_price_res['mid_usd']})."
        )
    if comps_res:
        if comps_res.get("source") == "SEARCH_GROUNDING":
            drivers.append(
                f"Search-grounded comps: Derived ${Decimal(str(comps_res['value'])):.2f} from live secondary market search citations ({comps_res['count']} citations)."
            )
        elif comps_res.get("source") == "ZERO_KEY_COMPS":
            drivers.append(
                f"Zero-key public comps: Median ${Decimal(str(comps_res['median'])):.2f} from {comps_res['count']} realized sales."
            )
        elif comps_res.get("is_blended"):
            sold_info = comps_res.get("sold") or {}
            ask_info = comps_res.get("active_ask") or {}
            n_sold = sold_info.get("count", 0)
            n_ask = ask_info.get("count", 0)
            sold_med = Decimal(str(sold_info.get("median", comps_res.get("low"))))
            ask_mean = Decimal(str(ask_info.get("mean", comps_res.get("high"))))
            blended_val = Decimal(str(comps_res.get("value") or comps_res.get("median")))
            drivers.append(
                f"Real-world market comps: ${blended_val:.2f} (blended average of {n_sold} sold sales [median ${sold_med:.2f}] and {n_ask} active asking listings [mean ${ask_mean:.2f}])."
            )
        else:
            comp_label = "Active eBay asking prices" if comps_res.get("is_ask") else "Realized sold comps"
            drivers.append(
                f"{comp_label} ({comps_res["count"]} listings): ${comps_res["low"]}–${comps_res["high"]} (median ${comps_res["median"]})."
            )
    if bullion_bench:
        drivers.append(
            f"Typical {bullion_bench["label"]} dealer premium: +{bullion_bench["low_pct"]:.0f}%–{bullion_bench["high_pct"]:.0f}% over melt (${bullion_bench["low_usd"]}–${bullion_bench["high_usd"]})."
        )
    if goldback_bench:
        drivers.append(
            f"Goldback Exchange Rate benchmark (~1.95x–2.10x 24K melt): ${goldback_bench["low_usd"]}–${goldback_bench["high_usd"]}."
        )
    if fractional_bench:
        drivers.append(
            f"Fractional/micro metal retail band (~{fractional_bench.get('low_mult')}x–{fractional_bench.get('high_mult')}x melt)"
            f"{' [AI grounded]' if fractional_grounded else ''}: "
            f"${fractional_bench['low_usd']}–${fractional_bench['high_usd']}."
        )
    if like_item_anchor:
        drivers.append(
            f"Vault like-item anchor: median ${like_item_anchor['median_usd']} "
            f"from {like_item_anchor['count']} peer(s)"
            f"{' [soft-clamped]' if like_item_grounded else ''} "
            f"(±${like_item_anchor['slack_usd']})."
        )
    for p in value_drivers_meta.get("privy_marks") or []:
        if p["valuation_note"] not in drivers:
            drivers.append(p["valuation_note"])
    for e in value_drivers_meta.get("errors_and_varieties") or []:
        if e["valuation_note"] not in drivers:
            drivers.append(e["valuation_note"])
    if value_drivers_meta.get("grading_tier") == "TIER_3":
        third_note = (
            f"Holder tier note ({value_drivers_meta.get('third_tier_brand') or 'Third-party/OTHER'}): "
            "grounded to raw/bullion market benchmark rather than Tier-1 PCGS/NGC slab multiples."
        )
        if third_note not in drivers:
            drivers.append(third_note)
    for w in anomaly_meta.get("warnings") or []:
        if w not in drivers:
            drivers.append(w)
    for d in (ai_raw or {}).get("valuation_drivers") or []:
        if d not in drivers:
            drivers.append(d)

    tier = (ai_raw or {}).get("collectibility_tier") or ""
    if value_drivers_meta.get("has_numismatic_premium_driver") and tier in {"", CollectionItem.CollectibilityTier.BULLION}:
        tier = (
            CollectionItem.CollectibilityTier.KEY_DATE_COLLECTIBLE
            if any(
                m.get("premium_tier") == "KEY_DATE_COLLECTIBLE"
                for m in (
                    (value_drivers_meta.get("privy_marks") or [])
                    + (value_drivers_meta.get("errors_and_varieties") or [])
                )
            )
            else CollectionItem.CollectibilityTier.SEMI_NUMISMATIC
        )
    if not tier:
        if final_source == CollectionItem.ValuationSource.SPOT_MELT:
            tier = CollectionItem.CollectibilityTier.BULLION
        elif item.metal_type == CollectionItem.MetalType.NONE:
            tier = CollectionItem.CollectibilityTier.NUMISMATIC
        elif final_val and melt_val > 0 and final_val > melt_val * Decimal("1.15"):
            tier = CollectionItem.CollectibilityTier.SEMI_NUMISMATIC
        else:
            tier = CollectionItem.CollectibilityTier.BULLION

    hold_outlook = (ai_raw or {}).get("hold_outlook") or (
        "Value tracks precious-metal spot prices closely; high bullion liquidity."
        if tier == CollectionItem.CollectibilityTier.BULLION
        else "Carries collector premium above melt; hold for numismatic demand or consider third-party grading if raw."
    )

    return {
        "market_value_unit": final_val,
        "valuation_source": final_source,
        "is_estimate": is_estimate,
        "market_value_low": low_val,
        "market_value_high": high_val,
        "valuation_confidence": confidence,
        "valuation_drivers": drivers,
        "sources_payload": sources_payload,
        "collectibility_tier": tier,
        "hold_outlook": hold_outlook,
        "quotes": quotes,
    }


def _narrative_quotes(
    cert_res: Any,
    gs_res: Any,
    nm_res: Any,
    card_guide_res: Any,
    pc_res: Any,
    tcg_res: Any,
    collectr_res: Any,
    comps_res: Any,
    bullion_bench: Any,
    goldback_bench: Any,
    fractional_bench: Any,
    local_price_res: Any = None,
) -> list[tuple[str, Any]]:
    return [
        ("PCGS price guide", cert_res),
        ("Greysheet", gs_res),
        ("NumisMedia", nm_res),
        ("Card guide", card_guide_res),
        ("PriceCharting", pc_res),
        ("TCGplayer", tcg_res),
        ("Collectr", collectr_res),
        ("Marketplace comps", comps_res),
        ("Local Pricing Registry", local_price_res),
        ("Dealer benchmark", bullion_bench),
        ("Goldback exchange", goldback_bench),
        ("Fractional metal benchmark", fractional_bench),
    ]


def build_comp_search_query(item: CollectionItem) -> str:
    """Build a marketplace comp search query enriched with stickers, variety, error, and Details qualifiers."""
    attrs = item.attributes if isinstance(item.attributes, dict) else {}
    is_card = item.category == CollectionItem.Category.CARD
    if is_card:
        q_parts = [
            item.title,
            str(attrs.get("set_name") or ""),
            str(attrs.get("card_number") or ""),
            str(attrs.get("card_finish") or ""),
            item.grading_service if item.grading_service != CollectionItem.GradingService.NONE else "",
            item.grade,
        ]
    else:
        q_parts = [
            str(item.year) if item.year else "",
            item.mint_mark or "",
            item.title or "",
            item.grade or "",
        ]
        if item.variety and item.variety.lower() not in (item.title or "").lower():
            q_parts.append(item.variety)
        if item.error_type and item.error_type.lower() not in (item.title or "").lower():
            q_parts.append(item.error_type)
        if item.is_details_grade:
            grade_l = (item.grade or "").lower()
            if "details" not in grade_l:
                q_parts.append("Details")
            if item.details_reason and item.details_reason not in {"NONE", "GENUINE"}:
                reason_label = item.details_reason.replace("_", " ").title()
                if reason_label.lower() not in grade_l:
                    q_parts.append(reason_label)

    # Append high/moderate-impact secondary slab sticker qualifiers
    from apps.catalog.reference_data.slab_stickers import normalize_slab_stickers

    stickers, _ = normalize_slab_stickers(
        getattr(item, "slab_stickers", None),
        cac_sticker=getattr(item, "cac_sticker", None),
    )
    for st in stickers:
        if st.get("market_impact") in {"HIGH", "MODERATE"} and st.get("comp_qualifier"):
            q_parts.append(str(st["comp_qualifier"]))

    return " ".join(p for p in q_parts if p).strip()


def appraise_item(
    item: CollectionItem, workspace: Workspace, job: AppraisalJob | None = None
) -> CollectionItem:
    """Run concurrent multi-source appraisal: Melt + Specs + Guides + Comps + Multimodal AI."""
    from apps.catalog.canonical_identity import canonicalize_collection_item
    from apps.catalog.fractional_metal import apply_fractional_specs_to_item
    from apps.catalog.locks import is_item_locked
    from apps.catalog.us_circulating import apply_emerging_liberty_specs_to_item
    from apps.catalog.weight_and_metal import (
        apply_stamped_weight_and_metal_to_item,
        normalize_item_physical_specs,
    )

    if is_item_locked(item):
        spots = get_latest_spot_map()
        refresh_item_melt_from_latest_spot(item, spots)
        _update_job_step(job, "melt", "DONE")
        _update_job_step(job, "specs", "DONE")
        _update_job_step(job, "price_guides", "DONE")
        _update_job_step(job, "comps", "DONE")
        return item

    # Correct circulating US mis-IDs (e.g. Emerging Liberty dime as micro gold) & spec guardrails first.
    if apply_emerging_liberty_specs_to_item(item):
        item.save()
    else:
        changed_guard = normalize_item_physical_specs(item)
        changed_frac = apply_fractional_specs_to_item(item)
        changed_weight = apply_stamped_weight_and_metal_to_item(item)
        changed_post = normalize_item_physical_specs(item)
        if changed_guard or changed_frac or changed_weight or changed_post:
            item.save()

    # Standardize canonical title, series, units, grade, and holder tier before melt & cache lookup.
    if canonicalize_collection_item(item):
        item.save()

    spots = get_latest_spot_map()
    refresh_item_melt_from_latest_spot(item, spots)
    _update_job_step(job, "melt", "DONE")

    is_card = item.is_card_item
    attrs = dict(item.attributes or {})

    pcgs_token = _get_workspace_secret(workspace, ProviderCredential.Provider.PCGS)
    ngc_token = _get_workspace_secret(workspace, ProviderCredential.Provider.NGC)
    gs_key = _get_workspace_secret(workspace, ProviderCredential.Provider.GREYSHEET_KEY)
    gs_tok = _get_workspace_secret(workspace, ProviderCredential.Provider.GREYSHEET_TOKEN)
    numismedia_key = _get_workspace_secret(workspace, ProviderCredential.Provider.NUMISMEDIA_KEY)
    numista_key = _get_workspace_secret(workspace, ProviderCredential.Provider.NUMISTA_KEY)
    from apps.accounts.platform_settings import resolve_ebay_app_credentials

    ebay_id, ebay_secret = resolve_ebay_app_credentials(workspace)
    pricecharting_key = _get_workspace_secret(workspace, ProviderCredential.Provider.PRICECHARTING_API_KEY)
    tcgplayer_id = _get_workspace_secret(workspace, ProviderCredential.Provider.TCGPLAYER_CLIENT_ID)
    tcgplayer_secret = _get_workspace_secret(workspace, ProviderCredential.Provider.TCGPLAYER_CLIENT_SECRET)
    collectr_key = _get_workspace_secret(workspace, ProviderCredential.Provider.COLLECTR_API_KEY)
    psa_token = _get_workspace_secret(workspace, ProviderCredential.Provider.PSA_API_TOKEN)

    from apps.vision.services import _sanitize_error_message, estimate_item_value_with_ai

    results: dict[str, Any] = {}
    errors: dict[str, str] = {}

    def _run_cert():
        if item.grading_service != CollectionItem.GradingService.NONE and item.cert_number:
            return lookup_cert_metadata(
                item.grading_service,
                item.cert_number,
                pcgs_token=pcgs_token,
                psa_token=psa_token,
                ngc_token=ngc_token,
                workspace=workspace,
                claimed={
                    "grade": item.grade,
                    "year": item.year,
                    "denomination": item.denomination,
                    "mint_mark": item.mint_mark,
                },
            )
        return None

    def _run_greysheet():
        if not is_card and gs_key and gs_tok:
            return lookup_greysheet(item.title, gs_key, gs_tok)
        return None

    def _run_numismedia():
        if not is_card and numismedia_key:
            return lookup_numismedia(
                item.title,
                year=item.year,
                denomination=item.denomination,
                mint_mark=item.mint_mark,
                grade=item.grade or item.estimated_grade,
                api_key=numismedia_key,
            )
        return None

    def _run_numista():
        if not is_card and numista_key:
            return lookup_numista_specs(
                item.title,
                year=item.year,
                country=item.country,
                denomination=item.denomination,
                api_key=numista_key,
                workspace=workspace,
            )
        return None

    def _run_card_guide():
        if not is_card:
            return None
        game = str(attrs.get("card_game") or "").lower()
        set_name = str(attrs.get("set_name") or item.series or "")
        set_code = str(attrs.get("set_code") or "")
        card_num = str(attrs.get("card_number") or "")
        finish = str(attrs.get("card_finish") or "")
        if "pok" in game:
            cat_nums = item.catalog_numbers if isinstance(item.catalog_numbers, dict) else {}
            existing_id = str(cat_nums.get("tcgdex_id") or cat_nums.get("pokemon_tcg_id") or "")
            return lookup_tcgdex_card(
                item.title,
                set_name=set_name,
                set_code=set_code,
                card_number=card_num,
                card_finish=finish,
                card_edition=str(attrs.get("card_edition") or ""),
                tcgdex_id=existing_id,
            )
        if "magic" in game or "mtg" in game:
            return lookup_scryfall_card(
                item.title,
                set_code=set_code,
                card_number=card_num,
                card_finish=finish,
            )
        return None

    def _run_pricecharting():
        if not is_card or not pricecharting_key:
            return None
        return lookup_pricecharting_card(
            item.title,
            set_name=str(attrs.get("set_name") or item.series or ""),
            card_number=str(attrs.get("card_number") or ""),
            grading_service=item.grading_service,
            grade=item.grade,
            api_key=pricecharting_key,
        )

    def _run_tcgplayer():
        if not is_card or not tcgplayer_id or not tcgplayer_secret:
            return None
        return lookup_tcgplayer_price(
            item.title,
            set_name=str(attrs.get("set_name") or item.series or ""),
            card_number=str(attrs.get("card_number") or ""),
            client_id=tcgplayer_id,
            client_secret=tcgplayer_secret,
        )

    def _run_collectr():
        if not is_card or not collectr_key:
            return None
        return lookup_collectr_price(
            item.title,
            set_name=str(attrs.get("set_name") or item.series or ""),
            card_number=str(attrs.get("card_number") or ""),
            api_key=collectr_key,
        )

    def _run_comps():
        q = build_comp_search_query(item)
        if not q:
            return None

        # Tier 1: Official eBay Developer API (if configured)
        if ebay_id and ebay_secret:
            res_tier1 = lookup_ebay_sold_comps(q, ebay_id, ebay_secret)
            if res_tier1 is not None:
                return res_tier1

        # Tier 2: Zero-Key Public Endpoint
        res_tier2 = lookup_zero_key_public_comps(q)
        if res_tier2 is not None:
            return res_tier2

        return None

    tasks = {
        "cert": _run_cert,
        "greysheet": _run_greysheet,
        "numismedia": _run_numismedia,
        "numista": _run_numista,
        "card_guide": _run_card_guide,
        "pricecharting": _run_pricecharting,
        "tcgplayer": _run_tcgplayer,
        "collectr": _run_collectr,
        "comps": _run_comps,
    }

    with ThreadPoolExecutor(max_workers=5) as pool:
        future_map = {pool.submit(fn): name for name, fn in tasks.items()}
        try:
            for fut in as_completed(future_map, timeout=25):
                name = future_map[fut]
                try:
                    results[name] = fut.result()
                except Exception as exc:
                    sanitized_err = _sanitize_error_message(str(exc))
                    logger.warning("Appraisal provider %s failed for item %s: %s", name, item.id, sanitized_err)
                    errors[name] = sanitized_err
        except TimeoutError:
            for fut, name in future_map.items():
                if not fut.done():
                    fut.cancel()
                    errors[name] = "Provider timed out."

    _update_job_step(job, "specs", "DONE")
    _update_job_step(job, "price_guides", "DONE")
    _update_job_step(job, "comps", "DONE")

    cert_res = results.get("cert")
    gs_res = results.get("greysheet")
    nm_res = results.get("numismedia")
    numista_res = results.get("numista")
    card_guide_res = results.get("card_guide")
    pc_res = results.get("pricecharting")
    tcg_res = results.get("tcgplayer")
    collectr_res = results.get("collectr")
    comps_res = results.get("comps")

    # 1. Enrich specs: authority cert verification first, then STATIC, PCGS > NUMISTA > AI
    from apps.catalog.hydration import (
        apply_cert_verification_to_item,
        build_query_for_item,
        enrich_item_from_new_corpus_fields,
        hydrate_from_static_match,
    )
    from apps.catalog.reference_catalog import match_static_reference
    from apps.catalog.reference_data.banknote_guru import analyze_us_serial

    if cert_res:
        apply_cert_verification_to_item(item, cert_res, save=False)

    static_match = match_static_reference(
        build_query_for_item(item),
        {
            "year": item.year,
            "catalog_number": item.friedberg_number or item.pick_number,
            "serial_number": item.serial_number,
            "set_code": (item.attributes or {}).get("set_code") if isinstance(item.attributes, dict) else "",
            "card_number": (item.attributes or {}).get("card_number") if isinstance(item.attributes, dict) else "",
        },
    )
    hydrate_from_static_match(item, static_match, save=False)

    # Persist fancy-serial analysis for paper items
    if item.category == CollectionItem.Category.PAPER and item.serial_number:
        analysis = analyze_us_serial(item.serial_number)
        if analysis:
            paper_specs = {
                "fancy_serial_tags": analysis.get("patterns") or [],
                "serial_analysis": analysis,
            }
            if item.friedberg_number:
                paper_specs["friedberg_number"] = item.friedberg_number
            _merge_enriched_specs(item, [("STATIC", paper_specs)])

    spec_candidates: list[tuple[str, dict[str, Any]]] = []
    if cert_res and cert_res.get("specs"):
        spec_candidates.append((cert_res.get("source", "PCGS"), cert_res["specs"]))
    if numista_res and numista_res.get("specs"):
        spec_candidates.append(("NUMISTA", numista_res["specs"]))
    _merge_enriched_specs(item, spec_candidates)
    enrich_item_from_new_corpus_fields(item, save=False)

    # Re-apply circulating / fractional catalog after AI specs, then refresh melt if needed.
    prior_melt = item.melt_value_unit or Decimal("0.00")
    if apply_emerging_liberty_specs_to_item(item):
        item.save()
    elif apply_fractional_specs_to_item(item):
        item.save()
    refresh_item_melt_from_latest_spot(item, spots)
    if (item.melt_value_unit or Decimal("0.00")) > prior_melt and prior_melt <= Decimal("0.00"):
        item.refresh_from_db()

    if is_card:
        prov = dict(item.specs_provenance or {})
        updated_attrs = dict(item.attributes or {})
        merged_cats = dict(item.catalog_numbers or {})
        for src_res in (card_guide_res, pc_res, cert_res):
            if not src_res:
                continue
            src_tag = src_res.get("source") or "CARD_GUIDE"
            for cat_k, cat_v in (src_res.get("catalog_numbers") or {}).items():
                if cat_v:
                    merged_cats[str(cat_k)] = str(cat_v)
            for card_k in ("card_game", "set_name", "set_code", "card_number", "rarity"):
                cval = (src_res.get("specs") or {}).get(card_k)
                if cval and prov.get(card_k) != "USER" and not updated_attrs.get(card_k):
                    updated_attrs[card_k] = str(cval)
                    prov[card_k] = src_tag
        item.attributes = updated_attrs
        item.catalog_numbers = merged_cats
        item.specs_provenance = prov

    bullion_bench = (
        None
        if is_card
        else lookup_bullion_dealer_benchmark(
            item.title, item.metal_type, item.melt_value_unit or Decimal("0.00")
        )
    )
    goldback_bench = (
        None
        if is_card
        else lookup_goldback_exchange_benchmark(
            item.title, item.series, item.denomination, item.melt_value_unit or Decimal("0.00")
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
            item.melt_value_unit or Decimal("0.00"),
            attributes=dict(item.attributes or {}),
        )
    )
    like_item_anchor = None if is_card else lookup_vault_like_item_anchor(item)

    from apps.valuation.local_pricing import lookup_local_price

    local_price_res = lookup_local_price(item, spots)

    from apps.valuation.ai_gate import (
        coverage_gaps,
        note_platform_vision_use,
        strip_grade_fields,
    )
    from apps.valuation.appraisal_cache import (
        item_photo_sha256,
        lookup_market_appraisal,
        lookup_photo_grade,
        photo_grade_covers,
        should_store_ai_payload,
        store_market_appraisal,
        store_photo_grade,
    )

    def _benchmarks() -> tuple[Any, Any, Any]:
        if is_card:
            return None, None, None
        return (
            lookup_bullion_dealer_benchmark(
                item.title, item.metal_type, item.melt_value_unit or Decimal("0.00")
            ),
            lookup_goldback_exchange_benchmark(
                item.title, item.series, item.denomination, item.melt_value_unit or Decimal("0.00")
            ),
            lookup_fractional_metal_benchmark(
                item.title,
                item.series,
                item.denomination,
                item.notes,
                item.metal_type,
                item.fine_troy_oz or Decimal("0"),
                item.melt_value_unit or Decimal("0.00"),
                attributes=dict(item.attributes or {}),
            ),
        )

    non_melt_quotes = [
        cert_res,
        gs_res,
        nm_res,
        card_guide_res,
        pc_res,
        tcg_res,
        collectr_res,
        comps_res,
        local_price_res,
        bullion_bench,
        goldback_bench,
        fractional_bench,
    ]
    from apps.valuation.narrative import prime_rule_narrative

    market_for_narrative = (
        item.market_value_unit
        if isinstance(item.market_value_unit, (int, float, Decimal))
        and not isinstance(item.market_value_unit, bool)
        and item.market_value_unit > 0
        else None
    )
    prime_rule_narrative(
        item,
        melt=item.melt_value_unit or Decimal("0.00"),
        market=market_for_narrative,
        market_quotes=_narrative_quotes(
            cert_res, gs_res, nm_res, card_guide_res, pc_res, tcg_res, collectr_res, comps_res,
            bullion_bench, goldback_bench, fractional_bench, local_price_res,
        ),
    )

    photo_sha = ""
    try:
        photo_sha = item_photo_sha256(item)
    except Exception as exc:
        logger.debug("Photo hash skipped for item %s: %s", item.id, exc)
    photo_hit = photo_grade_covers(item, workspace, photo_sha) if photo_sha else False
    gaps = coverage_gaps(
        item,
        non_melt_quotes=non_melt_quotes,
        like_item_anchor=like_item_anchor,
        photo_grade_hit=photo_hit,
    )
    provenance = item.specs_provenance if isinstance(item.specs_provenance, dict) else {}
    user_locked_grade = provenance.get("estimated_grade") == "USER" and bool(str(item.estimated_grade or "").strip())
    certified_grade = (
        item.grading_service != CollectionItem.GradingService.NONE and bool(str(item.grade or "").strip())
    )
    grade_covered = "grade" not in gaps
    ai_status = "SKIPPED_COVERED"
    ai_val: Decimal | None = None
    ai_raw: dict[str, Any] = {}
    if gaps:
        cached_ai = lookup_market_appraisal(item, workspace, spots=spots)
        if cached_ai is not None:
            ai_val, ai_raw = cached_ai
            ai_raw = dict(ai_raw or {})
            ai_status = "CACHE_HIT"
            note_platform_vision_use(skipped=True)
        else:
            note_platform_vision_use(skipped=False)
            ai_status = "CALLED"
            include_photos = not grade_covered
            try:
                try:
                    ai_tuple = estimate_item_value_with_ai(
                        item,
                        workspace,
                        include_photos=include_photos,
                    )
                except TypeError as tex:
                    if "include_photos" in str(tex):
                        ai_tuple = estimate_item_value_with_ai(item, workspace)
                    else:
                        raise
            except Exception as exc:
                sanitized_err = _sanitize_error_message(str(exc))
                logger.warning("Appraisal provider ai failed for item %s: %s", item.id, sanitized_err)
                errors["ai"] = sanitized_err
                ai_tuple = None
            if isinstance(ai_tuple, tuple):
                ai_val, ai_raw = ai_tuple if isinstance(ai_tuple[1], dict) else (ai_tuple[0], {})
                ai_raw = dict(ai_raw or {})
            if should_store_ai_payload(ai_val, ai_raw):
                store_market_appraisal(item, workspace, ai_val, ai_raw, spots=spots)
                if include_photos and photo_sha:
                    store_photo_grade(workspace, photo_sha, ai_raw)
        if user_locked_grade or certified_grade:
            ai_raw = strip_grade_fields(ai_raw)
        elif photo_hit:
            observed = lookup_photo_grade(workspace, photo_sha) or {}
            for key in (
                "estimated_grade",
                "estimated_grade_range",
                "estimated_grade_rationale",
                "raw_condition",
                "grading_upside_usd",
            ):
                if observed.get(key) and not ai_raw.get(key):
                    ai_raw[key] = observed[key]
        if not comps_res and ai_raw.get("grounded_comps"):
            comps_res = ai_raw.get("grounded_comps")
            results["comps"] = comps_res
        # Catalog facts come from corpus/authoritative providers only; never merge AI-inferred specs.
        if apply_emerging_liberty_specs_to_item(item):
            item.save()
        else:
            changed_frac = apply_fractional_specs_to_item(item)
            changed_guard = normalize_item_physical_specs(item)
            if changed_frac or changed_guard:
                item.save()
        refresh_item_melt_from_latest_spot(item, spots)
        bullion_bench, goldback_bench, fractional_bench = _benchmarks()
        local_price_res = lookup_local_price(item, spots)
    else:
        note_platform_vision_use(skipped=True)
    _update_job_step(job, "ai", "DONE")

    reconciled = reconcile_item_valuation(
        item,
        cert_res=cert_res,
        gs_res=gs_res,
        nm_res=nm_res,
        card_guide_res=card_guide_res,
        pc_res=pc_res,
        comps_res=comps_res,
        local_price_res=local_price_res,
        ai_val=ai_val,
        ai_raw=ai_raw,
        bullion_bench=bullion_bench,
        goldback_bench=goldback_bench,
        fractional_bench=fractional_bench,
        like_item_anchor=like_item_anchor,
        is_card=is_card,
    )

    final_val = reconciled["market_value_unit"]
    final_source = reconciled["valuation_source"]
    is_estimate = reconciled["is_estimate"]
    low_val = reconciled["market_value_low"]
    high_val = reconciled["market_value_high"]
    confidence = reconciled["valuation_confidence"]
    sources_payload = reconciled["sources_payload"]
    from apps.valuation.narrative import finalize_narrative

    tier, drivers, hold_outlook = finalize_narrative(
        item,
        melt=item.melt_value_unit or Decimal("0.00"),
        market=final_val,
        market_quotes=_narrative_quotes(
            cert_res, gs_res, nm_res, card_guide_res, pc_res, tcg_res, collectr_res, comps_res,
            bullion_bench, goldback_bench, fractional_bench, local_price_res,
        ),
        ai_raw=None if ai_status == "SKIPPED_COVERED" else ai_raw,
        base_drivers=reconciled["valuation_drivers"],
    )
    # Raw / ungraded grade estimation enrichment (preserve USER override)
    if (
        item.grading_service == CollectionItem.GradingService.NONE
        and item.category in {"COIN", "PAPER", "FLIPPER", "ROUND", "CARD"}
        and ai_raw
    ):
        prov = dict(item.specs_provenance or {})
        if ai_raw.get("estimated_grade") and prov.get("estimated_grade") != "USER":
            item.estimated_grade = ai_raw["estimated_grade"]
            prov["estimated_grade"] = "AI"
            item.specs_provenance = prov
        if ai_raw.get("raw_condition") and prov.get("raw_condition") != "USER":
            cur_attrs = dict(item.attributes or {})
            if not cur_attrs.get("raw_condition"):
                cur_attrs["raw_condition"] = ai_raw["raw_condition"]
                item.attributes = cur_attrs
                prov["raw_condition"] = "AI"
                item.specs_provenance = prov
        if ai_raw.get("estimated_grade_range"):
            item.estimated_grade_range = ai_raw["estimated_grade_range"]
        if ai_raw.get("estimated_grade_rationale"):
            item.estimated_grade_rationale = ai_raw["estimated_grade_rationale"]
        if ai_raw.get("estimated_grade_market_usd") is not None and item.market_value_unit:
            try:
                graded_est = Decimal(str(ai_raw["estimated_grade_market_usd"]))
                target_svc = "PSA" if item.category == "CARD" else ("PMG" if item.category == "PAPER" else "PCGS")
                item.grading_upside_usd = compute_grading_roi_usd(
                    raw_market_val=item.market_value_unit,
                    graded_market_val=graded_est,
                    service=target_svc,
                )
            except Exception as exc:
                logger.debug("Computed grading ROI error: %s", exc)
        elif ai_raw.get("grading_upside_usd") is not None:
            try:
                item.grading_upside_usd = Decimal(str(ai_raw["grading_upside_usd"])).quantize(Decimal("0.01"))
            except Exception as exc:
                logger.debug("Ignoring invalid grading_upside_usd value: %s", exc)

    # Clean & normalize title for uniform catalog readability (preserve USER override & canonical family titles)
    title_change: dict[str, str] | None = None
    prov = dict(item.specs_provenance or {})
    if prov.get("title") != "USER":
        from apps.catalog.canonical_identity import (
            canonicalize_identity_candidate,
            is_canonical_family_title,
        )
        from apps.valuation.narrative import build_rule_title

        ai_title = (ai_raw.get("normalized_title") or "").strip() if ai_raw and ai_status != "SKIPPED_COVERED" else ""
        if ai_title and not is_canonical_family_title(item.title, item.series):
            canon_ai = canonicalize_identity_candidate(
                {
                    "title": ai_title,
                    "series": item.series,
                    "year": item.year,
                    "mint_mark": item.mint_mark,
                    "denomination": item.denomination,
                    "metal_type": item.metal_type,
                    "weight_value": float(item.weight_value or 0),
                    "weight_unit": item.weight_unit,
                    "variety": item.variety,
                    "error_type": item.error_type,
                }
            )
            candidate_title = _clean_item_title(str(canon_ai.get("title") or ai_title))
            if candidate_title and candidate_title != item.title:
                title_change = {"from": item.title, "to": candidate_title}
                item.title = candidate_title
                prov["title"] = "AI"
                item.specs_provenance = prov
        elif not str(item.title or "").strip() or prov.get("title") == "AUTO":
            candidate_title = _clean_item_title(build_rule_title(item))
            if candidate_title and candidate_title != item.title:
                title_change = {"from": item.title, "to": candidate_title}
                item.title = candidate_title
                prov["title"] = "RULE"
                item.specs_provenance = prov
        else:
            candidate_title = _clean_item_title(item.title)
            if candidate_title and candidate_title != item.title:
                title_change = {"from": item.title, "to": candidate_title}
                item.title = candidate_title
                prov["title"] = "AUTO"
                item.specs_provenance = prov

    if ai_raw.get("ai_provider") in {"GEMINI", "OPENAI", "CLAUDE"}:
        # A complete multimodal appraisal from any BYOK provider resolves the deferred-enrichment queue.
        item.ai_enrichment_pending = False
        item.ai_enrichment_last_error = ""
    elif ai_raw.get("gemini_quota_hit"):
        item.ai_enrichment_pending = True
        if not item.ai_enqueued_at:
            item.ai_enqueued_at = timezone.now()
        item.ai_enrichment_last_error = "Gemini quota exceeded (429); queued for deferred upgrade."

    if final_val is not None and final_source is not None:
        item.market_value_unit = final_val
        item.market_value_low = low_val
        item.market_value_high = high_val
        item.valuation_source = final_source
        item.valuation_confidence = confidence
        item.collectibility_tier = tier
        item.hold_outlook = hold_outlook
        item.valuation_drivers = drivers
        item.is_estimate = is_estimate
        item.valued_at = timezone.now()
        item.save(
            update_fields=[
                "market_value_unit",
                "market_value_low",
                "market_value_high",
                "valuation_source",
                "valuation_confidence",
                "collectibility_tier",
                "hold_outlook",
                "valuation_drivers",
                "is_estimate",
                "valued_at",
                "ai_enrichment_pending",
                "ai_enqueued_at",
                "ai_enrichment_last_error",
                "estimated_grade",
                "estimated_grade_range",
                "estimated_grade_rationale",
                "grading_upside_usd",
                "title",
                "specs_provenance",
                "updated_at",
            ]
        )

        def _json_safe(obj: Any) -> Any:
            if isinstance(obj, Decimal):
                return str(obj)
            if isinstance(obj, dict):
                return {k: _json_safe(v) for k, v in obj.items()}
            if isinstance(obj, (list, tuple)):
                return [_json_safe(v) for v in obj]
            return obj

        ValuationHistory.objects.create(
            item=item,
            melt_value_unit=item.melt_value_unit,
            market_value_unit=item.market_value_unit,
            source=final_source,
            is_estimate=is_estimate,
            raw_payload=_json_safe({
                "sources": sources_payload,
                "low_usd": str(low_val) if low_val is not None else None,
                "high_usd": str(high_val) if high_val is not None else None,
                "confidence": confidence,
                "collectibility_tier": tier,
                "hold_outlook": hold_outlook,
                "valuation_drivers": drivers,
                "grounded_sources": ai_raw.get("grounded_sources") or [],
                "grounding_status": ai_raw.get("grounding_status") or ("DISABLED" if ai_status == "SKIPPED_COVERED" else "UNKNOWN"),
                "title_updated": title_change,
                "errors": errors,
                "ai_status": ai_status,
            }),
        )
    elif ai_raw.get("gemini_quota_hit") or ai_raw.get("ai_provider") == "GEMINI":
        item.save(
            update_fields=[
                "ai_enrichment_pending",
                "ai_enqueued_at",
                "ai_enrichment_last_error",
                "updated_at",
            ]
        )

    return item


def _run_appraisal_job_thread(job_id: Any) -> None:
    from django.conf import settings
    from django.db import close_old_connections

    eager = getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False)
    if not eager:
        close_old_connections()
    try:
        job = AppraisalJob.objects.select_related("item", "workspace").get(id=job_id)
        job.status = AppraisalJob.Status.RUNNING
        job.save(update_fields=["status"])
        appraise_item(job.item, job.workspace, job=job)
        job.status = AppraisalJob.Status.COMPLETED
        job.completed_at = timezone.now()
        job.save(update_fields=["status", "completed_at"])
    except Exception as exc:
        from apps.vision.services import _sanitize_error_message

        sanitized_err = _sanitize_error_message(str(exc))
        logger.exception("AppraisalJob %s failed: %s", job_id, sanitized_err)
        AppraisalJob.objects.filter(id=job_id).update(
            status=AppraisalJob.Status.FAILED,
            error_message=sanitized_err,
            completed_at=timezone.now(),
        )
    finally:
        if not eager:
            close_old_connections()


_ACTIVE_APPRAISAL_CAP_PER_WORKSPACE = 25
_STALE_APPRAISAL_JOB_MINUTES = 5


def start_appraisal_job(
    item: CollectionItem, workspace: Workspace, sync: bool = False
) -> AppraisalJob:
    """Create or reuse an active AppraisalJob with row locking and Celery dispatch."""
    from datetime import timedelta

    from django.conf import settings
    from ninja.errors import HttpError

    with transaction.atomic():
        locked_item = CollectionItem.objects.select_for_update().get(id=item.id, workspace=workspace)
        stale_cutoff = timezone.now() - timedelta(minutes=_STALE_APPRAISAL_JOB_MINUTES)
        AppraisalJob.objects.filter(
            item=locked_item,
            workspace=workspace,
            status__in=[AppraisalJob.Status.PENDING, AppraisalJob.Status.RUNNING],
            updated_at__lt=stale_cutoff,
        ).update(
            status=AppraisalJob.Status.FAILED,
            error_message="Expired orphaned appraisal job.",
            completed_at=timezone.now(),
        )

        active = AppraisalJob.objects.filter(
            item=locked_item,
            workspace=workspace,
            status__in=[AppraisalJob.Status.PENDING, AppraisalJob.Status.RUNNING],
        ).first()
        if active:
            return active

        active_count = AppraisalJob.objects.filter(
            workspace=workspace,
            status__in=[AppraisalJob.Status.PENDING, AppraisalJob.Status.RUNNING],
        ).count()
        if active_count >= _ACTIVE_APPRAISAL_CAP_PER_WORKSPACE:
            raise HttpError(429, "Too many concurrent appraisal jobs in this workspace.")

        spots = get_latest_spot_map()
        refresh_item_melt_from_latest_spot(locked_item, spots)

        job = AppraisalJob.objects.create(
            workspace=workspace,
            item=locked_item,
            status=AppraisalJob.Status.PENDING,
            steps={
                "melt": "DONE",
                "specs": "PENDING",
                "price_guides": "PENDING",
                "comps": "PENDING",
                "ai": "PENDING",
            },
        )
        run_eager = sync or getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False)
        if not run_eager:
            from apps.valuation.tasks import appraise_item_task

            job_id_str = str(job.id)
            transaction.on_commit(lambda: appraise_item_task.delay(job_id_str))

    if sync or getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False):
        _run_appraisal_job_thread(job.id)
        job.refresh_from_db()
    return job


def compute_portfolio_summary(
    workspace: Workspace,
    currency: str = "USD",
    valuation_mode: str = VALUATION_MODE_RETAIL,
) -> dict[str, Any]:
    """Compute portfolio totals, GSR, DCA cost/oz, breakdowns, and top valuable items.

    Canonical prices are USD. `currency` converts all money fields at read time using the cached
    FX rate; `valuation_mode=LIQUIDATION` replaces retail market values with the wholesale
    buyback bid (melt/market adjusted by workspace + per-item spreads).
    """
    from apps.catalog.api import _item_to_out

    cur = normalize_currency(currency)
    mode = valuation_mode if valuation_mode in VALUATION_MODES else VALUATION_MODE_RETAIL
    fx_payload = get_fx_payload()
    rate = get_fx_rate(cur)
    spreads = workspace.buyback_spreads or {}
    liquidation = mode == VALUATION_MODE_LIQUIDATION

    def fx(amount: Decimal) -> Decimal:
        return quantize_money(Decimal(amount) * rate)

    def unit_val(i: CollectionItem) -> Decimal:
        return valuation_unit_usd(i, mode, spreads)

    def total_val(i: CollectionItem) -> Decimal:
        return quantize_money(unit_val(i) * i.quantity)

    all_items = list(
        CollectionItem.objects.filter(workspace=workspace)
        .select_related("container")
        .prefetch_related("photos")
    )
    open_items = [i for i in all_items if i.status != CollectionItem.Status.SOLD]
    # Consigned-in stock belongs to the consignor: never count it as the dealer's own equity.
    consigned_items = [
        i for i in open_items if i.ownership_type == CollectionItem.OwnershipType.CONSIGNED_IN
    ]
    memo_items = [i for i in open_items if i.ownership_type == CollectionItem.OwnershipType.MEMO_OUT]
    active_items = [
        i for i in open_items if i.ownership_type != CollectionItem.OwnershipType.CONSIGNED_IN
    ]
    sold_items = [
        i for i in all_items if i.status == CollectionItem.Status.SOLD
    ]

    total_retail = sum((i.total_market_value for i in active_items), Decimal("0.00"))
    total_liquidation = sum(
        (quantize_money(liquidation_value_unit(i, spreads) * i.quantity) for i in active_items),
        Decimal("0.00"),
    )
    total_market = total_liquidation if liquidation else total_retail
    total_melt = sum((i.vault_melt_value for i in active_items), Decimal("0.00"))
    missing_metal_weight_count = sum(
        1 for i in active_items if not i.melt_weight_complete()
    )
    total_cost = sum(
        (i.purchase_price for i in active_items if i.purchase_price is not None),
        Decimal("0.00"),
    )
    costed_market = sum(
        (total_val(i) for i in active_items if i.purchase_price is not None),
        Decimal("0.00"),
    )
    unrealized_pnl = (costed_market - total_cost).quantize(Decimal("0.01"))

    realized_pnl = sum(
        (
            (i.sold_price - i.purchase_price)
            for i in sold_items
            if i.sold_price is not None and i.purchase_price is not None
        ),
        Decimal("0.00"),
    ).quantize(Decimal("0.01"))

    # Metal breakdown & DCA cost per troy oz
    metal_stats: dict[str, dict[str, Decimal]] = {}
    for item in active_items:
        if item.metal_type == CollectionItem.MetalType.NONE:
            continue
        if not item.melt_weight_complete():
            continue
        bucket = metal_stats.setdefault(
            item.metal_type,
            {
                "fine_troy_oz": Decimal("0.000000"),
                "melt_value": Decimal("0.00"),
                "market_value": Decimal("0.00"),
                "cost_basis": Decimal("0.00"),
                "costed_oz": Decimal("0.000000"),
            },
        )
        lot_oz = item.fine_troy_oz * item.quantity
        bucket["fine_troy_oz"] += lot_oz
        bucket["melt_value"] += item.total_melt_value
        bucket["market_value"] += total_val(item)
        if item.purchase_price is not None and lot_oz > 0:
            bucket["cost_basis"] += item.purchase_price
            bucket["costed_oz"] += lot_oz

    metal_breakdown = []
    for metal, st in metal_stats.items():
        avg_cost_per_oz = (
            fx(st["cost_basis"] / st["costed_oz"])
            if st["costed_oz"] > 0
            else None
        )
        metal_breakdown.append(
            {
                "metal_type": metal,
                "fine_troy_oz": st["fine_troy_oz"].quantize(Decimal("0.0001")),
                "melt_value": fx(st["melt_value"]),
                "market_value": fx(st["market_value"]),
                "avg_cost_per_troy_oz": avg_cost_per_oz,
            }
        )

    # Category breakdown
    cat_stats: dict[str, dict[str, Any]] = {}
    for item in active_items:
        c = cat_stats.setdefault(
            item.category,
            {"category": item.category, "count": 0, "market_value": Decimal("0.00")},
        )
        c["count"] += item.quantity
        c["market_value"] += total_val(item)
    for c in cat_stats.values():
        c["market_value"] = fx(c["market_value"])

    spots = get_latest_spot_map()
    gsr: Decimal | None = None
    if spots.get("GOLD") and spots.get("SILVER") and spots["SILVER"] > 0:
        gsr = (spots["GOLD"] / spots["SILVER"]).quantize(Decimal("0.01"))
    display_spots = (
        spots
        if cur == "USD"
        else {k: (v * rate).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP) for k, v in spots.items()}
    )

    top_items = sorted(active_items, key=total_val, reverse=True)[:10]
    top_out = []
    for i in top_items:
        out = _item_to_out(i)
        if cur != "USD" or liquidation:
            out = out.model_copy(
                update={
                    "melt_value_unit": fx(i.melt_value_unit),
                    "market_value_unit": fx(unit_val(i)),
                    "total_melt_value": fx(i.total_melt_value),
                    "total_market_value": fx(total_val(i)),
                    "liquidation_value_unit": fx(out.liquidation_value_unit),
                    "total_liquidation_value": fx(out.total_liquidation_value),
                }
            )
        out = out.model_copy(update={"display_currency": cur})
        top_out.append(out)

    return {
        "total_items": sum(i.quantity for i in active_items),
        "unique_entries": len(active_items),
        "currency": cur,
        "valuation_mode": mode,
        "valuation_label": "Liquidation Bid" if liquidation else "Retail Replacement Value",
        "fx_rate": rate,
        "fx_stale": bool(fx_payload.get("stale")),
        "fx_fetched_at": fx_payload.get("fetched_at"),
        "total_market_value": fx(total_market),
        "total_retail_value": fx(total_retail),
        "total_liquidation_value": fx(total_liquidation),
        "total_melt_value": fx(total_melt),
        "missing_metal_weight_count": missing_metal_weight_count,
        "total_cost_basis": fx(total_cost),
        "consigned_in_count": len(consigned_items),
        "consigned_in_value": fx(sum((total_val(i) for i in consigned_items), Decimal("0.00"))),
        "memo_out_count": len(memo_items),
        "memo_out_value": fx(sum((total_val(i) for i in memo_items), Decimal("0.00"))),
        "unrealized_pnl": fx(unrealized_pnl),
        "realized_pnl": fx(realized_pnl),
        "gold_silver_ratio": gsr,
        "spot_prices": display_spots,
        "metal_breakdown": metal_breakdown,
        "category_breakdown": list(cat_stats.values()),
        "top_valuable_items": top_out,
    }
