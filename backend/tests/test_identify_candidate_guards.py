"""Guards for native-scan identify mistakes seen on live iPhone intakes."""

from __future__ import annotations

from apps.vision.ocr import parse_ocr_numismatic_hints
from apps.vision.services import _normalize_candidate, _sanitize_identify_user_warning


def test_1979_cent_in_2x2_is_memorial_not_anthony_or_bullion():
    cand = _normalize_candidate(
        {
            "category": "FLIPPER",
            "title": "1979-S Susan B. Anthony Dollar Type 2 Proof",
            "year": "1979",
            "denomination": "1 Cent",
            "series": "Lincoln",
            "metal_type": "SILVER",
            "purity": 0.999,
            "weight_value": 1,
            "weight_unit": "OZ_T",
            "mint_mark": "",
            "variety": "Type 2",
            "notes": "handwritten .999 on 2x2",
        }
    )
    assert cand["category"] == "COIN"
    assert cand["metal_type"] == "NONE"
    assert float(cand["purity"]) == 0.0
    assert float(cand["weight_value"] or 0) == 0.0
    assert cand["weight_unit"] == "G"
    assert "Anthony" not in cand["title"]
    assert cand["title"] == "1979 Lincoln Memorial Cent"
    assert cand["series"] == "Lincoln Memorial Cent"
    assert "2x2" in cand["notes"]
    assert "2x2" not in cand["title"]


def test_illegible_mint_does_not_become_s_proof_or_type():
    cand = _normalize_candidate(
        {
            "category": "COIN",
            "title": "1979-S Lincoln Cent Proof Type 1",
            "year": "1979",
            "denomination": "1 Cent",
            "mint_mark": "illegible",
            "variety": "Type 1",
            "metal_type": "GOLD",
            "purity": 0.999,
            "weight_value": 1,
            "weight_unit": "OZ_T",
        }
    )
    assert cand["mint_mark"] == ""
    assert cand["variety"] == ""
    assert "Proof" not in cand["title"]
    assert "-S" not in cand["title"]
    assert cand["title"] == "1979 Lincoln Memorial Cent"
    assert cand["metal_type"] == "NONE"


def test_2x2_note_does_not_replace_the_coin_title():
    cand = _normalize_candidate(
        {
            "category": "FLIPPER",
            "title": "1979 Lincoln Memorial Cent",
            "year": "1979",
            "denomination": "1 Cent",
            "series": "Lincoln Memorial Cent",
            "notes": "",
        }
    )
    assert cand["title"] == "1979 Lincoln Memorial Cent"
    assert "Housed in a 2x2." in cand["notes"]


def test_bullion_flip_without_circulating_denom_keeps_weight():
    cand = _normalize_candidate(
        {
            "category": "FLIPPER",
            "title": "Sunshine Silver Round",
            "metal_type": "SILVER",
            "purity": 0.999,
            "weight_value": 1,
            "weight_unit": "OZ_T",
            "denomination": "",
            "notes": "2x2 .999 FS",
        }
    )
    assert cand["category"] == "COIN"
    assert cand["metal_type"] == "SILVER"
    assert float(cand["weight_value"]) == 1.0
    assert float(cand["purity"]) == 0.999
    assert cand["title"] == "Sunshine Silver Round"


def test_1979_cent_receives_memorial_copper_specs_not_copper_metal():
    cand = _normalize_candidate(
        {
            "category": "COIN",
            "title": "1979 Lincoln Cent",
            "year": "1979",
            "denomination": "1 Cent",
            "series": "Lincoln Memorial",
            "metal_type": "COPPER",
            "purity": 0.95,
            "weight_value": 0.1,
            "weight_unit": "OZ_T",
        }
    )
    assert cand["metal_type"] == "NONE"
    assert cand["gross_weight_grams"] == 3.11
    assert cand["diameter_mm"] == 19.05
    assert cand["composition"] == "95% Copper, 5% Tin/Zinc"

    unresolved = _normalize_candidate(
        {
            "category": "COIN",
            "title": "1982 Lincoln Memorial Cent",
            "year": "1982",
            "denomination": "1 Cent",
            "series": "Lincoln Memorial Cent",
        }
    )
    assert unresolved.get("gross_weight_grams") in (None, "", 0, 0.0)
    assert unresolved["metal_type"] == "NONE"

    named = _normalize_candidate(
        {
            "category": "COIN",
            "title": "1982 Lincoln Memorial Cent copper",
            "year": "1982",
            "denomination": "1 Cent",
            "series": "Lincoln Memorial Cent",
            "notes": "95% copper",
        }
    )
    assert named["gross_weight_grams"] == 3.11
    assert named["metal_type"] == "NONE"

    zinc = _normalize_candidate(
        {
            "category": "COIN",
            "title": "1982 Lincoln Memorial Cent",
            "year": "1982",
            "denomination": "1 Cent",
            "series": "Lincoln Memorial Cent",
            "notes": "copper-plated zinc",
        }
    )
    assert zinc.get("gross_weight_grams") in (None, "", 0, 0.0)
    assert zinc["metal_type"] == "NONE"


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
