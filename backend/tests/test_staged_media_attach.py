"""Tests for staged media caching between /vision/identify and item photo attachment."""

from __future__ import annotations

import io
import json
from unittest.mock import patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image


def _make_jpeg_bytes(color=(120, 120, 120)) -> bytes:
    im = Image.new("RGB", (240, 240), color)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


@pytest.mark.django_db
def test_staged_media_workspace_isolation_and_attach(api_client, user_a, user_b):
    _, ws_a, token_a = user_a
    _, ws_b, _ = user_b

    from apps.catalog.models import CollectionItem
    from apps.vision.staged_media import get_staged_image, stage_identify_images

    raw = _make_jpeg_bytes()
    tokens = stage_identify_images(str(ws_a.id), [(raw, "image/jpeg")])
    assert len(tokens) == 1
    assert get_staged_image(str(ws_a.id), tokens[0]) == (raw, "image/jpeg")
    # Workspace B cannot read Workspace A's staged token
    assert get_staged_image(str(ws_b.id), tokens[0]) is None

    item = CollectionItem.objects.create(
        workspace=ws_a,
        category="COIN",
        title="2026 Emerging Liberty Dime",
        year="2026",
        denomination="10 Cents",
    )
    resp = api_client.post(
        f"/api/v1/catalog/items/{item.id}/attach-staged-photos",
        data=json.dumps(
            {
                "photos": [
                    {
                        "staged_id": tokens[0],
                        "label": "OBVERSE",
                        "is_primary": True,
                        "auto_crop": False,
                        "clean_cutout": False,
                    }
                ]
            }
        ),
        content_type="application/json",
        HTTP_AUTHORIZATION=f"Bearer {token_a}",
    )
    assert resp.status_code == 201
    data = resp.json()
    assert len(data) == 1
    assert data[0]["label"] == "OBVERSE"
    assert item.photos.count() == 1

    # Expired/unknown token returns 404 so client can fall back to uploadPhoto
    missing = api_client.post(
        f"/api/v1/catalog/items/{item.id}/attach-staged-photos",
        data=json.dumps(
            {"photos": [{"staged_id": "0" * 32, "label": "REVERSE", "is_primary": False}]}
        ),
        content_type="application/json",
        HTTP_AUTHORIZATION=f"Bearer {token_a}",
    )
    assert missing.status_code == 404


@pytest.mark.django_db
def test_identify_endpoint_returns_staged_media_ids(api_client, user_a):
    _, _, token_a = user_a
    raw = _make_jpeg_bytes()
    f1 = SimpleUploadedFile("front.jpg", raw, content_type="image/jpeg")
    with patch(
        "apps.vision.api.identify_images",
        return_value={
            "job_id": "00000000-0000-0000-0000-000000000001",
            "provider_used": "PLATFORM_OLLAMA",
            "candidate": {"title": "2026 Emerging Liberty Dime", "category": "COIN"},
        },
    ):
        resp = api_client.post(
            "/api/v1/vision/identify",
            {"files": [f1]},
            HTTP_AUTHORIZATION=f"Bearer {token_a}",
        )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body.get("staged_media_ids") or []) == 1
