from __future__ import annotations

import io
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from PIL import Image

from apps.accounts.models import Workspace
from apps.catalog.canonical_identity import (
    canonicalize_collection_item,
    canonicalize_identity_candidate,
)
from apps.catalog.goldback import get_goldback_weight_ozt, parse_goldback_denomination
from apps.catalog.models import CollectionItem
from apps.catalog.reference_catalog import _candidate_contradicts_ocr
from apps.catalog.weight_and_metal import (
    enforce_stamped_weight_and_metal_candidate,
    parse_stamped_metal,
    parse_stamped_weight,
)
from apps.valuation.providers import lookup_fractional_metal_benchmark
from apps.vision import services as vision_services
from apps.vision.ocr import parse_ocr_numismatic_hints


def _make_jpeg_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(180, 140, 60)).save(buf, format="JPEG")
    return buf.getvalue()


@pytest.mark.parametrize(
    ("ocr_text", "expected_val", "expected_unit", "expected_metal"),
    [
        ("1/1000 OZ .9999 FINE GOLD", 0.001, "OZ_T", "GOLD"),
        ("1/500 OZ TROY .999 FINE GOLD", 0.002, "OZ_T", "GOLD"),
        ("1/200 OZ .9999 FINE GOLD COIN", 0.005, "OZ_T", "GOLD"),
        ("1/10 OZ .999 FINE SILVER COIN", 0.1, "OZ_T", "SILVER"),
        ("1/4 OZ .9999 FINE GOLD EAGLE", 0.25, "OZ_T", "GOLD"),
        ("1/2 OZ .999 FINE SILVER", 0.5, "OZ_T", "SILVER"),
        ("1 OZ .999 FINE SILVER EAGLE", 1.0, "OZ_T", "SILVER"),
        ("10 OZ .999 FINE SILVER BAR", 10.0, "OZ_T", "SILVER"),
        ("1 KG .999 FINE SILVER BAR", 1.0, "KG", "SILVER"),
        ("1 KILOGRAM .999 FINE COPPER BAR", 1.0, "KG", "COPPER"),
        ("1000G .999 FINE SILVER BAR", 1.0, "KG", "SILVER"),
        ("1 LB .999 FINE COPPER BAR", 16.0, "OZ_AVDP", "COPPER"),
        ("1 AVDP OZ .999 FINE COPPER ROUND", 1.0, "OZ_AVDP", "COPPER"),
    ],
)
def test_ocr_parses_exact_stamped_weights_and_metals(
    ocr_text: str,
    expected_val: float,
    expected_unit: str,
    expected_metal: str,
):
    hints = parse_ocr_numismatic_hints(ocr_text)
    assert hints["metal_type"] == expected_metal
    assert hints["weight_unit"] == expected_unit
    assert hints["weight_value"] == pytest.approx(expected_val, rel=1e-6)


def test_parse_stamped_weight_never_turns_fraction_denominator_into_whole_oz():
    parsed = parse_stamped_weight("1/1000 oz .9999 fine gold", metal_hint="GOLD")
    assert parsed is not None
    assert float(parsed.weight_value) == pytest.approx(0.001, rel=1e-6)
    assert parsed.weight_unit == "OZ_T"


def test_parse_stamped_metal_respects_circulating_coin_exclusion():
    assert parse_stamped_metal("2026 UNITED STATES ONE DIME") is None
    assert parse_stamped_metal(".999 FINE COPPER CANNABIS ROUND") == "COPPER"


def test_vision_candidate_locking_overrides_drifted_fractional_and_copper_weights():
    frac_200 = enforce_stamped_weight_and_metal_candidate(
        {
            "category": "ROUND",
            "title": "1/200 Oz Gold Micro Round",
            "metal_type": "GOLD",
            "weight_value": 1.0,
            "weight_unit": "OZ_T",
        }
    )
    assert frac_200["weight_value"] == pytest.approx(0.005, rel=1e-6)
    assert frac_200["weight_unit"] == "OZ_T"
    assert frac_200["metal_type"] == "GOLD"

    frac_200_from_001 = enforce_stamped_weight_and_metal_candidate(
        {
            "category": "ROUND",
            "title": "1/200 Oz Gold Round",
            "metal_type": "GOLD",
            "weight_value": 0.001,
            "weight_unit": "OZ_T",
        }
    )
    assert frac_200_from_001["weight_value"] == pytest.approx(0.005, rel=1e-6)

    frac_500 = enforce_stamped_weight_and_metal_candidate(
        {
            "category": "ROUND",
            "title": "1/500 oz Gold Capsule Coin",
            "metal_type": "GOLD",
            "weight_value": 1.0,
            "weight_unit": "OZ_T",
        }
    )
    assert frac_500["weight_value"] == pytest.approx(0.002, rel=1e-6)

    kg_copper = canonicalize_identity_candidate(
        {
            "category": "BAR",
            "title": "1 KG .999 Fine Copper Bar",
            "metal_type": "GOLD",
            "weight_value": 1.0,
            "weight_unit": "OZ_T",
        }
    )
    assert kg_copper["metal_type"] == "COPPER"
    assert kg_copper["weight_value"] == pytest.approx(1.0, rel=1e-6)
    assert kg_copper["weight_unit"] == "KG"

    copper_420 = canonicalize_identity_candidate(
        {
            "category": "ROUND",
            "title": "1 Oz .999 Copper Medical Marijuana Caduceus Round",
            "metal_type": "GOLD",
            "weight_value": 0.002,
            "weight_unit": "OZ_T",
        }
    )
    assert copper_420["metal_type"] == "COPPER"
    assert copper_420["weight_value"] == pytest.approx(1.0, rel=1e-6)
    assert copper_420["weight_unit"] == "OZ_AVDP"

    noahs_ark = canonicalize_identity_candidate(
        {
            "category": "COIN",
            "title": "2020 Armenia Noah's Ark 1/10 Oz Silver Coin",
            "metal_type": "SILVER",
            "weight_value": 0.0,
            "weight_unit": "OZ_T",
        }
    )
    assert noahs_ark["metal_type"] == "SILVER"
    assert noahs_ark["weight_value"] == pytest.approx(0.1, rel=1e-6)
    assert noahs_ark["weight_unit"] == "OZ_T"


@pytest.mark.django_db
def test_canonicalize_collection_item_enforces_stamped_weight_and_metal():
    user = get_user_model().objects.create_user(email="wt_lock_u1@example.com", password="x")
    ws = Workspace.objects.create(name="Weight Lock WS", slug="weight-lock-ws", owner=user)
    item = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.BAR,
        title="1 KG .999 Fine Copper Bar",
        metal_type=CollectionItem.MetalType.GOLD,
        weight_value=Decimal("0"),
        weight_unit=CollectionItem.WeightUnit.OZ_T,
    )
    changed = canonicalize_collection_item(item)
    assert changed is True
    assert item.metal_type == CollectionItem.MetalType.COPPER
    assert item.weight_unit == CollectionItem.WeightUnit.KG
    assert item.weight_value == Decimal("1.000000")


def test_candidate_contradicts_ocr_vetoes_weight_and_metal_mismatches():
    ocr_silver_bar = "1 OZ .999 FINE SILVER BAR"
    assert (
        _candidate_contradicts_ocr(
            ocr_silver_bar.upper(),
            parse_ocr_numismatic_hints(ocr_silver_bar),
            title="1 KG Copper Bar",
            series="Copper Bar",
            country="United States",
            denomination="1 kg",
            metal_type="COPPER",
            weight_value=1.0,
            weight_unit="KG",
        )
        is True
    )
    ocr_1oz_gold = "1 OZ .9999 FINE GOLD"
    assert (
        _candidate_contradicts_ocr(
            ocr_1oz_gold.upper(),
            parse_ocr_numismatic_hints(ocr_1oz_gold),
            title="1/200 Oz Gold Round",
            series="Micro Gold Round",
            country="United States",
            denomination="1/200 oz",
            metal_type="GOLD",
            weight_value=0.005,
            weight_unit="OZ_T",
        )
        is True
    )
    ocr_tenth_gold = "1/10 OZ .9999 FINE GOLD"
    assert (
        _candidate_contradicts_ocr(
            ocr_tenth_gold.upper(),
            parse_ocr_numismatic_hints(ocr_tenth_gold),
            title="1/200 Oz Gold Round",
            series="Micro Gold Round",
            country="United States",
            denomination="1/200 oz",
            metal_type="GOLD",
            weight_value=0.005,
            weight_unit="OZ_T",
        )
        is True
    )


@pytest.mark.django_db
def test_record_vision_success_flags_unweighed_bullion():
    user = get_user_model().objects.create_user(email="wt_lock_u2@example.com", password="x")
    ws = Workspace.objects.create(name="Flag Unweighed WS", slug="flag-unweighed-ws", owner=user)
    jpeg = _make_jpeg_bytes()
    with patch("apps.vision.cache.store_image_cache"):
        res = vision_services._record_vision_success(
            ws,
            "GEMINI",
            {
                "parsed": {
                    "category": "BAR",
                    "title": "Copper Bar",
                    "metal_type": "COPPER",
                    "weight_value": 0,
                    "weight_unit": "OZ_T",
                    "ai_confidence": 0.9,
                }
            },
            [(jpeg, "image/jpeg")],
            None,
            "camera",
        )
    assert res["verification_status"] == "FLAGGED"
    assert any("Stamped weight could not be verified" in w for w in res["verification_warnings"])


def test_goldback_fractional_and_benchmark_micro_ceiling():
    denom = parse_goldback_denomination(title="2028 Utah Goldback 1/4 Gold Note")
    assert denom == "1/4"
    assert get_goldback_weight_ozt(denom) == Decimal("0.00025")

    assert (
        lookup_fractional_metal_benchmark(
            title="1/10 Oz Gold Eagle",
            series="American Gold Eagle",
            denomination="1/10 oz",
            notes="",
            metal_type="GOLD",
            fine_troy_oz=Decimal("0.1"),
            melt_value_unit=Decimal("300.00"),
        )
        is None
    )
    assert (
        lookup_fractional_metal_benchmark(
            title="1/2 Oz Silver Eagle",
            series="Silver",
            denomination="1/2 oz",
            notes="",
            metal_type="SILVER",
            fine_troy_oz=Decimal("0.5"),
            melt_value_unit=Decimal("16.00"),
        )
        is None
    )
    assert (
        lookup_fractional_metal_benchmark(
            title="1 Oz Gold Buffalo",
            series="American Gold Buffalo",
            denomination="1 oz",
            notes="",
            metal_type="GOLD",
            fine_troy_oz=Decimal("1.0"),
            melt_value_unit=Decimal("3000.00"),
        )
        is None
    )
    assert (
        lookup_fractional_metal_benchmark(
            title="1 KG Silver Bar",
            series="Silver Bar",
            denomination="1 kg",
            notes="",
            metal_type="SILVER",
            fine_troy_oz=Decimal("32.1507"),
            melt_value_unit=Decimal("1030.00"),
        )
        is None
    )
