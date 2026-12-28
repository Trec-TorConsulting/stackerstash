from __future__ import annotations

import io
import json

import numpy as np
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image, ImageDraw

from apps.catalog import image_processing as ip
from apps.catalog.api import _item_shape_hint
from apps.catalog.models import CollectionItem, ItemPhoto


def _make_carbon_fiber_with_corner_slab(width: int = 800, height: int = 1100) -> Image.Image:
    """Synthesize a dark woven desk mat (near-black border >= 50%) with a bright slab in top-left."""
    yy, xx = np.mgrid[0:height, 0:width]
    weave = (((xx // 4 + yy // 4) % 2) * 18 + 8).astype(np.uint8)
    # Bright glossy diagonal specular band so global foreground spans the whole desk.
    glare = ((np.abs((xx * 0.7) - (yy * 0.5) - 180) < 28) & ((xx + yy) % 6 < 3)).astype(np.uint8) * 65
    bg = np.clip(weave + glare, 0, 255)
    rgb = np.stack([bg, bg, bg], axis=2)
    img = Image.fromarray(rgb, mode="RGB")
    draw = ImageDraw.Draw(img)
    # Bright portrait slab placed in top-left corner (roughly x: 0.03..0.44, y: 0.02..0.52).
    x0, y0, x1, y1 = 24, 22, 352, 572
    draw.rounded_rectangle([x0, y0, x1, y1], radius=18, fill=(235, 236, 240), outline=(185, 190, 198), width=6)
    draw.rectangle([x0 + 26, y0 + 28, x1 - 26, y0 + 150], fill=(248, 248, 250), outline=(120, 125, 130), width=3)
    draw.ellipse([x0 + 60, y0 + 220, x1 - 60, y1 - 70], fill=(195, 198, 202), outline=(150, 152, 158), width=4)
    return img


def _png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_dark_backdrop_rejects_full_frame_carbon_fiber_mat():
    img = _make_carbon_fiber_with_corner_slab()
    w, h = img.size
    bounds = ip._detect_dark_backdrop_holder_bounds(img)
    if bounds is not None:
        bw, bh = bounds[2] - bounds[0], bounds[3] - bounds[1]
        assert bw * bh < 0.85 * w * h
        assert not (bw >= 0.92 * w and bh >= 0.92 * h)

    out_bytes, ow, oh, _ext = ip.process_item_image(
        _png_bytes(img),
        clean_cutout=True,
        enhance=True,
        shape_hint="slab",
        auto_crop=True,
    )
    assert ow < w * 0.8 and oh < h * 0.8
    out_img = Image.open(io.BytesIO(out_bytes))
    assert ip._is_tight_slab_cutout(out_img)


def test_is_tight_slab_cutout_rejects_dark_border_even_with_rounded_alpha_corners():
    w, h = 600, 860
    arr = np.full((h, w, 4), (20, 22, 24, 255), dtype=np.uint8)
    # Bright slab sitting inside a large dark carbon mat.
    arr[20:420, 20:260, :3] = 225
    # Simulate extract_rectangular_cutout punching tiny transparent rounded corners.
    for r, c in ((0, 0), (0, w - 1), (h - 1, 0), (h - 1, w - 1)):
        arr[r, c, 3] = 0
    uncropped = Image.fromarray(arr, mode="RGBA")
    assert ip._is_tight_slab_cutout(uncropped) is False

    # Clean tightly cropped slab with bright outer housing.
    clean_arr = np.full((600, 360, 4), (225, 228, 232, 255), dtype=np.uint8)
    clean_arr[0, 0, 3] = 0
    clean_arr[0, -1, 3] = 0
    clean_arr[-1, 0, 3] = 0
    clean_arr[-1, -1, 3] = 0
    clean_slab = Image.fromarray(clean_arr, mode="RGBA")
    assert ip._is_tight_slab_cutout(clean_slab) is True


@pytest.mark.django_db
def test_item_shape_hint_ignores_stray_grading_service_on_raw_coin(user_a):
    _, workspace, _ = user_a
    raw_coin = CollectionItem.objects.create(
        workspace=workspace,
        title="1921 Morgan Silver Dollar",
        category=CollectionItem.Category.COIN,
        grading_service=CollectionItem.GradingService.PCGS,
        grade="",
        cert_number="",
    )
    assert _item_shape_hint(raw_coin, ItemPhoto.Label.OBVERSE) == "coin"

    graded_slab = CollectionItem.objects.create(
        workspace=workspace,
        title="2021 Australia 1 Oz Silver Wedge-Tailed Eagle",
        category=CollectionItem.Category.SLAB,
        grading_service=CollectionItem.GradingService.NGC,
        grade="PF69",
        cert_number="6255905-034",
    )
    assert _item_shape_hint(graded_slab, ItemPhoto.Label.OBVERSE) == "slab"


@pytest.mark.django_db
def test_upload_photo_replace_photo_id_updates_in_place_without_duplicates(api_client, user_a):
    _, workspace, token = user_a
    auth_headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    item = CollectionItem.objects.create(
        workspace=workspace,
        title="2021 Wedge-Tailed Eagle",
        category=CollectionItem.Category.SLAB,
        grading_service=CollectionItem.GradingService.NGC,
        grade="PF69",
    )

    first_img = Image.new("RGB", (400, 600), (200, 200, 210))
    first_upload = SimpleUploadedFile("rev1.png", _png_bytes(first_img), content_type="image/png")
    resp1 = api_client.post(
        f"/api/v1/catalog/items/{item.id}/photos",
        data={
            "file": first_upload,
            "label": "REVERSE",
            "is_primary": "true",
            "auto_crop": "false",
            "remove_background": "false",
            "clean_cutout": "false",
        },
        **auth_headers,
    )
    assert resp1.status_code == 201
    original_id = resp1.json()["id"]
    assert item.photos.count() == 1

    cropped_img = Image.new("RGB", (260, 420), (220, 222, 228))
    cropped_upload = SimpleUploadedFile("rev_cropped.png", _png_bytes(cropped_img), content_type="image/png")
    resp2 = api_client.post(
        f"/api/v1/catalog/items/{item.id}/photos",
        data={
            "file": cropped_upload,
            "label": "REVERSE",
            "is_primary": "true",
            "auto_crop": "false",
            "remove_background": "false",
            "clean_cutout": "false",
            "replace_photo_id": original_id,
        },
        **auth_headers,
    )
    assert resp2.status_code == 201
    body2 = resp2.json()
    assert body2["id"] == original_id
    assert body2["is_primary"] is True
    assert body2["width"] == 260
    assert body2["height"] == 420
    assert item.photos.count() == 1
    assert json.loads(json.dumps(body2["label"])) == "REVERSE"
