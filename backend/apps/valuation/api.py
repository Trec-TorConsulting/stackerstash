from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.shortcuts import get_object_or_404
from ninja import Query, Router, Schema
from ninja.errors import HttpError

from apps.accounts.auth import WorkspaceAuth, require_editor
from apps.catalog.api import ItemOut, _item_to_out
from apps.catalog.models import CollectionItem

from .fx import get_fx_payload, get_fx_rate
from .models import AppraisalJob, ValuationHistory
from .providers import build_cert_verification_url
from .services import (
    compute_portfolio_summary,
    get_latest_spot_map,
    refresh_spot_prices,
    start_appraisal_job,
)
from .valuation_math import (
    CONSTITUTIONAL_SILVER_FACTORS,
    CONSTITUTIONAL_SILVER_PRESETS,
    SUPPORTED_CURRENCIES,
    VALUATION_MODE_LIQUIDATION,
    VALUATION_MODE_RETAIL,
    VALUATION_MODES,
    constitutional_fine_oz,
    constitutional_x_face,
    effective_spread_pct,
    is_supported_currency,
    liquidation_value_unit,
    quantize_money,
)

valuation_router = Router(tags=["Valuation"], auth=WorkspaceAuth())
analytics_router = Router(tags=["Analytics"], auth=WorkspaceAuth())


@valuation_router.get("/spots")
def list_spots(request):
    spots = get_latest_spot_map()
    return {k: str(v) for k, v in spots.items()}


class FxRatesOut(Schema):
    base: str
    rates: dict[str, str]
    supported_currencies: list[str]
    fetched_at: str | None = None
    source: str
    stale: bool


@valuation_router.get("/fx", response=FxRatesOut)
def get_fx_rates_endpoint(request):
    """USD-based FX rates (Redis-cached 60m with last-known-rate fallback)."""
    payload = get_fx_payload()
    return FxRatesOut(
        base="USD",
        rates=payload["rates"],
        supported_currencies=list(SUPPORTED_CURRENCIES),
        fetched_at=payload.get("fetched_at"),
        source=payload.get("source", ""),
        stale=bool(payload.get("stale")),
    )


class ConstitutionalSilverQuery(Schema):
    face_value: Decimal | None = None
    preset: str | None = None


@valuation_router.get("/constitutional-silver")
def constitutional_silver_presets(request, params: Query[ConstitutionalSilverQuery]):
    """Constitutional/junk silver presets with live `X x Face` melt multiples.

    When `face_value` and `preset` are supplied, also returns the computed fine troy ounces.
    """
    spots = get_latest_spot_map()
    silver = spots.get("SILVER")
    presets = []
    for preset in CONSTITUTIONAL_SILVER_PRESETS:
        row = dict(preset)
        row["x_face"] = str(constitutional_x_face(silver, preset["key"])) if silver else None
        presets.append(row)
    result: dict[str, Any] = {
        "silver_spot_usd": str(silver) if silver else None,
        "factors": {k: str(v) for k, v in CONSTITUTIONAL_SILVER_FACTORS.items()},
        "presets": presets,
    }
    if params.preset is not None or params.face_value is not None:
        if params.preset not in CONSTITUTIONAL_SILVER_FACTORS:
            raise HttpError(400, "Unknown constitutional silver preset.")
        if params.face_value is None or params.face_value < 0:
            raise HttpError(400, "face_value must be >= 0.")
        fine_oz = constitutional_fine_oz(params.face_value, params.preset)
        result["calculation"] = {
            "preset": params.preset,
            "face_value": str(params.face_value),
            "fine_troy_oz": str(fine_oz),
            "x_face": str(constitutional_x_face(silver, params.preset)) if silver else None,
            "melt_value_usd": (
                str(quantize_money(fine_oz * silver)) if silver else None
            ),
        }
    return result


@valuation_router.post("/spots/refresh")
def trigger_spot_refresh(request):
    require_editor(request)
    spots = refresh_spot_prices(workspace=request.workspace)
    return {k: str(v) for k, v in spots.items()}


class AppraisalJobOut(Schema):
    id: UUID
    item_id: UUID
    status: str
    steps: dict[str, str]
    error_message: str
    created_at: datetime
    completed_at: datetime | None
    item: ItemOut | None = None


class ValuationHistoryOut(Schema):
    id: UUID
    melt_value_unit: Decimal
    market_value_unit: Decimal
    source: str
    is_estimate: bool
    raw_payload: dict[str, Any]
    recorded_at: datetime


@valuation_router.post("/items/{item_id}/appraise", response=AppraisalJobOut)
def appraise_collection_item(request, item_id: UUID):
    from apps.accounts.auth import enforce_rate_limit

    require_editor(request)
    enforce_rate_limit(
        request,
        "valuation_appraise",
        identifier=str(request.workspace.id),
        limit=30,
        window_seconds=60,
    )
    item = get_object_or_404(
        CollectionItem.objects.select_related("container").prefetch_related("photos"),
        id=item_id,
        workspace=request.workspace,
    )
    job = start_appraisal_job(item, request.workspace)
    job.item.refresh_from_db()
    return AppraisalJobOut(
        id=job.id,
        item_id=job.item_id,
        status=job.status,
        steps=job.steps or {},
        error_message=job.error_message,
        created_at=job.created_at,
        completed_at=job.completed_at,
        item=_item_to_out(job.item),
    )


@valuation_router.get("/jobs/{job_id}", response=AppraisalJobOut)
def get_appraisal_job(request, job_id: UUID):
    job = get_object_or_404(
        AppraisalJob.objects.select_related("item__container").prefetch_related("item__photos"),
        id=job_id,
        workspace=request.workspace,
    )
    return AppraisalJobOut(
        id=job.id,
        item_id=job.item_id,
        status=job.status,
        steps=job.steps or {},
        error_message=job.error_message,
        created_at=job.created_at,
        completed_at=job.completed_at,
        item=_item_to_out(job.item) if job.status == AppraisalJob.Status.COMPLETED else None,
    )


@valuation_router.get("/items/{item_id}/valuations", response=list[ValuationHistoryOut])
def list_item_valuations(request, item_id: UUID):
    item = get_object_or_404(CollectionItem, id=item_id, workspace=request.workspace)
    rows = ValuationHistory.objects.filter(item=item)[:10]
    return [
        ValuationHistoryOut(
            id=r.id,
            melt_value_unit=r.melt_value_unit,
            market_value_unit=r.market_value_unit,
            source=r.source,
            is_estimate=r.is_estimate,
            raw_payload=r.raw_payload or {},
            recorded_at=r.recorded_at,
        )
        for r in rows
    ]


@valuation_router.get("/items/{item_id}/cert-url")
def get_cert_verification_url(request, item_id: UUID):
    item = get_object_or_404(CollectionItem, id=item_id, workspace=request.workspace)
    url = build_cert_verification_url(item.grading_service, item.cert_number)
    return {"grading_service": item.grading_service, "cert_number": item.cert_number, "url": url}


class ValuationViewQuery(Schema):
    currency: str = "USD"
    valuation_mode: str = VALUATION_MODE_RETAIL


def _validated_view(params: ValuationViewQuery) -> tuple[str, str]:
    cur = (params.currency or "USD").strip().upper()
    if not is_supported_currency(cur):
        raise HttpError(400, f"Unsupported currency: {params.currency}")
    mode = (params.valuation_mode or VALUATION_MODE_RETAIL).strip().upper()
    if mode not in VALUATION_MODES:
        raise HttpError(400, "valuation_mode must be RETAIL or LIQUIDATION.")
    return cur, mode


@valuation_router.get("/items/{item_id}/value")
def get_item_value(request, item_id: UUID, params: Query[ValuationViewQuery]):
    """Item valuation in the requested display currency and RETAIL/LIQUIDATION mode."""
    cur, mode = _validated_view(params)
    item = get_object_or_404(CollectionItem, id=item_id, workspace=request.workspace)
    rate = get_fx_rate(cur)
    spreads = request.workspace.buyback_spreads or {}
    liq_unit = liquidation_value_unit(item, spreads)
    unit = liq_unit if mode == VALUATION_MODE_LIQUIDATION else item.market_value_unit

    def fx(amount: Decimal) -> Decimal:
        return quantize_money(Decimal(amount) * rate)

    return {
        "item_id": str(item.id),
        "currency": cur,
        "valuation_mode": mode,
        "fx_rate": str(rate),
        "quantity": item.quantity,
        "buyback_spread_pct": str(effective_spread_pct(item, spreads)),
        "melt_value_unit": str(fx(item.melt_value_unit)),
        "market_value_unit": str(fx(item.market_value_unit)),
        "liquidation_value_unit": str(fx(liq_unit)),
        "value_unit": str(fx(unit)),
        "total_value": str(fx(unit * item.quantity)),
        "total_melt_value": str(fx(item.total_melt_value)),
        "total_market_value": str(fx(item.total_market_value)),
        "total_liquidation_value": str(fx(liq_unit * item.quantity)),
    }


@analytics_router.get("/summary")
def portfolio_summary(request, params: Query[ValuationViewQuery]):
    cur, mode = _validated_view(params)
    return compute_portfolio_summary(request.workspace, currency=cur, valuation_mode=mode)
