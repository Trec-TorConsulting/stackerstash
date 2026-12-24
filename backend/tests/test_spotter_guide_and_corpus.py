"""Tests for compiled 15-sheet static corpus, spotter guide pack, spot_checks, and offline API."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

from apps.catalog.models import StaticNumismaticSpec
from apps.catalog.reference_catalog import match_static_reference
from apps.catalog.reference_sync import seed_static_reference_catalog
from apps.catalog.spot_checks import attach_spot_checks_to_candidate, build_spot_checks

COMPILED_DIR = Path(__file__).resolve().parents[1] / "apps" / "catalog" / "fixtures" / "reference" / "compiled"


def test_compiled_bundle_integrity_and_sqlite_queryable():
    manifest_path = COMPILED_DIR / "manifest.json"
    assert manifest_path.exists()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["source_workbook_count"] == 15
    assert manifest["total_source_rows"] == 667
    assert len(manifest["chunks"]) == 14

    sqlite_path = COMPILED_DIR / manifest["sqlite"]["file"]
    assert sqlite_path.exists()
    actual_sq_hash = hashlib.sha256(sqlite_path.read_bytes()).hexdigest()
    assert actual_sq_hash == manifest["sqlite"]["sha256"]

    conn = sqlite3.connect(str(sqlite_path))
    try:
        for name, meta in manifest["chunks"].items():
            chunk_path = COMPILED_DIR / meta["file"]
            assert chunk_path.exists()
            raw = chunk_path.read_bytes()
            assert hashlib.sha256(raw).hexdigest() == meta["sha256"]
            count = conn.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
            assert count == meta["row_count"]
            assert count > 0
    finally:
        conn.close()


@pytest.mark.django_db
def test_spotter_pack_coverage_and_key_tiers():
    counts = seed_static_reference_catalog()
    assert counts["numismatics"] >= 1000
    assert counts["banknotes"] >= 30

    required_varieties = [
        "us_spot_lincoln_1944_steel",
        "us_spot_lincoln_1969_s_ddo",
        "us_spot_lincoln_1982_d_small_date_copper",
        "us_spot_lincoln_1983_ddr",
        "us_spot_lincoln_1984_doubled_ear",
        "us_spot_lincoln_1992_close_am",
        "us_spot_lincoln_1992_d_close_am",
        "us_spot_lincoln_1995_ddo",
        "us_spot_lincoln_1998_wide_am",
        "us_spot_lincoln_1999_wide_am",
        "us_spot_lincoln_2000_wide_am",
        "us_spot_jefferson_1939_doubled_monticello",
        "us_spot_jefferson_1942_d_horiz_d",
        "us_spot_jefferson_1943_p_3_over_2",
        "us_spot_jefferson_1949_d_over_s",
        "us_spot_jefferson_1954_s_over_d",
        "us_spot_jefferson_1971_no_s_proof",
        "us_spot_jefferson_2005_d_speared_bison",
        "us_spot_roosevelt_1982_no_p",
        "us_spot_roosevelt_1968_no_s_proof",
        "us_spot_roosevelt_1970_no_s_proof",
        "us_spot_roosevelt_1975_no_s_proof",
        "us_spot_roosevelt_1983_no_s_proof",
        "us_spot_sq_1999_p_delaware_spitting_horse",
        "us_spot_sq_2004_d_wi_extra_leaf_high",
        "us_spot_sq_2004_d_wi_extra_leaf_low",
        "us_spot_sq_2005_p_kansas_in_god_we_rust",
        "us_spot_sq_2005_p_mn_extra_tree",
        "us_spot_sq_2005_d_mn_extra_tree",
        "us_spot_kennedy_1964_accented_hair",
        "us_spot_kennedy_1966_no_fg",
        "us_spot_kennedy_1972_d_no_fg",
        "us_spot_kennedy_1974_d_ddo",
        "us_spot_kennedy_1982_p_no_fg",
    ]
    for rk in required_varieties:
        obj = StaticNumismaticSpec.objects.get(ref_key=rk)
        assert obj.item_kind == "VARIETY"
        assert len((obj.extra_specs or {}).get("diagnostics") or []) >= 1

    required_key_tiers = [
        "us_jefferson_1938_d",
        "us_jefferson_1938_s",
        "us_jefferson_1939_d",
        "us_jefferson_1939_s",
        "us_jefferson_1950_d",
        "us_mercury_1919_d",
        "us_mercury_1919_s",
        "us_roosevelt_1996_w",
        "us_kennedy_1987_p",
        "us_kennedy_1987_d",
        "us_atb_2019_w",
        "us_atb_2020_w",
    ]
    for rk in required_key_tiers:
        obj = StaticNumismaticSpec.objects.get(ref_key=rk)
        assert obj.is_key_date is True
        assert (obj.extra_specs or {}).get("key_tier") in {"KEY_DATE", "SEMI_KEY"}


@pytest.mark.django_db
def test_spot_checks_for_key_transitions_and_varieties():
    seed_static_reference_catalog()

    # 1944 cent -> magnet + 2.7 g vs 3.11 g
    c1944 = match_static_reference("1944 LINCOLN WHEAT CENT", {"year": "1944"})
    assert c1944 is not None
    txt44 = json.dumps(c1944["specs"]["spot_checks"]).lower()
    assert "magnet" in txt44 and "2.70" in txt44 and "3.11" in txt44

    # 1982 cent -> 3.11 g copper vs 2.50 g zinc + small/large date
    checks82 = build_spot_checks({"title": "1982 Lincoln Memorial Cent", "series": "Lincoln Memorial Cent", "denomination": "1 Cent", "year": "1982", "country": "United States"})
    txt82 = json.dumps(checks82).lower()
    assert "3.11" in txt82 and "2.50" in txt82 and "small date" in txt82

    # 1943 war nickel -> large mint mark above Monticello + 35% silver
    checks43n = build_spot_checks({"title": "1943-P Jefferson War Nickel", "series": "Jefferson Nickel", "denomination": "5 Cents", "year": "1943", "mint_mark": "P", "country": "United States"})
    txt43n = json.dumps(checks43n).lower()
    assert "monticello" in txt43n and "35%" in txt43n

    # 2004-D Wisconsin quarter -> Extra Leaf High & Low
    checks_wi = build_spot_checks({"title": "2004-D Wisconsin State Quarter", "series": "50 State Quarters", "denomination": "25 Cents", "year": "2004", "mint_mark": "D", "country": "United States"})
    txt_wi = json.dumps(checks_wi).lower()
    assert "extra leaf" in txt_wi

    # 1982 Roosevelt dime -> No P
    checks_dime = build_spot_checks({"title": "1982-P Roosevelt Dime", "series": "Roosevelt Dime", "denomination": "10 Cents", "year": "1982", "mint_mark": "P", "country": "United States"})
    assert any("no p" in c["title"].lower() or "no p" in json.dumps(c).lower() for c in checks_dime)

    # 1878 Morgan dollar -> Top 100 VAM spot checks + PMD check
    checks_morg = build_spot_checks({"title": "1878 Morgan Silver Dollar", "series": "Morgan Dollar", "denomination": "$1", "year": "1878", "mint_mark": "P", "country": "United States"})
    assert any(c["kind"] == "VARIETY" and "vam" in c["catalog_code"].lower() for c in checks_morg)

    # Unknown / empty item -> empty list, no error
    assert build_spot_checks({}) == []

    # attach_spot_checks_to_candidate hydrates spot_checks & variety_candidates
    cand = {"title": "2005-D Jefferson Nickel", "series": "Jefferson Nickel", "denomination": "5 Cents", "year": "2005", "mint_mark": "D"}
    attach_spot_checks_to_candidate(cand)
    assert len(cand["spot_checks"]) >= 1
    assert any("bison" in json.dumps(c).lower() for c in cand["spot_checks"])


@pytest.mark.django_db
def test_offline_bundle_api_allowlist(api_client, user_a):
    _, _, token_a = user_a
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token_a}"}

    m = api_client.get("/api/v1/catalog/reference/offline-manifest", **headers)
    assert m.status_code == 200
    body = m.json()
    assert "varieties_errors" in body["chunks"]

    chunk = api_client.get("/api/v1/catalog/reference/offline-chunk/varieties_errors", **headers)
    assert chunk.status_code == 200
    assert isinstance(chunk.json(), list)
    assert len(chunk.json()) >= 100

    bad = api_client.get("/api/v1/catalog/reference/offline-chunk/not_a_real_chunk", **headers)
    assert bad.status_code == 404

    trav = api_client.get("/api/v1/catalog/reference/offline-chunk/..%2Fmanifest", **headers)
    assert trav.status_code == 404
