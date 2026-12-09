"""Tests for micro/fractional metal catalog, normalization, appraisal clamp, and vault peer anchor."""

from __future__ import annotations

from decimal import Decimal

import pytest

from apps.catalog.fractional_metal import (
    apply_fractional_specs_to_item,
    normalize_fractional_metal_candidate,
    parse_fractional_metal_key,
)
from apps.catalog.models import CollectionItem
from apps.catalog.reference_data.storage_fit import recommend_storage_fit
from apps.valuation import services
from apps.valuation.providers import lookup_fractional_metal_benchmark


def test_parse_fractional_metal_key_reads_stamped_legends():
    assert parse_fractional_metal_key("1/500 OZT .9999 GOLD") == "1/500_OZ_T"
    assert parse_fractional_metal_key("Micro Gold 1/2000 oz") == "1/2000_OZ_T"
    assert parse_fractional_metal_key("0.5g gold round") == "0.5_G"
    assert parse_fractional_metal_key("Utah 5 Goldback", "1/500") is None  # goldback skip


def test_normalize_fractional_candidate_cannabis_without_stamp_is_left_alone():
    """Novelty cannabis tokens without a stamped troy legend must not invent 1/500 ozt."""
    cand = normalize_fractional_metal_candidate(
        {
            "category": "ROUND",
            "title": "2026 Cannabis Themed Round",
            "notes": "Republic of Utopia assay card, denom 12 BLARS",
            "denomination": "12 BLARS",
            "metal_type": "GOLD",
            "weight_value": 0.001,
            "weight_unit": "OZ_T",
            "purity": 0.999,
        }
    )
    assert "fractional_metal_key" not in cand
    assert cand["weight_value"] == 0.001
    assert cand["denomination"] == "12 BLARS"


def test_normalize_fractional_candidate_respects_stamped_1_500():
    cand = normalize_fractional_metal_candidate(
        {
            "title": "Liquid Bullion 420 Round",
            "notes": "Reverse shows 1/500 OZT 9999 GOLD",
            "metal_type": "GOLD",
            "weight_value": 0,
            "weight_unit": "OZ_T",
        }
    )
    assert cand["weight_value"] == 0.002
    assert cand["fractional_metal_key"] == "1/500_OZ_T"


def test_normalize_does_not_alter_goldbacks():
    cand = normalize_fractional_metal_candidate(
        {
            "title": "Utah 1 Goldback",
            "notes": "Contains 1/1000 oz gold",
            "category": "PAPER",
            "metal_type": "GOLD",
            "weight_value": 0.001,
            "weight_unit": "OZ_T",
        }
    )
    assert "fractional_metal_key" not in cand
    assert cand["weight_value"] == 0.001


def test_storage_fit_includes_micro_capsule_sizes():
    fit = recommend_storage_fit(category="COIN", diameter_mm=8.0)
    assert fit is not None
    assert fit["recommended_capsule_code"] == "Micro-A11"
    assert recommend_storage_fit(category="COIN", diameter_mm=6.0)["recommended_capsule_code"] == "Micro-A8"


def test_lookup_fractional_metal_benchmark_band():
    melt = Decimal("5.30")
    res = lookup_fractional_metal_benchmark(
        title="420 Cannabis Gold Round",
        series="",
        denomination="1/500 ozt",
        notes="1/500 OZT .9999",
        metal_type="GOLD",
        fine_troy_oz=Decimal("0.002000"),
        melt_value_unit=melt,
    )
    assert res is not None
    assert Decimal(res["low_usd"]) == (melt * Decimal("2.50")).quantize(Decimal("0.01"))
    assert Decimal(res["high_usd"]) == (melt * Decimal("5.00")).quantize(Decimal("0.01"))
    assert Decimal(res["mid_usd"]) == (melt * Decimal("3.50")).quantize(Decimal("0.01"))


@pytest.mark.django_db
def test_one_two_thousandth_ounce_and_kilogram_weights_are_kept(user_a):
    _, ws, _ = user_a
    grain = CollectionItem.objects.create(
        workspace=ws,
        title="Micro Gold",
        category="ROUND",
        metal_type="GOLD",
        weight_value=Decimal("0"),
        weight_unit="OZ_T",
        purity=Decimal("0"),
        notes="1/2000 oz gold",
    )
    assert apply_fractional_specs_to_item(grain) is True
    grain.save()
    grain.refresh_from_db()
    assert grain.weight_unit == "OZ_T"
    assert grain.weight_value == Decimal("0.000500")
    assert grain.fine_troy_oz == Decimal("0.000500")

    bar = CollectionItem.objects.create(
        workspace=ws,
        title="1 Kilogram Silver Bar",
        category="BAR",
        metal_type="SILVER",
        weight_value=Decimal("1"),
        weight_unit="KG",
        purity=Decimal("0.999"),
        notes="1 kilogram .999 fine silver",
    )
    assert apply_fractional_specs_to_item(bar) is False
    bar.save()
    bar.refresh_from_db()
    assert bar.weight_value == Decimal("1.000000")
    assert bar.weight_unit == "KG"
    assert bar.fine_troy_oz > Decimal("30")


@pytest.mark.django_db
def test_apply_fractional_specs_fixes_wrong_gram_weight(user_a):
    _, ws, _ = user_a
    item = CollectionItem.objects.create(
        workspace=ws,
        title="420 Cannabis Gold Coin",
        category="ROUND",
        metal_type="GOLD",
        weight_value=Decimal("0.000100"),
        weight_unit="G",
        purity=Decimal("0.999000"),
        notes="capsule cannabis leaf novelty",
    )
    assert apply_fractional_specs_to_item(item) is True
    item.save()
    item.refresh_from_db()
    assert item.weight_unit == "OZ_T"
    assert item.weight_value == Decimal("0.002000")
    assert item.diameter_mm == Decimal("8.000")
    assert item.fine_troy_oz == Decimal("0.001998")  # 0.002 * 0.9999 catalog purity after apply
    # purity may be updated to .9999 from catalog
    assert item.attributes.get("fractional_metal_key") == "1/500_OZ_T"


@pytest.mark.django_db
def test_reconcile_grounds_wild_ai_into_fractional_band(user_a):
    _, ws, _ = user_a
    item = CollectionItem.objects.create(
        workspace=ws,
        title="420 Cannabis Micro Gold Round",
        category="ROUND",
        metal_type="GOLD",
        weight_value=Decimal("0.002000"),
        weight_unit="OZ_T",
        purity=Decimal("0.999900"),
        melt_value_unit=Decimal("5.30"),
        denomination="1/500 ozt",
        attributes={"fractional_metal_key": "1/500_OZ_T"},
    )
    bench = lookup_fractional_metal_benchmark(
        item.title,
        item.series,
        item.denomination,
        item.notes,
        item.metal_type,
        item.fine_troy_oz,
        item.melt_value_unit,
        attributes=item.attributes,
    )
    out = services.reconcile_item_valuation(
        item,
        ai_val=Decimal("60.00"),
        ai_raw={"low_usd": "50", "high_usd": "70", "valuation_drivers": ["Gold content"]},
        fractional_bench=bench,
    )
    assert out["market_value_unit"] == Decimal(bench["mid_usd"])
    assert any("Fractional/micro" in d for d in out["valuation_drivers"])


@pytest.mark.django_db
def test_vault_like_item_soft_anchor_keeps_peers_close(user_a):
    _, ws, _ = user_a
    peer = CollectionItem.objects.create(
        workspace=ws,
        title="420 Cannabis Gold Round",
        category="ROUND",
        metal_type="GOLD",
        weight_value=Decimal("0.002000"),
        weight_unit="OZ_T",
        purity=Decimal("0.999900"),
        fine_troy_oz=Decimal("0.001998"),
        melt_value_unit=Decimal("5.30"),
        market_value_unit=Decimal("18.50"),
        denomination="1/500 ozt",
        attributes={"fractional_metal_key": "1/500_OZ_T"},
    )
    item = CollectionItem.objects.create(
        workspace=ws,
        title="Micro Gold Round With Cannabis Leaf / 420 Design",
        category="ROUND",
        metal_type="GOLD",
        weight_value=Decimal("0.002000"),
        weight_unit="OZ_T",
        purity=Decimal("0.999900"),
        melt_value_unit=Decimal("5.30"),
        denomination="1/500 ozt",
        attributes={"fractional_metal_key": "1/500_OZ_T"},
    )
    # Ensure fine oz matches after save
    item.save()
    item.refresh_from_db()
    peer.refresh_from_db()

    anchor = services.lookup_vault_like_item_anchor(item)
    assert anchor is not None
    assert anchor["median_usd"] == Decimal("18.50")

    out = services.reconcile_item_valuation(
        item,
        ai_val=Decimal("60.00"),
        ai_raw={"low_usd": "50", "high_usd": "70"},
        like_item_anchor=anchor,
    )
    assert out["market_value_unit"] == Decimal("18.50")
    assert abs(out["market_value_unit"] - peer.market_value_unit) <= Decimal("3.00")
