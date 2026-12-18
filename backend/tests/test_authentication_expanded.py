from __future__ import annotations

from apps.catalog.reference_data.authentication import (
    PING_FREQUENCIES_HZ,
    get_authentication_profile,
)


def test_expanded_ping_frequencies_and_counterfeit_alerts():
    for key in (
        "AMERICAN_GOLD_BUFFALO_1OZ",
        "BRITISH_SILVER_BRITANNIA_1OZ",
        "MEXICAN_SILVER_LIBERTAD_1OZ",
        "AUSTRIAN_SILVER_PHILHARMONIC_1OZ",
        "AMERICAN_GOLD_EAGLE_1_10OZ",
        "PEACE_SILVER_DOLLAR",
    ):
        assert key in PING_FREQUENCIES_HZ

    prof_trade = get_authentication_profile("1877-CC Trade Dollar")
    assert prof_trade["has_counterfeit_alert"] is True
    assert "27.22g" in " ".join(prof_trade["counterfeit_alert"]["diagnostics"])

    prof_gold = get_authentication_profile("1924 Saint-Gaudens Double Eagle")
    assert prof_gold["has_counterfeit_alert"] is True

    prof_buffalo = get_authentication_profile("American Gold Buffalo 1 oz")
    assert prof_buffalo["ping_specs"] is not None
    assert prof_buffalo["ping_specs"]["f1_fundamental_hz"] == 7450
