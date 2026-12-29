"""Tests for kb-content-world-coins-core and kb-content-world-coins-expansion."""

from __future__ import annotations

import pytest

from apps.catalog.world_coinage_reference import (
    convert_calendar_year,
    decode_ancient_legend_attested,
    get_provider_cache_ttl_days,
    lookup_world_silver_purities,
    normalize_non_western_numerals,
    parse_nomisma_linked_record,
    resolve_issuer_from_legend,
)


def test_numerals_and_calendars():
    assert normalize_non_western_numerals("١٤٤٥") == "1445"
    assert normalize_non_western_numerals("۱۴۰۳") == "1403"
    assert convert_calendar_year("HIJRI", 1445) in {2023, 2024}
    assert convert_calendar_year("SHAMSI", 1403) == 2024
    assert convert_calendar_year("THAI_BE", 2567) == 2024
    assert convert_calendar_year("ROC", 113) == 2024
    assert convert_calendar_year("JAPANESE_ERA", 6, era="REIWA") == 2024
    assert convert_calendar_year("HEBREW", 5784) == 2024
    assert convert_calendar_year("ETHIOPIAN", 2017) == 2024
    with pytest.raises(ValueError, match="Japanese era"):
        convert_calendar_year("JAPANESE_ERA", 1, era="BAD")
    with pytest.raises(ValueError, match="Unsupported calendar"):
        convert_calendar_year("UNKNOWN", 100)


def test_silver_schedules_legends_ancient_and_cache():
    ca_1967 = lookup_world_silver_purities("Canada", 1967)
    assert ca_1967[0]["purities"] == ["0.800", "0.500"]
    assert lookup_world_silver_purities("United Kingdom", 1920)[0]["purities"] == ["0.925", "0.500"]
    assert lookup_world_silver_purities("Australia", 1946)[0]["purities"] == ["0.500"]
    assert lookup_world_silver_purities("Mexico", 1930)[0]["purities"] == ["0.720"]
    assert lookup_world_silver_purities("Germany", 1960)[0]["purities"] == ["0.625"]
    assert lookup_world_silver_purities("Switzerland", 1960)[0]["purities"] == ["0.835"]

    assert resolve_issuer_from_legend("HELVETIA 1960") == "Switzerland"
    assert resolve_issuer_from_legend("BUNDESREPUBLIK DEUTSCHLAND") == "Germany"
    assert resolve_issuer_from_legend("日本国") == "Japan"
    assert resolve_issuer_from_legend("MYSTERY TOKEN") is None

    hits = decode_ancient_legend_attested("IMP CAES AVG S C")
    assert any(h["ambiguous"] == "true" for h in hits)
    assert any(h["expansion"] == "Senatus Consulto" for h in hits)

    rec = parse_nomisma_linked_record("OCRE", {"id": "ric.1.aug.1a", "title": "Augustus Denarius"})
    assert rec["attribution"] == "American Numismatic Society — OCRE"
    with pytest.raises(ValueError, match="Unsupported Nomisma"):
        parse_nomisma_linked_record("BAD", {})

    assert get_provider_cache_ttl_days("OCRE") == 90
    assert get_provider_cache_ttl_days("ECB") == 1
    assert get_provider_cache_ttl_days("OTHER") == 30
