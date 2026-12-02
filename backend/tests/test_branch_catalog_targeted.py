"""Targeted branch-coverage tests for catalog helpers (auto-sort, importer, reference data, sync)."""

from __future__ import annotations

import io
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.core.files.base import ContentFile
from django.core.management import call_command
from PIL import Image

from apps.catalog import auto_sort, importer
from apps.catalog.models import CollectionItem, ItemPhoto
from apps.catalog.reference_data.banknote_guru import analyze_us_serial
from apps.catalog.reference_data.storage_fit import recommend_storage_fit
from apps.catalog.taxonomy import backfill_item_from_sort
from apps.vision.models import CertLookupCache


def _jpeg(color=(200, 30, 30), size=(64, 48)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="JPEG")
    return buf.getvalue()


def _noop_field_save(self, name, content, save=True):  # noqa: ARG001
    """Leave the stored filename untouched so callers see old_name == new name."""


@pytest.mark.django_db
def test_classify_and_save_item_when_ollama_returns_nothing(user_a, monkeypatch):
    _, ws, _ = user_a
    item = CollectionItem.objects.create(workspace=ws, title="Mystery", category="COIN")
    monkeypatch.setattr(
        auto_sort,
        "classify_item_deterministic",
        lambda i: SimpleNamespace(sort_category="COIN", sort_subcategory="Uncategorized", taxonomy_segments=()),
    )
    monkeypatch.setattr(auto_sort, "_get_workspace_ollama_config", lambda wid: ("http://ollama.example.com", "m"))
    monkeypatch.setattr(auto_sort, "_classify_with_local_ollama", lambda *a, **k: None)
    assert auto_sort.classify_and_save_item(item.id) is True
    item.refresh_from_db()
    assert item.sort_subcategory == "Uncategorized"


@pytest.mark.django_db
def test_importer_skips_photo_when_download_yields_nothing(user_a, monkeypatch):
    _, ws, _ = user_a
    monkeypatch.setattr(importer, "_download_and_validate_photo", lambda *a, **k: (None, None))
    csv_bytes = (
        b"Country,Year,Denomination,Composition,Estimated Value,Obverse Image\n"
        b"Canada,2024,Maple,Silver,$35.00,https://cdn.example.com/a.jpg\n"
    )
    res = importer.import_mapped_csv(csv_bytes, ws, import_photos=True, auto_appraise=False)
    assert res.created_count == 1 and res.warnings == []


@pytest.mark.django_db
def test_recrop_and_rotate_with_unchanged_filenames(user_a, api_client, tmp_path, settings):
    _, ws, token = user_a
    settings.MEDIA_ROOT = str(tmp_path / "media")
    item = CollectionItem.objects.create(workspace=ws, title="Round", category="COIN", metal_type="SILVER")
    photo = ItemPhoto(workspace=ws, item=item, label="OBVERSE", is_primary=True, width=64, height=48)
    photo.image.save("p.jpg", ContentFile(_jpeg()), save=True)

    with patch("django.db.models.fields.files.FieldFile.save", _noop_field_save):
        call_command("recrop_collection_photos", "--workspace", str(ws.id), "--backup-dir", str(tmp_path / "bk"))
        resp = api_client.post(
            f"/api/v1/catalog/items/{item.id}/photos/{photo.id}/rotate",
            data={"degrees": 90},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {token}",
            HTTP_X_WORKSPACE_ID=str(ws.id),
        )
    assert resp.status_code == 200, resp.content


@pytest.mark.django_db
def test_upsert_replacing_non_primary_photo_keeps_primary_flag(user_a):
    from apps.catalog import api as cat_api

    _, ws, _ = user_a
    item = CollectionItem.objects.create(workspace=ws, title="Two Sided", category="COIN")
    kwargs = dict(item=item, workspace=ws, processed_bytes=_jpeg(), width=64, height=48, ext="jpg")
    cat_api._upsert_item_photo(label="OBVERSE", is_primary=True, **kwargs)
    cat_api._upsert_item_photo(label="REVERSE", is_primary=False, **kwargs)
    replaced = cat_api._upsert_item_photo(label="REVERSE", is_primary=False, **kwargs)
    assert replaced.is_primary is False


@pytest.mark.django_db
def test_market_baselines_filter_combinations(api_client, user_a):
    _, ws, token = user_a
    hdr = {"HTTP_AUTHORIZATION": f"Bearer {token}", "HTTP_X_WORKSPACE_ID": str(ws.id)}
    base = "/api/v1/catalog/reference/market-baselines"
    assert api_client.get(base, **hdr).status_code == 200
    assert api_client.get(base + "?kind=fx", **hdr).status_code == 200
    assert api_client.get(base + "?symbol=gold", **hdr).status_code == 200


def test_storage_fit_for_diameter_outside_capsule_table():
    assert recommend_storage_fit(item_type="COIN", diameter_mm=1.0) is not None


def test_serial_patterns_preserve_stronger_rarity():
    assert "LOW_SERIAL" in analyze_us_serial("A00000500B")["patterns"]
    assert analyze_us_serial("A00000050B")["patterns"]
    assert analyze_us_serial("A12344321B")["patterns"]


@pytest.mark.django_db
def test_pop_rollup_skips_rows_without_population(user_a):
    from apps.catalog.reference_sync import run_daily_reference_sync

    _, ws, _ = user_a
    CertLookupCache.objects.create(workspace=ws, grading_service="PCGS", cert_number="1", payload={"unrelated": 1})
    CertLookupCache.objects.create(workspace=ws, grading_service="PCGS", cert_number="2", payload={"TotalPopulation": "bad"})
    run_daily_reference_sync(offline=True)


@pytest.mark.django_db
def test_backfill_taxonomy_without_subcategory_or_game(user_a):
    _, ws, _ = user_a
    for cat, sort_cat, extra in (
        ("PAPER", "PAPER", {}),
        ("COIN", "COIN", {}),
        ("CARD", "CARD", {"attributes": {}}),
        ("BAR", "BAR", {"mint_or_refiner": ""}),
    ):
        item = CollectionItem(
            workspace=ws, title="Plain", category=cat, sort_category=sort_cat, sort_subcategory="", **extra
        )
        assert backfill_item_from_sort(item) is not None
