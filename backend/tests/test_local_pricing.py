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


@pytest.mark.django_db
def test_us_denom_fallbacks_and_common_baseline_buckets():
    from apps.valuation.pricing_sync import run_daily_local_pricing_sync

    cache.clear()
    run_daily_local_pricing_sync(offline=True)

    # 1. Generic post-1964 clad US coins without series name in title
    penny_2025 = _make_item(
        title="2025 Penny",
        category=CollectionItem.Category.SLAB,
        year="2025",
        denomination="1 cent",
        series="Final Circulation Cents",
        metal_type="NONE",
        fine_troy_oz=Decimal("0"),
        melt_value_unit=Decimal("0"),
        grading_service=CollectionItem.GradingService.NGC,
        grade="BRILLIANT UNCIRCULATED",
    )
    assert build_canonical_pricing_keys(penny_2025)["primary_key"] == "coin:us:circulating_clad:cent"
    assert lookup_local_price(penny_2025) is not None

    q_2006 = _make_item(
        title="2006 25 Cents (PCGS MS67)",
        category=CollectionItem.Category.SLAB,
        year="2006",
        denomination="25 Cents",
        series="",
        metal_type="NONE",
        fine_troy_oz=Decimal("0"),
        melt_value_unit=Decimal("0"),
        grading_service=CollectionItem.GradingService.PCGS,
        grade="MS67",
    )
    assert build_canonical_pricing_keys(q_2006)["primary_key"] == "coin:us:circulating_clad:quarter"
    assert lookup_local_price(q_2006) is not None

    half_2026 = _make_item(
        title="2026 Semiquincentennial Half Dollar",
        category=CollectionItem.Category.SLAB,
        year="2026",
        denomination="50 Cents",
        series="",
        notes="encapsulated in case",
        metal_type="NONE",
        fine_troy_oz=Decimal("0"),
        melt_value_unit=Decimal("0"),
        grading_service=CollectionItem.GradingService.PCGS,
        grade="MS65",
    )
    assert build_canonical_pricing_keys(half_2026)["primary_key"] == "coin:us:circulating_clad:half_dollar"
    assert lookup_local_price(half_2026) is not None

    # 2. Pre-1965 silver quarter & half without 'Washington'/'Walking Liberty' in title
    q_1948 = _make_item(
        title="1948 25 Cents",
        category=CollectionItem.Category.COIN,
        year="1948",
        denomination="25 Cents",
        series="",
        metal_type="NONE",
        fine_troy_oz=Decimal("0"),
        melt_value_unit=Decimal("0"),
        grading_service=CollectionItem.GradingService.PCGS,
        grade="MS65",
    )
    assert build_canonical_pricing_keys(q_1948)["primary_key"] == "coin:us:washington_silver_quarter:1948:none"

    q_1963 = _make_item(
        title="1963-D",
        category=CollectionItem.Category.SLAB,
        year="1963",
        mint_mark="D",
        denomination="25C",
        notes="Matched near Lincoln",
        metal_type="SILVER",
        fine_troy_oz=Decimal("0"),
        melt_value_unit=Decimal("0"),
        grading_service=CollectionItem.GradingService.PCGS,
        grade="MS64",
    )
    assert build_canonical_pricing_keys(q_1963)["primary_key"] == "coin:us:washington_silver_quarter:1963:D"

    h_1963 = _make_item(
        title="1963 Half Dollar",
        category=CollectionItem.Category.COIN,
        year="1963",
        denomination="50C",
        series="",
        metal_type="SILVER",
        fine_troy_oz=Decimal("0"),
        melt_value_unit=Decimal("0"),
        grading_service=CollectionItem.GradingService.NONE,
        grade="",
    )
    assert build_canonical_pricing_keys(h_1963)["primary_key"] == "coin:us:walking_liberty_half:1963:none"

    # 3. Modern dollar fallback (1971 Ike Dollar with metal='SILVER' flag -> us_modern_dollar -> clad dollar)
    ike_1971 = _make_item(
        title="Ike Dollar",
        category=CollectionItem.Category.SLAB,
        year="1971",
        denomination="$1",
        series="Ike Dollar",
        metal_type="SILVER",
        fine_troy_oz=Decimal("0"),
        melt_value_unit=Decimal("0"),
        grading_service=CollectionItem.GradingService.ICG,
        grade="GENUINE",
    )
    ike_keys = build_canonical_pricing_keys(ike_1971)
    assert ike_keys["primary_key"] == "coin:us:us_modern_dollar:1971:none"
    assert "coin:us:circulating_clad:dollar" in ike_keys["fallback_keys"]
    assert lookup_local_price(ike_1971) is not None

    # 4. Lincoln Cent PF67 (PR_PF) and 1909 VDB (ANY) resolve against coin:us:lincoln_cent:common VF baseline
    pf_cent = _make_item(
        title="1964 1 Cent Lincoln Cent (NGC PF67)",
        category=CollectionItem.Category.SLAB,
        year="1964",
        denomination="1 Cent",
        series="Lincoln Cent",
        metal_type="NONE",
        fine_troy_oz=Decimal("0"),
        melt_value_unit=Decimal("0"),
        grading_service=CollectionItem.GradingService.NGC,
        grade="PF67",
    )
    pf_res = lookup_local_price(pf_cent)
    assert pf_res is not None
    assert pf_res["canonical_key"] == "coin:us:lincoln_cent:common"
    assert pf_res["market_value"] >= Decimal("10.00")


@pytest.mark.django_db
def test_corpus_code_cleanup_war_nickel_specs_and_tier1_tier2_baselines():
    from apps.catalog.canonical_identity import canonicalize_identity_candidate
    from apps.valuation.pricing_sync import run_daily_local_pricing_sync

    cache.clear()
    run_daily_local_pricing_sync(offline=True)

    # 1. Internal corpus code JEFFERSON_NICKEL-ALL -> clean title
    cleaned = canonicalize_identity_candidate({"title": "Jefferson_nickel-all", "year": "1938"})
    assert cleaned["title"] == "1938 Jefferson Nickel"
    assert cleaned["series"] == "Jefferson Nickel"

    # 2. 1942 Silver War Nickel gets 35% silver 5.0g specs + jefferson_nickel local price
    war = canonicalize_identity_candidate(
        {
            "title": "1942 Silver War Nickel",
            "year": "1942",
            "denomination": ".05",
            "metal_type": "SILVER",
            "weight_value": 0,
        }
    )
    assert war["metal_type"] == "SILVER"
    assert war["weight_value"] == 5.0
    assert war["weight_unit"] == "G"
    assert war["purity"] == 0.35

    war_item = _make_item(
        title="1942 Silver War Nickel",
        year="1942",
        denomination="5 Cents",
        series="Jefferson Nickel",
        metal_type="SILVER",
        weight_value=Decimal("5.0"),
        weight_unit="G",
        purity=Decimal("0.35"),
        fine_troy_oz=Decimal("0.056264"),
        melt_value_unit=Decimal("2.39"),
        grading_service=CollectionItem.GradingService.OTHER,
        grade="",
    )
    war_price = lookup_local_price(war_item, spot_map={"SILVER": Decimal("42.56")})
    assert war_price is not None
    assert war_price["canonical_key"] == "coin:us:jefferson_nickel:common"
    assert war_price["market_value"] >= Decimal("2.39")

    # 3. 1943 Steel Cent (ICG GENUINE) resolves TIER_2 1943 baseline
    steel_1943 = _make_item(
        title="1943 Lincoln Wheat Cent (zinc-coated Steel)",
        year="1943",
        denomination="1 Cent",
        series="Lincoln Wheat Cent",
        variety="zinc-coated Steel",
        metal_type="NONE",
        fine_troy_oz=Decimal("0"),
        melt_value_unit=Decimal("0"),
        grading_service=CollectionItem.GradingService.ICG,
        grade="GENUINE",
    )
    steel_price = lookup_local_price(steel_1943)
    assert steel_price is not None
    assert steel_price["canonical_key"] == "coin:us:lincoln_cent:1943:none"
    assert steel_price["market_value"] == Decimal("6.00")

    # 4. PCGS MS67 Quarter resolves TIER_1 MS67_68 ($28.00) instead of $0.50 raw
    q_pcgs = _make_item(
        title="2006 25 Cents (PCGS MS67)",
        category=CollectionItem.Category.SLAB,
        year="2006",
        denomination="25 Cents",
        series="",
        metal_type="NONE",
        fine_troy_oz=Decimal("0"),
        melt_value_unit=Decimal("0"),
        grading_service=CollectionItem.GradingService.PCGS,
        grade="MS67",
    )
    q_price = lookup_local_price(q_pcgs)
    assert q_price is not None
    assert q_price["grading_tier"] == "TIER_1"
    assert q_price["market_value"] == Decimal("28.00")


def test_lessons_learned_canonical_identity_and_inb_barcode_rules():
    from apps.catalog.canonical_identity import canonicalize_identity_candidate
    from apps.vision.barcode_parser import parse_slab_barcode

    # 1. 1887-S $10 Liberty Head Gold Eagle (not Morgan Dollar / Copper)
    eagle = canonicalize_identity_candidate(
        {
            "title": "1887-S Morgan Dollar",
            "year": "1887",
            "mint_mark": "S",
            "denomination": "$10",
            "metal_type": "COPPER",
            "grading_service": "PCGS",
            "grade": "MS62+",
            "cert_number": "40673311",
        }
    )
    assert eagle["title"] == "1887-S $10 Liberty Head Gold Eagle"
    assert eagle["metal_type"] == "GOLD"
    assert eagle["purity"] == 0.900
    assert eagle["weight_value"] == 16.718

    # 2. 1776-2026 Mayflower Compact 25C resolves year 2026 and clad specs
    mayflower = canonicalize_identity_candidate(
        {
            "title": "Mayflower Compact",
            "year": "1776",
            "denomination": "25C",
            "notes": "1776-2026 P 25C Mayflower Compact",
            "metal_type": "SILVER",
            "grading_service": "NGC",
            "grade": "GEM UNCIRCULATED",
        }
    )
    assert mayflower["year"] == "2026"
    assert mayflower["metal_type"] == "NONE"
    assert mayflower["weight_value"] == 5.67

    # 3. 1963-D 25C gets Washington Quarter title and 90% silver specs
    q1963 = canonicalize_identity_candidate(
        {
            "title": "1963-D",
            "year": "1963",
            "mint_mark": "D",
            "denomination": "25C",
            "grading_service": "PCGS",
            "grade": "MS64",
        }
    )
    assert q1963["title"] == "1963-D Washington Quarter"
    assert q1963["series"] == "Washington Quarter"
    assert q1963["metal_type"] == "SILVER"
    assert q1963["weight_value"] == 6.25

    # 4. Empty parens, doubled Oz Oz, ND grade, ALL mint_mark, and ICG tagline cleanup
    cleaned = canonicalize_identity_candidate(
        {
            "title": "0.001 Oz Oz Gold (NGC )",
            "year": "1938",
            "mint_mark": "ALL",
            "grade": "ND",
            "series": "Genuine Numismatic Expedition",
        }
    )
    assert cleaned["title"] == "0.001 oz Gold"
    assert cleaned["mint_mark"] == ""
    assert cleaned["grade"] == ""
    assert cleaned["series"] == ""

    # 5. 10-digit 221... INB barcodes never classify as PCGS
    bc = parse_slab_barcode("2216150194")
    assert bc is not None
    assert bc["grading_service"] == "OTHER"
    assert bc["barcode_format"] == "THIRD_TIER_BARCODE"


def test_grade_and_surface_modifier_lessons_learned():
    from apps.catalog.canonical_identity import canonicalize_collection_item
    from apps.catalog.models import CollectionItem
    from apps.catalog.reference_data.grading import extract_grade_modifiers

    # CACG slab label "CAC MS65" must NOT set cac_sticker="GREEN"
    cacg_mods = extract_grade_modifiers("CAC MS65", grading_service="CACG")
    assert cacg_mods["cac_sticker"] == "NONE"
    assert cacg_mods["numeric_grade"] == 65

    # Genuine CAC sticker on PCGS/NGC still sets cac_sticker="GREEN"
    sticker_mods = extract_grade_modifiers("MS65 CAC", grading_service="PCGS")
    assert sticker_mods["cac_sticker"] == "GREEN"

    # Hyphenated NGC cert wrongly tagged PCGS -> corrected to NGC
    it = CollectionItem(
        title="1948-S Washington Quarter",
        country="United States",
        year="1948",
        mint_mark="S",
        denomination="25C",
        grading_service="PCGS",
        cert_number="317860-048",
        grade="MS65",
    )
    canonicalize_collection_item(it)
    assert it.grading_service == "NGC"

    # CACG cac_sticker cleared & GENUINE surface_problems synced
    cacg_item = CollectionItem(
        title="2006-D North Dakota Satin Finish Washington Quarter",
        country="United States",
        year="2006",
        mint_mark="D",
        denomination="25C",
        grading_service="CACG",
        grade="MS65",
        cac_sticker="GREEN",
        is_details_grade=True,
        details_reason="GENUINE",
        surface_problems=[],
    )
    canonicalize_collection_item(cacg_item)
    assert cacg_item.cac_sticker == "NONE"
    assert cacg_item.surface_problems == ["GENUINE"]

