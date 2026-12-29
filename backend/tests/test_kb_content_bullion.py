"""Tests for kb-content-bullion-core and kb-content-bullion-expansion."""

from __future__ import annotations

from decimal import Decimal

import pytest

from apps.catalog.bullion_reference import (
    PHYSICAL_PROPERTIES,
    convert_scrap_to_fine_troy_oz,
    evaluate_bullion_compliance_rule,
    evaluate_physical_measurement,
    lookup_bullion_security_features,
    lookup_panda_weight_system,
)


def test_physical_properties_tolerances_and_security():
    assert PHYSICAL_PROPERTIES["GOLD_9999"]["density_g_cm3"] == 19.32
    assert PHYSICAL_PROPERTIES["RHODIUM_999"]["metal"] == "RHODIUM"
    assert evaluate_physical_measurement(31.12, 31.10, 0.05)["passed"] is True
    assert evaluate_physical_measurement(30.50, 31.10, 0.05)["passed"] is False

    assert "Bullion DNA" in " ".join(lookup_bullion_security_features("Canadian Maple Leaf", 2020))
    assert lookup_bullion_security_features("Canadian Maple Leaf", 2010) == []
    assert lookup_bullion_security_features("Unknown", 2024) == []
    assert lookup_panda_weight_system(2015) == "troy_oz"
    assert lookup_panda_weight_system(2016) == "grams"


def test_compliance_rules_and_scrap_conversion():
    ira_ok = evaluate_bullion_compliance_rule("US_IRA", metal="GOLD", fineness=0.9999)
    assert ira_ok["eligible"] is True
    assert "not tax" in ira_ok["notice"]
    assert evaluate_bullion_compliance_rule("US_IRA", metal="GOLD", fineness=0.9167)["eligible"] is False
    assert evaluate_bullion_compliance_rule("UK_CGT", metal="GOLD", fineness=0.9167, country="UK")["eligible"] is True
    assert evaluate_bullion_compliance_rule("OTHER", metal="GOLD", fineness=0.999)["eligible"] is False

    assert convert_scrap_to_fine_troy_oz(10, "DWT", "14K") == Decimal("0.2915")
    assert convert_scrap_to_fine_troy_oz(31.1034768, "G", "0.999") == Decimal("0.9990")
    with pytest.raises(ValueError, match="Unsupported weight unit"):
        convert_scrap_to_fine_troy_oz(1, "STONE", "14K")
