"""Tests for kb-content-trading-cards-core and kb-content-trading-cards-expansion."""

from __future__ import annotations

from apps.catalog.trading_cards_reference import (
    CARD_ERROR_AND_ALTERATION_CHECKS,
    CARD_GRADER_STANDARDS,
    extract_card_set_and_number,
    is_complete_set_checklist,
    lookup_card_storage_fit,
    normalize_game_identifier,
    normalize_scryfall_card,
    normalize_tcgdex_card,
    normalize_ygoprodeck_card,
    validate_card_cert_format,
)


def test_normalizers_and_ocr_extraction():
    assert normalize_game_identifier("mtg") == "MAGIC"
    assert normalize_game_identifier("Pokémon") == "POKEMON"
    assert normalize_game_identifier("Yu-Gi-Oh!") == "YUGIOH"

    p = normalize_tcgdex_card({"id": "base1-4", "localId": "4", "name": "Charizard", "set": {"id": "base1", "name": "Base Set"}})
    assert p["game"] == "POKEMON" and p["card_number"] == "4"
    m = normalize_scryfall_card({"id": "abc", "set": "lea", "set_name": "Alpha", "collector_number": "232", "name": "Black Lotus"})
    assert m["set_code"] == "LEA"
    y = normalize_ygoprodeck_card({"id": "89631139", "name": "Blue-Eyes White Dragon", "card_sets": [{"set_code": "LOB-001", "set_name": "Legend of Blue Eyes"}]})
    assert y["set_code"] == "LOB-001"

    assert extract_card_set_and_number("SV01 198/198") == {"set_code": "SV01", "card_number": "198/198"}
    assert extract_card_set_and_number("LOB-EN001") == {"set_code": "LOB", "card_number": "LOB-EN001"}
    assert extract_card_set_and_number("4/102") == {"set_code": "", "card_number": "4/102"}
    assert extract_card_set_and_number("") is None
    assert extract_card_set_and_number("no card number here") is None


def test_completeness_graders_certs_and_storage():
    assert is_complete_set_checklist({"expected_count": 102, "imported_count": 102, "source_verified": True}) is True
    assert is_complete_set_checklist({"expected_count": 102, "imported_count": 10, "source_verified": True}) is False

    assert CARD_GRADER_STANDARDS["PSA"]["front_centering_max"] == "55/45"
    assert validate_card_cert_format("PSA", "12345678") is True
    assert validate_card_cert_format("PSA", "BAD") is False
    assert validate_card_cert_format("UNKNOWN", "12345") is False

    assert lookup_card_storage_fit("JAPANESE")["width_mm"] == 59.0
    assert "130pt" in lookup_card_storage_fit("RELIC_THICK", 130)["recommended_holder"]
    assert "TRIMMING" in CARD_ERROR_AND_ALTERATION_CHECKS
