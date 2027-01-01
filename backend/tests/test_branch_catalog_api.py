"""Branch-coverage tests for apps.catalog.api (pagination, bulk update, photos, CSV import)."""

from __future__ import annotations

import io
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.catalog import api as cat_api
from apps.catalog.models import CollectionItem, Container, ItemPhoto


def _h(token, ws_id=None):
    out = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if ws_id is not None:
        out["HTTP_X_WORKSPACE_ID"] = str(ws_id)
    return out


def _j(client, method, url, body=None, **kw):
    return getattr(client, method)(
        url, data=json.dumps(body if body is not None else {}), content_type="application/json", **kw
    )


def _jpeg(size=(48, 32)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (90, 120, 150)).save(buf, format="JPEG")
    return buf.getvalue()


@pytest.mark.django_db
def test_list_items_paginated_sql_and_python_sorts(api_client, user_a):
    _, ws, token = user_a
    for i in range(3):
        CollectionItem.objects.create(workspace=ws, title=f"Coin {i}", tags=["t"] if i else [])
    hdr = _h(token, ws.id)

    page = api_client.get("/api/v1/catalog/items?paginated=true&limit=2", **hdr).json()
    assert page["has_more"] is True and page["next_offset"] == 2
    last = api_client.get("/api/v1/catalog/items?paginated=true&limit=2&offset=2", **hdr).json()
    assert last["has_more"] is False and last["next_offset"] is None

    page = api_client.get("/api/v1/catalog/items?paginated=true&limit=2&sort=-market_value_total", **hdr).json()
    assert page["has_more"] is True and page["total_count"] == 3
    last = api_client.get("/api/v1/catalog/items?paginated=true&limit=2&offset=2&tag=t", **hdr).json()
    assert last["total_count"] == 2 and last["has_more"] is False
    # Non-paginated python-sorted fallback
    assert len(api_client.get("/api/v1/catalog/items?sort=title&tag=t", **hdr).json()) == 2


@pytest.mark.django_db
def test_container_tree_and_photo_cleanup_helpers(user_a, user_b):
    _, alice_ws, _ = user_a
    _, bob_ws, _ = user_b
    foreign = Container.objects.create(workspace=bob_ws, name="Bob Safe")
    root = Container.objects.create(workspace=alice_ws, name="Root")
    # An item pointing at a container outside this workspace is ignored by tree stats.
    CollectionItem.objects.create(workspace=alice_ws, title="Stray", container=foreign)
    tree = cat_api._build_container_tree(alice_ws)
    assert [n.id for n in tree] == [root.id]

    a = SimpleNamespace(id=1, children=[])
    b = SimpleNamespace(id=2, children=[SimpleNamespace(id=3, children=[])])
    assert cat_api._find_container_node([a, b], 3).id == 3
    assert cat_api._find_container_node([a, b], 99) is None

    # Photo with neither image nor thumbnail schedules no deletions.
    cat_api._delete_photo_files(ItemPhoto())


@pytest.mark.django_db
def test_create_blank_title_patch_lock_and_bulk_clear_slab(api_client, user_a):
    _, ws, token = user_a
    hdr = _h(token, ws.id)

    created = _j(api_client, "post", "/api/v1/catalog/items", {"title": "   ", "intake_source": "CAMERA"}, **hdr)
    assert created.status_code == 201

    item = CollectionItem.objects.create(workspace=ws, title="Locker", category="COIN")
    assert _j(api_client, "patch", f"/api/v1/catalog/items/{item.id}", {"lock_market_value": True}, **hdr).status_code == 200
    item.refresh_from_db()
    assert item.specs_provenance.get("market_value_unit") == "USER"
    assert _j(api_client, "patch", f"/api/v1/catalog/items/{item.id}", {"lock_market_value": False}, **hdr).status_code == 200
    item.refresh_from_db()
    assert "market_value_unit" not in item.specs_provenance

    # Bulk clear_slab: PMG slab -> PAPER, PSA slab -> CARD, PCGS slab -> COIN; list provenance & duplicate tags.
    pmg = CollectionItem.objects.create(workspace=ws, title="Note", category="SLAB", grading_service="PMG", tags=["Keep"])
    psa = CollectionItem.objects.create(workspace=ws, title="Card", category="SLAB", grading_service="PSA")
    pcgs = CollectionItem.objects.create(
        workspace=ws, title="Coin", category="SLAB", grading_service="PCGS", attributes={"slab_designation": "DCAM"}
    )
    raw = CollectionItem.objects.create(workspace=ws, title="Raw", category="COIN", grading_service="PCGS")
    CollectionItem.objects.filter(id=raw.id).update(specs_provenance=[])
    ids = [str(i.id) for i in (pmg, psa, pcgs, raw)]
    resp = _j(
        api_client,
        "post",
        "/api/v1/catalog/items/bulk-update",
        {"item_ids": ids, "clear_slab": True, "add_tags": ["keep", "new"], "remove_tags": ["zzz"]},
        **hdr,
    )
    assert resp.status_code == 200, resp.content
    for it, cat in ((pmg, "PAPER"), (psa, "CARD"), (pcgs, "COIN")):
        it.refresh_from_db()
        assert it.category == cat
    pmg.refresh_from_db()
    assert pmg.tags.count("Keep") == 1 and "new" in pmg.tags


@pytest.mark.django_db
def test_photo_upsert_rotate_and_delete_branches(api_client, user_a, settings):
    _, ws, token = user_a
    hdr = _h(token, ws.id)
    item = CollectionItem.objects.create(workspace=ws, title="Photo Coin", category="COIN")

    # Replacing the primary photo with is_primary=False promotes the replacement.
    first = cat_api._upsert_item_photo(
        item=item, workspace=ws, label="OBVERSE", processed_bytes=_jpeg(), width=48, height=32, ext="jpg", is_primary=True
    )
    again = cat_api._upsert_item_photo(
        item=item, workspace=ws, label="OBVERSE", processed_bytes=_jpeg(), width=48, height=32, ext="jpg", is_primary=False
    )
    assert again.is_primary is True and again.id != first.id

    # Deleting the only (primary) photo finds no replacement; deleting a non-primary leaves primary alone.
    assert api_client.delete(f"/api/v1/catalog/items/{item.id}/photos/{again.id}", **hdr).status_code == 204
    p1 = cat_api._upsert_item_photo(
        item=item, workspace=ws, label="OBVERSE", processed_bytes=_jpeg(), width=48, height=32, ext="jpg", is_primary=True
    )
    p2 = cat_api._upsert_item_photo(
        item=item, workspace=ws, label="REVERSE", processed_bytes=_jpeg(), width=48, height=32, ext="jpg", is_primary=False
    )
    assert api_client.delete(f"/api/v1/catalog/items/{item.id}/photos/{p2.id}", **hdr).status_code == 204
    assert api_client.delete(f"/api/v1/catalog/items/{item.id}/photos/{p1.id}", **hdr).status_code == 204

    # Rotate where the storage reuses the same file names (no old-file deletion needed).
    rot_item = CollectionItem.objects.create(workspace=ws, title="Rot", category="COIN")
    photo = ItemPhoto(workspace=ws, item=rot_item, label="OBVERSE", is_primary=True)
    photo.image.save("rotated-obverse.jpg", ContentFile(_jpeg()), save=False)
    photo.thumbnail.save("thumb-rotated-obverse.jpg", ContentFile(_jpeg()), save=False)
    photo.save()
    same_name = lambda self, name, max_length=None: name  # noqa: E731
    with patch("django.core.files.storage.FileSystemStorage.get_available_name", same_name):
        resp = _j(api_client, "post", f"/api/v1/catalog/items/{rot_item.id}/photos/{photo.id}/rotate", {"degrees": 90}, **hdr)
    assert resp.status_code == 200, resp.content


@pytest.mark.django_db
def test_csv_import_sold_rows_with_quota_branches(api_client, user_a):
    _, ws, token = user_a
    hdr = _h(token, ws.id)
    csv_body = "title,status\nSold One,SOLD\nSold Two,SOLD\n"

    def upload():
        return api_client.post(
            "/api/v1/catalog/items/import/csv",
            data={"file": SimpleUploadedFile("s.csv", csv_body.encode(), content_type="text/csv")},
            **hdr,
        )

    with patch.object(cat_api, "get_remaining_active_item_slots", return_value=0):
        assert upload().json()["created_count"] == 2
    with patch.object(cat_api, "get_remaining_active_item_slots", return_value=5):
        assert upload().json()["created_count"] == 2


@pytest.mark.django_db
def test_only_slabs_are_graded_and_2x2_flips_never_graded(api_client, user_a):
    from apps.vision import services as vision_services

    _, ws, token = user_a
    hdr = _h(token, ws.id)

    # API create_item strips grading fields on non-SLAB categories (e.g., COIN in a 2x2 flip)
    resp = _j(
        api_client,
        "post",
        "/api/v1/catalog/items",
        {
            "title": "2019 Lincoln Shield Cent",
            "category": "COIN",
            "grading_service": "TAG",
            "cert_number": "POURIBUS",
            "grade": "MS65",
            "notes": "Housed in a 2x2.",
        },
        **hdr,
    )
    assert resp.status_code == 201, resp.content
    body = resp.json()
    assert body["is_graded"] is False
    assert body["grading_service"] == "NONE"
    assert body["cert_number"] == ""
    assert body["grade"] == ""

    # Vision _normalize_candidate strips hallucinated grading on 2x2 flips
    norm = vision_services._normalize_candidate(
        {
            "category": "COIN",
            "title": "2019 Lincoln Shield Cent",
            "grading_service": "TAG",
            "cert_number": "POURIBUS",
            "grade": "MS65",
            "notes": "Housed in a 2x2.",
        }
    )
    assert norm["grading_service"] == "NONE"
    assert norm["cert_number"] == ""
    assert norm["grade"] == ""


def test_per_category_canonical_naming_standards():
    from apps.catalog.canonical_identity import canonicalize_identity_candidate, format_bullion_weight

    assert format_bullion_weight(1, "OZ_T", "SILVER") == "1 oz"
    assert format_bullion_weight(0.1, "OZ_T", "GOLD") == "1/10 oz"
    assert format_bullion_weight(1, "OZ_AVDP", "COPPER") == "1 oz AVDP"
    assert format_bullion_weight(1000, "G", "TITANIUM") == "1000 g"

    bar = canonicalize_identity_candidate(
        {
            "category": "BAR",
            "title": "Geiger 1 Oz Silver Bar",
            "metal_type": "SILVER",
            "weight_value": 1,
            "weight_unit": "OZ_T",
            "mint_or_refiner": "Geiger Edelmetalle",
        }
    )
    assert bar["title"] == "1 oz Silver Bar - Geiger Edelmetalle"

    copper_bar = canonicalize_identity_candidate(
        {
            "category": "BAR",
            "title": "1 Oz Wild West Bullion Copper Bar",
            "metal_type": "COPPER",
            "weight_value": 1,
            "weight_unit": "OZ_AVDP",
            "mint_or_refiner": "Wild West Bullion",
        }
    )
    assert copper_bar["title"] == "1 oz AVDP Copper Bar - Wild West Bullion"

    slab = canonicalize_identity_candidate(
        {
            "category": "SLAB",
            "title": "1989 50 Cents (NGC Pf 69 Ultra Cameo)",
            "year": "1989",
            "mint_mark": "S",
            "grading_service": "NGC",
            "grade": "PF69 ULTRA CAMEO",
        }
    )
    assert slab["title"] == "1989-S 50 Cents"

    coin = canonicalize_identity_candidate(
        {
            "category": "COIN",
            "title": "2026 D Semiquincentennial Half Dollar in 2x2 flip",
            "year": "2026",
            "mint_mark": "D",
        }
    )
    assert coin["title"] == "2026-D Semiquincentennial Half Dollar"
