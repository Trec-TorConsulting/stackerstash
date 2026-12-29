"""Workspace-scoped reuse of AI appraisal payloads and exact-photo grades."""

from __future__ import annotations

import base64
import hashlib
import logging
from datetime import timedelta
from decimal import Decimal
from typing import Any

from django.core.cache import cache
from django.utils import timezone

from apps.accounts.models import Workspace
from apps.catalog.models import CollectionItem
from apps.valuation.models import AppraisalAiCache, PhotoGradeCache
from apps.valuation.valuation_math import VALUATION_MODE_RETAIL

logger = logging.getLogger(__name__)

_MARKET_TTL_SECONDS = 60 * 60 * 24 * 7
_GRADE_TTL_SECONDS = 60 * 60 * 24 * 90
_SPOT_BAND = Decimal("0.01")
_CONFIDENCE_FLOOR = 0.70
APPRAISAL_CACHE_VERSION = 4


def canonical_cache_key(item: CollectionItem, valuation_mode: str = VALUATION_MODE_RETAIL) -> str:
    from types import SimpleNamespace

    from apps.catalog.canonical_identity import canonicalize_identity_candidate
    from apps.catalog.corpus_views import get_current_corpus_bundle_version
    from apps.catalog.models import compute_fine_troy_oz
    from apps.catalog.reference_data.value_drivers import classify_grading_tier, detect_value_drivers
    from apps.catalog.weight_and_metal import normalize_item_physical_specs
    from apps.valuation.local_pricing import build_canonical_pricing_keys

    attrs = item.attributes if isinstance(item.attributes, dict) else {}
    slab_desig = str(attrs.get("slab_designation") or "").strip()
    raw_cat = str(getattr(item, "category", "") or "COIN").upper()
    eff_cat = "COIN" if raw_cat == "FLIPPER" else raw_cat

    probe = SimpleNamespace(
        category=eff_cat,
        title=item.title or "",
        year=item.year or "",
        mint_mark=item.mint_mark or "",
        denomination=item.denomination or "",
        series=item.series or "",
        variety=item.variety or "",
        error_type=item.error_type or "",
        country=getattr(item, "country", "") or "",
        metal_type=item.metal_type or "NONE",
        weight_value=Decimal(str(item.weight_value or 0)),
        weight_unit=item.weight_unit or "OZ_T",
        gross_weight_grams=getattr(item, "gross_weight_grams", None),
        purity=Decimal(str(item.purity or 0)),
        fine_troy_oz=Decimal(str(getattr(item, "fine_troy_oz", None) or 0)),
        melt_value_unit=Decimal("0.00"),
        grading_service=item.grading_service or "NONE",
        cert_number=item.cert_number or "",
        grade=item.grade or "",
        estimated_grade=item.estimated_grade or "",
        notes=item.notes or "",
        attributes=attrs,
        specs_provenance=dict(getattr(item, "specs_provenance", None) or {}),
        is_card_item=bool(getattr(item, "is_card_item", False)),
    )
    normalize_item_physical_specs(probe)

    norm = canonicalize_identity_candidate(
        {
            "category": probe.category,
            "title": probe.title,
            "year": probe.year,
            "mint_mark": probe.mint_mark,
            "denomination": probe.denomination,
            "series": probe.series,
            "variety": probe.variety,
            "error_type": probe.error_type,
            "metal_type": probe.metal_type,
            "weight_value": float(probe.weight_value or 0),
            "weight_unit": probe.weight_unit or "OZ_T",
            "purity": float(probe.purity or 0),
            "grading_service": probe.grading_service or "NONE",
            "cert_number": probe.cert_number or "",
            "grade": probe.grade or probe.estimated_grade or "",
            "slab_designation": slab_desig,
            "notes": probe.notes,
        }
    )
    metal = str(norm.get("metal_type") or probe.metal_type or "NONE").upper()
    fine_oz = compute_fine_troy_oz(
        norm.get("weight_value", probe.weight_value),
        str(norm.get("weight_unit") or probe.weight_unit or "OZ_T"),
        norm.get("purity", probe.purity),
        metal,
    )
    if fine_oz <= Decimal("0") and probe.fine_troy_oz:
        fine_oz = Decimal(str(probe.fine_troy_oz))
    fine_key = (
        f"{fine_oz.quantize(Decimal('0.0001'))}"
        if fine_oz > Decimal("0")
        else f"{Decimal(str(norm.get('weight_value') or 0)).quantize(Decimal('0.0001'))}_{norm.get('weight_unit') or ''}"
    )

    grading_srv = str(norm.get("grading_service") or probe.grading_service or "NONE").upper()
    drivers = detect_value_drivers(
        f"{norm.get('title', '')} {norm.get('series', '')} {probe.notes or ''}",
        variety=str(norm.get("variety") or probe.variety or ""),
        error_type=str(norm.get("error_type") or probe.error_type or ""),
        slab_designation=slab_desig,
        grading_service=grading_srv,
    )
    grading_tier = classify_grading_tier(grading_srv, f"{probe.title or ''} {probe.notes or ''}")
    pricing_keys = build_canonical_pricing_keys(probe)
    # Note: intentionally excludes item.cert_number / serial_number so identical
    # coins differing only by cert number or COIN/FLIPPER holder share cache entries.
    parts = [
        f"v{APPRAISAL_CACHE_VERSION}",
        f"corpus:{get_current_corpus_bundle_version()}",
        str(item.workspace_id),
        valuation_mode,
        pricing_keys["primary_key"],
        eff_cat,
        str(norm.get("year") or probe.year or "").strip(),
        str(norm.get("mint_mark") or probe.mint_mark or "").strip().upper(),
        str(norm.get("variety") or probe.variety or "").strip().lower(),
        str(norm.get("error_type") or probe.error_type or "").strip().lower(),
        str(drivers.get("privy_code") or ""),
        slab_desig.lower(),
        metal,
        fine_key,
        str(Decimal(str(norm.get("purity") or probe.purity or 0)).quantize(Decimal("0.0001"))),
        grading_srv,
        grading_tier,
        pricing_keys["grade_bucket"],
    ]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def _market_redis_key(workspace_id: Any, digest: str) -> str:
    return f"vision:appraisal:{workspace_id}:{digest}"


def _grade_redis_key(workspace_id: Any, sha256: str) -> str:
    return f"vision:photograde:{workspace_id}:{sha256}"


def _affected_metals(item: CollectionItem) -> list[str]:
    if not item.metal_type or item.metal_type == CollectionItem.MetalType.NONE:
        return []
    return [item.metal_type]


def _spots_within_band(stored: dict[str, Any], current: dict[str, Any], metals: list[str]) -> bool:
    for metal in metals:
        old_raw = stored.get(metal)
        new_raw = current.get(metal)
        if old_raw is None or new_raw is None:
            return False
        old = Decimal(str(old_raw))
        new = Decimal(str(new_raw))
        if old == 0:
            if new != 0:
                return False
            continue
        if abs(new - old) / abs(old) > _SPOT_BAND:
            return False
    return True


def _spot_strings(spots: dict[str, Decimal], metals: list[str]) -> dict[str, str]:
    return {metal: str(spots[metal]) for metal in metals if metal in spots}


def item_photo_sha256(item: CollectionItem) -> str:
    """SHA-256 of the normalized bytes appraisal would send. Empty when there are no photos."""
    from apps.vision.services import _collect_item_photo_b64

    encoded = _collect_item_photo_b64(item, limit=2, max_dimension=768)
    if not encoded:
        return ""
    digest = hashlib.sha256()
    for _mime, b64 in encoded:
        digest.update(base64.b64decode(b64))
    return digest.hexdigest()


def should_store_ai_payload(value: Decimal | None, raw: dict[str, Any] | None) -> bool:
    payload = raw or {}
    if payload.get("gemini_quota_hit"):
        return False
    if value is None or value <= 0:
        return False
    confidence = payload.get("ai_confidence")
    if confidence is not None:
        try:
            if float(confidence) < _CONFIDENCE_FLOOR:
                return False
        except (TypeError, ValueError):
            return False
    return True


def store_market_appraisal(
    item: CollectionItem,
    workspace: Workspace,
    value: Decimal,
    raw: dict[str, Any],
    *,
    spots: dict[str, Decimal] | None = None,
) -> None:
    if not isinstance(getattr(getattr(workspace, "_state", None), "db", None), str):
        return
    if not should_store_ai_payload(value, raw):
        return
    from apps.valuation.services import get_latest_spot_map

    digest = canonical_cache_key(item)
    metals = _affected_metals(item)
    spot_map = _spot_strings(spots if spots is not None else get_latest_spot_map(), metals)
    payload = {"value": str(value), "raw": raw}
    expires_at = timezone.now() + timedelta(seconds=_MARKET_TTL_SECONDS)
    AppraisalAiCache.objects.update_or_create(
        workspace=workspace,
        cache_key=digest,
        valuation_mode=VALUATION_MODE_RETAIL,
        defaults={"payload": payload, "spot_map": spot_map, "expires_at": expires_at},
    )
    try:
        cache.set(_market_redis_key(workspace.id, digest), payload | {"spot_map": spot_map}, _MARKET_TTL_SECONDS)
    except Exception as exc:
        logger.debug("Redis appraisal cache store skipped: %s", exc)


def lookup_market_appraisal(
    item: CollectionItem,
    workspace: Workspace,
    *,
    spots: dict[str, Decimal] | None = None,
) -> tuple[Decimal, dict[str, Any]] | None:
    if not isinstance(getattr(getattr(workspace, "_state", None), "db", None), str):
        return None
    from apps.valuation.services import get_latest_spot_map

    digest = canonical_cache_key(item)
    metals = _affected_metals(item)
    current = spots if spots is not None else get_latest_spot_map()
    redis_key = _market_redis_key(workspace.id, digest)
    cached = None
    try:
        cached = cache.get(redis_key)
    except Exception as exc:
        logger.debug("Redis appraisal cache read skipped: %s", exc)
    if not isinstance(cached, dict):
        row = (
            AppraisalAiCache.objects.filter(
                workspace=workspace,
                cache_key=digest,
                valuation_mode=VALUATION_MODE_RETAIL,
                expires_at__gt=timezone.now(),
            )
            .only("payload", "spot_map")
            .first()
        )
        if row is None:
            return None
        cached = {"value": (row.payload or {}).get("value"), "raw": (row.payload or {}).get("raw") or {}, "spot_map": row.spot_map or {}}
        try:
            cache.set(redis_key, cached, _MARKET_TTL_SECONDS)
        except Exception as exc:
            logger.debug("Redis appraisal cache fill skipped: %s", exc)
    if not _spots_within_band(cached.get("spot_map") or {}, {k: str(v) for k, v in current.items()}, metals):
        return None
    try:
        value = Decimal(str(cached.get("value")))
    except Exception:
        return None
    if value <= 0:
        return None
    raw = cached.get("raw") if isinstance(cached.get("raw"), dict) else {}
    return value, raw


def store_photo_grade(workspace: Workspace, sha256: str, fields: dict[str, Any]) -> None:
    grade = str(fields.get("estimated_grade") or "").strip()
    grade_range = str(fields.get("estimated_grade_range") or "").strip()
    rationale = str(fields.get("estimated_grade_rationale") or "").strip()
    if not sha256 or not grade or not grade_range or not rationale:
        return
    if fields.get("gemini_quota_hit"):
        return
    confidence = fields.get("ai_confidence")
    if confidence is not None:
        try:
            if float(confidence) < _CONFIDENCE_FLOOR:
                return
        except (TypeError, ValueError):
            return
    expires_at = timezone.now() + timedelta(seconds=_GRADE_TTL_SECONDS)
    stored = {
        "estimated_grade": grade[:32],
        "estimated_grade_range": grade_range[:32],
        "estimated_grade_rationale": rationale,
        "raw_condition": str(fields.get("raw_condition") or "")[:8],
        "grading_upside_usd": str(fields.get("grading_upside_usd") or "")[:32],
    }
    PhotoGradeCache.objects.update_or_create(
        workspace=workspace,
        sha256=sha256,
        defaults={**stored, "expires_at": expires_at},
    )
    try:
        cache.set(_grade_redis_key(workspace.id, sha256), stored, _GRADE_TTL_SECONDS)
    except Exception as exc:
        logger.debug("Redis photo-grade cache store skipped: %s", exc)


def lookup_photo_grade(workspace: Workspace, sha256: str) -> dict[str, Any] | None:
    if not sha256:
        return None
    redis_key = _grade_redis_key(workspace.id, sha256)
    try:
        cached = cache.get(redis_key)
        if isinstance(cached, dict) and cached.get("estimated_grade"):
            return cached
    except Exception as exc:
        logger.debug("Redis photo-grade cache read skipped: %s", exc)
    row = (
        PhotoGradeCache.objects.filter(
            workspace=workspace,
            sha256=sha256,
            expires_at__gt=timezone.now(),
        )
        .first()
    )
    if row is None or not row.estimated_grade:
        return None
    stored = {
        "estimated_grade": row.estimated_grade,
        "estimated_grade_range": row.estimated_grade_range,
        "estimated_grade_rationale": row.estimated_grade_rationale,
        "raw_condition": row.raw_condition,
        "grading_upside_usd": row.grading_upside_usd,
    }
    try:
        cache.set(redis_key, stored, _GRADE_TTL_SECONDS)
    except Exception as exc:
        logger.debug("Redis photo-grade cache fill skipped: %s", exc)
    return stored


def photo_grade_covers(item: CollectionItem, workspace: Workspace, sha256: str = "") -> bool:
    digest = sha256 or item_photo_sha256(item)
    hit = lookup_photo_grade(workspace, digest)
    return bool(
        hit
        and hit.get("estimated_grade")
        and hit.get("estimated_grade_range")
        and hit.get("estimated_grade_rationale")
    )
