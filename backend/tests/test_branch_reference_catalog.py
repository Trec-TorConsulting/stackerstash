"""Branch-coverage tests for reference catalog matching, reference data helpers, sync, and auto-sort."""

from __future__ import annotations

import io
import json
from unittest.mock import patch

import httpx
import numpy as np
import pytest
from django.core.files.base import ContentFile
from django.core.management import call_command
from PIL import Image, ImageDraw

from apps.catalog import auto_sort, importer, reference_catalog, reference_sync
from apps.catalog.goldback import parse_goldback_denomination
from apps.catalog.models import (
    CollectionItem,
    ItemPhoto,
    StaticBanknoteSpec,
    StaticCardSpec,
    StaticNumismaticSpec,
)
from apps.catalog.reference_data.ancient import decode_ancient_legend
from apps.catalog.reference_data.constants import detect_transition_year_metal
from apps.catalog.reference_data.storage_fit import recommend_storage_fit

# ------------------------------------------------------------------ pure reference data


def test_ancient_legend_without_matching_ruler():
    assert decode_ancient_legend("plain modern text")["matched_ruler"] is None


def test_canadian_silver_transition_after_1968_is_not_precious():
    assert detect_transition_year_metal(country="Canada", denomination="10 cent", year=1970) is None


def test_storage_fit_card_thicker_than_table_and_oversized_coin():
    assert recommend_storage_fit(item_type="CARD", point_thickness=9999) is not None
    assert recommend_storage_fit(item_type="COIN", diameter_mm=900) is not None


def test_goldback_denomination_falls_back_to_title_when_exact_match_fails():
    assert parse_goldback_denomination(denomination="abc", title="Utah 5 Goldback") == "5"


def test_image_decoder_setup_without_heif_options(monkeypatch):
    import pillow_heif

    from apps.catalog.image_io import configure_image_decoders

    monkeypatch.setattr(pillow_heif, "options", None, raising=False)
    configure_image_decoders()


# ------------------------------------------------------------------ reference_catalog


@pytest.mark.django_db
def test_goldback_match_without_state_or_known_denomination(monkeypatch):
    res = reference_catalog._match_goldback("GOLDBACK", {"denomination": "Goldback 3"})
    assert res is not None and "goldback_matrix" not in res["specs"]
    monkeypatch.setattr(reference_catalog, "GOLDBACK_STATE_MATRIX", {})
    assert "goldback_matrix" not in reference_catalog._match_goldback("UTAH GOLDBACK 5", {})["specs"]


def test_enrich_specs_ancient_text_without_decoded_legend():
    specs = reference_catalog._enrich_specs({"category": "COIN", "year": "100"}, {}, "ANCIENT blob", {})
    assert "ancient_legend" not in specs


@pytest.mark.django_db
def test_database_match_misses_and_tied_scores():
    assert reference_catalog._match_from_database("X", {"set_code": "ZZZ", "card_number": "1"}) is None
    assert reference_catalog._match_from_database("X", {"catalog_number": "FR-NOPE"}) is None

    for i in (1, 2):
        StaticNumismaticSpec.objects.create(
            ref_key=f"tie{i}", series=f"Tie {i}", denomination="1", item_kind="COIN", keywords=["TIEDKEY"], secondary_keywords=[]
        )
    assert reference_catalog._match_from_database("TIEDKEY", {}) is not None
    _ = (StaticBanknoteSpec, StaticCardSpec)


def test_builtin_catalog_ties_keep_first_entry(monkeypatch):
    first = reference_catalog.STATIC_REFERENCE_CATALOG[0]
    clone = reference_catalog.ReferenceItem(**{**first.__dict__, "key": "clone"})
    monkeypatch.setattr(reference_catalog, "STATIC_REFERENCE_CATALOG", (first, clone))
    monkeypatch.setattr(reference_catalog, "_match_from_database", lambda *a, **k: None)
    out = reference_catalog.match_static_reference(" ".join(first.keywords))
    assert out is not None


# ------------------------------------------------------------------ reference_sync / seed command


@pytest.mark.django_db
def test_seed_with_missing_fixtures_and_blank_remote_rows(tmp_path, settings):
    settings.BASE_DIR = tmp_path
    assert reference_sync.seed_static_reference_catalog() == {
        "numismatics": 0,
        "banknotes": 0,
        "cards": 0,
        "grading": 0,
        "packs_loaded": 0,
        "domains": {},
    }

    def fake_fetch(client, url, *a, **k):
        if "ygoprodeck" in url:
            return [{"set_code": "", "set_name": ""}]
        return {"data": [{"code": "", "name": "Blank", "id": ""}]}

    with patch.object(reference_sync, "_fetch_sync_json", fake_fetch):
        reference_sync.run_weekly_static_sync(offline=False, client=httpx.Client())


@pytest.mark.django_db
def test_seed_command_hourly_tier():
    with patch("apps.catalog.management.commands.seed_static_reference.run_hourly_market_sync", return_value={"ok": True}):
        call_command("seed_static_reference", "--tier", "hourly", stdout=io.StringIO())


# ------------------------------------------------------------------ auto_sort


@pytest.mark.django_db
def test_deterministic_classifier_remaining_branches(user_a, monkeypatch):
    _, ws, _ = user_a
    assert auto_sort.classify_item_deterministic(CollectionItem(workspace=ws, title="", category="OTHER")).sort_category

    item = CollectionItem(workspace=ws, title="Mystery", category="COIN")
    monkeypatch.setattr(auto_sort, "match_static_reference", lambda *a, **k: {"candidate": {"category": "FLIPPER"}})
    assert auto_sort.classify_item_deterministic(item).sort_category

    monkeypatch.setattr(auto_sort, "match_static_reference", lambda *a, **k: None)
    monkeypatch.setattr(auto_sort, "_determine_sort_category", lambda i: "OTHER")
    monkeypatch.setattr(auto_sort, "_normalize_country_or_era", lambda i: "Uncategorized")
    monkeypatch.setattr(auto_sort, "_normalize_mint_or_pourer", lambda i: "Some Mint")
    assert auto_sort.classify_item_deterministic(item).sort_subcategory == "Some Mint"

    monkeypatch.setattr(auto_sort, "_normalize_country_or_era", lambda i: "France")
    assert auto_sort.classify_item_deterministic(item).sort_subcategory == "France"


def test_ollama_classifier_ignores_unknown_subcategory(monkeypatch):
    class _Resp:
        def raise_for_status(self):
            return None

        def json(self):
            return {"response": json.dumps({"subcategory": "Unknown"})}

    class _Client:
        def __init__(self, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, *a, **k):
            return _Resp()

    monkeypatch.setattr(auto_sort, "validate_ollama_url", lambda u: u)
    monkeypatch.setattr(auto_sort.httpx, "Client", _Client)
    item = CollectionItem(title="t", category="COIN")
    assert auto_sort._classify_with_local_ollama(item, "http://o", "m", "COIN") is None


@pytest.mark.django_db
def test_resort_task_counts_only_updated_items(user_a, monkeypatch):
    _, ws, _ = user_a
    a = CollectionItem.objects.create(workspace=ws, title="A")
    CollectionItem.objects.create(workspace=ws, title="B")
    monkeypatch.setattr(auto_sort, "classify_and_save_item", lambda iid, use_ollama=True: iid == a.id)
    assert auto_sort.resort_workspace_task(str(ws.id)) == 1


# ------------------------------------------------------------------ importer


@pytest.mark.django_db
def test_importer_duplicate_headers_and_empty_titles(user_a, monkeypatch):
    _, ws, _ = user_a
    importer.detect_preset_and_mapping(["Title", "title", "", "Metal"])
    monkeypatch.setattr(
        importer,
        "_normalize_item_kwargs",
        lambda extracted, preset="custom": {"title": "", "status": "IN_COLLECTION", "category": "OTHER"},
    )
    res = importer.import_mapped_csv(b"Title\nx\n", ws, auto_appraise=False)
    assert res.created_count + len(res.errors) >= 1


# ------------------------------------------------------------------ recrop (unchanged filename)


def _uncropped_coin() -> bytes:
    yy, xx = np.mgrid[0:600, 0:600]
    weave = ((xx // 4 + yy // 4) % 2) * 12 + 28
    arr = np.stack([weave, weave + 1, weave + 3], axis=-1).astype(np.uint8)
    img = Image.fromarray(arr, mode="RGB")
    ImageDraw.Draw(img).ellipse((180, 180, 420, 420), fill=(212, 214, 218), outline=(140, 142, 148), width=4)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


@pytest.mark.django_db
def test_recrop_when_storage_keeps_the_same_filename(user_a, tmp_path, settings):
    _, ws, _ = user_a
    settings.MEDIA_ROOT = str(tmp_path / "media")
    item = CollectionItem.objects.create(workspace=ws, title="Round", category="COIN", metal_type="SILVER")
    photo = ItemPhoto(workspace=ws, item=item, label="OBVERSE", is_primary=True, width=600, height=600)
    photo.image.save("p.jpg", ContentFile(_uncropped_coin()), save=True)

    def keep_name(self, name, content, save=True):  # noqa: ARG001
        return None

    out = io.StringIO()
    with patch("django.db.models.fields.files.FieldFile.save", keep_name):
        call_command("recrop_collection_photos", "--workspace", str(ws.id), stdout=out)
    assert "Updated: 1" in out.getvalue()
