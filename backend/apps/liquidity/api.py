"""Liquidity network APIs: deals, deal alerts, verified dealers, 3-quote flow."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.shortcuts import get_object_or_404
from django.utils import timezone
from ninja import Query, Router, Schema
from ninja.errors import HttpError

from apps.accounts.auth import WorkspaceAuth, require_editor, require_owner
from apps.accounts.models import PlanTier, require_tier
from apps.catalog.models import CollectionItem

from .models import (
    CANONICAL_SKUS,
    DealAlertRule,
    DealerPriceOffer,
    LiquidityQuoteRequest,
    LiquidityQuoteResponse,
    VerifiedDealerListing,
)
from .services import (
    anonymized_item_snapshot,
    evaluate_deal_alerts,
    ingest_offers,
    list_fresh_deals,
    search_dealers,
)

liquidity_router = Router(tags=["Liquidity"], auth=WorkspaceAuth())


class DealOut(Schema):
    id: UUID
    dealer_name: str
    canonical_sku: str
    metal_type: str
    fine_ozt: Decimal
    ask_price_cash: Decimal
    ask_price_card: Decimal | None
    spot_price: Decimal
    premium_per_ozt: Decimal
    premium_pct: Decimal
    in_stock: bool
    affiliate_url: str
    fetched_at: datetime


class DealQuery(Schema):
    sku: str | None = None
    limit: int = 50


class SkuOut(Schema):
    code: str
    label: str


class AlertIn(Schema):
    canonical_sku: str
    metric: str = DealAlertRule.Metric.PREMIUM_PCT
    max_value: Decimal


class AlertOut(Schema):
    id: UUID
    canonical_sku: str
    metric: str
    max_value: Decimal
    is_active: bool
    last_triggered_at: datetime | None


class DealerQuery(Schema):
    postal_code: str = ""
    state: str = ""
    specialty: str = ""
    near_lat: float | None = None
    near_lon: float | None = None
    limit: int = 50


class DealerOut(Schema):
    id: str
    business_name: str
    city: str
    state: str
    postal_code: str
    specialties: list[str]
    hours: str
    buyback_spread_note: str
    is_verified: bool
    accepts_quotes: bool
    distance_miles: float | None


class ClaimDealerIn(Schema):
    business_name: str
    city: str
    state: str
    postal_code: str
    specialties: list[str] | None = None
    hours: str = ""
    buyback_spread_note: str = ""
    accepts_quotes: bool = True


class QuoteRequestIn(Schema):
    item_id: UUID
    quote_type: str = LiquidityQuoteRequest.QuoteType.BUYBACK
    notes: str = ""


class QuoteRequestOut(Schema):
    id: UUID
    quote_type: str
    status: str
    item_snapshot: dict[str, Any]
    created_at: datetime
    expires_at: datetime | None
    responses: list[dict[str, Any]] = []


class QuoteResponseIn(Schema):
    partner_name: str
    offered_amount: Decimal
    fee_terms: str = ""
    partner_id: UUID | None = None


class IngestIn(Schema):
    offers: list[dict[str, Any]]


def _deal_out(o: DealerPriceOffer) -> DealOut:
    return DealOut(
        id=o.id,
        dealer_name=o.dealer_name,
        canonical_sku=o.canonical_sku,
        metal_type=o.metal_type,
        fine_ozt=o.fine_ozt,
        ask_price_cash=o.ask_price_cash,
        ask_price_card=o.ask_price_card,
        spot_price=o.spot_price,
        premium_per_ozt=o.premium_per_ozt,
        premium_pct=o.premium_pct,
        in_stock=o.in_stock,
        affiliate_url=o.affiliate_url,
        fetched_at=o.fetched_at,
    )


@liquidity_router.get("/skus", response=list[SkuOut], auth=None)
def list_skus(request):
    return [SkuOut(code=c, label=label) for c, label in CANONICAL_SKUS]


@liquidity_router.get("/deals", response=list[DealOut])
def get_deals(request, params: Query[DealQuery]):
    require_editor(request)
    return [_deal_out(o) for o in list_fresh_deals(sku=params.sku, limit=params.limit)]


@liquidity_router.post("/deals/ingest", response=list[DealOut])
def ingest_deals(request, payload: IngestIn):
    """Admin/ops feed ingest (workspace owner + DEALER_PRO for partner feeds)."""
    require_owner(request)
    require_tier(request.workspace.owner, PlanTier.DEALER_PRO, feature="Deal feed ingest")
    if not payload.offers:
        raise HttpError(400, "offers required.")
    created = ingest_offers(payload.offers)
    evaluate_deal_alerts()
    return [_deal_out(o) for o in created]


@liquidity_router.get("/deal-alerts", response=list[AlertOut])
def list_alerts(request):
    require_editor(request)
    return [
        AlertOut(
            id=a.id,
            canonical_sku=a.canonical_sku,
            metric=a.metric,
            max_value=a.max_value,
            is_active=a.is_active,
            last_triggered_at=a.last_triggered_at,
        )
        for a in DealAlertRule.objects.filter(workspace=request.workspace, user=request.user)
    ]


@liquidity_router.post("/deal-alerts", response={201: AlertOut})
def create_alert(request, payload: AlertIn):
    require_editor(request)
    if payload.canonical_sku not in {c for c, _ in CANONICAL_SKUS}:
        raise HttpError(400, "Unknown canonical_sku.")
    if payload.metric not in DealAlertRule.Metric.values:
        raise HttpError(400, "metric must be PREMIUM_USD or PREMIUM_PCT.")
    alert = DealAlertRule.objects.create(
        workspace=request.workspace,
        user=request.user,
        canonical_sku=payload.canonical_sku,
        metric=payload.metric,
        max_value=payload.max_value,
    )
    return 201, AlertOut(
        id=alert.id,
        canonical_sku=alert.canonical_sku,
        metric=alert.metric,
        max_value=alert.max_value,
        is_active=alert.is_active,
        last_triggered_at=alert.last_triggered_at,
    )


@liquidity_router.get("/dealers", response=list[DealerOut], auth=None)
def get_dealers(request, params: Query[DealerQuery]):
    rows = search_dealers(
        postal_code=params.postal_code,
        state=params.state,
        specialty=params.specialty,
        near_lat=params.near_lat,
        near_lon=params.near_lon,
        limit=params.limit,
    )
    return [DealerOut(**r) for r in rows]


@liquidity_router.post("/dealers/claim", response={201: DealerOut})
def claim_dealer(request, payload: ClaimDealerIn):
    require_owner(request)
    require_tier(request.workspace.owner, PlanTier.DEALER_PRO, feature="Verified LCS claim")
    listing = VerifiedDealerListing.objects.create(
        workspace=request.workspace,
        business_name=payload.business_name[:160],
        city=payload.city[:80],
        state=payload.state[:2].upper(),
        postal_code=payload.postal_code[:16],
        specialties=list(payload.specialties or []),
        hours=payload.hours[:200],
        buyback_spread_note=payload.buyback_spread_note[:200],
        is_verified=True,
        accepts_quotes=payload.accepts_quotes,
        claimed_by=request.user,
    )
    return 201, DealerOut(
        id=str(listing.id),
        business_name=listing.business_name,
        city=listing.city,
        state=listing.state,
        postal_code=listing.postal_code,
        specialties=list(listing.specialties or []),
        hours=listing.hours,
        buyback_spread_note=listing.buyback_spread_note,
        is_verified=listing.is_verified,
        accepts_quotes=listing.accepts_quotes,
        distance_miles=None,
    )


def _quote_out(req: LiquidityQuoteRequest) -> QuoteRequestOut:
    responses = [
        {
            "id": str(r.id),
            "partner_name": r.partner_name,
            "offered_amount": format(r.offered_amount, "f"),
            "fee_terms": r.fee_terms,
            "is_accepted": r.is_accepted,
            "created_at": r.created_at.isoformat(),
        }
        for r in req.responses.all()
    ]
    return QuoteRequestOut(
        id=req.id,
        quote_type=req.quote_type,
        status=req.status,
        item_snapshot=req.item_snapshot or {},
        created_at=req.created_at,
        expires_at=req.expires_at,
        responses=responses,
    )


@liquidity_router.post("/quotes", response={201: QuoteRequestOut})
def create_quote_request(request, payload: QuoteRequestIn):
    require_editor(request)
    if payload.quote_type not in LiquidityQuoteRequest.QuoteType.values:
        raise HttpError(400, "quote_type must be BUYBACK or CONSIGNMENT.")
    item = get_object_or_404(CollectionItem, id=payload.item_id, workspace=request.workspace)
    snap = anonymized_item_snapshot(item)
    # Hard assert no PII/location leakage
    forbidden = {"address", "phone", "email", "container", "location", "purchase_price", "notes"}
    leaked = forbidden.intersection(snap.keys())
    if leaked:
        raise HttpError(500, f"PII leak in snapshot: {', '.join(sorted(leaked))}")
    req = LiquidityQuoteRequest.objects.create(
        workspace=request.workspace,
        created_by=request.user,
        item=item,
        quote_type=payload.quote_type,
        item_snapshot=snap,
        notes=(payload.notes or "")[:300],
        expires_at=timezone.now() + timedelta(days=7),
    )
    return 201, _quote_out(req)


@liquidity_router.get("/quotes", response=list[QuoteRequestOut])
def list_quotes(request):
    require_editor(request)
    qs = LiquidityQuoteRequest.objects.filter(workspace=request.workspace).prefetch_related("responses")[:50]
    return [_quote_out(q) for q in qs]


@liquidity_router.post("/quotes/{request_id}/responses", response={201: QuoteRequestOut})
def submit_quote_response(request, request_id: UUID, payload: QuoteResponseIn):
    """Partner quote submission (authenticated dealer workspace)."""
    require_editor(request)
    require_tier(request.workspace.owner, PlanTier.DEALER_PRO, feature="Partner quotes")
    req = get_object_or_404(LiquidityQuoteRequest, id=request_id)
    if req.responses.count() >= 3:
        raise HttpError(400, "This request already has 3 quotes.")
    partner = None
    if payload.partner_id:
        partner = VerifiedDealerListing.objects.filter(id=payload.partner_id).first()
    LiquidityQuoteResponse.objects.create(
        request=req,
        partner=partner,
        partner_name=(payload.partner_name or (partner.business_name if partner else "Partner"))[:160],
        offered_amount=payload.offered_amount,
        fee_terms=(payload.fee_terms or "")[:300],
        expires_at=timezone.now() + timedelta(days=3),
    )
    req.status = LiquidityQuoteRequest.Status.QUOTED
    req.save(update_fields=["status"])
    return 201, _quote_out(LiquidityQuoteRequest.objects.prefetch_related("responses").get(pk=req.pk))


@liquidity_router.post("/quotes/{request_id}/accept/{response_id}", response=QuoteRequestOut)
def accept_quote(request, request_id: UUID, response_id: UUID):
    require_editor(request)
    req = get_object_or_404(LiquidityQuoteRequest, id=request_id, workspace=request.workspace)
    resp = get_object_or_404(LiquidityQuoteResponse, id=response_id, request=req)
    LiquidityQuoteResponse.objects.filter(request=req).update(is_accepted=False)
    resp.is_accepted = True
    resp.save(update_fields=["is_accepted"])
    req.status = LiquidityQuoteRequest.Status.ACCEPTED
    req.save(update_fields=["status"])
    return _quote_out(LiquidityQuoteRequest.objects.prefetch_related("responses").get(pk=req.pk))
