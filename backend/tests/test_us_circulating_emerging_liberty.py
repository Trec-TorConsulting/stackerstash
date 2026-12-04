"""Tests for 2026 Emerging Liberty dime identification (vs micro-gold mis-ID)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from apps.catalog.fractional_metal import normalize_fractional_metal_candidate
from apps.catalog.models import CollectionItem
from apps.catalog.us_circulating import (
    apply_emerging_liberty_specs_to_item,
    is_emerging_liberty_dime,
    normalize_us_circulating_candidate,
)
from apps.vision.ocr import parse_ocr_numismatic_hints


def test_detect_emerging_liberty_from_legends():
    assert is_emerging_liberty_dime(
        "Micro Gold Round",
        "1776-2026 Liberty ONE DIME UNITED STATES OF AMERICA",
    )
    assert is_emerging_liberty_dime("2026 Emerging Liberty Dime", "")
    assert not is_emerging_liberty_dime("1/500 OZT Cannabis Gold", "capsule micro gold")


def test_normalize_overrides_micro_gold_misid():
    cand = normalize_us_circulating_candidate(
        {
            "category": "ROUND",
            "title": "Micro Gold Round - Liberty Head 1776-2024",
            "notes": "Extremely small fractional gold round with 1776-2026 and ONE DIME on reverse",
            "metal_type": "SILVER",
            "weight_value": 0.001,
            "weight_unit": "OZ_T",
            "year": "2024",
            "denomination": "1/1000 oz",
            "series": "Micro Gold",
        }
    )
    assert cand["title"] == "2026 Emerging Liberty Dime"
    assert cand["category"] == "COIN"
    assert cand["year"] == "2026"
    assert cand["series"] == "Emerging Liberty"
    assert cand["denomination"] == "10 Cents"
    assert cand["metal_type"] == "NONE"
    assert cand["weight_value"] == 2.268
    assert cand["weight_unit"] == "G"
    assert cand["diameter_mm"] == 17.91


def test_fractional_normalizer_skips_emerging_liberty():
    cand = {
        "title": "Micro Gold Round - Liberty Head 1776-2024",
        "notes": "ONE DIME eagle 1776-2026 UNITED STATES",
        "metal_type": "SILVER",
        "weight_value": 0.001,
        "weight_unit": "OZ_T",
        "denomination": "1/1000 oz",
        "series": "Micro Gold",
    }
    # US circulating normalize first in production; fractional alone must also no-op
    out = normalize_fractional_metal_candidate(dict(cand))
    assert "fractional_metal_key" not in out
    assert out["weight_value"] == 0.001  # unchanged when circulating detected


def test_ocr_dual_date_and_one_dime():
    hints = parse_ocr_numismatic_hints(
        "LIBERTY 1776 ~ 2026 IN GOD WE TRUST UNITED STATES OF AMERICA ONE DIME E PLURIBUS UNUM"
    )
    assert hints["year"] == "2026"
    assert hints["denomination"] == "10 Cents"
    assert hints["series"] == "Emerging Liberty"
    assert hints["title"] == "2026 Emerging Liberty Dime"
    assert hints["metal_type"] == "NONE"
    assert hints["category"] == "COIN"
    assert hints["weight_value"] == 2.268


@pytest.mark.django_db
def test_apply_emerging_liberty_fixes_vault_item(user_a):
    _, ws, _ = user_a
    item = CollectionItem.objects.create(
        workspace=ws,
        title="Micro Gold Round - Liberty Head 1776-2024",
        category="ROUND",
        metal_type="SILVER",
        weight_value=Decimal("0.001000"),
        weight_unit="OZ_T",
        year="2024",
        denomination="1/1000 oz",
        series="Micro Gold",
        notes="ONE DIME reverse with 1776-2026 dual date",
        market_value_unit=Decimal("0.18"),
        melt_value_unit=Decimal("0.05"),
        attributes={"fractional_metal_key": "1/1000_OZ_T"},
    )
    assert apply_emerging_liberty_specs_to_item(item) is True
    item.save()
    item.refresh_from_db()
    assert item.title == "2026 Emerging Liberty Dime"
    assert item.category == "COIN"
    assert item.year == "2026"
    assert item.metal_type == "NONE"
    assert item.weight_value == Decimal("2.268")
    assert item.diameter_mm == Decimal("17.91")
    assert item.fine_troy_oz == Decimal("0.000000")
    assert item.melt_value_unit == Decimal("0.00")
    assert "fractional_metal_key" not in (item.attributes or {})
