"""Tests for kb-content-us-coins-core and kb-content-us-coins-expansion."""

from __future__ import annotations

from apps.catalog.us_coinage_reference import (
    check_us_issue_validity,
    compute_annual_set_metal_content,
    get_us_2026_schedule,
    parse_us_mint_production_report,
    resolve_edge_type,
    resolve_mint_mark_location,
    resolve_privy_issue,
    resolve_us_mint_facility,
)


def test_us_mint_facilities_and_disambiguation():
    assert resolve_us_mint_facility("D", 1850)["name"] == "Dahlonega Mint"
    assert resolve_us_mint_facility("D", 1950)["name"] == "Denver Mint"
    assert resolve_us_mint_facility("CC", 1878)["name"] == "Carson City Mint"
    assert resolve_us_mint_facility("CC", 1900) is None
    assert resolve_us_mint_facility("", 1921)["name"] == "Philadelphia Mint"
    assert resolve_us_mint_facility("D")["name"] == "Dahlonega Mint"
    assert resolve_us_mint_facility("Z", 2000) is None


def test_issue_validity_and_2026_schedule():
    assert any("No regular federal issue" in w for w in check_us_issue_validity(series="Jefferson Nickel", year=1950, mint_mark="S"))
    assert any("No regular federal issue" in w for w in check_us_issue_validity(series="Washington Quarter", year=1933, mint_mark="P"))
    assert any("not active" in w for w in check_us_issue_validity(series="Morgan Dollar", year=1921, mint_mark="CC"))
    assert any("ended in 2025" in w for w in check_us_issue_validity(series="Lincoln Cent", year=2026, mint_mark="P"))
    assert check_us_issue_validity(series="Lincoln Cent", year=2026, mint_mark="P", finish="PROOF") == []

    sched = get_us_2026_schedule()
    quarters = [s["design"] for s in sched if s["denomination"] == "25 Cents" and s["circulating"]]
    assert quarters == [
        "Mayflower Compact",
        "Revolutionary War",
        "Declaration of Independence",
        "U.S. Constitution",
        "Gettysburg Address",
    ]
    assert all(s["mintage"] is None for s in sched)


def test_identification_fields_privies_sets_and_importer():
    assert resolve_mint_mark_location("Walking Liberty Half", 1916) == "obverse"
    assert resolve_mint_mark_location("Walking Liberty Half", 1921) == "reverse"
    assert resolve_mint_mark_location("Morgan Dollar", 1893) == "reverse"
    assert resolve_mint_mark_location("Lincoln Cent", 1909) == "obverse"
    assert resolve_mint_mark_location("Unknown", 2000) == ""

    assert resolve_edge_type("Saint-Gaudens Double Eagle", 1924) == "lettered"
    assert resolve_edge_type("Presidential Dollar", 2008) == "lettered"
    assert resolve_edge_type("Lincoln Cent", 1955) == "plain"
    assert resolve_edge_type("Morgan Dollar", 1921) == "reeded"
    assert resolve_edge_type("Unknown", 1900) == ""

    assert "V75" in (resolve_privy_issue(2020, "V75") or "")
    assert resolve_privy_issue(2020, "NONE") is None

    totals = compute_annual_set_metal_content(
        [
            {"metal_type": "SILVER", "fine_troy_oz": "0.1808", "quantity": 2},
            {"metal_type": "GOLD", "fine_troy_oz": "0.1000", "quantity": 1},
        ]
    )
    assert totals == {"fine_silver_ozt": "0.3616", "fine_gold_ozt": "0.1000"}

    parsed = parse_us_mint_production_report(
        [
            "bad",
            {"year": 2024, "denomination": "5 Cents", "mint": "D", "mintage": "1,234,567", "status": "final"},
            {"year": "", "denomination": "1 Cent", "mint": "P", "mintage": ""},
        ]
    )
    assert parsed[0]["mintage"] == 1234567
    assert parsed[1]["mintage"] is None
