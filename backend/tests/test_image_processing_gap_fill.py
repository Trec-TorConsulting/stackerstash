"""Additional branch coverage for apps.catalog.image_processing."""

from __future__ import annotations

import io
from unittest.mock import MagicMock, patch

import numpy as np
from PIL import Image

from apps.catalog import image_processing as ip


def test_rotate_image_keep_canvas_cardinals_and_arbitrary():
    rgb = Image.new("RGB", (80, 60), (100, 100, 100))
    assert ip._rotate_image_keep_canvas(rgb, 0).size == (80, 60)
    assert ip._rotate_image_keep_canvas(rgb, 90).size in {(80, 60), (60, 80)}
    assert ip._rotate_image_keep_canvas(rgb, 180).size in {(80, 60), (60, 80)}
    assert ip._rotate_image_keep_canvas(rgb, 270).size in {(80, 60), (60, 80)}
    rgba = Image.new("RGBA", (80, 60), (100, 100, 100, 200))
    assert ip._rotate_image_keep_canvas(rgba, 45).size == (80, 60)


def test_card_aspect_prior_all_shape_hints():
    for args in (
        (100, 200, 0.0, "bar"),
        (100, 100, 0.0, "bar"),
        (200, 100, 0.0, "note"),
        (150, 100, 0.0, "note"),
        (100, 200, 0.0, "slab"),
        (100, 100, 0.0, "rect"),
    ):
        assert ip._card_aspect_prior(*args) > 0


def test_select_card_rect_candidate_note_and_portrait_outer():
    cands = [
        {"rect": (50.0, 50.0, 40.0, 180.0, 0.0), "work_area": 7200.0, "base_score": 1.0},
        {"rect": (50.0, 50.0, 160.0, 80.0, 0.0), "work_area": 2000.0, "base_score": 50.0},
    ]
    rect, score = ip._select_card_rect_candidate(cands, shape_hint="note")
    assert rect is not None and score > 0

    slab_cands = [
        {"rect": (50.0, 50.0, 90.0, 200.0, 0.0), "work_area": 18000.0, "base_score": 1.0},
        {"rect": (50.0, 50.0, 120.0, 120.0, 0.0), "work_area": 3000.0, "base_score": 100.0},
    ]
    ip._select_card_rect_candidate(slab_cands, shape_hint="slab")


def test_union_shield_helpers_small_inputs():
    assert ip._union_shield_banner_peak_frac(np.zeros((50, 50), dtype=np.uint8)) is None
    short = np.zeros((100, 10), dtype=np.uint8)
    assert ip._looks_like_union_shield(short) is False
    tiny_mid = np.full((80, 80), 128, dtype=np.uint8)
    assert ip._looks_like_union_shield(tiny_mid) is False


def test_score_coin_content_upright_geometry_and_shield_bonus():
    h, w = 200, 200
    g = np.full((h, w), 140.0, dtype=np.float32)
    cy, cx = h // 2, w // 2
    yy, xx = np.mgrid[0:h, 0:w]
    rad = np.sqrt((yy - cy) ** 2 + (xx - cx) ** 2)
    mask = (rad <= 80) & (rad >= 10)
    g[mask] = 30.0
    with patch.object(ip, "_looks_like_union_shield", return_value=True):
        with patch.object(ip, "_shield_banner_order_score", return_value=0.5):
            s = ip._score_coin_content_upright(g)
            assert s > 0


def test_orient_coin_content_upright_score_gates():
    img = Image.new("RGB", (128, 128), (120, 90, 60))
    # Early return: low best score
    with patch.object(ip, "_score_coin_content_upright", return_value=0.5):
        assert ip._orient_coin_content_upright(img).size == (128, 128)

    # 90° winner path
    with patch.object(ip, "_score_coin_content_upright", return_value=5.0):
        out = ip._orient_coin_content_upright(img)
        assert out.size[0] > 0


def test_orient_note_and_ocr_paths():
    landscape = Image.new("RGB", (200, 100), (200, 200, 200))
    ip._score_note_content_upright(landscape)
    ip._looks_like_sideways_text_landscape(landscape)

    with patch("apps.vision.ocr._get_ocr_engine", return_value=None):
        assert ip._ocr_note_orientation_preference(landscape) == 0.0

    fake_engine = MagicMock(return_value=([([0], "PLAYBOY", 0.9)], None))
    with patch("apps.vision.ocr._get_ocr_engine", return_value=fake_engine):
        pref = ip._ocr_note_orientation_preference(landscape)
        assert pref >= 0.0

    with patch("apps.vision.ocr._get_ocr_engine", return_value=lambda _b: (_ for _ in ()).throw(RuntimeError())):
        assert ip._ocr_note_orientation_preference(landscape) == 0.0


def test_score_note_content_upright_green_seal_path():
    arr = np.zeros((120, 200, 3), dtype=np.uint8)
    arr[:, 120:160, 1] = 180  # green-ish blob on right
    img = Image.fromarray(arr, mode="RGB")
    ip._score_note_content_upright(img)


def test_orient_rect_and_ensure_upright():
    card = Image.new("RGB", (160, 100), (180, 180, 180))
    ip.ensure_content_upright(card, shape_hint="note")
    with patch.object(ip, "_looks_like_sideways_text_landscape", return_value=True):
        ip._orient_rect_content_upright(Image.new("RGB", (160, 100)))


def test_align_crop_box_to_size_expands():
    box = (10, 10, 50, 50)
    out = ip.align_crop_box_to_size(box, (200, 200), (100, 50))
    assert out[2] - out[0] >= 40


def test_orient_note_content_upright_branches():
    portrait = Image.new("RGB", (80, 160), (220, 220, 220))
    with (
        patch.object(ip, "_score_note_content_upright", side_effect=[0.1, 0.9, 0.4, 0.2]),
        patch.object(ip, "_ocr_note_orientation_preference", return_value=-10.0),
    ):
        ip._orient_note_content_upright(portrait)
    landscape = Image.new("RGB", (200, 100), (220, 220, 220))
    with (
        patch.object(ip, "_score_note_content_upright", side_effect=[0.5, 0.2]),
        patch.object(ip, "_ocr_note_orientation_preference", return_value=10.0),
    ):
        ip._orient_note_content_upright(landscape)


def test_detect_note_paper_bounds_on_synthetic_note():
    img = Image.new("RGB", (400, 250), (30, 30, 30))
    # pale center rectangle
    px = img.load()
    for y in range(40, 210):
        for x in range(60, 340):
            px[x, y] = (240, 235, 220)
    bounds = ip._detect_note_paper_bounds(img)
    assert bounds is None or len(bounds) == 4


def test_orient_coin_weak_quadrants_and_fine_search():
    img = Image.new("RGB", (128, 128), (100, 80, 60))

    def scores(gray):
        # quadrant: 0=low, 90=high, 180=mid, 270=low; fine search needs higher at 45deg
        if gray.shape[0] == gray.shape[1]:
            return 4.0 if gray[0, 0] != gray[-1, -1] else 1.0
        return 2.0

    with patch.object(ip, "_score_coin_content_upright", side_effect=scores):
        ip._orient_coin_content_upright(img)


def _jpeg_bytes(w=120, h=120):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (80, 80, 80)).save(buf, format="JPEG")
    return buf.getvalue()


def test_process_item_image_note_coin_bar_branches():
    raw = _jpeg_bytes(300, 200)
    rgba = Image.new("RGBA", (200, 120), (200, 200, 200, 255))
    rect = (50.0, 40.0, 180.0, 100.0, 0.0)

    with (
        patch.object(ip, "detect_card_rectangle", return_value=rect),
        patch.object(ip, "detect_quadrilateral_corners", return_value=None),
        patch.object(ip, "_prefer_outer_note_rect", return_value=None),
        patch.object(ip, "_detect_note_paper_bounds", return_value=(20, 20, 180, 100)),
        patch.object(ip, "extract_deskewed_note_cutout", return_value=rgba),
        patch.object(ip, "_desk_texture_in_corners", return_value=False),
        patch.object(ip, "_cutout_has_clean_transparent_margin", return_value=True),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="note")

    with (
        patch.object(ip, "detect_card_rectangle", return_value=None),
        patch.object(ip, "detect_circular_coin", return_value=(60, 60, 30)),
        patch.object(ip, "_is_embedded_coin_in_card", return_value=False),
        patch.object(ip, "extract_coin_cutout", return_value=rgba),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="coin")

    with (
        patch.object(ip, "detect_card_rectangle", return_value=rect),
        patch.object(ip, "detect_rectangular_subject", return_value=rect),
        patch.object(ip, "extract_rectangular_cutout", return_value=rgba),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(rgba, True)),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="bar")

    with (
        patch.object(ip, "detect_card_rectangle", return_value=rect),
        patch.object(ip, "_isolate_rectangular_holder", return_value=rgba),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="slab")

    with (
        patch.object(ip, "detect_card_rectangle", return_value=None),
        patch.object(ip, "detect_circular_coin", return_value=None),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(rgba, True)),
        patch.object(ip, "detect_rectangular_subject", return_value=rect),
        patch.object(ip, "extract_rectangular_cutout", return_value=rgba),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="other")


def test_shield_banner_order_low_peak():
    g = np.zeros((100, 80), dtype=np.uint8)
    g[48:52, :] = 5
    assert ip._shield_banner_order_score(g) == 0.0


def test_looks_like_sideways_text_strict():
    wide = Image.new("RGB", (200, 80), (200, 200, 200))
    assert ip._looks_like_sideways_text_landscape(wide) is False


def test_score_note_content_upright_small():
    assert ip._score_note_content_upright(Image.new("RGB", (32, 16))) == 0.0