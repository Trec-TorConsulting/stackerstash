"""Deal finder premium math, alerts, PII redaction, and quote acceptance."""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.utils import timezone

from apps.accounts.models import AccountSubscription, PlanTier
from apps.catalog.models import CollectionItem
from apps.liquidity.models import DealAlertRule, LiquidityQuoteRequest, VerifiedDealerListing
from apps.liquidity.services import anonymized_item_snapshot, compute_premium, evaluate_deal_alerts, ingest_offers

BASE = "/api/v1/liquidity"


def _h(token, ws=None):
    h = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if ws is not None:
        h["HTTP_X_WORKSPACE_ID"] = str(ws)
    return h


def _tier(user, tier):
    AccountSubscription.objects.update_or_create(
        user=user,
        defaults={
            "tier": tier,
            "source": AccountSubscription.Source.ADMIN_OVERRIDE,
            "status": AccountSubscription.Status.ACTIVE,
        },
    )


@pytest.fixture
def dealer(user_a):
    user, ws, token = user_a
    _tier(user, PlanTier.DEALER_PRO)
    return user, ws, token


def test_premium_math_ase():
    # ask $40, spot $30, 0.999 ozt → melt 29.97, premium total 10.03 → $/ozt 10.0400
    prem, pct = compute_premium(ask_price=Decimal("40"), spot_price=Decimal("30"), fine_ozt=Decimal("0.999"))
    assert prem == Decimal("10.0400")
    assert pct > Decimal("33") and pct < Decimal("34")


def test_deals_sorted_by_premium_and_alert_fires(api_client, dealer):
    _, ws, token = dealer
    ingest_offers(
        [
            {
                "dealer_name": "A",
                "canonical_sku": "BUFFALO_1OZ",
                "metal_type": "GOLD",
                "fine_ozt": "1",
                "ask_price_cash": "2655.00",
                "spot_price": "2600",
                "affiliate_url": "https://a.example/buff",
            },
            {
                "dealer_name": "B",
                "canonical_sku": "BUFFALO_1OZ",
                "metal_type": "GOLD",
                "fine_ozt": "1",
                "ask_price_cash": "2640.00",
                "spot_price": "2600",
                "affiliate_url": "https://b.example/buff",
            },
        ],
        fetched_at=timezone.now(),
    )
    DealAlertRule.objects.create(
        workspace=ws,
        user=ws.owner,
        canonical_sku="BUFFALO_1OZ",
        metric=DealAlertRule.Metric.PREMIUM_PCT,
        max_value=Decimal("2.5"),
    )
    fired = evaluate_deal_alerts()
    assert fired and fired[0]["dealer_name"] == "B"
    # B premium = 40/2600 = 1.5385% < 2.5%

    resp = api_client.get(f"{BASE}/deals?sku=BUFFALO_1OZ", **_h(token, ws.id))
    assert resp.status_code == 200
    dealers = [r["dealer_name"] for r in resp.json()]
    assert dealers[0] == "B" and dealers[1] == "A"


def test_quote_snapshot_strips_pii(api_client, dealer):
    _, ws, token = dealer
    item = CollectionItem.objects.create(
        workspace=ws,
        title="1908 $20 St Gaudens PCGS MS65",
        category="SLAB",
        grading_service="PCGS",
        cert_number="1234567",
        grade="MS65",
        metal_type="GOLD",
        fine_troy_oz=Decimal("0.9675"),
        market_value_unit=Decimal("12000.00"),
        notes="Home safe top shelf — DO NOT LEAK",
        purchase_price=Decimal("9000.00"),
    )
    snap = anonymized_item_snapshot(item)
    assert "notes" not in snap and "purchase_price" not in snap
    assert "container" not in snap and snap["cert_number"] == "1234567"
    assert "title" in snap and "photos" in snap

    created = api_client.post(
        f"{BASE}/quotes",
        data={"item_id": str(item.id), "quote_type": "BUYBACK"},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert created.status_code == 201, created.content
    body = created.json()
    assert "notes" not in body["item_snapshot"]
    assert body["item_snapshot"]["cert_number"] == "1234567"
    req_id = body["id"]

    partner = VerifiedDealerListing.objects.create(
        business_name="Metro Coin",
        city="Austin",
        state="TX",
        postal_code="78701",
        is_verified=True,
        accepts_quotes=True,
        specialties=["Bullion & 90% Silver"],
    )
    q1 = api_client.post(
        f"{BASE}/quotes/{req_id}/responses",
        data={"partner_name": "Metro Coin", "offered_amount": "11200.00", "partner_id": str(partner.id)},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert q1.status_code == 201
    resp_id = q1.json()["responses"][0]["id"]
    accepted = api_client.post(f"{BASE}/quotes/{req_id}/accept/{resp_id}", **_h(token, ws.id))
    assert accepted.status_code == 200 and accepted.json()["status"] == "ACCEPTED"


def test_dealer_directory_search(api_client, dealer):
    VerifiedDealerListing.objects.create(
        business_name="Hill Country Metals",
        city="Austin",
        state="TX",
        postal_code="78704",
        specialties=["Bullion & 90% Silver"],
        is_verified=True,
        latitude=Decimal("30.250000"),
        longitude=Decimal("-97.750000"),
    )
    resp = api_client.get(f"{BASE}/dealers?state=TX&specialty=Bullion")
    assert resp.status_code == 200 and len(resp.json()) == 1
    assert resp.json()[0]["is_verified"] is True
