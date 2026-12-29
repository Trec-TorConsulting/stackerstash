"""Tests for kb-content-paper-money-core and kb-content-paper-money-expansion."""

from __future__ import annotations

from decimal import Decimal

from apps.catalog.paper_money_reference import (
    NOTE_ERROR_AND_DEFECT_TAXONOMY,
    US_SERIES_PREFIX_LETTERS,
    analyze_serial_scoped,
    lookup_goldback_fine_gold_ozt,
    lookup_us_security_features,
    parse_banknote_grade,
    parse_bep_monthly_star_report,
    validate_euro_serial,
)


def test_bep_importer_and_series_prefixes():
    res = parse_bep_monthly_star_report(
        [
            "bad",
            {"series": "2017A", "denomination": "$1", "district": "b", "serial_start": 1, "serial_end": 320000},
            {"series": "2017A", "denomination": "$1", "district": "c", "serial_start": 0, "serial_end": 0},
        ]
    )
    assert res["reconciled_total"] == 320000
    assert res["runs"][0]["district"] == "B"
    assert "S" in US_SERIES_PREFIX_LETTERS["2025"]


def test_scoped_serials_goldbacks_security_and_grading():
    us_solid = analyze_serial_scoped("B 77777777 *", country="US")
    assert us_solid["is_star_note"] is True
    assert "SOLID" in us_solid["patterns"]
    assert "RADAR" in us_solid["patterns"]

    us_low = analyze_serial_scoped("A 00000042 A", country="US")
    assert "LOW_SERIAL" in us_low["patterns"]

    # Non-US notes never run US FRN rules
    world = analyze_serial_scoped("B 77777777 *", country="CANADA")
    assert world["us_rules_applied"] is False
    assert world["is_star_note"] is False

    # Euro checksum check (X=24, sum digits=29 -> 53 % 9 == 8 -> valid)
    assert validate_euro_serial("X12345678901") is False
    assert validate_euro_serial("SHORT") is False
    # Construct valid Euro serial: X=24 + 0*10 + 2 = 26 -> 26 % 9 == 8
    eu = analyze_serial_scoped("X00000000002", country="EURO")
    assert eu["valid_checksum"] is True
    assert eu["us_rules_applied"] is False

    # 3 Goldback = 0.003 ozt
    assert lookup_goldback_fine_gold_ozt("3") == Decimal("0.003")
    assert lookup_goldback_fine_gold_ozt("1/2") == Decimal("0.0005")
    assert lookup_goldback_fine_gold_ozt("999") is None

    assert "watermark" in lookup_us_security_features(1999)
    assert lookup_us_security_features(1800) == []

    assert parse_banknote_grade("PMG 65 EPQ")["original_paper"] is True
    assert parse_banknote_grade("not-a-grade") is None
    assert "GUTTER_FOLD" in NOTE_ERROR_AND_DEFECT_TAXONOMY
