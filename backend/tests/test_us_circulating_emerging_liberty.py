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


def test_trump_2026_dollar_slab_not_misidentified_as_emerging_liberty():
    from apps.vision.services import _normalize_candidate

    gemini_raw = {
        "category": "SLAB",
        "title": "2026 President Donald J. Trump $1 NGC MS 65",
        "country": "United States",
        "year": "2026",
        "mint_or_refiner": "NGC",
        "denomination": "$1",
        "series": "President Donald J. Trump",
        "metal_type": "NONE",
        "weight_value": 8.1,
        "weight_unit": "G",
        "purity": 0.0,
        "grading_service": "NGC",
        "cert_number": "8868440-170",
        "grade": "MS 65",
        "ai_confidence": 0.95,
        "notes": (
            "Encapsulated by NGC with certification number 8868440-170, graded MS 65. "
            "Features President Donald J. Trump with dual dates 1776-2026."
        ),
    }

    assert not is_emerging_liberty_dime(
        gemini_raw["title"],
        gemini_raw["notes"],
        gemini_raw["series"],
        gemini_raw["denomination"],
    )
    assert not is_emerging_liberty_dime(
        "1776-2026 S1 President Donald Trump (NGC 8868440-170)",
        "",
    )

    live_ocr = "1776-2026S1\nPresldentDonaldTrump\nMS65\n8868440-170\nNGC\nn.com/verify"
    norm = _normalize_candidate(gemini_raw, ocr_text=live_ocr)
    assert norm["category"] == "SLAB"
    assert norm["title"] == "2026 President Donald J. Trump $1 NGC MS 65"
    assert norm["series"] == "President Donald J. Trump"
    assert norm["denomination"] == "$1"
    assert norm["grading_service"] == "NGC"
    assert norm["cert_number"] == "8868440-170"
    assert norm["grade"] == "MS65"
    assert norm["weight_value"] == 8.1


@pytest.mark.django_db
def test_apply_emerging_liberty_ignores_trump_2026_dollar_slab(user_a):
    _, ws, _ = user_a
    item = CollectionItem.objects.create(
        workspace=ws,
        title="2026 President Donald J. Trump $1 NGC MS 65",
        category="SLAB",
        metal_type="NONE",
        weight_value=Decimal("8.100000"),
        weight_unit="G",
        year="2026",
        denomination="$1",
        series="President Donald J. Trump",
        grading_service="NGC",
        cert_number="8868440-170",
        grade="MS65",
        notes=(
            "Encapsulated by NGC with certification number 8868440-170, graded MS 65. "
            "Features President Donald J. Trump with dual dates 1776-2026."
        ),
    )
    assert apply_emerging_liberty_specs_to_item(item) is False
    item.refresh_from_db()
    assert item.title == "2026 President Donald J. Trump $1 NGC MS 65"
    assert item.category == "SLAB"
    assert item.denomination == "$1"


def test_non_dime_2026_semiquincentennial_and_sets_rejected():
    assert not is_emerging_liberty_dime("2026-S Emerging Liberty Semiquincentennial Proof Set", "")
    assert not is_emerging_liberty_dime("2026 Semiquincentennial Mint Set", "ONE DIME 1776-2026")
    assert not is_emerging_liberty_dime("2026 Semiquincentennial Quarter", "1776-2026")
    assert not is_emerging_liberty_dime("2026 Semiquincentennial Nickel", "1776-2026")


def test_normalize_preserves_slab_category_for_graded_emerging_liberty_dime():
    cand = normalize_us_circulating_candidate(
        {
            "category": "SLAB",
            "title": "Micro Gold Round",
            "notes": "ONE DIME 1776-2026 UNITED STATES",
            "grading_service": "NGC",
            "grade": "MS65",
            "cert_number": "1234567-001",
            "metal_type": "GOLD",
            "weight_value": 0.001,
            "weight_unit": "OZ_T",
        }
    )
    assert cand["category"] == "SLAB"
    assert cand["title"] == "2026 Emerging Liberty Dime"
    assert cand["denomination"] == "10 Cents"


@pytest.mark.django_db
def test_apply_emerging_liberty_preserves_slab_category(user_a):
    _, ws, _ = user_a
    item = CollectionItem.objects.create(
        workspace=ws,
        title="Micro Gold Round",
        notes="ONE DIME 1776-2026 UNITED STATES",
        category="COIN",
        grading_service="NGC",
        grade="MS65",
        cert_number="1234567-001",
        metal_type="GOLD",
    )
    assert apply_emerging_liberty_specs_to_item(item) is True
    assert item.category == "SLAB"
    assert item.title == "2026 Emerging Liberty Dime"


def test_cached_emerging_liberty_poison_rejection():
    from apps.vision.services import _cached_ocr_text_hit_is_safe

    # Poisoned GEMINI & OCR_TEXT cache hits: slabbed as COIN or Trump notes
    poisoned_slab_as_coin = {
        "title": "2026 Emerging Liberty Dime",
        "category": "COIN",
        "grading_service": "NGC",
        "grade": "MS65",
        "denomination": "10 Cents",
        "notes": "2026 United States Semiquincentennial circulating Emerging Liberty Dime.",
    }
    poisoned_trump_notes = {
        "title": "2026 Emerging Liberty Dime",
        "category": "COIN",
        "grading_service": "NONE",
        "denomination": "10 Cents",
        "notes": "Encapsulated by NGC. Features President Donald J. Trump with dual dates 1776-2026.",
    }
    assert _cached_ocr_text_hit_is_safe("GEMINI", poisoned_slab_as_coin) is False
    assert _cached_ocr_text_hit_is_safe("OCR_TEXT", poisoned_slab_as_coin) is False
    assert _cached_ocr_text_hit_is_safe("GEMINI", poisoned_trump_notes) is False
    assert _cached_ocr_text_hit_is_safe("OCR_TEXT", poisoned_trump_notes) is False

    # Legitimate GEMINI cache hits stay accepted
    valid_raw_with_notes = {
        "title": "2026 Emerging Liberty Dime",
        "category": "COIN",
        "grading_service": "NONE",
        "denomination": "10 Cents",
        "notes": "2026 United States Semiquincentennial circulating Emerging Liberty Dime.",
    }
    valid_raw_empty_notes = {
        "title": "2026 Emerging Liberty Dime",
        "category": "COIN",
        "grading_service": "NONE",
        "denomination": "10 Cents",
        "notes": "",
    }
    valid_slab = {
        "title": "2026 Emerging Liberty Dime",
        "category": "SLAB",
        "grading_service": "NGC",
        "grade": "MS65",
        "denomination": "10 Cents",
        "notes": "2026 Emerging Liberty Dime ONE DIME 1776-2026.",
    }
    assert _cached_ocr_text_hit_is_safe("GEMINI", valid_raw_with_notes) is True
    assert _cached_ocr_text_hit_is_safe("GEMINI", valid_raw_empty_notes) is True
    assert _cached_ocr_text_hit_is_safe("GEMINI", valid_slab) is True


def test_emerging_liberty_strips_designer_initials_from_mint():
    from apps.catalog.us_circulating import normalize_us_circulating_candidate

    cand = normalize_us_circulating_candidate(
        {
            "category": "COIN",
            "title": "2026 US Semiquincentennial Dime",
            "country": "United States",
            "year": "2026",
            "mint_or_refiner": "CAC",
            "mint_mark": "CAC",
            "denomination": "ONE DIME",
            "series": "Emerging Liberty Dime",
            "metal_type": "CLAD",
        }
    )
    assert cand["title"] == "2026 Emerging Liberty Dime"
    assert cand["denomination"] == "10 Cents"
    assert cand["metal_type"] == "NONE"
    assert cand["weight_value"] == 2.268
    assert cand["weight_unit"] == "G"
    assert cand["mint_or_refiner"] == "United States Mint"
    assert cand["mint_mark"] == ""


def test_emerging_liberty_catches_american_women_quarter_misread():
    from apps.catalog.us_circulating import normalize_us_circulating_candidate

    cand = normalize_us_circulating_candidate(
        {
            "category": "COIN",
            "title": "American Women Quarters Program",
            "country": "United States",
            "year": "2025",
            "mint_or_refiner": "P",
            "denomination": "ONE DIME",
            "series": "American Women Quarters Program",
            "metal_type": "CLAD",
        }
    )
    assert cand["title"] == "2026 Emerging Liberty Dime"
    assert cand["year"] == "2026"
    assert cand["denomination"] == "10 Cents"
    assert cand["series"] == "Emerging Liberty"
    assert cand["metal_type"] == "NONE"
    assert cand["weight_value"] == 2.268
    assert cand["weight_unit"] == "G"
