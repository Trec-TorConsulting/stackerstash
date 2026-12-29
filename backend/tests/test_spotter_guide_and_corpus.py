"""Tests for relational static corpus pipeline, data/corpus hygiene, spot_checks, offline API, and static_ref_key."""

from __future__ import annotations

import gzip
import hashlib
import importlib.util
import json
import sqlite3
from pathlib import Path

import pytest

from apps.catalog.hydration import hydrate_from_static_match
from apps.catalog.models import CollectionItem, StaticNumismaticSpec
from apps.catalog.reference_catalog import match_static_reference
from apps.catalog.reference_sync import seed_static_reference_catalog
from apps.catalog.spot_checks import attach_spot_checks_to_candidate, build_spot_checks

ROOT = Path(__file__).resolve().parents[2]
CORPUS_DIR = ROOT / "data" / "corpus"
COMPILED_DIR = Path(__file__).resolve().parents[1] / "apps" / "catalog" / "fixtures" / "reference" / "compiled"
COMPILER_SCRIPT = ROOT / "scripts" / "compile_static_corpus.py"


def _load_compiler():
    spec = importlib.util.spec_from_file_location("compile_static_corpus", COMPILER_SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_clean_checkout_compile_relational_sqlite_and_hygiene(tmp_path: Path):
    """Proves compiler runs strictly from data/corpus/ with zero Inputs/ dependency."""
    mod = _load_compiler()
    build_dir = tmp_path / "build"
    rt_dir = tmp_path / "compiled"
    manifest = mod.compile_corpus(
        corpus_dir=CORPUS_DIR,
        build_dir=build_dir,
        compiled_dir=rt_dir,
        skip_packs=True,
    )

    assert manifest["schema_version"] == "2.0.0"
    assert manifest["source_table_count"] == 16
    assert manifest["total_rows"] >= 700
    assert not (COMPILED_DIR / "stackerstash_corpus.sqlite").exists()

    sqlite_path = build_dir / manifest["sqlite"]["file"]
    gz_path = build_dir / manifest["sqlite"]["gzip_file"]
    assert sqlite_path.exists()
    assert gz_path.exists()
    assert hashlib.sha256(sqlite_path.read_bytes()).hexdigest() == manifest["sqlite"]["sha256"]
    assert hashlib.sha256(gz_path.read_bytes()).hexdigest() == manifest["sqlite"]["gzip_sha256"]
    assert gzip.decompress(gz_path.read_bytes()) == sqlite_path.read_bytes()

    for _name, meta in manifest["chunks"].items():
        chunk_path = build_dir / meta["file"]
        assert chunk_path.exists()
        assert hashlib.sha256(chunk_path.read_bytes()).hexdigest() == meta["sha256"]
        assert meta["row_count"] > 0

    conn = sqlite3.connect(str(sqlite_path))
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        assert conn.execute("PRAGMA foreign_key_check;").fetchall() == []

        # Core typed relational tables (not payload_json blobs)
        for tbl in ("coin_master_catalog", "metallurgy_specs", "varieties_and_errors", "slab_and_barcode_rules"):
            cols = [r[1] for r in conn.execute(f'PRAGMA table_info("{tbl}")').fetchall()]
            assert "payload_json" not in cols
            assert len(cols) >= 10

        # Part 8 world/ancient keywords & diagnostics populated
        empty_wa = conn.execute(
            "SELECT COUNT(*) FROM world_ancient WHERE TRIM(ocr_keywords) = '' OR TRIM(diagnostics) = ''"
        ).fetchone()[0]
        assert empty_wa == 0

        # Part 9 NOTE-GB-001 (1/2 Goldback = 0.0005 ozt)
        gb_backing = conn.execute(
            "SELECT gold_or_silver_backing FROM banknotes WHERE record_id = 'NOTE-GB-001'"
        ).fetchone()[0]
        assert "0.0005" in gb_backing

        # Part 7 repaired bullion rows
        brit_markers = conn.execute(
            "SELECT genuine_die_markers FROM counterfeit_diagnostics WHERE diagnostic_id = 'DIAG_BUL_BRITANNIA_AU'"
        ).fetchone()[0]
        assert "surface wave animation" in brit_markers

        # Part 14 WALLET_SNAP_25X1G consistent & no scientific notation
        ws_row = conn.execute(
            "SELECT labeled_weight, exact_grams FROM fractional_cards WHERE item_id = 'WALLET_SNAP_25X1G'"
        ).fetchone()
        assert ws_row == ("25x1", "25.0")

        # Part 15 repaired rows & 2000-P Cheerios
        sba_keys = conn.execute(
            "SELECT key_slots FROM collector_sets WHERE set_id = 'SET-US-1D-SBA-SAC'"
        ).fetchone()[0]
        assert "2000-P Cheerios" in sba_keys and "2000-W Cheerios" not in sba_keys
        pkm_slots = conn.execute(
            "SELECT years_covered, total_slots FROM collector_sets WHERE set_id = 'SET-TCG-PKM-BASE'"
        ).fetchone()
        assert pkm_slots == ("1999", "102")

        # Extended row 57 DEALER_OPS repaired
        dlr_text = conn.execute(
            "SELECT diagnostic_or_rule_text FROM dealer_rules WHERE category_code = 'DLR-HOLD'"
        ).fetchone()[0]
        assert "municipal hold periods" in dlr_text

        # Zero static USD price columns in varieties_and_errors & clean integer years
        var_cols = [r[1].lower() for r in conn.execute("PRAGMA table_info('varieties_and_errors')").fetchall()]
        assert not any("usd" in c or "price" in c for c in var_cols)
        assert conn.execute("SELECT COUNT(*) FROM slab_and_barcode_rules").fetchone()[0] == 13
    finally:
        conn.close()


@pytest.mark.django_db
def test_compiled_runtime_manifest_integrity():
    manifest_path = COMPILED_DIR / "manifest.json"
    assert manifest_path.exists()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["schema_version"] == "2.0.0"
    assert "sqlite" not in manifest  # binary .sqlite is NOT committed inside backend fixtures
    for meta in manifest["chunks"].values():
        chunk_path = COMPILED_DIR / meta["file"]
        assert chunk_path.exists()
        assert hashlib.sha256(chunk_path.read_bytes()).hexdigest() == meta["sha256"]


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

    c1944 = match_static_reference("1944 LINCOLN WHEAT CENT", {"year": "1944"})
    assert c1944 is not None
    txt44 = json.dumps(c1944["specs"]["spot_checks"]).lower()
    assert "magnet" in txt44 and "2.70" in txt44 and "3.11" in txt44

    checks82 = build_spot_checks({"title": "1982 Lincoln Memorial Cent", "series": "Lincoln Memorial Cent", "denomination": "1 Cent", "year": "1982", "country": "United States"})
    txt82 = json.dumps(checks82).lower()
    assert "3.11" in txt82 and "2.50" in txt82 and "small date" in txt82

    checks43n = build_spot_checks({"title": "1943-P Jefferson War Nickel", "series": "Jefferson Nickel", "denomination": "5 Cents", "year": "1943", "mint_mark": "P", "country": "United States"})
    txt43n = json.dumps(checks43n).lower()
    assert "monticello" in txt43n and "35%" in txt43n

    checks_wi = build_spot_checks({"title": "2004-D Wisconsin State Quarter", "series": "50 State Quarters", "denomination": "25 Cents", "year": "2004", "mint_mark": "D", "country": "United States"})
    assert "extra leaf" in json.dumps(checks_wi).lower()

    checks_dime = build_spot_checks({"title": "1982-P Roosevelt Dime", "series": "Roosevelt Dime", "denomination": "10 Cents", "year": "1982", "mint_mark": "P", "country": "United States"})
    assert any("no p" in c["title"].lower() or "no p" in json.dumps(c).lower() for c in checks_dime)

    checks_morg = build_spot_checks({"title": "1878 Morgan Silver Dollar", "series": "Morgan Dollar", "denomination": "$1", "year": "1878", "mint_mark": "P", "country": "United States"})
    assert any(c["kind"] == "VARIETY" and "vam" in c["catalog_code"].lower() for c in checks_morg)

    assert build_spot_checks({}) == []

    cand = {"title": "2005-D Jefferson Nickel", "series": "Jefferson Nickel", "denomination": "5 Cents", "year": "2005", "mint_mark": "D"}
    attach_spot_checks_to_candidate(cand)
    assert len(cand["spot_checks"]) >= 1
    assert any("bison" in json.dumps(c).lower() for c in cand["spot_checks"])


@pytest.mark.django_db
def test_static_ref_key_column_filter_and_hydration(api_client, user_a):
    _, ws_a, token_a = user_a
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token_a}"}

    item1 = CollectionItem.objects.create(
        workspace=ws_a,
        title="1921-D Morgan Dollar",
        category="COIN",
        static_ref_key="us_morgan_1921_d",
    )
    item2 = CollectionItem.objects.create(
        workspace=ws_a,
        title="1964 Kennedy Half",
        category="COIN",
    )

    # Hydration writes dedicated column while keeping catalog_numbers backwards compatibility.
    hydrate_from_static_match(
        item2,
        {"matched": True, "key": "us_kennedy_1964", "candidate": {}, "specs": {}},
        save=True,
    )
    item2.refresh_from_db()
    assert item2.static_ref_key == "us_kennedy_1964"
    assert item2.catalog_numbers["static_ref_key"] == "us_kennedy_1964"

    resp = api_client.get("/api/v1/catalog/items?static_ref_key=us_morgan_1921_d", **headers)
    assert resp.status_code == 200
    ids = [r["id"] for r in resp.json()]
    assert ids == [str(item1.id)]

    # Verify composite index is declared on model Meta.
    idx_names = {idx.name for idx in CollectionItem._meta.indexes}
    assert "cat_item_ws_static_ref_idx" in idx_names


@pytest.mark.django_db
def test_offline_bundle_api_allowlist(api_client, user_a):
    _, _, token_a = user_a
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token_a}"}

    m = api_client.get("/api/v1/catalog/reference/offline-manifest", **headers)
    assert m.status_code == 200
    body = m.json()
    assert "varieties_errors" in body["chunks"]
    assert "slab_and_barcode_rules" in body["chunks"]

    chunk = api_client.get("/api/v1/catalog/reference/offline-chunk/varieties_errors", **headers)
    assert chunk.status_code == 200
    assert isinstance(chunk.json(), list)
    assert len(chunk.json()) >= 36
    assert all(r.get("citation_publisher") and r.get("citation_locator") for r in chunk.json())

    bad = api_client.get("/api/v1/catalog/reference/offline-chunk/not_a_real_chunk", **headers)
    assert bad.status_code == 404

    trav = api_client.get("/api/v1/catalog/reference/offline-chunk/..%2Fmanifest", **headers)
    assert trav.status_code == 404
