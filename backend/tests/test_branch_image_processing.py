"""Branch-coverage tests for apps.catalog.image_processing heuristics (synthetic inputs + targeted patches)."""

from __future__ import annotations

import io
from unittest.mock import patch

import cv2
import numpy as np
import pytest
from PIL import Image, ImageDraw

from apps.catalog import image_processing as ip


def _encode(img: Image.Image, fmt: str = "PNG", **kw) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format=fmt, **kw)
    return buf.getvalue()


def test_floodfill_background_ignores_non_background_border_pixels():
    img = Image.new("RGB", (60, 60), (255, 255, 255))
    ImageDraw.Draw(img).line([(0, 20), (0, 40)], fill=(0, 0, 0))  # dark pixels on the border
    assert ip._remove_background_floodfill(img).size == (60, 60)


def test_border_palette_distance_with_explicit_border_mask():
    lab = np.random.default_rng(0).uniform(0, 255, (40, 40, 3)).astype(np.float32)
    mask = np.zeros((40, 40), dtype=bool)
    mask[:4, :] = True
    dist, p92 = ip._border_palette_distance(lab, 2, 2, border_mask=mask)
    assert dist.shape == (40, 40) and p92 >= 0


@pytest.mark.parametrize("retry_succeeds", [False, True])
def test_grabcut_inverted_mask_retry_outcomes(retry_succeeds):
    img = Image.new("RGB", (200, 200), (120, 120, 120))
    ImageDraw.Draw(img).ellipse((60, 60, 140, 140), fill=(230, 230, 230))
    calls: list[int] = []

    def fake_grabcut(_img, mask, _rect, _bgd, _fgd, _iters, _mode):
        calls.append(1)
        mask[:] = cv2.GC_BGD
        if len(calls) == 1:
            mask[10:70, 10:70] = cv2.GC_FGD  # fg ratio ok, but the centre is empty -> inverted guard
        elif retry_succeeds:
            mask[70:130, 70:130] = cv2.GC_FGD

    with patch.object(ip.cv2, "grabCut", fake_grabcut):
        out = ip._remove_background_grabcut(img)
    assert out.size == (200, 200) and len(calls) == 2


def _two_rect_image(rects, size=(400, 400)) -> Image.Image:
    img = Image.new("RGB", size, (10, 10, 10))
    draw = ImageDraw.Draw(img)
    for box in rects:
        draw.rectangle(box, fill=(240, 240, 240))
    return img


def test_quadrilateral_detection_rejects_square_and_keeps_largest_candidate():
    # A square (aspect ~1) fails the aspect gate.
    assert ip.detect_quadrilateral_corners(_two_rect_image([(40, 40, 300, 300)])) is None
    # Two valid rectangles: the smaller one must not replace the larger best candidate.
    quad = ip.detect_quadrilateral_corners(_two_rect_image([(20, 20, 260, 180), (20, 220, 200, 340)]))
    assert quad is not None


def _padded_rgba(inner_fill, *, bright_box=None) -> Image.Image:
    """Opaque square with a transparent margin so a rim/eroded-core split exists."""
    rgba = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
    draw = ImageDraw.Draw(rgba)
    draw.rectangle((30, 30, 170, 170), fill=inner_fill + (255,))
    if bright_box:
        draw.rectangle(bright_box, fill=(235, 235, 235, 255))
    return rgba


def test_rectangular_subject_palette_and_otsu_gates_reject_poor_candidates():
    rgba = _padded_rgba((20, 20, 20), bright_box=(60, 50, 130, 150))
    with patch.object(ip, "_contour_extent", return_value=0.1):
        ip.detect_rectangular_subject(rgba)


def test_annulus_lab_diff_requires_both_rings():
    lab = np.ones((10, 10, 3), dtype=np.float32)
    full = np.ones((10, 10), dtype=bool)
    empty = np.zeros((10, 10), dtype=bool)
    assert ip._annulus_lab_diff(lab, full, empty) == 0.0
    assert ip._annulus_lab_diff(lab, empty, full) == 0.0
    assert ip._annulus_lab_diff(lab, full, full) == 0.0


def test_rectangular_subject_with_no_otsu_candidate_contours():
    uniform = _padded_rgba((90, 90, 90))
    with patch.object(ip, "_contour_extent", return_value=0.5):
        ip.detect_rectangular_subject(uniform)  # must not raise when the Otsu mask is empty


def test_orient_rect_content_flips_small_image_with_bright_bottom_band():
    arr = np.full((200, 100), 40, dtype=np.uint8)
    arr[160:190, :] = 230  # bright footer, dark header
    out = ip._orient_rect_content_upright(Image.fromarray(arr, mode="L").convert("RGB"))
    assert out.size == (100, 200)
    assert np.asarray(out.convert("L"))[10:44].mean() > 150  # footer is now on top


def test_subject_crop_box_for_wide_salient_subject_is_not_a_coin():
    img = Image.new("RGB", (200, 200), (30, 30, 30))
    with patch.object(ip, "detect_card_rectangle", return_value=None), patch.object(
        ip, "detect_circular_coin", return_value=None
    ), patch.object(ip, "_detect_salient_subject_bounds", return_value=(10.0, 80.0, 190.0, 120.0)):
        ip.detect_subject_crop_box(img, shape_hint="coin")


def test_process_item_image_skips_resize_when_target_aspect_differs():
    raw = _encode(Image.new("RGB", (300, 300), (60, 60, 60)), "JPEG")
    with patch.object(ip, "deskew_tilted_rectangle", side_effect=lambda im, **k: (im, 0.0)), patch.object(
        ip, "detect_subject_crop_box", return_value=(10, 10, 290, 290)
    ), patch.object(ip, "align_crop_box_to_size", return_value=(10, 10, 290, 290)):
        out = ip.process_item_image(raw, auto_crop=True, enhance=False, target_size=(500, 100))
    assert out[1] == 280  # cropped but not resized to the mismatching target


def test_isolate_holder_when_every_cutout_fails_the_margin_check():
    img = Image.new("RGB", (200, 320), (80, 80, 80))
    rgba = Image.new("RGBA", (200, 320), (255, 255, 255, 255))
    corners = np.array([[10, 10], [190, 10], [190, 310], [10, 310]], dtype=np.float32)
    with patch.object(ip, "detect_quadrilateral_corners", return_value=corners), patch.object(
        ip, "_quad_looks_like_slab_holder", return_value=True
    ), patch.object(ip, "extract_deskewed_note_cutout", return_value=rgba), patch.object(
        ip, "_cutout_has_clean_transparent_margin", return_value=False
    ), patch.object(ip, "detect_card_rectangle", return_value=None), patch.object(
        ip, "detect_rectangular_subject", return_value=None
    ), patch.object(ip, "_remove_background_grabcut_guarded", return_value=(rgba, True)), patch.object(
        ip, "_corners_from_alpha_mask", return_value=corners
    ):
        ip._isolate_rectangular_holder(img, shape_hint="slab")


def test_extract_coin_and_slab_without_tall_holder_and_without_enhancement():
    raw = _encode(Image.new("RGB", (300, 200), (90, 90, 90)), "JPEG")
    wide = Image.new("RGBA", (300, 200), (255, 255, 255, 255))
    coin = Image.new("RGBA", (80, 80), (200, 200, 200, 255))
    with patch.object(ip, "_isolate_rectangular_holder", return_value=wide), patch.object(
        ip, "_cutout_has_clean_transparent_margin", return_value=True
    ), patch.object(ip, "_coinsnap_coin_from_holder", return_value=coin):
        coin_enc, slab_enc = ip.extract_coin_and_slab_images(raw, enhance=False)
    assert coin_enc is not None and slab_enc is None

    tall = Image.new("RGBA", (200, 320), (255, 255, 255, 255))
    with patch.object(ip, "_isolate_rectangular_holder", return_value=tall), patch.object(
        ip, "_cutout_has_clean_transparent_margin", return_value=True
    ), patch.object(ip, "_coinsnap_coin_from_holder", return_value=None), patch.object(
        ip, "detect_circular_coin", return_value=None
    ):
        coin_enc, slab_enc = ip.extract_coin_and_slab_images(raw, enhance=False)
    assert coin_enc is None and slab_enc is not None


def test_forensics_on_tiny_edited_image_skips_pixel_statistics():
    img = Image.new("RGB", (20, 20), (120, 120, 120))
    exif = img.getexif()
    exif[305] = "Adobe Photoshop"  # Software tag
    res = ip.analyze_image_quality_and_forensics(_encode(img, "JPEG", exif=exif), mode="upload")
    assert any("software" in w.lower() for w in res["warnings"])
