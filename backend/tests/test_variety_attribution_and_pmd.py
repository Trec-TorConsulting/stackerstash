"""Tests for variety/error attribution columns, normalization, indexes, PMD protection, and corpus hygiene."""

from __future__ import annotations

import gzip
import json
import re
from pathlib import Path

import pytest

from apps.catalog.attribution import (
    normalize_attribution_code,
    safe_normalize_filter_code,
)
from apps.catalog.hydration import hydrate_item_from_sources
from apps.catalog.models import CollectionItem
from apps.catalog.spot_checks import _series_matches, build_spot_checks

ROOT = Path(__file__).resolve().parents[2]
COMPILED_DIR = (
    Path(__file__).resolve().parents[1]
    / "apps"
    / "catalog"
    / "fixtures"
    / "reference"
    / "compiled"
)
SPOTTER_PACK = (
    Path(__file__).resolve().parents[1]
    / "apps"
    / "catalog"
    / "fixtures"
    / "reference"
    / "packs"
    / "numismatics"
    / "us_spotter_guide.json"
)


def _h(token: str, ws=None) -> dict[str, str]:
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if ws is not None:
        headers["HTTP_X_WORKSPACE_ID"] = str(ws)
    return headers


def test_collection_item_attribution_columns_and_indexes():
    field_names = {f.name for f in CollectionItem._meta.concrete_fields}
    for name in (
        "sheldon_number",
        "coneca_number",
        "attribution_status",
        "error_classification",
        "pmd_type",
    ):
        assert name in field_names

    index_names = {idx.name for idx in CollectionItem._meta.indexes}
    for idx_name in (
        "cat_item_ws_fs_num_idx",
        "cat_item_ws_vam_num_idx",
        "cat_item_ws_overton_idx",
        "cat_item_ws_sheldon_idx",
        "cat_item_ws_coneca_idx",
        "cat_item_ws_breen_idx",
        "cat_item_ws_snow_idx",
        "cat_item_ws_err_cls_idx",
        "cat_item_ws_attr_stat_idx",
    ):
        assert idx_name in index_names


@pytest.mark.parametrize(
    "catalog,raw,expected",
    [
        ("fs_number", None, ""),
        ("fs_number", "   #   ", ""),
        ("fs_number", "fs 101", "FS-101"),
        ("fs_number", "101", "FS-101"),
        ("fs_number", "fs", "FS"),
        ("fs_number", "FS\u201301 1955 101", "FS-01-1955-101"),
        ("vam_number", "vam 14a", "VAM-14A"),
        ("vam_number", "14.1", "VAM-14.1"),
        ("vam_number", "VAM", "VAM"),
        ("overton_number", "overton 101", "O-101"),
        ("overton_number", "o 102a", "O-102A"),
        ("overton_number", "o116", "O-116"),
        ("overton_number", "101", "O-101"),
        ("sheldon_number", "sheldon 262", "S-262"),
        ("sheldon_number", "nc 1", "NC-1"),
        ("sheldon_number", "s 1", "S-1"),
        ("sheldon_number", "s48", "S-48"),
        ("sheldon_number", "295", "S-295"),
        ("coneca_number", "ddo 1", "DDO-001"),
        ("coneca_number", "rpm-4a", "RPM-004A"),
        ("coneca_number", "custom var", "CUSTOM-VAR"),
        ("breen_number", "breen 1234", "B-1234"),
        ("breen_number", "b 1234", "B-1234"),
        ("breen_number", "b1234", "B-1234"),
        ("breen_number", "1234", "B-1234"),
        ("snow_number", "snow s1 1", "S1-1"),
        ("snow_number", "s 2", "S-2"),
        ("snow_number", "3", "S-3"),
        ("snow_number", "pt 1", "PT-1"),
        ("snow_number", "other", "OTHER"),
        ("custom", "ab cd", "AB-CD"),
    ],
)
def test_normalize_attribution_code_cases(catalog, raw, expected):
    assert normalize_attribution_code(catalog, raw) == expected


def test_normalize_attribution_code_rejects_bad_input():
    with pytest.raises(ValueError, match="control"):
        normalize_attribution_code("fs_number", "FS\x00101")
    with pytest.raises(ValueError, match="32"):
        normalize_attribution_code("fs_number", "FS-" + "1" * 40)
    assert safe_normalize_filter_code("fs_number", None) == ""
    assert safe_normalize_filter_code("fs_number", "  #fs\u2013101") == "FS-101"
    assert safe_normalize_filter_code("fs_number", "FS\x00" + "1" * 40).startswith("FS")


@pytest.mark.django_db
def test_catalog_api_attribution_crud_filter_sort_search(client, user_a):
    _user, ws, token = user_a
    headers = _h(token, ws.id)

    # Validation errors -> 422
    bad_enum = client.post(
        "/api/v1/catalog/items",
        data=json.dumps(
            {
                "title": "Bad enum",
                "category": "COIN",
                "attribution_status": "INVALID",
                "auto_appraise": False,
            }
        ),
        content_type="application/json",
        **headers,
    )
    assert bad_enum.status_code == 422

    bad_code = client.post(
        "/api/v1/catalog/items",
        data=json.dumps(
            {
                "title": "Bad code",
                "category": "COIN",
                "fs_number": "FS-" + "9" * 40,
                "auto_appraise": False,
            }
        ),
        content_type="application/json",
        **headers,
    )
    assert bad_code.status_code == 422

    # Create attributed Lincoln cent with unnormalized codes
    r1 = client.post(
        "/api/v1/catalog/items",
        data=json.dumps(
            {
                "title": "1955 Lincoln Cent DDO",
                "category": "COIN",
                "year": "1955",
                "fs_number": "fs 101",
                "coneca_number": "ddo 1",
                "breen_number": "breen 2219",
                "snow_number": "s1 1",
                "attribution_status": "confirmed",
                "error_classification": "die_variety",
                "pmd_type": "none",
                "tags": ["cherries"],
                "auto_appraise": False,
            }
        ),
        content_type="application/json",
        **headers,
    )
    assert r1.status_code == 201, r1.content
    d1 = r1.json()
    assert d1["fs_number"] == "FS-101"
    assert d1["coneca_number"] == "DDO-001"
    assert d1["breen_number"] == "B-2219"
    assert d1["snow_number"] == "S1-1"
    assert d1["attribution_status"] == "CONFIRMED"
    assert d1["error_classification"] == "DIE_VARIETY"
    assert d1["specs_provenance"]["fs_number"] == "USER"
    assert d1["specs_provenance"]["attribution_status"] == "USER"

    # Create Overton + Sheldon coin and PMD coin
    r2 = client.post(
        "/api/v1/catalog/items",
        data=json.dumps(
            {
                "title": "1814/3 Capped Bust Half",
                "category": "COIN",
                "year": "1814",
                "overton_number": "overton 101",
                "sheldon_number": "sheldon 1",
                "vam_number": "vam 14",
                "tags": ["cherries"],
                "auto_appraise": False,
            }
        ),
        content_type="application/json",
        **headers,
    )
    assert r2.status_code == 201
    d2 = r2.json()
    assert d2["overton_number"] == "O-101"
    assert d2["sheldon_number"] == "S-1"
    assert d2["vam_number"] == "VAM-14"

    r3 = client.post(
        "/api/v1/catalog/items",
        data=json.dumps(
            {
                "title": "Normal Pocket Change",
                "category": "COIN",
                "year": "1999",
                "auto_appraise": False,
            }
        ),
        content_type="application/json",
        **headers,
    )
    assert r3.status_code == 201
    d3 = r3.json()

    # Patch item to PMD_RULED_OUT
    rp = client.patch(
        f"/api/v1/catalog/items/{d3['id']}",
        data=json.dumps(
            {
                "attribution_status": "PMD_RULED_OUT",
                "error_classification": "PMD",
                "pmd_type": "MACHINE_DOUBLING",
            }
        ),
        content_type="application/json",
        **headers,
    )
    assert rp.status_code == 200
    assert rp.json()["pmd_type"] == "MACHINE_DOUBLING"

    # SQL filters
    assert len(client.get("/api/v1/catalog/items?fs_number=fs%20101", **headers).json()) == 1
    assert len(client.get("/api/v1/catalog/items?vam_number=14", **headers).json()) == 1
    assert len(client.get("/api/v1/catalog/items?overton_number=o-101", **headers).json()) == 1
    assert len(client.get("/api/v1/catalog/items?sheldon_number=s1", **headers).json()) == 1
    assert len(client.get("/api/v1/catalog/items?coneca_number=ddo%201", **headers).json()) == 1
    assert len(client.get("/api/v1/catalog/items?breen_number=2219", **headers).json()) == 1
    assert len(client.get("/api/v1/catalog/items?snow_number=s1-1", **headers).json()) == 1
    assert len(client.get("/api/v1/catalog/items?error_classification=DIE_VARIETY", **headers).json()) == 1
    assert len(client.get("/api/v1/catalog/items?attribution_status=CONFIRMED", **headers).json()) == 1
    assert len(client.get("/api/v1/catalog/items?pmd_type=MACHINE_DOUBLING", **headers).json()) == 1
    assert len(client.get("/api/v1/catalog/items?has_attribution=true", **headers).json()) == 3
    assert len(client.get("/api/v1/catalog/items?has_attribution=false", **headers).json()) == 0

    # q search with space ("fs 101" -> "FS-101")
    q_res = client.get("/api/v1/catalog/items?q=fs%20101", **headers).json()
    assert [i["id"] for i in q_res] == [d1["id"]]

    # SQL sorting
    for sort_key in (
        "fs_number",
        "-fs_number",
        "vam_number",
        "overton_number",
        "sheldon_number",
        "coneca_number",
        "attribution_status",
        "error_classification",
    ):
        res = client.get(f"/api/v1/catalog/items?sort={sort_key}", **headers)
        assert res.status_code == 200
        assert len(res.json()) == 3

    # Python sort path (with tag filter)
    res_tag = client.get("/api/v1/catalog/items?tag=cherries&sort=fs_number", **headers)
    assert res_tag.status_code == 200
    assert len(res_tag.json()) == 2


@pytest.mark.django_db
def test_grading_patch_variety_normalizes_and_validates(client, user_a):
    _user, ws, token = user_a
    headers = _h(token, ws.id)
    item = CollectionItem.objects.create(workspace=ws, title="1793 Chain Cent", category="COIN")

    bad_enum = client.patch(
        f"/api/v1/grading/items/{item.id}/variety",
        data=json.dumps({"attribution_status": "BOGUS"}),
        content_type="application/json",
        **headers,
    )
    assert bad_enum.status_code == 422

    bad_code = client.patch(
        f"/api/v1/grading/items/{item.id}/variety",
        data=json.dumps({"sheldon_number": "S\x011"}),
        content_type="application/json",
        **headers,
    )
    assert bad_code.status_code == 422

    ok = client.patch(
        f"/api/v1/grading/items/{item.id}/variety",
        data=json.dumps(
            {
                "sheldon_number": "sheldon 1",
                "coneca_number": "ddo 2",
                "attribution_status": "confirmed",
                "error_classification": "die_variety",
                "pmd_type": "none",
                "variety": "AMERI.",
            }
        ),
        content_type="application/json",
        **headers,
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["sheldon_number"] == "S-1"
    assert body["coneca_number"] == "DDO-002"
    assert body["attribution_status"] == "CONFIRMED"
    assert body["error_classification"] == "DIE_VARIETY"

    item.refresh_from_db()
    assert item.specs_provenance["sheldon_number"] == "USER"
    assert item.specs_provenance["coneca_number"] == "USER"


@pytest.mark.django_db
def test_hydration_protects_pmd_ruled_out_and_maps_catalog_codes(user_a):
    _user, ws, _token = user_a

    # 1. PMD_RULED_OUT must never be overwritten by static hydration
    pmd_item = CollectionItem.objects.create(
        workspace=ws,
        title="1955 Lincoln Cent",
        year="1955",
        attribution_status=CollectionItem.AttributionStatus.PMD_RULED_OUT,
        error_classification=CollectionItem.ErrorClassification.PMD,
        pmd_type=CollectionItem.PmdType.MACHINE_DOUBLING,
        specs_provenance={"attribution_status": "USER", "pmd_type": "USER"},
    )
    hydrate_item_from_sources(
        pmd_item,
        [
            (
                "STATIC",
                {
                    "fs_number": "FS-101",
                    "attribution_status": "CONFIRMED",
                    "error_classification": "DIE_VARIETY",
                    "variety_candidates": [
                        {"title": "1955 DDO", "catalog_numbers": {"FS": "FS-101"}}
                    ],
                },
            )
        ],
        save=True,
    )
    pmd_item.refresh_from_db()
    assert pmd_item.attribution_status == CollectionItem.AttributionStatus.PMD_RULED_OUT
    assert pmd_item.pmd_type == CollectionItem.PmdType.MACHINE_DOUBLING
    assert pmd_item.fs_number == ""

    # 2. Fresh item gets normalized Overton/Sheldon/CONECA and replaces default UNCHECKED/NONE
    fresh = CollectionItem.objects.create(workspace=ws, title="1814 Bust Half", year="1814")
    res = hydrate_item_from_sources(
        fresh,
        [
            (
                "STATIC",
                {
                    "attribution_status": "CONFIRMED",
                    "error_classification": "DIE_VARIETY",
                    "breen_number": "BAD\x00CODE",
                    "fs_number": "   #   ",
                    "variety_candidates": [
                        {
                            "title": "1814/3 Overdate",
                            "catalog_numbers": {
                                "Overton": "overton 101",
                                "Sheldon": "sheldon 1",
                                "CONECA": "ddo 3",
                                "Breen": "breen 12",
                                "Snow": "s1 2",
                            },
                        }
                    ],
                },
            )
        ],
        save=True,
    )
    assert "overton_number" in res["updated_fields"]
    fresh.refresh_from_db()
    assert fresh.overton_number == "O-101"
    assert fresh.sheldon_number == "S-1"
    assert fresh.coneca_number == "DDO-003"
    assert fresh.breen_number == "B-12"
    assert fresh.snow_number == "S1-2"
    assert fresh.attribution_status == "CONFIRMED"
    assert fresh.error_classification == "DIE_VARIETY"


def test_series_matches_boundary_and_bullion_collision_fix():
    assert _series_matches("", "Buffalo Nickel", "1937-D Buffalo Nickel") is False
    assert _series_matches("Buffalo Nickel", "Buffalo Nickel", "1937-D Buffalo Nickel") is True
    assert _series_matches("Buffalo Nickel", "American Buffalo", "2024 American Gold Buffalo") is False
    assert _series_matches("Lincoln Cent", "Gold Eagle", "2024 Gold Eagle Cent") is False

    # Gold Buffalo produces zero Buffalo Nickel spot checks
    checks = build_spot_checks(
        {
            "title": "2024 American Gold Buffalo",
            "series": "American Buffalo",
            "year": "2024",
            "category": "COIN",
        }
    )
    assert not any("Three-Legged" in c["title"] or "3-Legged" in c["title"] for c in checks)

    # 1814 Capped Bust Half Dollar surfaces Overton O-101
    bust_checks = build_spot_checks(
        {
            "title": "1814 Capped Bust Half Dollar",
            "series": "Capped Bust Half Dollar",
            "year": "1814",
            "mint_mark": "P",
            "category": "COIN",
        }
    )
    assert any(c.get("catalog_code") == "O-101" for c in bust_checks)


def test_compiled_varieties_corpus_hygiene_and_compact_overlay_triage():
    rows = json.loads((COMPILED_DIR / "chunks" / "varieties_errors.json").read_text(encoding="utf-8"))
    for r in rows:
        assert "estimated_raw_value_range_usd" not in r
        assert "estimated_value_range_usd" not in r
        y = str(r.get("year") or "").strip()
        if y and y.lower() != "any":
            assert re.match(r"^\d{4}$", y), f"Float/bad year: {y!r}"

    us_spot = [r for r in rows if str(r.get("variety_id") or "").startswith("us_spot_")]
    overton = [r for r in rows if str(r.get("overton_number") or "").startswith("O-")]
    sheldon = [r for r in rows if str(r.get("sheldon_number") or "").startswith("S-")]
    assert len(us_spot) == 36
    assert len(overton) >= 6
    assert len(sheldon) >= 7

    spot_text = SPOTTER_PACK.read_text(encoding="utf-8")
    assert "estimated_raw_value_range_usd" not in spot_text
    assert "estimated_value_range_usd" not in spot_text

    gz_overlays = len(gzip.compress((ROOT / "data/corpus/die_marker_overlays.json").read_bytes()))
    gz_triage = len(gzip.compress((ROOT / "data/corpus/pmd_triage_tree.json").read_bytes()))
    assert gz_overlays + gz_triage < 50_000
