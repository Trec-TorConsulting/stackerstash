from __future__ import annotations

from apps.catalog.reference_data.grading import (
    detect_slab_generation,
    parse_details_grade,
)


def test_expanded_slab_generations():
    gen_blue = detect_slab_generation("PCGS Blue Label Gen 4")
    assert gen_blue is not None
    assert gen_blue["generation"] == "Gen 4 (Blue Label)"

    gen_gold_shield = detect_slab_generation("PCGS Gold Shield NFC")
    assert gen_gold_shield is not None
    assert "Gold Shield" in gen_gold_shield["generation"]

    gen_edgeview = detect_slab_generation("NGC EdgeView MS69")
    assert gen_edgeview is not None
    assert gen_edgeview["service"] == "NGC"

    gen_soapbox = detect_slab_generation("ANACS Soapbox MS64")
    assert gen_soapbox is not None
    assert gen_soapbox["service"] == "ANACS"
    assert gen_soapbox["premium_tier"] == "MEDIUM_HIGH"

    gen_sample = detect_slab_generation("PCGS Sample Slab")
    assert gen_sample is not None
    assert gen_sample["premium_tier"] == "COLLECTIBLE"


def test_parse_details_grade():
    d1 = parse_details_grade("UNC DETAILS", "Cleaned")
    assert d1["is_details_grade"] is True
    assert d1["details_reason"] == "Cleaned"

    d2 = parse_details_grade("Genuine", "Questionable Color")
    assert d2["is_details_grade"] is True
    assert d2["details_reason"] == "Questionable Color"

    d3 = parse_details_grade("MS-65", "CAC")
    assert d3["is_details_grade"] is False
    assert d3["details_reason"] is None
