"""Guards for native-scan identify mistakes seen on live iPhone intakes."""

from __future__ import annotations

from apps.vision.ocr import parse_ocr_numismatic_hints
from apps.vision.services import _normalize_candidate, _sanitize_identify_user_warning


def test_flip_2x2_stays_coin_not_flipper():
    h = parse_ocr_numismatic_hints(
        "2004-S\nSACAGAWEA DOLLAR\nPROOF\nIN 2x2 COIN FLIP\nUNITED STATES OF AMERICA"
    )
    assert h["category"] == "COIN"
    # Packaging cue must not win over the coin itself.
    assert h["category"] != "FLIPPER"
    cand = _normalize_candidate({**h, "category": "FLIPPER", "title": "2004-S Sacagawea Dollar Proof"})
    assert cand["category"] == "COIN"


def test_gold_plated_steel_cent_not_bullion():
    h = parse_ocr_numismatic_hints(
        "1943 GENUINE STEEL WARTIME WHEAT CENT\n24KT GOLD PLATED\nONE CENT"
    )
    assert h["metal_type"] == "NONE"
    assert float(h["purity"] or 0) == 0.0
    cand = _normalize_candidate(
        {
            "title": "1943 Genuine Steel Wartime Wheat Cent 24kt Gold Plated",
            "category": "COIN",
            "metal_type": "GOLD",
            "purity": 0.999,
            "year": "1943",
            "denomination": "1 Cent",
            "notes": "24KT GOLD PLATED packaging",
        }
    )
    assert cand["metal_type"] == "NONE"
    assert float(cand["purity"]) == 0.0


def test_year_range_normalized():
    cand = _normalize_candidate(
        {
            "title": "Silver World War II Nickel",
            "category": "SLAB",
            "year": "1942-1945",
            "denomination": "5 Cents",
            "grading_service": "ICG",
            "metal_type": "SILVER",
            "purity": 0.35,
        }
    )
    assert cand["year"] == "1942"
    assert "1942-1945" in (cand.get("notes") or "")


def test_nickel_title_scrub_25_cents():
    cand = _normalize_candidate(
        {
            "title": "1948-S 25 Cents Jefferson Nickel",
            "category": "SLAB",
            "denomination": "25 Cents",
            "grading_service": "NGC",
            "grade": "MS 65",
            "metal_type": "SILVER",
            "purity": 0.4,
        }
    )
    assert cand["denomination"] == "5 Cents"
    assert "25 Cents" not in cand["title"]
    assert "5 Cents" in cand["title"]


def test_sgc_coin_not_forced_to_card():
    cand = _normalize_candidate(
        {
            "title": "2000-P South Carolina Washington Quarter",
            "category": "SLAB",
            "denomination": "25C",
            "grading_service": "SGC",
            "grade": "MS70",
            "metal_type": "NONE",
            "purity": 0,
        }
    )
    assert cand["category"] == "SLAB"
    assert cand["grading_service"] == "SGC"


def test_buffalo_nickel_not_copper_75():
    cand = _normalize_candidate(
        {
            "title": "Buffalo Nickel No Date",
            "category": "COIN",
            "denomination": "Five Cents",
            "series": "Buffalo Nickel",
            "metal_type": "COPPER",
            "purity": 0.75,
            "weight_value": 5,
            "weight_unit": "G",
        }
    )
    assert cand["metal_type"] == "NONE"
    assert float(cand["purity"]) == 0.0


def test_default_purity_is_zero_not_999():
    cand = _normalize_candidate({"title": "US Nickel Coin", "category": "COIN"})
    assert float(cand["purity"]) == 0.0


def test_user_warning_hides_cascade_telemetry():
    msg = _sanitize_identify_user_warning(
        "No AI vision provider succeeded (Gemini: HTTP 429; OCR fallback skipped: request deadline near Gunicorn timeout).",
        ["Gemini: HTTP 429", "OCR fallback skipped: request deadline near Gunicorn timeout"],
    )
    assert "OCR fallback skipped" not in msg
    assert "429" not in msg
    assert "verify" in msg.lower() or "trouble" in msg.lower()
