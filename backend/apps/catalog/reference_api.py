from __future__ import annotations

import logging
import math
from typing import Any

from ninja import Query, Router, Schema
from ninja.errors import HttpError
from pydantic import Field

from apps.accounts.auth import WorkspaceAuth, enforce_rate_limit
from apps.catalog.models import ReferenceSyncLog, StaticMarketBaseline
from apps.catalog.reference_catalog import match_static_reference
from apps.catalog.reference_data.banknote_guru import analyze_us_serial
from apps.catalog.reference_data.grading import lookup_glossary_term
from apps.catalog.reference_data.storage_fit import recommend_storage_fit
from apps.catalog.reference_sync import get_reference_coverage_status
from apps.valuation.services import compute_grading_roi_usd

logger = logging.getLogger(__name__)

reference_router = Router(tags=["Reference Data"], auth=WorkspaceAuth())


class SerialAnalysisIn(Schema):
    serial_number: str = Field(..., max_length=64)


def _rl(request: Any, scope: str) -> None:
    enforce_rate_limit(request, scope, identifier=str(request.user.id), limit=120, window_seconds=60)


@reference_router.get("/lookup")
def reference_lookup(
    request: Any,
    q: str = Query("", max_length=200),
    category: str | None = Query(None, max_length=32),
    year: str | None = Query(None, max_length=16),
) -> dict[str, Any]:
    """Look up collectible reference specs and guru diagnostics locally."""
    _rl(request, "reference_lookup")
    hints: dict[str, Any] = {}
    if category:
        hints["category"] = category
    if year:
        hints["year"] = year
    res = match_static_reference(q, hints)
    if res:
        return res
    return {"matched": False, "query": q}


@reference_router.post("/analyze-serial")
def reference_analyze_serial(request: Any, payload: SerialAnalysisIn) -> dict[str, Any]:
    """Deterministic fancy serial number pattern and FRB district analysis."""
    _rl(request, "reference_serial")
    return analyze_us_serial(payload.serial_number)


@reference_router.get("/storage-fit")
def reference_storage_fit(
    request: Any,
    item_type: str = Query("COIN", max_length=32),
    diameter_mm: float | None = None,
    thickness_mm: float | None = None,
    point_thickness: int | None = None,
) -> dict[str, Any]:
    """Recommend capsule, tube, toploader, or sleeve protection sizing."""
    _rl(request, "reference_storage_fit")
    return recommend_storage_fit(
        item_type=item_type,
        diameter_mm=diameter_mm,
        thickness_mm=thickness_mm,
        point_thickness=point_thickness,
    )


@reference_router.get("/grading-roi")
def reference_grading_roi(
    request: Any,
    raw_value: float,
    graded_value: float,
    service: str = Query("PCGS", max_length=24),
    tier: str = Query("ECONOMY", max_length=24),
) -> dict[str, Any]:
    """Compute deterministic grading ROI backed by StaticGradingReference fee schedule."""
    _rl(request, "reference_grading_roi")
    if (
        not math.isfinite(raw_value)
        or not math.isfinite(graded_value)
        or raw_value < 0
        or graded_value < 0
    ):
        raise HttpError(400, "raw_value and graded_value must be finite non-negative numbers.")
    upside = compute_grading_roi_usd(
        raw_market_val=raw_value,
        graded_market_val=graded_value,
        service=service,
        tier=tier,
    )
    return {
        "raw_value": str(raw_value),
        "graded_value": str(graded_value),
        "service": service.upper(),
        "tier": tier.upper(),
        "grading_upside_usd": str(upside),
    }


@reference_router.get("/glossary")
def reference_glossary(request: Any, term: str = Query("", max_length=120)) -> dict[str, Any]:
    """Look up collector and grading terminology definitions."""
    _rl(request, "reference_glossary")
    defn = lookup_glossary_term(term)
    if defn:
        fn = defn.get("full_name") or ""
        ds = defn.get("desc") or ""
        desc = f"{fn}: {ds}" if fn and ds else (fn or ds)
    else:
        desc = None
    return {"term": term, "definition": desc, "details": defn}


@reference_router.get("/market-baselines")
def reference_market_baselines(
    request: Any,
    kind: str | None = Query(None, max_length=32),
    symbol: str | None = Query(None, max_length=16),
) -> list[dict[str, Any]]:
    """Return latest market baseline metrics (FX rates, spot snapshots, GSR)."""
    _rl(request, "reference_baselines")
    qs = StaticMarketBaseline.objects.all()
    if kind:
        qs = qs.filter(metric_kind=kind.upper())
    if symbol:
        qs = qs.filter(symbol=symbol.upper())
    return [
        {
            "ref_key": b.ref_key,
            "metric_kind": b.metric_kind,
            "symbol": b.symbol,
            "as_of_date": b.as_of_date.isoformat() if b.as_of_date else None,
            "value": str(b.value),
            "source_name": b.source_name,
            "extra_metrics": b.extra_metrics,
        }
        for b in qs[:100]
    ]


@reference_router.get("/sync-status")
def reference_sync_status(request: Any) -> list[dict[str, Any]]:
    """Return recent sync execution logs."""
    _rl(request, "reference_sync_status")
    is_admin = bool(getattr(request.user, "is_staff", False) or getattr(request.user, "is_superuser", False))
    logs = ReferenceSyncLog.objects.order_by("-started_at")[:20]
    return [
        {
            "id": log.id,
            "sync_tier": log.sync_tier,
            "source_name": log.source_name,
            "status": log.status,
            "records_upserted": log.records_upserted,
            "error_message": (
                log.error_message
                if is_admin
                else ("Sync completed with warnings." if log.error_message else "")
            ),
            "started_at": log.started_at.isoformat() if log.started_at else None,
            "completed_at": log.completed_at.isoformat() if log.completed_at else None,
        }
        for log in logs
    ]


@reference_router.get("/coverage")
def reference_coverage(request: Any) -> dict[str, Any]:
    """Return per-domain factual corpus coverage counts and completeness gates."""
    _rl(request, "reference_coverage")
    return get_reference_coverage_status()