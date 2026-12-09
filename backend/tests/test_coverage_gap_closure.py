"""Targeted tests for lines that the CI 100% line-coverage gate was missing.

Each block below maps to a previously uncovered range reported by
``pytest --cov=apps --cov=config --cov-fail-under=100`` on ``main``.
"""

from __future__ import annotations

import io
import json
import sys
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from PIL import Image

from apps.catalog import reference_sync
from apps.catalog.auto_sort import _determine_sort_category
from apps.catalog.fractional_metal import normalize_fractional_metal_candidate
from apps.catalog.models import CollectionItem, StaticBanknoteSpec, StaticNumismaticSpec
from apps.catalog.reference_catalog import _match_from_database, _variety_candidates_for
from apps.catalog.reference_sync import (
    _upsert_json_array,
    list_reference_pack_files,
    seed_static_reference_catalog,
)
from apps.valuation.models import SpotPriceSnapshot
from apps.valuation.services import appraise_item
from apps.vision.ocr import parse_ocr_numismatic_hints
from apps.vision.services import _normalize_candidate, _sanitize_identify_user_warning, identify_images

# ---------------------------------------------------------------------------
# apps/catalog/reference_sync.py
# ---------------------------------------------------------------------------


def test_list_reference_pack_files_walks_packs_when_manifest_missing(tmp_path, monkeypatch):
    packs = tmp_path / "packs"
    for sub in ("banknotes", "cards", "numismatics"):
        (packs / sub).mkdir(parents=True)
    (packs / "_generator_helper.json").write_text("[]", encoding="utf-8")
    (packs / "banknotes" / "notes.json").write_text("[]", encoding="utf-8")
    (packs / "cards" / "cards.json").write_text("[]", encoding="utf-8")
    (packs / "numismatics" / "coins.json").write_text("[]", encoding="utf-8")
    monkeypatch.setattr(reference_sync, "_packs_dir", lambda: packs)
    monkeypatch.setattr(reference_sync, "_reference_fixtures_dir", lambda: tmp_path)

    found = {row["file"]: row for row in list_reference_pack_files(include_legacy=False)}

    assert "_generator_helper.json" not in found
    assert found["banknotes/notes.json"]["record_model"] == "StaticBanknoteSpec"
    assert found["cards/cards.json"]["record_model"] == "StaticCardSpec"
    assert found["numismatics/coins.json"]["record_model"] == "StaticNumismaticSpec"
    assert all(row["source"] == "pack_walk" for row in found.values())


def test_upsert_json_array_rejects_non_array_payload(tmp_path):
    path = tmp_path / "not_a_list.json"
    path.write_text(json.dumps({"ref_key": "x"}), encoding="utf-8")

    with pytest.raises(ValueError, match="must be a JSON array"):
        _upsert_json_array(path, reference_sync.NumismaticSpecSchema, StaticNumismaticSpec)


@pytest.mark.django_db
def test_upsert_json_array_skips_non_objects_and_defaults_blank_source(tmp_path):
    sample = json.loads(
        (reference_sync._packs_dir() / "numismatics" / "us_morgan_dollars.json").read_text(encoding="utf-8")
    )[0]
    path = tmp_path / "mixed.json"
    path.write_text(json.dumps([42, "not-a-row", {**sample, "source_name": ""}]), encoding="utf-8")

    upserted = _upsert_json_array(path, reference_sync.NumismaticSpecSchema, StaticNumismaticSpec)

    assert upserted == 1
    assert StaticNumismaticSpec.objects.get(ref_key=sample["ref_key"]).source_name == "STATIC_SEED"


@pytest.mark.django_db
def test_seed_skips_pack_files_that_do_not_exist(tmp_path, monkeypatch):
    missing = str(tmp_path / "absent_pack.json")
    monkeypatch.setattr(
        reference_sync,
        "list_reference_pack_files",
        lambda **_: [{"source": "pack", "path": missing, "record_model": "", "domain": "test"}],
    )

    counts = seed_static_reference_catalog()

    assert counts["packs_loaded"] == 0


@pytest.mark.django_db
def test_seed_infers_record_model_from_pack_path_when_unspecified(tmp_path, monkeypatch):
    # Empty arrays keep this a pure dispatch test (no DB rows written).
    packs = []
    for name in ("banknote_bundle.json", "card_bundle.json", "coin_bundle.json"):
        path = tmp_path / name
        path.write_text("[]", encoding="utf-8")
        packs.append({"source": "pack", "path": str(path), "record_model": "", "domain": "test"})
    monkeypatch.setattr(reference_sync, "list_reference_pack_files", lambda **_: packs)

    counts = seed_static_reference_catalog()

    assert counts["packs_loaded"] == 3


# ---------------------------------------------------------------------------
# apps/catalog/reference_catalog.py
# ---------------------------------------------------------------------------


def test_variety_candidates_return_empty_when_models_cannot_import(monkeypatch):
    monkeypatch.setitem(sys.modules, "apps.catalog.models", None)

    assert _variety_candidates_for(SimpleNamespace(ref_key="orphan")) == []


@pytest.mark.django_db
def test_variety_candidates_include_varieties_linked_by_parent_key():
    parent = StaticNumismaticSpec.objects.create(
        ref_key="cov_parent_cent",
        item_kind=StaticNumismaticSpec.ItemKind.COIN,
        series="Lincoln Cent",
        denomination="1 Cent",
        keywords=["cov parent cent"],
    )
    StaticNumismaticSpec.objects.create(
        ref_key="cov_variety_ddo",
        item_kind=StaticNumismaticSpec.ItemKind.VARIETY,
        series="Lincoln Cent",
        denomination="1 Cent",
        title="1955 Doubled Die Obverse",
        keywords=["cov ddo"],
        extra_specs={"parent_ref_key": "cov_parent_cent", "error_type": "doubled_die_obverse"},
    )

    candidates = _variety_candidates_for(parent)

    assert [c["ref_key"] for c in candidates] == ["cov_variety_ddo"]
    assert candidates[0]["error_type"] == "doubled_die_obverse"


@pytest.mark.django_db
def test_match_banknote_from_fr_number_in_ocr_text():
    StaticBanknoteSpec.objects.create(
        ref_key="cov_fr_1600",
        country="United States",
        denomination="$1",
        series="1899",
        friedberg_number="Fr. 1600",
        title="Cov Silver Certificate",
    )

    result = _match_from_database("SILVER CERTIFICATE FR-1600 ONE DOLLAR", {})

    assert result is not None
    assert result["key"] == "cov_fr_1600"


@pytest.mark.django_db
def test_match_banknote_by_compact_friedberg_number():
    StaticBanknoteSpec.objects.create(
        ref_key="cov_fr_2000",
        country="United States",
        denomination="$5",
        series="1914",
        friedberg_number="Fr. 2000",
        title="Cov Compact Note",
    )

    result = _match_from_database("NOTE", {"catalog_number": "FR2000"})

    assert result is not None
    assert result["key"] == "cov_fr_2000"


@pytest.mark.django_db
def test_match_numismatic_rewards_explicit_ref_key_mention():
    StaticNumismaticSpec.objects.create(
        ref_key="cov_zz_ref",
        item_kind=StaticNumismaticSpec.ItemKind.COIN,
        series="Cov Series",
        denomination="1 Dollar",
        keywords=["COVZZKEY"],
        secondary_keywords=[],
    )

    result = _match_from_database("COVZZKEY COV-ZZ-REF", {})

    assert result is not None
    assert result["key"] == "cov_zz_ref"


@pytest.mark.django_db
def test_match_numismatic_falls_back_to_inline_varieties():
    StaticNumismaticSpec.objects.create(
        ref_key="cov_inline_var",
        item_kind=StaticNumismaticSpec.ItemKind.COIN,
        series="Cov Inline",
        denomination="5 Cents",
        keywords=["COVINLINEKEY"],
        secondary_keywords=[],
        extra_specs={"varieties": [{"ref_key": "inline_v1", "title": "Inline V1"}]},
    )

    result = _match_from_database("COVINLINEKEY", {})

    assert result is not None
    assert result["candidate"]["variety_candidates"] == [{"ref_key": "inline_v1", "title": "Inline V1"}]


# ---------------------------------------------------------------------------
# apps/vision/ocr.py
# ---------------------------------------------------------------------------


def test_steel_cent_is_not_classified_as_precious_metal():
    hints = parse_ocr_numismatic_hints("ONE CENT STEEL 1943 UNITED STATES")

    assert hints["denomination"] == "1 Cent"
    assert hints["metal_type"] == "NONE"


# ---------------------------------------------------------------------------
# apps/vision/services.py
# ---------------------------------------------------------------------------


def test_sanitize_identify_warning_handles_empty_and_long_text():
    assert _sanitize_identify_user_warning(None) == ""

    long_text = "x" * 200
    out = _sanitize_identify_user_warning(long_text)

    assert out.endswith("…")
    assert len(out) <= 180


def test_normalize_candidate_coerces_bad_purity_to_zero():
    candidate = _normalize_candidate({"title": "Silver round", "category": "ROUND", "purity": "not-a-number"})

    assert candidate["purity"] == 0.0


def _jpeg_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (200, 200, 200)).save(buf, format="JPEG")
    return buf.getvalue()


def _identify_with_static_match(workspace, static_match):
    with (
        patch("apps.vision.cache.lookup_image_cache", return_value=None),
        patch("apps.vision.services.extract_barcode_hint", return_value=None),
        patch("apps.vision.services.extract_text_from_images", return_value="1955 LINCOLN CENT"),
        patch("apps.catalog.reference_catalog.match_static_reference", return_value=static_match),
    ):
        return identify_images(
            [(_jpeg_bytes(), "image/jpeg")],
            workspace,
            identify_mode="fast_local",
        )


@pytest.mark.django_db
def test_identify_local_match_promotes_static_varieties_to_candidates(user_a):
    _user, workspace, _token = user_a
    static_match = {
        "matched": True,
        "key": "cov_static_cent",
        "candidate": {"category": "COIN", "title": "1955 Lincoln Cent", "year": "1955", "denomination": "1 Cent"},
        "specs": {"varieties": [{"ref_key": "cov_v1", "title": "1955 DDO"}]},
    }

    result = _identify_with_static_match(workspace, static_match)

    assert result["provider_used"] == "LOCAL_CATALOG"
    assert result["candidate"]["variety_candidates"] == [{"ref_key": "cov_v1", "title": "1955 DDO"}]


@pytest.mark.django_db
def test_identify_local_match_prefers_static_variety_candidates_over_empty_candidate(user_a):
    _user, workspace, _token = user_a
    static_match = {
        "matched": True,
        "key": "cov_static_cent_2",
        "candidate": {
            "category": "COIN",
            "title": "1955 Lincoln Cent",
            "year": "1955",
            "denomination": "1 Cent",
            "variety_candidates": [],
        },
        "specs": {"variety_candidates": [{"ref_key": "cov_v2", "title": "1955 DDO"}]},
    }

    result = _identify_with_static_match(workspace, static_match)

    assert result["provider_used"] == "LOCAL_CATALOG"
    assert result["candidate"]["variety_candidates"] == [{"ref_key": "cov_v2", "title": "1955 DDO"}]


# ---------------------------------------------------------------------------
# apps/catalog/auto_sort.py
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_graded_non_coin_without_card_game_sorts_as_card(user_a):
    _user, workspace, _token = user_a
    item = CollectionItem.objects.create(
        workspace=workspace,
        category=CollectionItem.Category.OTHER,
        title="Mystery Holo Booster Pack",
        grading_service=CollectionItem.GradingService.PSA,
    )

    assert _determine_sort_category(item) == CollectionItem.SortCategory.CARD


# ---------------------------------------------------------------------------
# apps/catalog/fractional_metal.py
# ---------------------------------------------------------------------------


def test_fractional_stamp_overrides_tiny_gram_weight_with_troy_unit():
    cand = normalize_fractional_metal_candidate(
        {
            "title": "Gold round",
            "notes": "1/2000 oz gold",
            "category": "ROUND",
            "metal_type": "NONE",
            "weight_value": "0.0005",
            "weight_unit": "G",
            "purity": 0,
        }
    )

    # 1/2000 oz is exactly 0.0005 troy oz: the stamped weight replaces the bogus gram value.
    assert cand["weight_unit"] == "OZ_T"
    assert float(cand["weight_value"]) == pytest.approx(0.0005)


# ---------------------------------------------------------------------------
# apps/valuation/services.py
# ---------------------------------------------------------------------------


@pytest.mark.django_db
@patch("apps.vision.services.estimate_item_value_with_ai")
def test_appraise_paper_note_applies_fancy_serial_analysis(mock_ai, user_a):
    mock_ai.return_value = (Decimal("0"), {})
    _user, workspace, _token = user_a
    SpotPriceSnapshot.objects.create(
        metal_type=CollectionItem.MetalType.SILVER,
        price_usd_per_troy_oz=Decimal("30.0000"),
    )
    item = CollectionItem.objects.create(
        workspace=workspace,
        category=CollectionItem.Category.PAPER,
        title="1935 Silver Certificate $1",
        denomination="$1",
        year="1935",
        series="Silver Certificate",
        serial_number="L 12345678 A",
        friedberg_number="Fr. 1614",
    )

    updated = appraise_item(item, workspace)

    assert updated.fancy_serial_tags


# ---------------------------------------------------------------------------
# apps/catalog/api.py (item create / patch)
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_create_item_persists_variety_candidates_and_key_date_lock(api_client, user_a):
    _user, _workspace, token = user_a
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    res = api_client.post(
        "/api/v1/catalog/items",
        data=json.dumps(
            {
                "title": "1955 Doubled Die Lincoln Cent",
                "category": "COIN",
                "year": "1955",
                "series": "Lincoln Cent",
                "denomination": "1 Cent",
                "is_key_date": True,
                "variety_candidates": [{"ref_key": "cov_create_v", "title": "1955 DDO"}],
                "auto_appraise": False,
            }
        ),
        content_type="application/json",
        **headers,
    )

    assert res.status_code == 201, res.content
    item = CollectionItem.objects.get(id=res.json()["id"])
    assert item.is_key_date is True
    assert item.specs_provenance.get("is_key_date") == "USER"
    assert item.attributes["variety_candidates"][0]["ref_key"] == "cov_create_v"


@pytest.mark.django_db
def test_patch_item_replaces_variety_candidates(api_client, user_a):
    _user, workspace, token = user_a
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    item = CollectionItem.objects.create(workspace=workspace, category="COIN", title="Patch target")

    res = api_client.patch(
        f"/api/v1/catalog/items/{item.id}",
        data=json.dumps({"variety_candidates": [{"ref_key": "cov_patch_v", "title": "Patched"}]}),
        content_type="application/json",
        **headers,
    )

    assert res.status_code == 200, res.content
    item.refresh_from_db()
    assert item.attributes["variety_candidates"][0]["ref_key"] == "cov_patch_v"
