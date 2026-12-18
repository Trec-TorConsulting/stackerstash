from __future__ import annotations

from decimal import Decimal
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command

from apps.accounts.models import Workspace
from apps.catalog.fractional_metal import apply_fractional_specs_to_item
from apps.catalog.goldback import is_goldback_text
from apps.catalog.models import CollectionItem
from apps.catalog.weight_and_metal import normalize_item_physical_specs
from apps.valuation.appraisal_cache import canonical_cache_key
from apps.valuation.local_pricing import lookup_local_price
from apps.valuation.models import SpotPriceSnapshot, ValuationHistory
from apps.valuation.pricing_sync import run_daily_local_pricing_sync
from apps.valuation.providers import (
    lookup_fractional_metal_benchmark,
    lookup_goldback_exchange_benchmark,
)
from apps.valuation.services import (
    appraise_item,
    lookup_vault_like_item_anchor,
    reconcile_item_valuation,
    refresh_spot_prices,
)

SPOTS = {
    CollectionItem.MetalType.SILVER: Decimal("32.0000"),
    CollectionItem.MetalType.GOLD: Decimal("3000.0000"),
    CollectionItem.MetalType.PLATINUM: Decimal("1000.0000"),
    CollectionItem.MetalType.COPPER: Decimal("0.3000"),
}


@pytest.fixture()
def seeded_vault():
    user = get_user_model().objects.create_user(email="tobey@example.com", password="pw")
    ws = Workspace.objects.create(name="Tobey's Vault", slug="tobey-s-vault", owner=user)
    for metal, price in SPOTS.items():
        SpotPriceSnapshot.objects.create(metal_type=metal, price_usd_per_troy_oz=price)
    sync_res = run_daily_local_pricing_sync(sources=["CURATED_PACKS"], offline=True)
    assert sync_res["total_upserted"] > 0
    return ws


@pytest.mark.django_db
def test_morgan_dollars_double_purity_consistency_and_grade_isolation(seeded_vault):
    ws = seeded_vault
    # 1. Double-applied purity: 0.7734 OZ_T with 0.90 purity -> normalize to 26.73g x 0.90 (~0.773451)
    morgan_double = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.COIN,
        title="1880 Morgan Dollar",
        series="Morgan Dollar",
        year="1880",
        mint_mark="P",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("0.7734"),
        weight_unit=CollectionItem.WeightUnit.OZ_T,
        purity=Decimal("0.9000"),
        estimated_grade="VF30",
        melt_value_unit=Decimal("22.28"),
    )
    changed = normalize_item_physical_specs(morgan_double)
    assert changed is True
    assert Decimal("0.7700") < morgan_double.fine_troy_oz < Decimal("0.7760")

    morgan_gross = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.COIN,
        title="1880 Morgan Dollar",
        series="Morgan Dollar",
        year="1880",
        mint_mark="P",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("26.7300"),
        weight_unit=CollectionItem.WeightUnit.G,
        purity=Decimal("0.9000"),
        estimated_grade="VF30",
        melt_value_unit=Decimal("24.75"),
    )
    assert canonical_cache_key(morgan_double) == canonical_cache_key(morgan_gross)

    p1 = lookup_local_price(morgan_double, SPOTS)
    p2 = lookup_local_price(morgan_gross, SPOTS)
    assert p1 is not None and p2 is not None
    assert p1["value"] == p2["value"]
    assert p1["value"] >= Decimal("24.75")

    # 2. 1880-O Morgan Dollar MS62 must not be clamped down by VF30 raw peers
    morgan_double.market_value_unit = p1["value"]
    morgan_double.valuation_source = CollectionItem.ValuationSource.LOCAL_GUIDE
    morgan_double.save()

    morgan_ms62 = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.COIN,
        title="1880-O Morgan Dollar",
        series="Morgan Dollar",
        year="1880",
        mint_mark="O",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("26.7300"),
        weight_unit=CollectionItem.WeightUnit.G,
        purity=Decimal("0.9000"),
        estimated_grade="MS62",
        melt_value_unit=Decimal("24.75"),
    )
    anchor = lookup_vault_like_item_anchor(morgan_ms62)
    assert anchor is None

    reconciled_ms62 = reconcile_item_valuation(
        morgan_ms62,
        local_price_res=lookup_local_price(morgan_ms62, SPOTS),
        ai_val=Decimal("220.00"),
    )
    assert reconciled_ms62["valuation_source"] == CollectionItem.ValuationSource.LOCAL_GUIDE
    assert reconciled_ms62["market_value_unit"] > p1["value"]


@pytest.mark.django_db
def test_copper_rounds_guardrail_and_consistent_pricing(seeded_vault):
    ws = seeded_vault
    mis_tagged = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.ROUND,
        title="1 Oz .999 Copper Medical Marijuana",
        metal_type=CollectionItem.MetalType.GOLD,
        weight_value=Decimal("1.0000"),
        weight_unit=CollectionItem.WeightUnit.OZ_T,
        purity=Decimal("0.9990"),
        melt_value_unit=Decimal("3000.00"),
    )
    assert normalize_item_physical_specs(mis_tagged) is True
    assert mis_tagged.metal_type == CollectionItem.MetalType.COPPER
    mis_tagged.melt_value_unit = Decimal("0.30")

    frac = lookup_fractional_metal_benchmark(
        mis_tagged.title,
        mis_tagged.series,
        mis_tagged.denomination,
        mis_tagged.notes,
        mis_tagged.metal_type,
        mis_tagged.fine_troy_oz,
        mis_tagged.melt_value_unit,
    )
    assert frac is None

    copper_std = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.ROUND,
        title="1 oz .999 Fine Copper Bullion Round",
        metal_type=CollectionItem.MetalType.COPPER,
        weight_value=Decimal("1.0000"),
        weight_unit=CollectionItem.WeightUnit.OZ_T,
        purity=Decimal("0.9990"),
        melt_value_unit=Decimal("0.30"),
    )
    p_mj = lookup_local_price(mis_tagged, SPOTS)
    p_std = lookup_local_price(copper_std, SPOTS)
    assert p_mj is not None and p_std is not None
    assert Decimal("1.50") <= p_mj["value"] <= Decimal("4.50")
    assert p_mj["value"] == p_std["value"]


@pytest.mark.django_db
def test_silver_bullion_and_tier1_pf67_ase_floor(seeded_vault):
    ws = seeded_vault
    libertad = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.COIN,
        title="2023 Mexico 1 oz Silver Libertad",
        series="Libertad",
        country="Mexico",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("1.0000"),
        weight_unit=CollectionItem.WeightUnit.OZ_T,
        purity=Decimal("0.9990"),
        melt_value_unit=Decimal("31.97"),
    )
    rcm_bar = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.BAR,
        title="1 oz Royal Canadian Mint Silver Bar",
        mint_or_refiner="Royal Canadian Mint",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("1.0000"),
        weight_unit=CollectionItem.WeightUnit.OZ_T,
        purity=Decimal("0.9999"),
        melt_value_unit=Decimal("32.00"),
    )
    ase_pf67 = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.COIN,
        title="1995-S American Silver Eagle Proof",
        series="American Silver Eagle",
        year="1995",
        mint_mark="S",
        grading_service=CollectionItem.GradingService.NGC,
        grade="PF67",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("1.0000"),
        weight_unit=CollectionItem.WeightUnit.OZ_T,
        purity=Decimal("0.9990"),
        melt_value_unit=Decimal("31.97"),
    )

    for bullion_item in (libertad, rcm_bar):
        assert lookup_fractional_metal_benchmark(
            bullion_item.title,
            bullion_item.series,
            bullion_item.denomination,
            bullion_item.notes,
            bullion_item.metal_type,
            bullion_item.fine_troy_oz,
            bullion_item.melt_value_unit,
        ) is None
        res = reconcile_item_valuation(
            bullion_item,
            local_price_res=lookup_local_price(bullion_item, SPOTS),
        )
        assert res["valuation_source"] == CollectionItem.ValuationSource.LOCAL_GUIDE
        assert bullion_item.melt_value_unit <= res["market_value_low"] <= res["market_value_unit"] <= res["market_value_high"]

    # Tier-1 PF67 sovereign ASE slab keeps sovereign dealer low floor above raw melt (never SPOT_MELT)
    ase_res = reconcile_item_valuation(
        ase_pf67,
        local_price_res=lookup_local_price(ase_pf67, SPOTS),
        ai_val=Decimal("10.00"),
    )
    assert ase_res["valuation_source"] != CollectionItem.ValuationSource.SPOT_MELT
    assert ase_res["market_value_unit"] > ase_pf67.melt_value_unit


@pytest.mark.django_db
def test_fractional_valcambi_vs_liberia_micro_vs_utah_goldback(seeded_vault):
    ws = seeded_vault
    valcambi = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.BAR,
        title="Valcambi 0.5g Fine Gold Bar",
        mint_or_refiner="Valcambi",
        metal_type=CollectionItem.MetalType.GOLD,
        weight_value=Decimal("0.5000"),
        weight_unit=CollectionItem.WeightUnit.G,
        purity=Decimal("0.9999"),
        melt_value_unit=Decimal("48.22"),
    )
    val_local = lookup_local_price(valcambi, SPOTS)
    val_frac = lookup_fractional_metal_benchmark(
        valcambi.title,
        valcambi.series,
        valcambi.denomination,
        valcambi.notes,
        valcambi.metal_type,
        valcambi.fine_troy_oz,
        valcambi.melt_value_unit,
    )
    assert val_local is not None and val_frac is not None
    assert Decimal("55.00") <= val_local["value"] <= Decimal("72.00")
    frac_mid = Decimal(str(val_frac["mid_usd"]))
    assert Decimal("1.15") * valcambi.melt_value_unit <= frac_mid <= Decimal("1.45") * valcambi.melt_value_unit

    liberia_bar = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.BAR,
        title="2026 Liberia 1/1000 oz Gold Bar in Assay",
        country="Liberia",
        year="2026",
        metal_type=CollectionItem.MetalType.GOLD,
        weight_value=Decimal("0.0010"),
        weight_unit=CollectionItem.WeightUnit.OZ_T,
        purity=Decimal("0.9999"),
        melt_value_unit=Decimal("3.00"),
    )
    assert is_goldback_text(liberia_bar.title) is False
    assert lookup_goldback_exchange_benchmark(
        liberia_bar.title, liberia_bar.series, liberia_bar.denomination, liberia_bar.melt_value_unit
    ) is None
    lib_frac = lookup_fractional_metal_benchmark(
        liberia_bar.title,
        liberia_bar.series,
        liberia_bar.denomination,
        liberia_bar.notes,
        liberia_bar.metal_type,
        liberia_bar.fine_troy_oz,
        liberia_bar.melt_value_unit,
    )
    assert lib_frac is not None
    assert Decimal("7.50") <= Decimal(str(lib_frac["mid_usd"])) <= Decimal("15.00")

    liberia_coin_bad_weight = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.COIN,
        title="2026 Liberia 1/1000 oz Gold Coin",
        country="Liberia",
        year="2026",
        metal_type=CollectionItem.MetalType.GOLD,
        weight_value=Decimal("1.0000"),
        weight_unit=CollectionItem.WeightUnit.OZ_T,
        purity=Decimal("0.9990"),
    )
    assert normalize_item_physical_specs(liberia_coin_bad_weight) is True
    assert liberia_coin_bad_weight.weight_value == Decimal("0.001000")

    utah_quarter_gb = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.PAPER,
        title="2028 Utah 1/4 Goldback Gold Foil Note",
        series="Utah Goldback",
        denomination="1/4 Goldback",
        metal_type=CollectionItem.MetalType.GOLD,
        weight_value=Decimal("0.0010"),
        weight_unit=CollectionItem.WeightUnit.OZ_T,
        purity=Decimal("0.9990"),
    )
    assert normalize_item_physical_specs(utah_quarter_gb) is True
    assert utah_quarter_gb.weight_value == Decimal("0.000250")
    gb_local = lookup_local_price(utah_quarter_gb, SPOTS)
    assert gb_local is not None
    assert gb_local["canonical_key"] == "goldback:0.25"
    assert Decimal("1.50") <= gb_local["value"] <= Decimal("4.00")


@pytest.mark.django_db
def test_st_helena_duplicates_cache_and_slab_peer_anchor(seeded_vault):
    ws = seeded_vault
    s1 = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.COIN,
        title="2020 St. Helena 10 Pence Spade Guinea Shield",
        series="Spade Guinea",
        country="St. Helena",
        year="2020",
        grading_service=CollectionItem.GradingService.NGC,
        grade="MS68",
        metal_type=CollectionItem.MetalType.NONE,
    )
    s2 = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.FLIPPER,
        title="2020 St. Helena 10 Pence Spade Guinea Shield",
        series="Spade Guinea",
        country="St. Helena",
        year="2020",
        grading_service=CollectionItem.GradingService.NGC,
        grade="MS68",
        metal_type=CollectionItem.MetalType.NONE,
    )
    assert canonical_cache_key(s1) == canonical_cache_key(s2)

    p1 = lookup_local_price(s1, SPOTS)
    p2 = lookup_local_price(s2, SPOTS)
    assert p1 is not None and p2 is not None
    assert p1["value"] == p2["value"]
    assert Decimal("20.00") <= p1["value"] <= Decimal("55.00")

    s1.market_value_unit = p1["value"]
    s1.valuation_source = CollectionItem.ValuationSource.LOCAL_GUIDE
    s1.save()
    peer = lookup_vault_like_item_anchor(s2)
    assert peer is not None
    assert peer["median_usd"] == p1["value"]


@pytest.mark.django_db
def test_silver_proof_quarter_vs_tier3_other_slab_cap(seeded_vault):
    ws = seeded_vault
    utah_s = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.COIN,
        title="2007-S Utah State Quarter Silver Proof",
        series="State Quarters",
        year="2007",
        mint_mark="S",
        grading_service=CollectionItem.GradingService.NGC,
        grade="PF67",
        metal_type=CollectionItem.MetalType.SILVER,
    )
    assert normalize_item_physical_specs(utah_s) is True
    assert utah_s.weight_value == Decimal("6.2500")
    assert utah_s.purity == Decimal("0.9000")
    assert Decimal("0.1800") <= utah_s.fine_troy_oz <= Decimal("0.1820")

    sc_other = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.COIN,
        title="2000-P South Carolina Quarter",
        series="State Quarters",
        year="2000",
        mint_mark="P",
        grading_service=CollectionItem.GradingService.OTHER,
        grade="MS70",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("0.1808"),
        purity=Decimal("0.9000"),
    )
    normalize_item_physical_specs(sc_other)
    assert sc_other.metal_type == CollectionItem.MetalType.NONE
    res = reconcile_item_valuation(
        sc_other,
        local_price_res=lookup_local_price(sc_other, SPOTS),
        ai_val=Decimal("250.00"),
    )
    assert res["market_value_unit"] <= Decimal("15.00")


@pytest.mark.django_db
def test_world_silver_clad_plated_frn_refresh_and_recalibrate_cli(seeded_vault):
    ws = seeded_vault

    # 1957 Mexico 1 Peso NGC GENUINE -> 16g x 0.10 Ag (0.051441 ozt), $3-$10
    mex_peso = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.COIN,
        title="1957 Mexico 1 Peso Morelos",
        country="Mexico",
        year="1957",
        grading_service=CollectionItem.GradingService.NGC,
        grade="GENUINE",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("16.0000"),
        weight_unit=CollectionItem.WeightUnit.G,
        purity=Decimal("0.9000"),
    )
    assert normalize_item_physical_specs(mex_peso) is True
    assert mex_peso.purity == Decimal("0.1000")
    assert Decimal("0.0510") <= mex_peso.fine_troy_oz <= Decimal("0.0520")
    mex_price = lookup_local_price(mex_peso, SPOTS)
    assert mex_price is not None
    assert Decimal("3.00") <= mex_price["value"] <= Decimal("10.00")

    # Samoa 1g Silver: MS63 >= AU58 ordering
    samoa_au58 = CollectionItem(
        workspace=ws,
        category=CollectionItem.Category.COIN,
        title="2020 Samoa 1g Silver Coin",
        country="Samoa",
        year="2020",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("1.0000"),
        weight_unit=CollectionItem.WeightUnit.G,
        purity=Decimal("0.9990"),
        estimated_grade="AU58",
    )
    samoa_ms63 = CollectionItem(
        workspace=ws,
        category=CollectionItem.Category.COIN,
        title="2020 Samoa 1g Silver Coin",
        country="Samoa",
        year="2020",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("1.0000"),
        weight_unit=CollectionItem.WeightUnit.G,
        purity=Decimal("0.9990"),
        estimated_grade="MS63",
    )
    p_au58 = lookup_local_price(samoa_au58, SPOTS)
    p_ms63 = lookup_local_price(samoa_ms63, SPOTS)
    assert p_au58 is not None and p_ms63 is not None
    assert p_ms63["value"] >= p_au58["value"]

    # Post-1964 clad quarter + 1943 gold-plated steel cent -> melt == $0.00
    clad_quarter = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.COIN,
        title="1988-D Washington Quarter",
        year="1988",
        mint_mark="D",
        denomination="25 Cents",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("5.6700"),
        weight_unit=CollectionItem.WeightUnit.G,
        purity=Decimal("0.9990"),
        melt_value_unit=Decimal("5.80"),
        market_value_unit=Decimal("6.00"),
        valuation_source=CollectionItem.ValuationSource.SPOT_MELT,
    )
    plated_cent = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.COIN,
        title="1943 Steel Wheat Cent 24kt Gold Plated",
        year="1943",
        denomination="1 Cent",
        metal_type=CollectionItem.MetalType.GOLD,
        weight_value=Decimal("2.7000"),
        weight_unit=CollectionItem.WeightUnit.G,
        purity=Decimal("0.9990"),
        melt_value_unit=Decimal("260.00"),
        market_value_unit=Decimal("260.00"),
        valuation_source=CollectionItem.ValuationSource.SPOT_MELT,
    )
    frn_1 = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.PAPER,
        title="2017A $1 Federal Reserve Note",
        denomination="$1",
        year="2017",
        metal_type=CollectionItem.MetalType.NONE,
        market_value_unit=Decimal("1.00"),
        valuation_source=CollectionItem.ValuationSource.LOCAL_GUIDE,
    )
    user_locked_coin = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.COIN,
        title="1880 Morgan Dollar",
        series="Morgan Dollar",
        year="1880",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("26.7300"),
        weight_unit=CollectionItem.WeightUnit.G,
        purity=Decimal("0.9000"),
        market_value_unit=Decimal("999.00"),
        valuation_source=CollectionItem.ValuationSource.MANUAL,
        specs_provenance={"market_value_unit": "USER"},
    )
    non_precious_slab = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.COIN,
        title="2020 St. Helena 10 Pence Spade Guinea Shield",
        series="Spade Guinea",
        country="St. Helena",
        year="2020",
        grading_service=CollectionItem.GradingService.NGC,
        grade="MS68",
        metal_type=CollectionItem.MetalType.NONE,
        melt_value_unit=Decimal("0.00"),
        market_value_unit=Decimal("32.00"),
        market_value_low=Decimal("25.00"),
        market_value_high=Decimal("40.00"),
        valuation_source=CollectionItem.ValuationSource.LOCAL_GUIDE,
    )

    # refresh_spot_prices must NOT zero fine_troy_oz == 0 item and must maintain range invariants
    refresh_spot_prices(ws)
    non_precious_slab.refresh_from_db()
    assert non_precious_slab.market_value_unit == Decimal("32.00")
    assert non_precious_slab.market_value_low <= non_precious_slab.market_value_unit <= non_precious_slab.market_value_high

    # Ordinary $1 FRN lookup
    frn_price = lookup_local_price(frn_1, SPOTS)
    assert frn_price is not None
    assert Decimal("1.00") <= frn_price["value"] <= Decimal("1.50")

    # recalibrate_vault_valuations --dry-run makes zero DB writes
    call_command("recalibrate_vault_valuations", workspace=ws.slug, dry_run=True)
    clad_quarter.refresh_from_db()
    plated_cent.refresh_from_db()
    assert clad_quarter.metal_type == CollectionItem.MetalType.SILVER
    assert plated_cent.metal_type == CollectionItem.MetalType.GOLD
    assert ValuationHistory.objects.filter(item=plated_cent).count() == 0

    # --apply fixes specs/prices and preserves USER override
    call_command("recalibrate_vault_valuations", workspace=ws.slug, apply=True)
    clad_quarter.refresh_from_db()
    plated_cent.refresh_from_db()
    user_locked_coin.refresh_from_db()
    assert clad_quarter.metal_type == CollectionItem.MetalType.NONE
    assert clad_quarter.melt_value_unit == Decimal("0.00")
    assert Decimal("0.25") <= clad_quarter.market_value_unit <= Decimal("2.00")
    assert plated_cent.metal_type == CollectionItem.MetalType.NONE
    assert plated_cent.melt_value_unit == Decimal("0.00")
    assert plated_cent.market_value_unit <= Decimal("10.00")
    assert ValuationHistory.objects.filter(item=plated_cent).count() == 1
    assert user_locked_coin.market_value_unit == Decimal("999.00")
    assert user_locked_coin.valuation_source == CollectionItem.ValuationSource.MANUAL


@pytest.mark.django_db
@patch("apps.valuation.services.lookup_zero_key_public_comps", return_value=None)
@patch("apps.vision.services.estimate_item_value_with_ai")
def test_appraise_item_end_to_end_local_guide_closes_market_gap(mock_ai, _comps, seeded_vault):
    ws = seeded_vault
    mock_ai.return_value = (
        Decimal("30.00"),
        {
            "mid_usd": "30.00",
            "low_usd": "24.00",
            "high_usd": "36.00",
            "valuation_drivers": ["Specs fill"],
            "collectibility_tier": "NUMISMATIC",
            "hold_outlook": "Hold.",
            "inferred_specs": {
                "mintage": 500000,
                "composition": "90% silver",
                "gross_weight_grams": 26.73,
                "diameter_mm": 38.1,
                "thickness_mm": 2.4,
                "edge_type": "Reeded",
                "designer": "George T. Morgan",
            },
            "grounding_status": "DISABLED",
        },
    )
    item = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.COIN,
        title="1881-S Morgan Dollar",
        series="Morgan Dollar",
        year="1881",
        mint_mark="S",
        grading_service=CollectionItem.GradingService.PCGS,
        grade="MS64",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("26.7300"),
        weight_unit=CollectionItem.WeightUnit.G,
        purity=Decimal("0.9000"),
        mintage=500000,
        composition="90% Silver",
        gross_weight_grams=Decimal("26.73"),
        diameter_mm=Decimal("38.1"),
        thickness_mm=Decimal("2.4"),
        edge_type="Reeded",
        designer="George T. Morgan",
        collectibility_tier="NUMISMATIC",
        hold_outlook="Solid coin.",
        valuation_drivers=["Key collector grade"],
    )
    apply_fractional_specs_to_item(item)
    updated = appraise_item(item, ws)
    assert updated.valuation_source == CollectionItem.ValuationSource.LOCAL_GUIDE
    mock_ai.assert_not_called()
