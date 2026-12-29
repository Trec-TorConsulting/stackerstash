"""Tests for kb-fix-4: strict reference matching & shared cross-platform parity cases."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from apps.catalog.reference_catalog import (
    clear_static_reference_snapshot_cache,
    match_static_reference,
)
from apps.catalog.reference_data.banknote_guru import lookup_star_note_run
from apps.catalog.reference_matching import (
    build_coin_master_index,
    detect_banknote_catalog_query,
    is_unmarked_philadelphia_era,
    lookup_coin_master_candidate,
    match_card_candidates,
    variety_mint_matches,
)
from apps.catalog.reference_models import StaticBanknoteSpec, StaticCardSpec
from apps.catalog.spot_checks import build_spot_checks

ROOT = Path(__file__).resolve().parents[2]
CASES = json.loads((ROOT / "data/corpus/reference_matching_cases.json").read_text(encoding="utf-8"))


def test_shared_variety_mint_cases():
    for case in CASES["variety_mint_cases"]:
        assert (
            variety_mint_matches(
                case["row_mint"],
                case["cand_mint"],
                series=case["series"],
                year=case["year"],
            )
            is case["expected"]
        ), case["id"]


def test_shared_unmarked_era_cases():
    for case in CASES["unmarked_era_cases"]:
        assert is_unmarked_philadelphia_era(case["series"], case["year"]) is case["expected"], case["id"]


def test_shared_coin_lookup_cases_and_order_independence():
    for case in CASES["coin_lookup_cases"]:
        idx_fwd = build_coin_master_index(case["rows"])
        idx_rev = build_coin_master_index(list(reversed(case["rows"])))
        hit_fwd = lookup_coin_master_candidate(idx_fwd, **case["query"])
        hit_rev = lookup_coin_master_candidate(idx_rev, **case["query"])
        assert (hit_fwd["original_mintage"] if hit_fwd else None) == case["expected_mintage"], case["id"]
        assert (hit_rev["original_mintage"] if hit_rev else None) == case["expected_mintage"], case["id"]

    # Explicit qualifier disambiguates duplicates
    idx = build_coin_master_index(
        [
            {"series_name": "Standing Liberty Quarter", "year": 1917, "mint_mark": "P", "variety": "Type 1", "original_mintage": 8740000},
            {"series_name": "Standing Liberty Quarter", "year": 1917, "mint_mark": "P", "variety": "Type 2", "original_mintage": 13880000},
        ]
    )
    t2 = lookup_coin_master_candidate(idx, series="Standing Liberty Quarter", title="1917 Type 2 SLQ", year=1917, mint_mark="P")
    assert t2 is not None and t2["original_mintage"] == 13880000


def test_shared_card_lookup_cases():
    for case in CASES["card_lookup_cases"]:
        hit = match_card_candidates(case["candidates"], **case["query"])
        assert (hit["ref_key"] if hit else None) == case["expected_ref_key"], case["id"]


def test_shared_banknote_catalog_cases():
    for case in CASES["banknote_catalog_cases"]:
        system, key = detect_banknote_catalog_query(case["catalog_number"], case["ocr_text"])
        assert system == case["expected_system"], case["id"]
        assert key == case["expected_key"], case["id"]


def test_1983_d_cent_does_not_get_unmarked_1983_ddr_spot_check():
    d_checks = build_spot_checks(
        {"title": "1983-D Lincoln Memorial Cent", "series": "Lincoln Memorial Cent", "year": "1983", "mint_mark": "D"}
    )
    assert not any("1983 doubled die reverse" in c["title"].lower() for c in d_checks)

    p_checks = build_spot_checks(
        {"title": "1983 Lincoln Memorial Cent", "series": "Lincoln Memorial Cent", "year": "1983", "mint_mark": ""}
    )
    assert any("1983 doubled die reverse" in c["title"].lower() for c in p_checks)

    # All-mint mechanical errors marked ANY apply to D mint as well (when undated/generic check matches)
    assert variety_mint_matches("ANY", "D", series="Lincoln Cent", year=1983) is True


@pytest.mark.django_db
def test_shared_star_note_cases():
    for case in CASES["star_note_cases"]:
        StaticBanknoteSpec.objects.filter(record_kind=StaticBanknoteSpec.RecordKind.STAR_RUN).delete()
        for row in case["rows"]:
            StaticBanknoteSpec.objects.create(
                ref_key=row["ref_key"],
                record_kind=StaticBanknoteSpec.RecordKind.STAR_RUN,
                title=f"Federal Reserve Note {row['series']} {row['denomination']} Star",
                series=row["series"],
                denomination=row["denomination"],
                frb_district=row["frb_district"],
                serial_range_start=row["serial_range_start"],
                serial_range_end=row["serial_range_end"],
                print_run_size=row["print_run_size"],
            )
        hit = lookup_star_note_run(**case["query"])
        assert (hit["ref_key"] if hit else None) == case["expected_ref_key"], case["id"]


@pytest.mark.django_db
def test_pick_122_does_not_fall_back_to_friedberg_122():
    clear_static_reference_snapshot_cache()
    StaticBanknoteSpec.objects.all().delete()
    StaticBanknoteSpec.objects.create(
        ref_key="bn_fr_122",
        record_kind=StaticBanknoteSpec.RecordKind.BANKNOTE,
        country="United States",
        title="1901 Legal Tender Note",
        series="1901",
        denomination="$10",
        friedberg_number="Fr. 122",
        pick_number="",
    )
    clear_static_reference_snapshot_cache()
    assert match_static_reference("P-122", {"catalog_number": "P-122"}) is None
    hit = match_static_reference("Fr. 122", {"catalog_number": "Fr. 122"})
    assert hit is not None and hit["key"] == "bn_fr_122"


@pytest.mark.django_db
def test_set_only_query_does_not_return_individual_card():
    clear_static_reference_snapshot_cache()
    StaticCardSpec.objects.all().delete()
    StaticCardSpec.objects.create(
        ref_key="card_only_1",
        card_game="POKEMON",
        set_name="Base Set",
        set_code="XYZ1",
        card_number="4",
        card_name="Charizard",
        release_year=1999,
    )
    clear_static_reference_snapshot_cache()
    assert match_static_reference("XYZ1", {"set_code": "XYZ1"}) is None

    StaticCardSpec.objects.create(
        ref_key="card_idx_xyz1",
        card_game="POKEMON",
        set_name="Base Set",
        set_code="XYZ1",
        card_number="SET_INDEX",
        card_name="Base Set Index",
        release_year=1999,
    )
    clear_static_reference_snapshot_cache()
    hit = match_static_reference("XYZ1", {"set_code": "XYZ1"})
    assert hit is not None and hit["key"] == "card_idx_xyz1"
    assert hit["specs"]["is_set_index"] is True


def test_reference_matching_full_edge_coverage():
    from decimal import Decimal

    from apps.catalog.reference_matching import (
        normalize_frb_district,
        normalize_star_block,
        normalize_star_denomination,
        normalize_star_series,
    )

    # Unmarked Philadelphia eras edge cases
    assert is_unmarked_philadelphia_era("", 1950) is False
    assert is_unmarked_philadelphia_era("American Silver Eagle", 2024) is False
    assert is_unmarked_philadelphia_era("Susan B. Anthony Dollar", 1979) is False
    assert is_unmarked_philadelphia_era("Saint-Gaudens Double Eagle", 1924) is True
    assert is_unmarked_philadelphia_era("Unknown Foreign Series", 1950) is False

    # Coin lookup edge cases (missing year, empty title, qualifier narrowing, identical dups, blank/P symmetry)
    idx = build_coin_master_index(
        [
            {"series_name": "", "year": 1921, "mint_mark": "P"},
            {"series_name": "Morgan Dollar", "year": "bad", "mint_mark": "P"},
            {"series_name": "Morgan Dollar", "year": 1921, "mint_mark": "", "original_mintage": 44690000},
            {"series_name": "Morgan Dollar", "year": 1921, "mint_mark": "P", "original_mintage": 44690000},
            {"series_name": "Standing Liberty Quarter", "year": 1917, "mint_mark": "P", "variety": "Type 1", "original_mintage": 8740000},
            {"series_name": "Standing Liberty Quarter", "year": 1917, "mint_mark": "P", "variety": "Type 1 Proof", "original_mintage": 8740000},
            {"series_name": "Standing Liberty Quarter", "year": 1917, "mint_mark": "P", "variety": "Type 2", "original_mintage": 13880000},
            {"series_name": "Lincoln Cent", "year": 1943, "mint_mark": "P", "variety": "Steel", "original_mintage": 684628670},
        ]
    )
    assert lookup_coin_master_candidate(idx, series="Morgan Dollar", title="no year", year="", mint_mark="") is None
    assert lookup_coin_master_candidate(idx, series="", title="1921", year=1921, mint_mark="") is None
    assert lookup_coin_master_candidate(idx, series="", title="1921 Morgan Dollar", year=1921, mint_mark="P") is not None
    # Qualifier narrows 3 rows to 2 identical-fact rows -> still deterministic
    t1 = lookup_coin_master_candidate(idx, series="Standing Liberty Quarter", title="1917 Type 1 SLQ", year=1917, mint_mark="P")
    assert t1 is not None and t1["original_mintage"] == 8740000
    # Non-matching qualifier keeps full pool -> conflict -> None
    assert lookup_coin_master_candidate(idx, series="Standing Liberty Quarter", title="1917 Silver SLQ", year=1917, mint_mark="P") is None
    # Empty candidate list
    assert lookup_coin_master_candidate(idx, series="Mercury Dime", title="1916-D", year=1916, mint_mark="D") is None
    # Title with empty normalized words and blank-words series entry
    idx_sym = build_coin_master_index([{"series_name": "!!!", "year": 1921, "mint_mark": "P"}])
    idx_sym["series_words"]["sym"] = ""
    assert lookup_coin_master_candidate(idx_sym, series="", title="!!!", year=1921, mint_mark="P") is None
    assert lookup_coin_master_candidate(idx_sym, series="", title="1921 coin", year=1921, mint_mark="P") is None
    # Title with series word mismatch
    assert lookup_coin_master_candidate(idx, series="", title="1943 Unknown Coin", year=1943, mint_mark="P") is None

    # Variety mint edge cases
    assert variety_mint_matches("ANY/D", "S") is True
    assert variety_mint_matches("P", "", series="Morgan Dollar", year=1921) is True
    assert variety_mint_matches("", "P", series="Morgan Dollar", year=1921) is True
    assert variety_mint_matches("PLAIN/D", "P", series="Morgan Dollar", year=1921) is True
    assert variety_mint_matches("P", "D", series="Morgan Dollar", year=1921) is False
    assert variety_mint_matches("D", "P", series="Morgan Dollar", year=1921) is False
    # Blank token with P in marked era
    assert variety_mint_matches(" / ", "P", series="Roosevelt Dime", year=1982) is False
    assert variety_mint_matches("", "", series="Lincoln Cent", year=1983) is True
    assert variety_mint_matches(" / , ", "P", series="Morgan Dollar", year=1921) is True

    # Card lookup edge cases
    assert match_card_candidates([], query_text="anything") is None
    cards = [
        {"ref_key": "idx", "card_game": "POKEMON", "set_name": "Base Set", "set_code": "BS1", "card_number": "SET_INDEX", "card_name": "Base Set"},
        {"ref_key": "c1", "card_game": "FOOTBALL", "set_name": "2024 Topps Chrome", "set_code": "TC24", "card_number": "1", "card_name": "Patrick Mahomes", "release_year": 2024},
        {"ref_key": "c2", "card_game": "POKEMON", "set_name": "Base Set", "set_code": "BS1", "card_number": "4", "card_name": "Charizard", "release_year": 1999},
    ]
    # Case A rejects mismatching set/num, franchise, year, brand
    assert match_card_candidates(cards, set_code="BS1", card_number="99") is None
    assert match_card_candidates(cards, set_code="TC24", card_number="1", card_game="BASEBALL") is None
    assert match_card_candidates(cards, set_code="TC24", card_number="1", year=2023) is None
    assert match_card_candidates(cards, set_code="TC24", card_number="1", brand="Donruss") is None
    assert match_card_candidates(cards, set_code="TC24", card_number="1", query_text="2024 Topps Chrome #1") is not None
    # Case B empty query text
    assert match_card_candidates(cards, query_text="") is None
    # Case B franchise mismatch
    assert match_card_candidates(cards, card_game="MTG", query_text="1999 Charizard Base Set") is None
    # Case B corroborated year + set_code + number + brand (all match)
    hit_b = match_card_candidates(
        cards,
        set_code="TC24",
        year=2024,
        brand="Topps Chrome",
        query_text="2024 Topps Chrome Patrick Mahomes",
    )
    assert hit_b is not None and hit_b["ref_key"] == "c1"
    # Case B corroborated via set_name in query_text
    hit_sn = match_card_candidates(
        cards,
        year=1999,
        query_text="1999 Base Set Charizard",
    )
    assert hit_sn is not None and hit_sn["ref_key"] == "c2"
    # Case B conflicts on set_code, set_name, card_number
    assert match_card_candidates(cards, set_code="OTHER", year=2024, query_text="2024 Topps Chrome Patrick Mahomes") is None
    assert match_card_candidates(cards, set_name="Other Set", year=2024, query_text="2024 Topps Chrome Patrick Mahomes") is None
    assert match_card_candidates(cards, card_number="99", year=2024, query_text="2024 Topps Chrome Patrick Mahomes") is None
    assert match_card_candidates(cards, set_name="2024 Topps Chrome", year=2024, query_text="Patrick Mahomes") is not None
    assert match_card_candidates(cards, card_number="1", year=2024, query_text="2024 Patrick Mahomes") is not None

    # Star note normalizers
    assert normalize_star_series("2017-a") == "2017A"
    assert normalize_star_denomination("") is None
    assert normalize_star_denomination("$") is None
    assert normalize_star_denomination("bad") is None
    assert normalize_star_denomination("1 Dollar") == Decimal("1")
    assert normalize_frb_district("") == ""
    assert normalize_frb_district("Boston") == "A"
    assert normalize_frb_district("2") == "B"
    assert normalize_frb_district("L12") == "L"
    assert normalize_frb_district("ZZ") == "ZZ"
    assert normalize_star_block("a b*") == "AB"

    # Banknote catalog detection edge cases
    assert detect_banknote_catalog_query("", "", pick_number="Pick 12") == ("pick", "P12")
    assert detect_banknote_catalog_query("", "", pick_number="12") == ("pick", "P12")
    assert detect_banknote_catalog_query("", "", friedberg_number="Friedberg 1900") == ("friedberg", "FR1900")
    assert detect_banknote_catalog_query("", "", friedberg_number="1900") == ("friedberg", "FR1900")
    assert detect_banknote_catalog_query("UNKNOWN-99", "") == (None, "")
    assert detect_banknote_catalog_query("", "note Fr. 1600") == ("friedberg", "FR1600")
    assert detect_banknote_catalog_query("", "note P-122") == ("pick", "P122")
    assert detect_banknote_catalog_query("", "no catalog ref") == (None, "")

