from __future__ import annotations

import base64
import io
import os

import pytest
from django.core.files.base import ContentFile
from django.core.management import call_command
from PIL import Image

from apps.accounts.models import User, Workspace
from apps.catalog.image_variants import (
    apply_variants,
    generate_image_variants,
    variant_storage_names,
)
from apps.catalog.models import CollectionItem, ItemPhoto
from config.media_signing import build_signed_media_url


def _noisy_png(size=(2000, 1500)) -> bytes:
    img = Image.effect_noise(size, 80).convert("RGB")
    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()


def _flat_jpeg(size=(1200, 900)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, (180, 140, 60)).save(out, format="JPEG")
    return out.getvalue()


@pytest.fixture
def photo(db, tmp_path, settings):
    settings.MEDIA_ROOT = str(tmp_path)
    user = User.objects.create_user(email="var@example.com", password="StrongPassword!123")
    ws = Workspace.objects.create(name="Var", slug="var", owner=user)
    item = CollectionItem.objects.create(workspace=ws, title="Coin", category=CollectionItem.Category.COIN)
    return ItemPhoto.objects.create(
        workspace=ws, item=item, image=ContentFile(_flat_jpeg(), name="p.jpg"), is_primary=True
    )


def test_variants_tiers_budget_and_placeholder():
    variants, placeholder = generate_image_variants(_noisy_png())
    assert set(variants) == {320, 720, 1080}
    for tier, (data, w, h) in variants.items():
        assert max(w, h) <= tier
        assert Image.open(io.BytesIO(data)).format == "WEBP"
    assert len(variants[320][0]) <= 40 * 1024
    raw = base64.b64decode(placeholder.split(",", 1)[1])
    assert placeholder.startswith("data:image/webp;base64,")
    assert len(raw) <= 2048


def test_small_source_is_never_upscaled():
    variants, _ = generate_image_variants(_flat_jpeg((500, 400)))
    assert all(max(w, h) <= 500 for _, w, h in variants.values())
    # 500px source: tier 320 plus one tier capped at 500; no duplicates beyond source size
    assert max(max(w, h) for _, w, h in variants.values()) == 500
    assert len(variants) == 2


def test_apply_variants_persists_and_api_shape(photo):
    assert apply_variants(photo, _flat_jpeg())
    photo.refresh_from_db()
    assert set(photo.variants) == {"320", "720", "1080"}
    assert photo.placeholder.startswith("data:image/webp")
    for name in variant_storage_names(photo):
        assert photo.image.storage.exists(name)
        assert os.path.splitext(photo.image.name)[0] in name  # version-bound to the original

    from apps.catalog.api import _photo_to_out

    out = _photo_to_out(photo)
    assert set(out.variants) == {"320", "720", "1080"}
    assert out.variants["320"].url.startswith("/media/s/")
    assert out.placeholder


def test_variant_failure_never_breaks_photo(photo, monkeypatch):
    monkeypatch.setattr(
        "apps.catalog.image_variants.generate_image_variants",
        lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("boom")),
    )
    assert apply_variants(photo, b"not an image") is False
    photo.refresh_from_db()
    assert photo.image and photo.variants == {}


def test_regeneration_removes_old_variant_files(photo, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        apply_variants(photo, _flat_jpeg())
    first = variant_storage_names(photo)
    photo.image.save("rotated.jpg", ContentFile(_flat_jpeg((900, 1200))), save=True)
    with django_capture_on_commit_callbacks(execute=True):
        apply_variants(photo, _flat_jpeg((900, 1200)))
    second = variant_storage_names(photo)
    assert set(first).isdisjoint(second)
    assert not any(photo.image.storage.exists(n) for n in first)
    assert all(photo.image.storage.exists(n) for n in second)


def test_delete_photo_removes_variant_files(photo, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        apply_variants(photo, _flat_jpeg())
    names = variant_storage_names(photo)
    storage = photo.image.storage
    with django_capture_on_commit_callbacks(execute=True):
        photo.delete()
    assert not any(storage.exists(n) for n in names)


def test_backfill_is_idempotent(photo):
    out = io.StringIO()
    call_command("backfill_item_variants", dry_run=True, stdout=out)
    assert "1 ItemPhoto record(s) missing variants" in out.getvalue()
    out = io.StringIO()
    call_command("backfill_item_variants", stdout=out)
    assert "1 photo(s) processed, 0 failed" in out.getvalue()
    out = io.StringIO()
    call_command("backfill_item_variants", stdout=out)
    assert "0 photo(s) processed, 0 failed" in out.getvalue()


def test_media_serving_is_immutable_with_etag_and_304(photo, api_client):
    apply_variants(photo, _flat_jpeg())
    name = variant_storage_names(photo)[0]
    url = build_signed_media_url(name)
    first = api_client.get(url)
    assert first.status_code == 200
    assert "immutable" in first["Cache-Control"]
    assert "max-age=31536000" in first["Cache-Control"]
    etag = first["ETag"]
    again = api_client.get(url, HTTP_IF_NONE_MATCH=etag)
    assert again.status_code == 304


def test_media_cross_workspace_signature_rejected(photo, api_client):
    apply_variants(photo, _flat_jpeg())
    name = variant_storage_names(photo)[0]
    url = build_signed_media_url(name)
    parts = url.split("/")
    parts[4] = "0" * 32  # tamper with signature
    assert api_client.get("/".join(parts)).status_code == 403
    assert api_client.get(f"/media/{name}").status_code == 403


def test_s3_redirect_cache_window_below_url_lifetime(photo, api_client, settings, monkeypatch):
    settings.MEDIA_STORAGE_BACKEND = "s3"
    monkeypatch.setattr("config.urls.default_storage", type("S", (), {"url": staticmethod(lambda p: f"https://s3.example/{p}?sig=1")}))
    apply_variants(photo, _flat_jpeg())
    url = build_signed_media_url(variant_storage_names(photo)[0])
    resp = api_client.get(url)
    assert resp.status_code == 302
    assert resp["Location"].startswith("https://s3.example/")
    assert resp["Cache-Control"] == f"private, max-age={settings.MEDIA_REDIRECT_MAX_AGE}"
    assert settings.MEDIA_REDIRECT_MAX_AGE < 3600


# ---- API-level: variants in response, idempotency, pixel limits, metrics -------------------


def _png(size=(64, 64), color=(200, 30, 30)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, format="PNG")
    return out.getvalue()


def _item(api_client, headers):
    resp = api_client.post(
        "/api/v1/catalog/items",
        data={"title": "Idem Coin", "category": "COIN"},
        content_type="application/json",
        **headers,
    )
    assert resp.status_code in (200, 201), resp.content
    return resp.json()["id"]


def test_upload_returns_variants_and_is_idempotent(api_client, user_a):
    from django.core.files.uploadedfile import SimpleUploadedFile

    _, _, token = user_a
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    item_id = _item(api_client, headers)

    def post(key=None):
        extra = dict(headers)
        if key:
            extra["HTTP_IDEMPOTENCY_KEY"] = key
        return api_client.post(
            f"/api/v1/catalog/items/{item_id}/photos",
            data={
                "file": SimpleUploadedFile("c.png", _png((600, 600)), content_type="image/png"),
                "label": "OBVERSE",
                "auto_crop": "false",
            },
            **extra,
        )

    first = post("retry-key-1")
    assert first.status_code == 201
    body = first.json()
    assert body["variants"] and body["placeholder"].startswith("data:image/webp")
    assert body["thumbnail_url"]  # legacy field preserved

    again = post("retry-key-1")
    assert again.status_code == 201
    assert again.json()["id"] == body["id"]
    assert ItemPhoto.objects.filter(item_id=item_id).count() == 1


def test_upload_rejects_oversized_pixels_with_413(api_client, user_a):
    from django.core.files.uploadedfile import SimpleUploadedFile

    _, _, token = user_a
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    item_id = _item(api_client, headers)
    # 9000x10 passes pixel count but exceeds the per-edge limit; compresses to a tiny PNG.
    big = _png((9000, 10))
    resp = api_client.post(
        f"/api/v1/catalog/items/{item_id}/photos",
        data={"file": SimpleUploadedFile("w.png", big, content_type="image/png"), "label": "OBVERSE"},
        **headers,
    )
    assert resp.status_code == 413
    assert "limit" in resp.json()["detail"].lower()


def test_metrics_view_exposes_image_events(monkeypatch):
    from django.test import RequestFactory

    import config.metrics as metrics

    class FakeRedis:
        def hgetall(self, key):
            return {"variant_generation_failed": "2", "served_w320": "5"} if key == "metrics:image:events" else {}

        def get(self, key):
            return None

    monkeypatch.setattr(metrics, "_get_metrics_redis", lambda: FakeRedis())
    monkeypatch.setattr(metrics, "get_cached_inventory_gauges", lambda: (0, 0, 0))
    monkeypatch.setattr(metrics, "get_latest_spot_age_seconds", lambda: None)
    body = metrics.metrics_view(RequestFactory().get("/metrics")).content.decode()
    assert 'stackerstash_image_events_total{event="variant_generation_failed"} 2' in body
    assert 'stackerstash_image_events_total{event="served_w320"} 5' in body
