"""Unit tests for canonical local pricing keys, grade buckets, spot evaluation, and lookup."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from django.core.cache import cache

from apps.catalog.models import CollectionItem
from apps.valuation.local_pricing import (
    build_canonical_pricing_keys,
    bump_local_pricing_cache_version,
    evaluate_entry_usd,
    get_local_pricing_cache_version,
    is_official_goldback,
    lookup_local_price,
    normalize_grade_bucket,
)
from apps.valuation.models import LocalPriceEntry, SpotPriceSnapshot


def _make_item(**kwargs) -> CollectionItem:
    defaults = {
        "title": "1880 Morgan Silver Dollar",
        "category": CollectionItem.Category.COIN,
        "year": "1880",
        "mint_mark": "",
        "series": "Morgan Dollar",
        "metal_type": CollectionItem.MetalType.SILVER,
        "weight_value": Decimal("26.730000"),
        "weight_unit": CollectionItem.WeightUnit.G,
        "purity": Decimal("0.900000"),
        "fine_troy_oz": Decimal("0.773451"),
        "melt_value_unit": Decimal("32.92"),
        "grading_service": CollectionItem.GradingService.NONE,
        "grade": "",
        "estimated_grade": "VF30",
    }
    defaults.update(kwargs)
    return CollectionItem(**defaults)


def test_grade_bucket_normalization_coins_and_cards():
    assert normalize_grade_bucket("AG3") == "AG_G"
    assert normalize_grade_bucket("VG10") == "VG_F"
    assert normalize_grade_bucket("VF30") == "VF"
    assert normalize_grade_bucket("XF45") == "XF"
    assert normalize_grade_bucket("AU55") == "AU"
    assert normalize_grade_bucket("MS62") == "MS60_62"
    assert normalize_grade_bucket("MS-64") == "MS63_64"
    assert normalize_grade_bucket("MS65") == "MS65_66"
    assert normalize_grade_bucket("MS68") == "MS67_68"
    assert normalize_grade_bucket("MS69") == "MS69"
    assert normalize_grade_bucket("PF67") == "PR_PF"
    assert normalize_grade_bucket("PF 70") == "MS70"
    assert normalize_grade_bucket("GENUINE") == "GENUINE"

    assert normalize_grade_bucket("PSA 10", is_card=True) == "GRADE_10"
    assert normalize_grade_bucket("9.5", is_card=True) == "GRADE_9_5"
    assert normalize_grade_bucket("8", is_card=True) == "GRADE_8"
    assert normalize_grade_bucket("", is_card=True, raw_condition="LP") == "RAW_LP"
    assert normalize_grade_bucket("", is_card=True) == "RAW_NM"


def test_canonical_pricing_key_determinism_across_categories():
    # Identical St. Helena slabs differing only in cert/category/title casing
    s1 = _make_item(
        title="2020 St. Helena 10 Pence Spade Guinea Shield Coin",
        category=CollectionItem.Category.SLAB,
        year="2020",
        metal_type="NONE",
        fine_troy_oz=Decimal("0"),
        melt_value_unit=Decimal("0"),
        grading_service=CollectionItem.GradingService.NGC,
        grade="MS68",
        cert_number="8875821-347",
    )
    s2 = _make_item(
        title="St. Helena 10p Spade Guinea Shield",
        category=CollectionItem.Category.COIN,
        year="2020",
        metal_type="NONE",
        fine_troy_oz=Decimal("0"),
        melt_value_unit=Decimal("0"),
        grading_service=CollectionItem.GradingService.NGC,
        grade="MS-68",
        cert_number="8875822-356",
    )
    k1 = build_canonical_pricing_keys(s1)
    k2 = build_canonical_pricing_keys(s2)
    assert k1["primary_key"] == k2["primary_key"] == "coin:sh:spade_guinea_10p:2020:none"
    assert k1["grade_bucket"] == k2["grade_bucket"] == "MS67_68"
    assert k1["grading_tier"] == k2["grading_tier"] == "TIER_1"

    # Official Goldback vs Liberia 1/1000 oz novelty
    assert is_official_goldback("2028 Utah Goldback 1/4 Gold Note") is True
    assert is_official_goldback("2026 Republic Of Liberia 1/1000 Oz Gold Dia De Los Muertos Goldback") is False

    gb = _make_item(
        title="2028 Utah Goldback 1/4 Gold Note",
        category=CollectionItem.Category.PAPER,
        denomination="1/4 Goldback",
        metal_type=CollectionItem.MetalType.GOLD,
        fine_troy_oz=Decimal("0.000250"),
    )
    assert build_canonical_pricing_keys(gb)["primary_key"] == "goldback:0.25"

    liberia = _make_item(
        title="2026 Republic Of Liberia 1/1000 Oz Gold Dia De Los Muertos Goldback",
        category=CollectionItem.Category.PAPER,
        metal_type=CollectionItem.MetalType.GOLD,
        fine_troy_oz=Decimal("0.001000"),
    )
    assert build_canonical_pricing_keys(liberia)["primary_key"] == "bullion:au:micro_novelty:1_1000ozt"


@pytest.mark.django_db
def test_spot_multiplier_and_precedence_and_interpolation():
    today = date(2026, 12, 18)
    cache.clear()
    # Curated lower-priority Goldback curve vs live-synced StakTrakr higher-priority entry
    curated = LocalPriceEntry.objects.create(
        asset_class=LocalPriceEntry.AssetClass.GOLDBACK,
        canonical_key="goldback:1",
        grading_tier="RAW",
        grade_bucket="ANY",
        source_name="CURATED_CURVE",
        source_priority=80,
        pricing_basis=LocalPriceEntry.PricingBasis.SPOT_MULTIPLIER,
        metal_type="GOLD",
        fine_troy_oz=Decimal("0.001000"),
        spot_multiplier=Decimal("2.0200"),
        raw_meta={"low_mult": "1.95", "high_mult": "2.10"},
        as_of_date=today,
    )
    low, mid, high = evaluate_entry_usd(
        curated,
        spot_map={"GOLD": Decimal("3648.00")},
        item_fine_ozt=Decimal("0.001000"),
        item_melt_usd=Decimal("3.65"),
    )
    assert Decimal("3.65") <= low <= mid <= high
    assert mid == Decimal("7.37")

    # Live-synced priority 20 supersedes priority 80
    LocalPriceEntry.objects.create(
        asset_class=LocalPriceEntry.AssetClass.GOLDBACK,
        canonical_key="goldback:1",
        grading_tier="RAW",
        grade_bucket="ANY",
        source_name="STAKTRAKR_V2",
        source_priority=20,
        pricing_basis=LocalPriceEntry.PricingBasis.FIXED_USD,
        metal_type="GOLD",
        fine_troy_oz=Decimal("0.001000"),
        low_usd=Decimal("7.40"),
        mid_usd=Decimal("7.65"),
        high_usd=Decimal("7.90"),
        as_of_date=today,
    )
    gb_item = _make_item(
        title="2025 Arizona 1 Goldback",
        category=CollectionItem.Category.PAPER,
        denomination="1 Goldback",
        metal_type=CollectionItem.MetalType.GOLD,
        fine_troy_oz=Decimal("0.001000"),
        melt_value_unit=Decimal("3.65"),
    )
    res = lookup_local_price(gb_item, spot_map={"GOLD": Decimal("3648.00")})
    assert res is not None
    assert res["entry_source"] == "STAKTRAKR_V2"
    assert res["market_value"] == Decimal("7.65")

    # Adjacent grade interpolation (XF between VF and AU)
    LocalPriceEntry.objects.create(
        asset_class=LocalPriceEntry.AssetClass.COIN,
        canonical_key="coin:us:morgan_dollar:common",
        grading_tier="RAW",
        grade_bucket="VF",
        source_name="CURATED_BASELINE",
        source_priority=80,
        pricing_basis=LocalPriceEntry.PricingBasis.FIXED_USD,
        metal_type="SILVER",
        fine_troy_oz=Decimal("0.773451"),
        low_usd=Decimal("34.00"),
        mid_usd=Decimal("36.00"),
        high_usd=Decimal("40.00"),
        as_of_date=today,
    )
    LocalPriceEntry.objects.create(
        asset_class=LocalPriceEntry.AssetClass.COIN,
        canonical_key="coin:us:morgan_dollar:common",
        grading_tier="RAW",
        grade_bucket="AU",
        source_name="CURATED_BASELINE",
        source_priority=80,
        pricing_basis=LocalPriceEntry.PricingBasis.FIXED_USD,
        metal_type="SILVER",
        fine_troy_oz=Decimal("0.773451"),
        low_usd=Decimal("38.00"),
        mid_usd=Decimal("44.00"),
        high_usd=Decimal("52.00"),
        as_of_date=today,
    )
    xf_morgan = _make_item(
        title="1889 Morgan Silver Dollar",
        year="1889",
        estimated_grade="XF45",
        melt_value_unit=Decimal("32.92"),
    )
    interp = lookup_local_price(xf_morgan, spot_map={"SILVER": Decimal("42.56")})
    assert interp is not None
    assert interp["interpolated"] is True
    assert interp["market_value"] == Decimal("40.00")

    # Cache version bump invalidation
    v_before = get_local_pricing_cache_version()
    v_after = bump_local_pricing_cache_version()
    assert v_after > v_before


@pytest.mark.django_db
def test_reference_pricing_api_lookup_and_status(api_client, user_a):
    _, ws, token_a = user_a
    from apps.valuation.pricing_sync import run_daily_local_pricing_sync
    from apps.valuation.tasks import sync_daily_local_pricing_task

    cache.clear()
    run_daily_local_pricing_sync(offline=True)
    SpotPriceSnapshot.objects.create(metal_type="GOLD", price_usd_per_troy_oz=Decimal("3648.00"))

    # Unauthenticated request rejected
    unauth = api_client.get("/api/v1/catalog/reference/pricing/status")
    assert unauth.status_code == 401

    # Authenticated lookup & status
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token_a}", "HTTP_X_WORKSPACE_ID": str(ws.id)}
    status_resp = api_client.get("/api/v1/catalog/reference/pricing/status", **headers)
    assert status_resp.status_code == 200
    status_data = status_resp.json()
    assert status_data["total_active_entries"] >= 50
    assert len(status_data["recent_logs"]) >= 1

    lookup_resp = api_client.get(
        "/api/v1/catalog/reference/pricing/lookup?q=Valcambi+0.5g+Gold+Bar&asset_class=BAR&metal_type=GOLD&fine_troy_oz=0.016075",
        **headers,
    )
    assert lookup_resp.status_code == 200
    ldata = lookup_resp.json()
    assert ldata["matched"] is True
    assert Decimal(ldata["mid_usd"]) > Decimal("58.00")

    # Celery task executes cleanly
    task_res = sync_daily_local_pricing_task(offline=True)
    assert task_res["total_upserted"] >= 50

