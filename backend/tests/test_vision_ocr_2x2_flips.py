from __future__ import annotations

from apps.catalog.image_processing import _prefer_centered_circle
from apps.vision.ocr import parse_2x2_collector_shorthand, parse_ocr_numismatic_hints


def test_parse_2x2_collector_shorthand():
    parsed = parse_2x2_collector_shorthand("1921-S Morgan Dollar VF-20 VAM-1A $45.00")
    assert parsed["estimated_grade"] == "VF-20"
    assert parsed["variety"] == "VAM-1A"
    assert parsed["tag_price_usd"] == "45.00"


def test_ocr_distinguishes_pvc_vs_mylar_2x2_flips():
    hints_pvc = parse_ocr_numismatic_hints("1943-S Lincoln Cent 2x2 PVC Vinyl Flip VF-20")
    assert hints_pvc["holder_type"] == "PLASTIC_2X2_PVC"
    assert hints_pvc["holder_material"] == "PVC"
    assert hints_pvc["pvc_risk"] is True
    assert hints_pvc["estimated_grade"] == "VF-20"

    hints_mylar = parse_ocr_numismatic_hints("1964 Kennedy Half Dollar Saflip Mylar 2x2 AU-58")
    assert hints_mylar["holder_type"] == "PLASTIC_2X2_MYLAR"
    assert hints_mylar["holder_material"] == "MYLAR"
    assert hints_mylar["pvc_risk"] is False


def test_double_pocket_flip_circle_preferred():
    # Unfolded 2:1 horizontal double-pocket flip (400x200) with coin centered in left pocket (100, 100)
    rect = (200.0, 100.0, 400.0, 200.0, 0.0)
    coin_circle = (100, 100, 55)
    assert _prefer_centered_circle(coin_circle, rect) is True
