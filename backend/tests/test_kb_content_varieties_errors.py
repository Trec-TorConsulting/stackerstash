"""Tests for kb-content-varieties-errors-core and kb-content-varieties-errors-expansion."""

from __future__ import annotations

from apps.catalog.varieties_reference import (
    BULLION_SURFACE_DIAGNOSTICS,
    MINT_ERROR_TAXONOMY,
    evaluate_designation_eligibility,
    normalize_attribution_code,
    parse_details_grade_canonical,
    validate_overlay_coordinates,
)


def test_taxonomy_details_designations_codes_and_overlays():
    assert MINT_ERROR_TAXONOMY["MACHINE_DOUBLING"]["is_mint_error"] is False
    assert MINT_ERROR_TAXONOMY["OFF_CENTER"]["class"] == "STRIKE"
    assert "MILK_SPOTS" in BULLION_SURFACE_DIAGNOSTICS

    d = parse_details_grade_canonical("UNC Details - Cleaned", service="NGC")
    assert d["is_details"] is True and "CLEANED" in d["reasons"]
    straight = parse_details_grade_canonical("MS65", service="PCGS")
    assert straight["is_details"] is False

    assert evaluate_designation_eligibility(service="PCGS", series="Jefferson Nickel", grade_num=65, designation="FS") is True
    assert evaluate_designation_eligibility(service="PCGS", series="Jefferson Nickel", grade_num=55, designation="FS") is False
    assert evaluate_designation_eligibility(service="PCGS", series="Morgan Dollar", grade_num=65, designation="FS") is False
    assert evaluate_designation_eligibility(service="PCGS", series="Silver Eagle", grade_num=69, designation="DCAM", is_proof=False) is False
    assert evaluate_designation_eligibility(service="PCGS", series="Silver Eagle", grade_num=69, designation="DCAM", is_proof=True) is True
    assert evaluate_designation_eligibility(service="UNKNOWN", series="Morgan", grade_num=65, designation="FS") is False

    assert normalize_attribution_code("VAM", "14A") == "VAM-14A"
    assert normalize_attribution_code("VAM", "VAM-14A") == "VAM-14A"
    assert normalize_attribution_code("SNOW", "1") == "S-1"
    assert normalize_attribution_code("VAM", "") == ""

    assert validate_overlay_coordinates({"x": 0.5, "y": 0.4, "radius": 0.08}) is True
    assert validate_overlay_coordinates({"x": 1.5, "y": 0.4}) is False
    assert validate_overlay_coordinates({"y": 0.4}) is False
