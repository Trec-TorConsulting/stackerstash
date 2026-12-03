"""Insurance packets, estate contacts, and step-up basis reports."""

from __future__ import annotations

import io
import zipfile
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.accounts.models import AccountSubscription, PlanTier
from apps.catalog.models import CollectionItem
from apps.reports.models import InsurancePolicyProfile
from apps.reports.services import build_insurance_packet_zip, build_step_up_basis_report, compute_compliance
from apps.valuation.models import SpotPriceSnapshot, VaultValuationSnapshot

BASE = "/api/v1/reports"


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
def unlimited(user_a):
    user, ws, token = user_a
    _tier(user, PlanTier.UNLIMITED)
    return user, ws, token


def test_insurance_profile_coverage_gap(api_client, unlimited):
    _, ws, token = unlimited
    CollectionItem.objects.create(
        workspace=ws,
        title="High value ASE",
        category=CollectionItem.Category.COIN,
        market_value_unit=Decimal("6000.00"),
        quantity=1,
        purchase_date=timezone.now().date(),
    )
    r = api_client.get(f"{BASE}/insurance-profile", **_h(token, ws.id))
    assert r.status_code == 200
    body = r.json()
    assert body["carrier_preset"] == InsurancePolicyProfile.CarrierPreset.COLLECT_INSURE
    assert Decimal(body["itemization_threshold"]) == Decimal("5000.00")
    assert len(body["scheduled_items"]) == 1
    assert Decimal(body["coverage_gap"]) >= 0

    r2 = api_client.put(
        f"{BASE}/insurance-profile",
        data={"carrier_preset": "CHUBB", "apply_carrier_defaults": True, "policy_limit": "5000.00"},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert r2.status_code == 200
    assert r2.json()["carrier_preset"] == "CHUBB"
    assert Decimal(r2.json()["itemization_threshold"]) == Decimal("10000.00")


def test_estate_contacts_roundtrip(api_client, unlimited):
    _, ws, token = unlimited
    r = api_client.put(
        f"{BASE}/estate-contacts",
        data={"spouse_name": "Alex", "trusted_lcs_name": "Main Street Coins", "bullion_floor_pct_of_spot": "92.5"},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert r.status_code == 200
    assert r.json()["spouse_name"] == "Alex"
    g = api_client.get(f"{BASE}/estate-contacts", **_h(token, ws.id))
    assert g.json()["trusted_lcs_name"] == "Main Street Coins"


def test_insurance_packet_zip_and_tier_gate(api_client, unlimited, user_b):
    _, ws, token = unlimited
    CollectionItem.objects.create(
        workspace=ws,
        title="Maple",
        category=CollectionItem.Category.COIN,
        collectibility_tier=CollectionItem.CollectibilityTier.BULLION,
        market_value_unit=Decimal("80.00"),
        quantity=1,
    )
    blob = build_insurance_packet_zip(ws)
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        names = zf.namelist()
        assert "00_Schedule_Summary.pdf" in names
        assert "Spouse_Executor_Liquidation_Guide.pdf" in names
        assert zf.read("00_Schedule_Summary.pdf")[:4] == b"%PDF"

    r = api_client.post(f"{BASE}/insurance-packet", **_h(token, ws.id))
    assert r.status_code == 200
    assert r["Content-Type"] == "application/zip"

    free_user, free_ws, free_token = user_b
    _tier(free_user, PlanTier.FREE)
    r_free = api_client.post(f"{BASE}/insurance-packet", **_h(free_token, free_ws.id))
    assert r_free.status_code == 402


def test_step_up_basis_pdf_csv(api_client, unlimited):
    _, ws, token = unlimited
    valuation_date = date.today() - timedelta(days=1)
    VaultValuationSnapshot.objects.create(
        workspace=ws,
        snapshot_date=valuation_date,
        total_market_value=Decimal("1000.00"),
    )
    SpotPriceSnapshot.objects.create(
        metal_type="SILVER",
        price_usd_per_troy_oz=Decimal("30.00"),
    )
    CollectionItem.objects.create(
        workspace=ws,
        title="ASE",
        category=CollectionItem.Category.COIN,
        metal_type=CollectionItem.MetalType.SILVER,
        fine_troy_oz=Decimal("1.0000"),
        market_value_unit=Decimal("40.00"),
        purchase_price=Decimal("25.00"),
        quantity=1,
        collectibility_tier=CollectionItem.CollectibilityTier.BULLION,
    )
    pdf, csv_bytes = build_step_up_basis_report(ws, valuation_date)
    assert pdf[:4] == b"%PDF"
    assert b"title,cert_number" in csv_bytes or b"ASE" in csv_bytes

    r = api_client.post(
        f"{BASE}/step-up-basis",
        data={"valuation_date": valuation_date.isoformat()},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert r.status_code == 200
    with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
        assert "step_up_basis.pdf" in zf.namelist()
        assert "step_up_basis.csv" in zf.namelist()


def test_compute_compliance_scheduling_flags(unlimited):
    _, ws, _ = unlimited
    CollectionItem.objects.create(
        workspace=ws,
        title="Recent buy",
        category=CollectionItem.Category.COIN,
        market_value_unit=Decimal("8000"),
        quantity=1,
        purchase_date=timezone.now().date(),
    )
    data = compute_compliance(ws)
    assert data["acquisition_flags"]
    assert data["scheduled_items"]
