"""Premium math, feed ingestion, deal-alert evaluation, and PII-redacted quote snapshots."""

from __future__ import annotations

import math
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.utils import timezone

from apps.catalog.models import CollectionItem

from .models import (
    DealAlertRule,
    DealerPriceOffer,
    LiquidityQuoteRequest,
    VerifiedDealerListing,
)

CENT = Decimal("0.01")
OZT4 = Decimal("0.0001")
OFFER_MAX_AGE = timedelta(hours=2)


def money(value: Decimal | str | float | int) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def compute_premium(
    *, ask_price: Decimal, spot_price: Decimal, fine_ozt: Decimal
) -> tuple[Decimal, Decimal]:
    """Return (premium_per_ozt, premium_pct) over spot melt."""
    ask = money(ask_price)
    spot = Decimal(str(spot_price))
    ozt = Decimal(str(fine_ozt))
    if ozt <= 0 or spot <= 0:
        raise ValueError("fine_ozt and spot_price must be positive.")
    melt = (spot * ozt).quantize(CENT, rounding=ROUND_HALF_UP)
    premium_total = ask - melt
    premium_per_ozt = (premium_total / ozt).quantize(OZT4, rounding=ROUND_HALF_UP)
    premium_pct = ((premium_total / melt) * Decimal("100")).quantize(OZT4, rounding=ROUND_HALF_UP)
    return premium_per_ozt, premium_pct


def ingest_offers(raw_offers: list[dict[str, Any]], *, fetched_at=None) -> list[DealerPriceOffer]:
    """Normalize dealer feed rows into DealerPriceOffer records."""
    ts = fetched_at or timezone.now()
    created: list[DealerPriceOffer] = []
    for row in raw_offers:
        fine = Decimal(str(row["fine_ozt"]))
        spot = Decimal(str(row["spot_price"]))
        ask = money(row["ask_price_cash"])
        prem, pct = compute_premium(ask_price=ask, spot_price=spot, fine_ozt=fine)
        card = row.get("ask_price_card")
        offer = DealerPriceOffer.objects.create(
            dealer_name=str(row["dealer_name"])[:120],
            canonical_sku=str(row["canonical_sku"])[:32],
            metal_type=str(row.get("metal_type") or "SILVER")[:16],
            fine_ozt=fine,
            ask_price_cash=ask,
            ask_price_card=money(card) if card is not None else None,
            spot_price=spot,
            premium_per_ozt=prem,
            premium_pct=pct,
            in_stock=bool(row.get("in_stock", True)),
            affiliate_url=str(row.get("affiliate_url") or "")[:500],
            fetched_at=ts,
        )
        created.append(offer)
    return created


def list_fresh_deals(*, sku: str | None = None, limit: int = 50) -> list[DealerPriceOffer]:
    cutoff = timezone.now() - OFFER_MAX_AGE
    qs = DealerPriceOffer.objects.filter(in_stock=True, fetched_at__gte=cutoff)
    if sku:
        qs = qs.filter(canonical_sku=sku)
    return list(qs.order_by("premium_per_ozt", "ask_price_cash")[: max(1, min(limit, 200))])


def evaluate_deal_alerts() -> list[dict[str, Any]]:
    """Trigger rules when the best fresh offer is at or below the user's max premium."""
    fired: list[dict[str, Any]] = []
    cutoff = timezone.now() - OFFER_MAX_AGE
    for rule in DealAlertRule.objects.filter(is_active=True).select_related("user", "workspace"):
        best = (
            DealerPriceOffer.objects.filter(
                canonical_sku=rule.canonical_sku, in_stock=True, fetched_at__gte=cutoff
            )
            .order_by("premium_per_ozt")
            .first()
        )
        if best is None:
            continue
        value = best.premium_pct if rule.metric == DealAlertRule.Metric.PREMIUM_PCT else best.premium_per_ozt
        if value <= rule.max_value:
            rule.last_triggered_at = timezone.now()
            rule.save(update_fields=["last_triggered_at"])
            fired.append(
                {
                    "rule_id": str(rule.id),
                    "user_id": str(rule.user_id),
                    "offer_id": str(best.id),
                    "canonical_sku": rule.canonical_sku,
                    "premium_pct": format(best.premium_pct, "f"),
                    "premium_per_ozt": format(best.premium_per_ozt, "f"),
                    "dealer_name": best.dealer_name,
                    "affiliate_url": best.affiliate_url,
                }
            )
    return fired


PII_KEYS = {
    "notes", "purchase_price", "container_id", "container", "location", "address",
    "phone", "email", "owner", "safe", "shelf", "bin",
}


def anonymized_item_snapshot(item: CollectionItem) -> dict[str, Any]:
    """Copy only listing-safe fields; strip owner PII and physical location."""
    photos = []
    for p in item.photos.all()[:4]:
        photos.append({"id": str(p.id), "label": p.label, "is_primary": p.is_primary})
    snap = {
        "item_id": str(item.id),
        "title": item.title,
        "category": item.category,
        "taxonomy_path": getattr(item, "taxonomy_path", "") or "",
        "grading_service": item.grading_service or "",
        "grade": item.grade or "",
        "cert_number": item.cert_number or "",
        "metal_type": item.metal_type or "",
        "fine_troy_oz": format(item.fine_troy_oz, "f") if item.fine_troy_oz else "",
        "weight_ozt": format(item.fine_troy_oz, "f") if item.fine_troy_oz else "",
        "year": item.year or "",
        "mint_mark": item.mint_mark or "",
        "quantity": item.quantity,
        "market_value_unit": format(item.market_value_unit or Decimal("0"), "f"),
        "photos": photos,
    }
    # Defense-in-depth: ensure no accidental PII keys leaked via attributes
    for key in list(snap.keys()):
        if key.lower() in PII_KEYS:
            snap.pop(key, None)
    return snap


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 3958.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def search_dealers(
    *,
    postal_code: str = "",
    state: str = "",
    specialty: str = "",
    near_lat: float | None = None,
    near_lon: float | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    qs = VerifiedDealerListing.objects.filter(is_verified=True)
    if postal_code:
        qs = qs.filter(postal_code__startswith=postal_code[:5])
    if state:
        qs = qs.filter(state__iexact=state[:2])
    if specialty:
        # JSON list contains specialty string
        qs = qs.filter(specialties__icontains=specialty)
    rows = list(qs[:200])
    out: list[dict[str, Any]] = []
    for d in rows:
        distance = None
        if near_lat is not None and near_lon is not None and d.latitude is not None and d.longitude is not None:
            distance = round(haversine_miles(near_lat, near_lon, float(d.latitude), float(d.longitude)), 1)
        out.append(
            {
                "id": str(d.id),
                "business_name": d.business_name,
                "city": d.city,
                "state": d.state,
                "postal_code": d.postal_code,
                "specialties": list(d.specialties or []),
                "hours": d.hours,
                "buyback_spread_note": d.buyback_spread_note,
                "is_verified": d.is_verified,
                "accepts_quotes": d.accepts_quotes,
                "distance_miles": distance,
            }
        )
    if near_lat is not None:
        out.sort(key=lambda r: (r["distance_miles"] is None, r["distance_miles"] or 1e9))
    return out[: max(1, min(limit, 100))]
