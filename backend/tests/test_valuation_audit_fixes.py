from __future__ import annotations

from decimal import Decimal
import pytest

from apps.accounts.models import User, Workspace
from apps.catalog.fractional_metal import (
    normalize_fractional_metal_candidate,
    parse_fractional_metal_key,
)
from apps.catalog.models import CollectionItem
from apps.catalog.reference_data.value_drivers import detect_valuation_anomalies
from apps.valuation.local_pricing import build_canonical_pricing_keys
from apps.valuation.services import reconcile_item_valuation, refresh_item_melt_from_latest_spot


@pytest.mark.django_db
def test_non_bullion_never_receives_spot_melt():
    user = User.objects.create_user(email="audit1@example.com", password="x")
    ws = Workspace.objects.create(name="Audit WS 1", slug="audit-ws-1", owner=user)
    item = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.SLAB,
        title="1948-S 5 Cents Jefferson Nickel",
        year="1948",
        mint_mark="S",
        metal_type=CollectionItem.MetalType.NONE,
        grading_service=CollectionItem.GradingService.NGC,
        grade="MS 65",
        melt_value_unit=Decimal("0.00"),
        market_value_unit=Decimal("0.00"),
    )
    res = reconcile_item_valuation(item, results={})
    assert res["valuation_source"] != CollectionItem.ValuationSource.SPOT_MELT
    assert "SPOT_MELT" not in res["sources_payload"]

    refreshed = refresh_item_melt_from_latest_spot(item, {"SILVER": Decimal("42.00")})
    assert refreshed.valuation_source != CollectionItem.ValuationSource.SPOT_MELT


def test_fractional_and_gram_weight_normalization_preserves_explicit_weights():
    assert parse_fractional_metal_key("Dbd Cannabis Leaf 1.6g Silver Round") is None
    assert parse_fractional_metal_key("1 Oz .999 Copper Medical Marijuana Caduceus Round") is None
    assert parse_fractional_metal_key("1/500 OZT .9999 GOLD") == "1/500_OZ_T"

    cand = normalize_fractional_metal_candidate(
        {
            "title": "Dbd Cannabis Leaf 1.6g Silver Round",
            "category": "ROUND",
            "metal_type": "SILVER",
            "weight_value": 1.6,
            "weight_unit": "G",
        }
    )
    assert cand["weight_value"] == 1.6
    assert cand["weight_unit"] == "G"


@pytest.mark.django_db
def test_impossible_ms70_and_series_year_anomalies():
    anomalies = detect_valuation_anomalies(
        title="1991-O Barber Half Dollar",
        series="Barber Half Dollar",
        year="1991",
        grading_service="NONE",
        grade="",
        metal_type="SILVER",
    )
    assert anomalies["has_year_mismatch"] is True
    assert any("1892-1915" in w for w in anomalies["warnings"])

    user = User.objects.create_user(email="audit2@example.com", password="x")
    ws = Workspace.objects.create(name="Audit WS 2", slug="audit-ws-2", owner=user)
    quarter = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.SLAB,
        title="2000-P South Carolina Washington Quarter",
        year="2000",
        mint_mark="P",
        metal_type=CollectionItem.MetalType.NONE,
        grading_service=CollectionItem.GradingService.OTHER,
        grade="MS70",
    )
    res = reconcile_item_valuation(
        quarter,
        results={"ai": (Decimal("250.00"), {"low_usd": "225.00", "high_usd": "275.00"})},
    )
    assert res["market_value_unit"] <= Decimal("5.00")
    assert any("Implausible MS70" in d for d in res["valuation_drivers"])


def test_key_date_and_small_date_bypass_circulating_clad_shortcut():
    class DummyItem:
        category = "COIN"
        title = "1970-S Small Date Lincoln Memorial Cent"
        series = "Lincoln Memorial Cent"
        denomination = "1 Cent"
        notes = ""
        country = "United States"
        year = "1970"
        mint_mark = "S"
        metal_type = "COPPER"
        fine_troy_oz = Decimal("0.094989")
        weight_value = Decimal("3.11")
        weight_unit = "G"
        grading_service = "NONE"
        grade = ""
        estimated_grade = "AU50"
        is_key_date = True
        variety = "Small Date"
        attributes = {}

    keys = build_canonical_pricing_keys(DummyItem())
    assert keys["primary_key"] != "coin:us:circulating_clad:cent"
    assert "coin:us:circulating_clad:cent" not in keys["fallback_keys"]
