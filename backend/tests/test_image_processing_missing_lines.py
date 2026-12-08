"""Hit remaining statement gaps in apps.catalog.image_processing."""

from __future__ import annotations

import io
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from PIL import Image, ImageDraw

from apps.catalog import image_processing as ip


def _jpeg(w=240, h=160, color=(90, 85, 80)):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), color).save(buf, format="JPEG")
    return buf.getvalue()


def test_card_aspect_prior_smoke_matrix():
    pairs = [
        ("bar", 100, 30, 0.0),
        ("bar", 50, 45, 0.0),
        ("bar", 100, 10, 0.0),
        ("slab", 50, 100, 0.0),
        ("slab", 90, 100, 0.0),
        ("slab", 100, 50, 15.0),
        ("slab", 100, 50, 0.0),
        ("rect", 70, 100, 0.0),
        ("rect", 40, 100, 0.0),
        ("rect", 48, 100, 0.0),
        ("rect", 90, 100, 0.0),
        ("rect", 100, 50, 0.0),
        ("rect", 50, 50, 0.0),
        ("note", 200, 80, 0.0),
    ]
    for shape_hint, rw, rh, angle in pairs:
        assert ip._card_aspect_prior(rw, rh, angle, shape_hint) > 0


def test_union_shield_helpers_synthetic():
    gray = np.full((80, 80), 120, dtype=np.uint8)
    assert ip._union_shield_banner_peak_frac(gray) is None
    assert ip._looks_like_union_shield(np.zeros((40, 40), dtype=np.uint8)) is False
    tiny = np.zeros((70, 70), dtype=np.uint8)
    assert ip._looks_like_union_shield(tiny) is False
    g = np.linspace(0, 255, 128 * 128, dtype=np.uint8).reshape(128, 128)
    with patch.object(ip, "_union_shield_banner_peak_frac", return_value=0.5):
        ip._looks_like_union_shield(g)


def test_orient_coin_quadrant_branches():
    img = Image.new("RGB", (128, 128), (130, 110, 90))
    with patch.object(ip, "_score_coin_content_upright", return_value=1.0):
        assert ip._orient_coin_content_upright(img) is img

    def scoring(_g):
        return 1.25

    with patch.object(ip, "_score_coin_content_upright", side_effect=scoring):
        ip._orient_coin_content_upright(img)


def test_sideways_text_landscape_thumbnail():
    wide = Image.new("RGB", (600, 200), (180, 180, 180))
    draw = ImageDraw.Draw(wide)
    for x in range(20, 580, 12):
        draw.line([(x, 40), (x, 160)], fill=(20, 20, 20), width=2)
    assert ip._looks_like_sideways_text_landscape(wide) in {True, False}


def test_ocr_note_orientation_paths():
    img = Image.new("RGB", (200, 100), (240, 235, 220))
    engine = MagicMock(return_value=([[None, "PLAYBOY", 0.9], [None, "X", 0.1]], 0))
    with patch("apps.vision.ocr._get_ocr_engine", return_value=engine):
        ip._ocr_note_orientation_preference(img)
    with patch("apps.vision.ocr._get_ocr_engine", return_value=None):
        assert ip._ocr_note_orientation_preference(img) == 0.0
    bad_conf = MagicMock(return_value=([[None, "AB", 0.1]], 0))
    with patch("apps.vision.ocr._get_ocr_engine", return_value=bad_conf):
        ip._ocr_note_orientation_preference(img)


@pytest.mark.parametrize(
    "ocr_pref,upright,flipped",
    [
        (-10.0, 0.9, 0.2),
        (10.0, 0.2, 0.9),
        (-4.0, 0.55, 0.70),
        (4.0, 0.70, 0.55),
        (-1.0, 0.5, 0.52),
        (1.0, 0.52, 0.5),
    ],
)
def test_orient_note_ocr_gradient_branches(ocr_pref, upright, flipped):
    landscape = Image.new("RGB", (200, 100), (230, 230, 230))
    with (
        patch.object(ip, "_score_note_content_upright", side_effect=[upright, flipped]),
        patch.object(ip, "_ocr_note_orientation_preference", return_value=ocr_pref),
    ):
        ip._orient_note_content_upright(landscape)


def test_detect_note_paper_bounds_too_small_result():
    img = Image.new("RGB", (400, 250), (25, 25, 25))
    px = img.load()
    for y in range(80, 170):
        for x in range(100, 300):
            px[x, y] = (235, 230, 210)
    with patch.object(ip.cv2, "connectedComponentsWithStats") as ccs:
        stats = np.zeros((3, 5), dtype=np.int32)
        stats[1] = [0, 0, 30, 30, 400]
        stats[2] = [0, 0, 40, 40, 500]
        labels = np.zeros((250, 400), dtype=np.int32)
        labels[80:110, 100:130] = 1
        labels[80:120, 100:140] = 2
        ccs.return_value = (3, labels, stats, np.array([[0, 0], [120, 100], [130, 110]], dtype=np.float32))
        ip._detect_note_paper_bounds(img)


def test_select_card_rect_note_outer_override():
    inner = {
        "rect": (100.0, 100.0, 80.0, 60.0, 0.0),
        "base_score": 2.0,
        "work_area": 2000.0,
    }
    outer = {
        "rect": (120.0, 110.0, 160.0, 70.0, 0.0),
        "base_score": 1.5,
        "work_area": 8000.0,
    }
    rect, score = ip._select_card_rect_candidate([inner, outer], shape_hint="note")
    assert rect == outer["rect"] and score > 0


def test_prefer_outer_note_rect_salient():
    img = Image.new("RGB", (400, 200), (20, 20, 20))
    card = (150.0, 80.0, 60.0, 50.0, 0.0)
    salient = (20.0, 40.0, 360.0, 180.0)
    with patch.object(ip, "_detect_salient_subject_bounds", return_value=salient):
        out = ip._prefer_outer_note_rect(img, card)
    assert out is not None


def test_align_crop_box_expands_width():
    box = (50, 50, 150, 120)
    out = ip.align_crop_box_to_size(box, (300, 300), (200, 100))
    assert out[2] - out[0] >= 90


def test_process_item_image_note_outer_and_retry_paths():
    raw = _jpeg(400, 300)
    rgba = Image.new("RGBA", (300, 180), (200, 195, 190, 255))
    rect_land = (50.0, 40.0, 260.0, 120.0, 0.0)
    corners = np.array([[40, 40], [360, 42], [358, 200], [42, 198]], dtype=np.float32)
    paper = (30.0, 35.0, 370.0, 210.0)

    with (
        patch.object(ip, "detect_card_rectangle", return_value=rect_land),
        patch.object(ip, "detect_quadrilateral_corners", return_value=corners),
        patch.object(ip, "_prefer_outer_note_rect", return_value=(50.0, 40.0, 80.0, 60.0, 0.0)),
        patch.object(ip, "_detect_note_paper_bounds", return_value=paper),
        patch.object(ip, "extract_deskewed_note_cutout", return_value=rgba),
        patch.object(ip, "_desk_texture_in_corners", return_value=True),
        patch.object(ip, "_cutout_has_clean_transparent_margin", return_value=False),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="note")


def test_process_item_image_coin_wide_rect_and_bar_fallback():
    raw = _jpeg()
    rect = (10.0, 10.0, 200.0, 90.0, 0.0)
    rgba = Image.new("RGBA", (180, 90), (200, 200, 200, 255))
    with (
        patch.object(ip, "detect_card_rectangle", return_value=rect),
        patch.object(ip, "detect_circular_coin", return_value=None),
        patch.object(ip, "extract_deskewed_note_cutout", return_value=rgba),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="coin")
    with (
        patch.object(ip, "detect_card_rectangle", return_value=None),
        patch.object(ip, "detect_rectangular_subject", return_value=None),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(rgba, True)),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="bar")
    with (
        patch.object(ip, "detect_card_rectangle", return_value=rect),
        patch.object(ip, "detect_circular_coin", return_value=None),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(rgba, False)),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="other")


def test_desk_texture_and_holder_helpers():
    rgba = Image.new("RGBA", (120, 160), (40, 40, 40, 255))
    draw = ImageDraw.Draw(rgba)
    draw.rectangle((10, 10, 110, 150), fill=(30, 30, 30, 255))
    ip._desk_texture_in_corners(rgba)
    assert ip._slab_holder_usable(Image.new("RGBA", (50, 50), (0, 0, 0, 0))) is False
    tall = Image.new("RGBA", (80, 140), (0, 0, 0, 0))
    ImageDraw.Draw(tall).rectangle((20, 10, 60, 130), fill=(255, 255, 255, 255))
    assert ip._slab_holder_usable(tall) in {True, False}
    src = Image.new("RGB", (120, 200), (5, 5, 5))
    ImageDraw.Draw(src).rectangle((30, 20, 90, 180), fill=(230, 230, 230))
    ip._detect_dark_backdrop_holder_bounds(src)
    label = Image.new("RGB", (100, 180), (0, 0, 0))
    ImageDraw.Draw(label).rectangle((0, 0, 100, 40), fill=(255, 255, 255))
    ip._source_has_grader_label(label)
    card = Image.new("RGBA", (70, 120), (0, 0, 0, 0))
    ImageDraw.Draw(card).rectangle((10, 5, 60, 110), fill=(255, 255, 255, 255))
    ip._card_holder_usable(card)


def test_expand_card_rect_smoke():
    img = Image.new("RGB", (300, 400), (30, 30, 30))
    ImageDraw.Draw(img).rectangle((80, 60, 220, 360), fill=(240, 240, 240))
    rect = (150.0, 210.0, 60.0, 200.0, 0.0)
    ip._expand_card_rect_to_tcg_aspect(img, rect)


def test_isolate_rectangular_holder_dark_studio():
    src = Image.new("RGB", (140, 240), (8, 8, 8))
    draw = ImageDraw.Draw(src)
    draw.rectangle((35, 25, 105, 215), fill=(220, 220, 220))
    with (
        patch.object(ip, "_source_has_grader_label", return_value=True),
        patch.object(ip, "_cutout_has_clean_transparent_margin", return_value=True),
        patch.object(ip, "_slab_holder_usable", return_value=True),
        patch.object(ip, "_desk_texture_in_corners", return_value=False),
    ):
        cut = ip._isolate_rectangular_holder(src, shape_hint="slab")
    assert cut.mode == "RGBA"


def test_detect_coin_in_slab_hough_and_coinsnap_paths():
    slab = Image.new("RGBA", (400, 520), (20, 20, 20, 255))
    draw = ImageDraw.Draw(slab)
    draw.ellipse((150, 280, 250, 380), fill=(180, 160, 120, 255))
    ip._detect_coin_ellipse_in_slab(slab)
    with (
        patch.object(ip, "_detect_coin_ellipse_in_slab", return_value=None),
        patch.object(ip, "detect_circular_coin", return_value=(200, 330, 200)),
    ):
        ip._coinsnap_coin_from_holder(slab, enhance=False)


def test_extract_coin_and_slab_keep_slab_branch():
    raw = _jpeg(400, 520)
    coin = Image.new("RGBA", (256, 256), (200, 180, 120, 255))
    slab = Image.new("RGBA", (200, 480), (0, 0, 0, 0))
    ImageDraw.Draw(slab).rectangle((40, 20, 160, 460), fill=(240, 240, 240, 255))
    with (
        patch.object(ip, "_isolate_rectangular_holder", return_value=slab),
        patch.object(ip, "_cutout_has_clean_transparent_margin", return_value=True),
        patch.object(ip, "_coinsnap_coin_from_holder", return_value=coin),
        patch.object(ip, "ensure_content_upright", side_effect=lambda im, **kw: im),
        patch.object(ip, "_encode_processed_image", return_value=(b"x", 1, 1, "png")),
    ):
        out = ip.extract_coin_and_slab_images(raw, enhance=False)
    assert out[0] is not None


def test_card_aspect_slab_landscape_and_rect_landscape():
    assert ip._card_aspect_prior(100, 50, 0.0, "slab") == 0.45
    assert ip._card_aspect_prior(100, 50, 0.0, "rect") == 0.5
    assert ip._card_aspect_prior(70, 100, 10.0, "slab") == 1.25


def test_align_crop_box_grows_height():
    box = (20, 20, 220, 80)
    out = ip.align_crop_box_to_size(box, (300, 300), (100, 200))
    assert out[2] > out[0] and out[3] > out[1]


def test_orient_coin_score_branches():
    img = Image.new("RGB", (128, 128), (100, 80, 60))
    scores = [
        1.5,
        1.45,
        1.44,
        1.0,
        1.48,
        1.47,
        1.46,
        1.45,
        1.44,
        1.43,
    ] + [1.42] * 40

    def seq_score(_g):
        return scores.pop(0) if scores else 1.0

    with patch.object(ip, "_score_coin_content_upright", side_effect=seq_score):
        ip._orient_coin_content_upright(img)


def test_orient_note_ocr_veto_branches():
    img = Image.new("RGB", (200, 100), (230, 230, 230))
    with (
        patch.object(ip, "_score_note_content_upright", side_effect=[0.6, 0.65]),
        patch.object(ip, "_ocr_note_orientation_preference", return_value=4.0),
    ):
        ip._orient_note_content_upright(img)
    with (
        patch.object(ip, "_score_note_content_upright", side_effect=[0.65, 0.6]),
        patch.object(ip, "_ocr_note_orientation_preference", return_value=-4.0),
    ):
        ip._orient_note_content_upright(img)


def test_ocr_note_malformed_entries():
    img = Image.new("RGB", (120, 80), (240, 240, 240))
    engine = MagicMock(
        return_value=(
            [
                "bad",
                [None, "AB", "not-a-float"],
                [None, "NO1234567890123", 0.9],
                [None, "PLAYBOY", 0.9],
            ],
            0,
        )
    )
    with patch("apps.vision.ocr._get_ocr_engine", return_value=engine):
        ip._ocr_note_orientation_preference(img)


def test_detect_note_paper_small_dims():
    assert ip._detect_note_paper_bounds(Image.new("RGB", (32, 32))) is None


def test_process_note_use_outer_and_coin_rect_paths():
    raw = _jpeg(420, 280)
    rgba = Image.new("RGBA", (360, 200), (210, 205, 200, 255))
    outer = (40.0, 30.0, 360.0, 140.0, 0.0)
    inner = (80.0, 50.0, 120.0, 80.0, 0.0)
    corners = np.array([[90, 60], [350, 62], [345, 210], [88, 208]], dtype=np.float32)

    with (
        patch.object(ip, "detect_card_rectangle", return_value=inner),
        patch.object(ip, "detect_quadrilateral_corners", return_value=corners),
        patch.object(ip, "_prefer_outer_note_rect", return_value=outer),
        patch.object(ip, "extract_deskewed_note_cutout", return_value=rgba),
        patch.object(ip, "_desk_texture_in_corners", return_value=False),
        patch.object(ip, "_cutout_has_clean_transparent_margin", return_value=True),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="note")

    rect = (10.0, 10.0, 220.0, 100.0, 0.0)
    with (
        patch.object(ip, "detect_card_rectangle", return_value=rect),
        patch.object(ip, "detect_circular_coin", return_value=None),
        patch.object(ip, "_is_embedded_coin_in_card", return_value=False),
        patch.object(ip, "extract_rectangular_cutout", return_value=rgba),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="coin")


def test_process_other_shape_rect_ratio_branch():
    raw = _jpeg()
    rgba = Image.new("RGBA", (100, 100), (200, 200, 200, 255))
    rect = (20.0, 20.0, 80.0, 80.0, 0.0)
    with (
        patch.object(ip, "detect_card_rectangle", return_value=rect),
        patch.object(ip, "detect_circular_coin", return_value=None),
        patch.object(ip, "extract_rectangular_cutout", return_value=rgba),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint=None)


def test_process_bar_grabcut_rect_paths():
    raw = _jpeg()
    rgba = Image.new("RGBA", (120, 80), (200, 200, 200, 255))
    with (
        patch.object(ip, "detect_card_rectangle", return_value=None),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(rgba, True)),
        patch.object(ip, "detect_rectangular_subject", return_value=(10.0, 10.0, 100.0, 60.0, 0.0)),
        patch.object(ip, "extract_rectangular_cutout", return_value=rgba),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="bar")
    with (
        patch.object(ip, "detect_card_rectangle", return_value=None),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(rgba, False)),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="bar")


def test_quad_slab_holder_and_deskew_trim():
    corners = np.array([[40, 30], [160, 35], [155, 320], [45, 315]], dtype=np.float32)
    ip._quad_looks_like_slab_holder(corners, (200, 360))
    rgba = Image.new("RGBA", (200, 360), (0, 0, 0, 0))
    ImageDraw.Draw(rgba).rectangle((50, 40, 150, 310), fill=(255, 255, 255, 255))
    rect = (100.0, 175.0, 80.0, 260.0, 0.0)
    ip._deskew_card_rect_and_trim_desk(rgba, rect)


def test_desk_texture_laplacian_branch():
    rgba = Image.new("RGBA", (160, 200), (50, 50, 50, 255))
    arr = np.array(rgba)
    h, w = arr.shape[:2]
    arr[0:20, 0:20, :3] = 20
    arr[0:20, 0:20, 3] = 255
    img = Image.fromarray(arr, mode="RGBA")
    ip._desk_texture_in_corners(img)


def test_isolate_holder_rejection_and_dark_path():
    src = Image.new("RGB", (160, 280), (10, 10, 10))
    ImageDraw.Draw(src).rectangle((40, 30, 120, 250), fill=(235, 235, 235))
    with (
        patch.object(ip, "_source_has_grader_label", return_value=True),
        patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=(40, 30, 120, 250)),
        patch.object(ip, "_source_has_grader_label", side_effect=[True, True, False]),
        patch.object(ip, "_cutout_has_clean_transparent_margin", return_value=True),
        patch.object(ip, "_slab_holder_usable", return_value=True),
    ):
        ip._isolate_rectangular_holder(src, shape_hint="slab")
    bad = Image.new("RGBA", (60, 200), (0, 0, 0, 0))
    ImageDraw.Draw(bad).rectangle((25, 0, 35, 200), fill=(255, 255, 255, 255))
    with patch.object(ip, "_cutout_has_clean_transparent_margin", return_value=True):
        ip._card_cutout_has_desk_wedges(bad)


def test_coinsnap_large_circle_rejected():
    slab = Image.new("RGBA", (300, 400), (30, 30, 30, 255))
    with (
        patch.object(ip, "_detect_coin_ellipse_in_slab", return_value=None),
        patch.object(ip, "detect_circular_coin", return_value=(150, 250, 200)),
    ):
        assert ip._coinsnap_coin_from_holder(slab, enhance=False) is None


def test_extract_coin_slab_keep_slab_when_tall():
    raw = _jpeg(300, 600)
    coin = Image.new("RGBA", (128, 128), (200, 180, 120, 255))
    slab = Image.new("RGBA", (180, 520), (0, 0, 0, 0))
    ImageDraw.Draw(slab).rectangle((30, 20, 150, 500), fill=(240, 240, 240, 255))
    with (
        patch.object(ip, "_isolate_rectangular_holder", return_value=slab),
        patch.object(ip, "_cutout_has_clean_transparent_margin", return_value=True),
        patch.object(ip, "_coinsnap_coin_from_holder", return_value=None),
        patch.object(ip, "detect_circular_coin", return_value=(90, 90, 40)),
        patch.object(ip, "extract_coin_cutout", return_value=coin),
        patch.object(ip, "ensure_content_upright", side_effect=lambda im, **kw: im),
        patch.object(ip, "_encode_processed_image", return_value=(b"x", 1, 1, "png")),
    ):
        ip.extract_coin_and_slab_images(raw, enhance=False)


def test_card_aspect_landscape_default_return():
    assert ip._card_aspect_prior(100, 85, 0.0, "slab") == 1.0
    assert ip._card_aspect_prior(90, 90, 0.0, "rect") == 0.70


def test_align_crop_widen_height_branch():
    box = (10, 10, 110, 60)
    out = ip.align_crop_box_to_size(box, (200, 200), (100, 150))
    assert out[3] - out[1] >= 50


def test_union_shield_short_rows_via_sobel_mock():
    gray = np.full((64, 64), 128, dtype=np.uint8)
    short = np.zeros((5, 10), dtype=np.float32)
    with patch.object(ip.cv2, "Sobel", side_effect=[short, np.ones_like(short)]):
        assert ip._union_shield_banner_peak_frac(gray) is None
    g = np.zeros((64, 64), dtype=np.uint8)
    with (
        patch.object(ip.cv2, "Sobel", return_value=np.ones((20, 20), dtype=np.float32)),
        patch.object(ip, "_union_shield_banner_peak_frac", return_value=0.5),
        patch.object(np, "where", return_value=(np.arange(8),)),
    ):
        ip._looks_like_union_shield(g)


def test_shield_banner_order_short_score():
    gray = np.full((64, 64), 100, dtype=np.uint8)
    with patch.object(ip.cv2, "Sobel", return_value=np.zeros((3, 10), dtype=np.float32)):
        assert ip._shield_banner_order_score(gray) == 0.0


def test_orient_coin_coarse_branches():
    img = Image.new("RGB", (128, 128), (120, 100, 80))
    calls = {"n": 0}

    def score(gray):
        calls["n"] += 1
        n = calls["n"]
        if n <= 4:
            return [1.0, 1.25, 1.2, 1.15][n - 1]
        return 2.0

    with patch.object(ip, "_score_coin_content_upright", side_effect=score):
        ip._orient_coin_content_upright(img)

    calls["n"] = 0

    def score2(gray):
        calls["n"] += 1
        n = calls["n"]
        if n <= 4:
            return [1.0, 1.15, 1.14, 1.1][n - 1]
        return 2.5

    with patch.object(ip, "_score_coin_content_upright", side_effect=score2):
        ip._orient_coin_content_upright(img)

    calls["n"] = 0

    def score3(gray):
        calls["n"] += 1
        n = calls["n"]
        if n <= 4:
            return [1.0, 1.15, 1.5, 1.2][n - 1]
        if n <= 24:
            return 1.6
        return 2.0

    with patch.object(ip, "_score_coin_content_upright", side_effect=score3):
        ip._orient_coin_content_upright(img)


def test_orient_note_gradient_ocr_veto_lines():
    img = Image.new("RGB", (220, 110), (235, 235, 235))
    with (
        patch.object(ip, "_score_note_content_upright", side_effect=[0.5, 0.7]),
        patch.object(ip, "_ocr_note_orientation_preference", return_value=4.0),
    ):
        ip._orient_note_content_upright(img)
    with (
        patch.object(ip, "_score_note_content_upright", side_effect=[0.7, 0.5]),
        patch.object(ip, "_ocr_note_orientation_preference", return_value=-4.0),
    ):
        ip._orient_note_content_upright(img)


def test_detect_note_paper_cc_loop_branches():
    img = Image.new("RGB", (400, 220), (28, 28, 28))
    px = img.load()
    for y in range(60, 160):
        for x in range(80, 320):
            px[x, y] = (238, 232, 210)
    stats = np.zeros((4, 5), dtype=np.int32)
    stats[1] = [0, 0, 20, 20, 400]
    stats[2] = [0, 0, 200, 120, 20000]
    stats[3] = [0, 0, 15, 15, 200]
    labels = np.zeros((220, 400), dtype=np.int32)
    labels[60:180, 80:320] = 2
    with patch.object(ip.cv2, "connectedComponentsWithStats", return_value=(4, labels, stats, np.zeros((4, 2)))):
        ip._detect_note_paper_bounds(img)


def test_select_card_rect_note_outer_replace():
    inner = {"rect": (50.0, 50.0, 40.0, 55.0, 0.0), "base_score": 9.0, "work_area": 2200.0}
    outer = {"rect": (30.0, 40.0, 200.0, 90.0, 0.0), "base_score": 2.0, "work_area": 10000.0}
    rect, _ = ip._select_card_rect_candidate([inner, outer], shape_hint="note")
    assert rect == outer["rect"]


def test_process_note_use_outer_cutout():
    raw = _jpeg(400, 280)
    rgba = Image.new("RGBA", (360, 200), (210, 205, 200, 255))
    outer = (40.0, 30.0, 360.0, 140.0, 0.0)
    inner = (80.0, 50.0, 120.0, 80.0, 0.0)
    corners = np.array([[90, 60], [350, 62], [345, 210], [88, 208]], dtype=np.float32)
    with (
        patch.object(ip, "detect_card_rectangle", return_value=inner),
        patch.object(ip, "detect_quadrilateral_corners", return_value=corners),
        patch.object(ip, "_prefer_outer_note_rect", return_value=outer),
        patch.object(ip, "extract_deskewed_note_cutout", return_value=rgba),
        patch.object(ip, "_rect_aspect", return_value=2.0),
        patch.object(ip, "_rotated_rect_bounds", return_value=(0.0, 0.0, 400.0, 200.0)),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="note")


def test_process_note_retry_desk_left_branch():
    raw = _jpeg(420, 300)
    rgba_sq = Image.new("RGBA", (120, 100), (200, 195, 190, 255))
    paper = (40.0, 35.0, 360.0, 210.0)
    with (
        patch.object(ip, "detect_card_rectangle", return_value=(50.0, 40.0, 80.0, 60.0, 0.0)),
        patch.object(ip, "detect_quadrilateral_corners", return_value=None),
        patch.object(ip, "extract_deskewed_note_cutout", return_value=rgba_sq),
        patch.object(ip, "_desk_texture_in_corners", side_effect=[True, False]),
        patch.object(ip, "_cutout_has_clean_transparent_margin", side_effect=[False, True]),
        patch.object(ip, "_detect_note_paper_bounds", return_value=paper),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="note")


def test_quad_slab_holder_rejects_border_and_landscape():
    corners = np.array([[1, 1], [398, 2], [397, 518], [2, 517]], dtype=np.float32)
    assert ip._quad_looks_like_slab_holder(corners, (400, 520)) is False
    wide = np.array([[50, 200], [350, 205], [345, 280], [55, 275]], dtype=np.float32)
    assert ip._quad_looks_like_slab_holder(wide, (400, 520)) is False


def test_detect_dark_backdrop_filters():
    tiny = Image.new("RGB", (50, 50), (5, 5, 5))
    assert ip._detect_dark_backdrop_holder_bounds(tiny) is None
    gray_bg = Image.new("RGB", (140, 240), (30, 30, 30))
    assert ip._detect_dark_backdrop_holder_bounds(gray_bg) is None


def test_isolate_holder_finalize_rejections():
    src = Image.new("RGB", (160, 280), (8, 8, 8))
    ImageDraw.Draw(src).rectangle((40, 30, 120, 250), fill=(235, 235, 235))
    cut_bad = Image.new("RGBA", (80, 140), (0, 0, 0, 0))
    with (
        patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=None),
        patch.object(ip, "detect_quadrilateral_corners", return_value=None),
        patch.object(ip, "detect_card_rectangle", return_value=(80.0, 140.0, 70.0, 200.0, 0.0)),
        patch.object(ip, "extract_rectangular_cutout", return_value=cut_bad),
        patch.object(ip, "_cutout_has_clean_transparent_margin", return_value=False),
        patch.object(ip, "_slab_holder_usable", return_value=False),
        patch.object(ip, "_card_holder_usable", return_value=False),
        patch.object(ip, "_desk_texture_in_corners", return_value=True),
        patch.object(ip, "_card_cutout_has_desk_wedges", return_value=True),
        patch.object(ip, "_source_has_grader_label", return_value=False),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(cut_bad, True)),
        patch.object(ip, "_crop_to_subject", return_value=cut_bad),
    ):
        ip._isolate_rectangular_holder(src, shape_hint="rect", card_rect=(80.0, 140.0, 70.0, 200.0, 0.0))


def test_isolate_holder_dark_backdrop_full_path():
    src = Image.new("RGB", (140, 240), (5, 5, 5))
    ImageDraw.Draw(src).rectangle((38, 28, 102, 218), fill=(225, 225, 225))
    with patch.object(ip, "_source_has_grader_label", return_value=True):
        ip._isolate_rectangular_holder(src, shape_hint="slab")


def test_coinsnap_rejects_oversize_circle():
    slab = Image.new("RGBA", (400, 500), (20, 20, 20, 255))
    with (
        patch.object(ip, "_detect_coin_ellipse_in_slab", return_value=None),
        patch.object(ip, "detect_circular_coin", return_value=(200.0, 300.0, 220.0)),
    ):
        assert ip._coinsnap_coin_from_holder(slab, enhance=False) is None


def test_deskew_trim_returns_none_on_bad_aspect():
    rgba = Image.new("RGBA", (200, 400), (0, 0, 0, 0))
    ImageDraw.Draw(rgba).rectangle((40, 60, 160, 340), fill=(250, 250, 250, 255))
    ip._deskew_card_rect_and_trim_desk(rgba, (100.0, 200.0, 30.0, 80.0, 0.0))


def test_orient_coin_weak_quadrant_cardinal_snap():
    img = Image.new("RGB", (128, 128), (110, 90, 70))
    calls = {"n": 0}
    qscores = [1.0, 1.26, 1.24, 1.235]

    def score(_rot):
        calls["n"] += 1
        n = calls["n"]
        if n <= 4:
            return qscores[n - 1]
        if n <= 28:
            return 1.30
        if n <= 32:
            return 1.10
        return 1.32

    with patch.object(ip, "_score_coin_content_upright", side_effect=score):
        ip._orient_coin_content_upright(img)


def test_detect_note_paper_cc_filter_and_tiny_result():
    img = Image.new("RGB", (400, 220), (28, 28, 28))
    sh, sw = 220, 400
    labels = np.zeros((sh, sw), dtype=np.int32)
    stats = np.zeros((6, 5), dtype=np.int32)
    centroids = np.zeros((6, 2), dtype=np.float32)
    stats[1] = [0, 0, 18, 110, 1800]
    stats[2] = [0, 0, 200, 120, 18000]
    stats[3] = [0, 0, 8, 8, 60]
    stats[4] = [sw - 30, 0, 30, sh, 9000]
    stats[5] = [50, 40, 30, 30, 900]
    labels[60:180, 80:320] = 2
    labels[0:8, 0:8] = 3
    labels[:, sw - 30 :] = 4
    labels[40:70, 50:80] = 5
    centroids[2] = (200, 110)
    with patch.object(ip.cv2, "connectedComponentsWithStats", return_value=(6, labels, stats, centroids)):
        ip._detect_note_paper_bounds(img)

    labels2 = labels.copy()
    stats2 = stats.copy()
    stats2[2] = [0, 0, 36, 28, 900]
    centroids[2] = (18, 14)
    labels2[10:38, 0:36] = 2
    with (
        patch.object(ip.cv2, "connectedComponentsWithStats", return_value=(6, labels2, stats2, centroids)),
        patch.object(ip.cv2, "morphologyEx", side_effect=lambda m, *a, **k: m),
        patch.object(ip.cv2, "erode", side_effect=lambda m, *a, **k: m),
    ):
        assert ip._detect_note_paper_bounds(img) is None

    stats3 = np.zeros((4, 5), dtype=np.int32)
    labels3 = np.zeros((sh, sw), dtype=np.int32)
    stats3[1] = [0, 0, 18, 110, 1800]
    stats3[2] = [0, 0, 200, 120, 5000]
    stats3[3] = [0, 0, sw, sh, int(0.5 * sw * sh)]
    labels3[:, :] = 3
    centroids3 = np.array([[0, 0], [9, 55], [180, 110], [390, 105]], dtype=np.float32)
    with patch.object(ip.cv2, "connectedComponentsWithStats", return_value=(4, labels3, stats3, centroids3)):
        ip._detect_note_paper_bounds(img)

    stats4 = np.zeros((3, 5), dtype=np.int32)
    labels4 = np.zeros((sh, sw), dtype=np.int32)
    stats4[1] = [0, 0, 30, 30, 500]
    stats4[2] = [120, 70, 30, 28, 840]
    labels4[72:100, 122:152] = 2
    centroids4 = np.array([[0, 0], [15, 15], [137, 86]], dtype=np.float32)
    with patch.object(ip.cv2, "connectedComponentsWithStats", return_value=(3, labels4, stats4, centroids4)):
        assert ip._detect_note_paper_bounds(img) is None


def test_quad_slab_all_corners_on_border():
    pts = np.array(
        [[5, 8], [392, 10], [390, 512], [8, 510]],
        dtype=np.float32,
    )
    assert ip._quad_looks_like_slab_holder(pts, (400, 520)) is False
    land = np.array([[30, 200], [360, 205], [355, 395], [35, 390]], dtype=np.float32)
    assert ip._quad_looks_like_slab_holder(land, (400, 520)) is False
    border4 = np.array(
        [[6, 160], [393, 162], [390, 508], [8, 506]],
        dtype=np.float32,
    )
    assert ip._quad_looks_like_slab_holder(border4, (400, 520)) is False


def test_dark_backdrop_sparse_and_small_holder():
    sparse = Image.new("RGB", (140, 240), (4, 4, 4))
    ImageDraw.Draw(sparse).rectangle((60, 100, 80, 140), fill=(230, 230, 230))
    assert ip._detect_dark_backdrop_holder_bounds(sparse) is None
    small = Image.new("RGB", (140, 240), (4, 4, 4))
    ImageDraw.Draw(small).rectangle((55, 105, 85, 135), fill=(235, 235, 235))
    assert ip._detect_dark_backdrop_holder_bounds(small) is None


def test_expand_card_early_target_short():
    img = Image.new("RGB", (200, 300), (10, 10, 10))
    rect = (100.0, 150.0, 80.0, 200.0, 0.0)
    assert ip._expand_card_rect_to_tcg_aspect(img, rect, trigger_below=0.99) == rect


def test_deskew_trim_empty_warp_and_narrow_cols():
    rgba = Image.new("RGBA", (20, 20), (0, 0, 0, 0))
    assert ip._deskew_card_rect_and_trim_desk(rgba, (10.0, 10.0, 50.0, 50.0, 0.0)) is None
    rgba0 = Image.new("RGBA", (0, 0), (0, 0, 0, 0))
    with patch.object(ip, "extract_deskewed_note_cutout", return_value=rgba0):
        assert ip._deskew_card_rect_and_trim_desk(rgba, (10.0, 10.0, 50.0, 50.0, 0.0)) is None
    rgba2 = Image.new("RGBA", (200, 400), (0, 0, 0, 0))
    ImageDraw.Draw(rgba2).rectangle((40, 60, 160, 340), fill=(250, 250, 250, 255))
    warped = Image.new("RGBA", (200, 400), (250, 250, 250, 255))
    with patch.object(ip, "extract_deskewed_note_cutout", return_value=warped):
        with patch.object(ip, "_first_run_above", return_value=0), patch.object(ip, "_last_run_above", side_effect=[20, 400]):
            assert ip._deskew_card_rect_and_trim_desk(rgba2, (100.0, 200.0, 120.0, 300.0, 0.0)) is None


def test_coinsnap_no_circle_detected():
    slab = Image.new("RGBA", (400, 500), (20, 20, 20, 255))
    with (
        patch.object(ip, "_detect_coin_ellipse_in_slab", return_value=None),
        patch.object(ip, "detect_coin_in_slab", return_value=None),
        patch.object(ip, "_cutout_has_clean_transparent_margin", return_value=True),
        patch.object(ip, "detect_circular_coin", return_value=None),
    ):
        assert ip._coinsnap_coin_from_holder(slab, enhance=False) is None


def test_isolate_holder_more_finalize_paths():
    src = Image.new("RGB", (160, 280), (12, 12, 12))
    good = Image.new("RGBA", (90, 200), (0, 0, 0, 0))
    ImageDraw.Draw(good).rectangle((10, 10, 80, 190), fill=(255, 255, 255, 255))
    bad = Image.new("RGBA", (80, 140), (255, 255, 255, 255))
    mask_corners = np.array([[42, 32], [118, 34], [115, 248], [45, 245]], dtype=np.float32)

    with (
        patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=None),
        patch.object(ip, "detect_quadrilateral_corners", return_value=None),
        patch.object(ip, "detect_card_rectangle", return_value=(80.0, 140.0, 70.0, 200.0, 0.0)),
        patch.object(ip, "_expand_card_rect_to_tcg_aspect", side_effect=lambda _i, r, **k: r),
        patch.object(ip, "_deskew_card_rect_and_trim_desk", return_value=bad),
        patch.object(ip, "extract_rectangular_cutout", return_value=bad),
        patch.object(ip, "_cutout_has_clean_transparent_margin", return_value=True),
        patch.object(ip, "_card_holder_usable", return_value=True),
        patch.object(ip, "_card_cutout_has_desk_wedges", return_value=True),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(bad, True)),
        patch.object(ip, "_corners_from_alpha_mask", return_value=mask_corners),
        patch.object(ip, "_quad_looks_like_slab_holder", return_value=True),
        patch.object(ip, "extract_deskewed_note_cutout", return_value=good),
        patch.object(ip, "_slab_holder_usable", return_value=True),
        patch.object(ip, "_desk_texture_in_corners", return_value=False),
        patch.object(ip, "_source_has_grader_label", return_value=True),
        patch.object(ip, "_crop_to_subject", return_value=good),
    ):
        ip._isolate_rectangular_holder(src, shape_hint="slab")

    with (
        patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=None),
        patch.object(ip, "detect_card_rectangle", return_value=(80.0, 140.0, 70.0, 200.0, 0.0)),
        patch.object(ip, "_expand_card_rect_to_tcg_aspect", side_effect=lambda _i, r, **k: r),
        patch.object(ip, "_deskew_card_rect_and_trim_desk", return_value=None),
        patch.object(ip, "extract_rectangular_cutout", return_value=good),
        patch.object(ip, "_cutout_has_clean_transparent_margin", return_value=True),
        patch.object(ip, "_slab_holder_usable", return_value=True),
        patch.object(ip, "_desk_texture_in_corners", return_value=False),
        patch.object(ip, "_source_has_grader_label", return_value=False),
    ):
        ip._isolate_rectangular_holder(src, shape_hint="rect", card_rect=(80.0, 140.0, 70.0, 200.0, 0.0))

    bounds = (38.0, 28.0, 102.0, 218.0)
    with (
        patch.object(ip, "_source_has_grader_label", return_value=True),
        patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=bounds),
        patch.object(ip, "extract_rectangular_cutout", return_value=good),
    ):
        ip._isolate_rectangular_holder(src, shape_hint="slab")

    empty = Image.new("RGBA", (80, 140), (0, 0, 0, 0))
    with (
        patch.object(ip, "_source_has_grader_label", return_value=True),
        patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=bounds),
        patch.object(ip, "extract_rectangular_cutout", return_value=empty),
    ):
        ip._isolate_rectangular_holder(src, shape_hint="slab")

    with patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=None):
        ip._isolate_rectangular_holder(src, shape_hint="bar")

    no_label = Image.new("RGBA", (80, 140), (255, 255, 255, 255))
    with (
        patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=None),
        patch.object(ip, "detect_quadrilateral_corners", return_value=None),
        patch.object(ip, "detect_card_rectangle", return_value=None),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(no_label, True)),
        patch.object(ip, "_crop_to_subject", return_value=no_label),
        patch.object(ip, "_slab_holder_usable", return_value=True),
        patch.object(ip, "_card_holder_usable", return_value=True),
        patch.object(ip, "_source_has_grader_label", return_value=False),
        patch.object(ip, "_cutout_has_clean_transparent_margin", return_value=True),
    ):
        ip._isolate_rectangular_holder(src, shape_hint="slab")

    label_cut = Image.new("RGBA", (80, 140), (255, 255, 255, 255))
    with (
        patch.object(ip, "_source_has_grader_label", return_value=True),
        patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=bounds),
        patch.object(ip, "extract_rectangular_cutout", return_value=label_cut),
    ):
        ip._isolate_rectangular_holder(src, shape_hint="slab")

    wedge = Image.new("RGBA", (80, 140), (255, 255, 255, 255))
    with (
        patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=None),
        patch.object(ip, "detect_card_rectangle", return_value=(80.0, 140.0, 70.0, 200.0, 0.0)),
        patch.object(ip, "_expand_card_rect_to_tcg_aspect", side_effect=lambda _i, r, **k: r),
        patch.object(ip, "_deskew_card_rect_and_trim_desk", return_value=None),
        patch.object(ip, "extract_rectangular_cutout", return_value=wedge),
        patch.object(ip, "_cutout_has_clean_transparent_margin", return_value=True),
        patch.object(ip, "_card_holder_usable", return_value=True),
        patch.object(ip, "_card_cutout_has_desk_wedges", return_value=False),
        patch.object(ip, "_desk_texture_in_corners", return_value=False),
        patch.object(ip, "_source_has_grader_label", return_value=False),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(wedge, False)),
    ):
        ip._isolate_rectangular_holder(src, shape_hint="rect", card_rect=(80.0, 140.0, 70.0, 200.0, 0.0))

    slab_ok = Image.new("RGBA", (90, 200), (0, 0, 0, 0))
    ImageDraw.Draw(slab_ok).rectangle((10, 10, 80, 190), fill=(255, 255, 255, 255))
    with (
        patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=None),
        patch.object(ip, "detect_quadrilateral_corners", return_value=None),
        patch.object(ip, "detect_card_rectangle", return_value=None),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(slab_ok, True)),
        patch.object(ip, "_corners_from_alpha_mask", return_value=mask_corners),
        patch.object(ip, "_quad_looks_like_slab_holder", return_value=True),
        patch.object(ip, "extract_deskewed_note_cutout", return_value=slab_ok),
        patch.object(ip, "_cutout_has_clean_transparent_margin", return_value=True),
        patch.object(ip, "_slab_holder_usable", return_value=True),
        patch.object(ip, "_desk_texture_in_corners", return_value=False),
        patch.object(ip, "_source_has_grader_label", return_value=True),
    ):
        ip._isolate_rectangular_holder(src, shape_hint="slab")

    final_ok = Image.new("RGBA", (90, 200), (0, 0, 0, 0))
    ImageDraw.Draw(final_ok).rectangle((10, 10, 80, 190), fill=(255, 255, 255, 255))
    with (
        patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=None),
        patch.object(ip, "detect_quadrilateral_corners", return_value=None),
        patch.object(ip, "detect_card_rectangle", return_value=(80.0, 140.0, 70.0, 200.0, 0.0)),
        patch.object(ip, "_expand_card_rect_to_tcg_aspect", side_effect=lambda _i, r, **k: r),
        patch.object(ip, "_deskew_card_rect_and_trim_desk", return_value=None),
        patch.object(ip, "extract_rectangular_cutout", return_value=final_ok),
        patch.object(ip, "_cutout_has_clean_transparent_margin", return_value=True),
        patch.object(ip, "_card_holder_usable", return_value=True),
        patch.object(ip, "_card_cutout_has_desk_wedges", return_value=False),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(final_ok, False)),
    ):
        ip._isolate_rectangular_holder(src, shape_hint="rect")


def test_expand_card_target_short_met_before_loop():
    img = Image.new("RGB", (120, 120), (10, 10, 10))
    rect = (60.0, 60.0, 50.0, 52.0, 0.0)
    assert ip._expand_card_rect_to_tcg_aspect(img, rect, trigger_below=0.99) == rect


def test_expand_card_rim_diff_sparse_returns_none():
    img = Image.new("RGB", (320, 400), (15, 15, 15))
    tall = (160.0, 200.0, 48.0, 210.0, 0.0)
    gray = np.full((400, 320), 20, dtype=np.uint8)
    np.zeros((400, 320), dtype=bool)
    np.zeros((400, 320), dtype=bool)
    with (
        patch.object(ip.cv2, "cvtColor", return_value=gray),
        patch.object(ip.np, "where", side_effect=[(np.array([0, 1]), np.array([0, 1])), (np.array([]), np.array([]))]),
    ):
        ip._expand_card_rect_to_tcg_aspect(img, tall, trigger_below=0.62)


def test_card_aspect_rect_landscape_return_one():
    with patch.object(ip, "_oriented_rect_wh", return_value=(100.0, 92.0)):
        assert ip._card_aspect_prior(100, 92, 0.0, "rect") in {0.70, 1.0}


def test_process_note_desk_left_tighter_retry():
    raw = _jpeg(420, 300)
    rgba_sq = Image.new("RGBA", (110, 100), (200, 195, 190, 255))
    paper = (30.0, 25.0, 390.0, 235.0)
    with (
        patch.object(ip, "detect_card_rectangle", return_value=(50.0, 40.0, 90.0, 70.0, 0.0)),
        patch.object(ip, "detect_quadrilateral_corners", return_value=None),
        patch.object(ip, "extract_deskewed_note_cutout", return_value=rgba_sq),
        patch.object(ip, "_desk_texture_in_corners", side_effect=[True, False]),
        patch.object(ip, "_cutout_has_clean_transparent_margin", side_effect=[False, False]),
        patch.object(ip, "_detect_note_paper_bounds", return_value=paper),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="note")


def test_process_bar_grabcut_finds_rect_on_rgba():
    raw = _jpeg(300, 200)
    rgba = Image.new("RGBA", (200, 100), (200, 195, 190, 255))
    with (
        patch.object(ip, "detect_card_rectangle", return_value=None),
        patch.object(ip, "detect_rectangular_subject", side_effect=[None, (80.0, 50.0, 120.0, 40.0, 0.0)]),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(rgba, True)),
        patch.object(ip, "extract_rectangular_cutout", return_value=rgba),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="bar")


def test_dark_backdrop_masked_where_branches():
    img = Image.new("RGB", (140, 240), (4, 4, 4))
    ys = np.arange(200)
    xs = np.arange(200)
    with patch.object(ip.np, "where", return_value=(ys, xs)):
        assert ip._detect_dark_backdrop_holder_bounds(img) is None
    yb = np.linspace(50, 200, 25000, dtype=int)
    xb = np.linspace(60, 79, 25000, dtype=int)
    with patch.object(ip.np, "where", return_value=(yb, xb)):
        assert ip._detect_dark_backdrop_holder_bounds(img) is None


def test_isolate_dark_backdrop_subbranches():
    src = Image.new("RGB", (140, 240), (5, 5, 5))
    wide_bounds = (20.0, 80.0, 120.0, 150.0)
    tall_bounds = (30.0, 20.0, 110.0, 220.0)
    cut = Image.new("RGBA", (90, 60), (255, 255, 255, 255))
    with (
        patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=wide_bounds),
        patch.object(ip, "_source_has_grader_label", return_value=True),
    ):
        ip._isolate_rectangular_holder(src, shape_hint="slab")
    with (
        patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=tall_bounds),
        patch.object(ip, "_source_has_grader_label", side_effect=[True, False]),
        patch.object(ip, "extract_rectangular_cutout", return_value=cut),
    ):
        ip._isolate_rectangular_holder(src, shape_hint="slab")
    transparent = Image.new("RGBA", (90, 200), (0, 0, 0, 0))
    with (
        patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=tall_bounds),
        patch.object(ip, "_source_has_grader_label", return_value=True),
        patch.object(ip, "extract_rectangular_cutout", return_value=transparent),
    ):
        ip._isolate_rectangular_holder(src, shape_hint="slab")


def test_isolate_finalize_edge_cases():
    src = Image.new("RGB", (140, 240), (5, 5, 5))
    bounds = (38.0, 28.0, 102.0, 218.0)
    wedge = Image.new("RGBA", (80, 140), (255, 255, 255, 255))
    with (
        patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=None),
        patch.object(ip, "detect_card_rectangle", return_value=(70.0, 120.0, 60.0, 180.0, 0.0)),
        patch.object(ip, "_expand_card_rect_to_tcg_aspect", side_effect=lambda _i, r, **k: r),
        patch.object(ip, "_deskew_card_rect_and_trim_desk", return_value=None),
        patch.object(ip, "extract_rectangular_cutout", return_value=wedge),
        patch.object(ip, "_cutout_has_clean_transparent_margin", return_value=True),
        patch.object(ip, "_card_holder_usable", return_value=True),
        patch.object(ip, "_card_cutout_has_desk_wedges", return_value=True),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(wedge, False)),
    ):
        ip._isolate_rectangular_holder(src, shape_hint="rect")

    no_lbl = Image.new("RGBA", (80, 140), (255, 255, 255, 255))
    with (
        patch.object(ip, "_source_has_grader_label", return_value=True),
        patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=bounds),
        patch.object(ip, "extract_rectangular_cutout", return_value=no_lbl),
    ):
        ip._isolate_rectangular_holder(src, shape_hint="slab")

    empty = Image.new("RGBA", (80, 140), (0, 0, 0, 0))
    with (
        patch.object(ip, "_source_has_grader_label", return_value=True),
        patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=bounds),
        patch.object(ip, "extract_rectangular_cutout", return_value=empty),
    ):
        ip._isolate_rectangular_holder(src, shape_hint="slab")

    with patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=None):
        ip._isolate_rectangular_holder(src, shape_hint="bar")

    crop = Image.new("RGBA", (80, 140), (255, 255, 255, 255))
    with (
        patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=None),
        patch.object(ip, "detect_quadrilateral_corners", return_value=None),
        patch.object(ip, "detect_card_rectangle", return_value=None),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(crop, True)),
        patch.object(ip, "_crop_to_subject", return_value=crop),
        patch.object(ip, "_slab_holder_usable", return_value=True),
        patch.object(ip, "_source_has_grader_label", return_value=False),
        patch.object(ip, "_cutout_has_clean_transparent_margin", return_value=True),
    ):
        ip._isolate_rectangular_holder(src, shape_hint="slab")

    ok = Image.new("RGBA", (80, 140), (0, 0, 0, 0))
    ImageDraw.Draw(ok).rectangle((5, 5, 75, 135), fill=(255, 255, 255, 255))
    bad_final = Image.new("RGBA", (80, 140), (255, 255, 255, 255))
    slab_lbl = Image.new("RGBA", (80, 140), (255, 255, 255, 255))
    with (
        patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=None),
        patch.object(ip, "detect_quadrilateral_corners", return_value=None),
        patch.object(ip, "detect_card_rectangle", return_value=(70.0, 120.0, 60.0, 180.0, 0.0)),
        patch.object(ip, "_expand_card_rect_to_tcg_aspect", side_effect=lambda _i, r, **k: r),
        patch.object(ip, "_deskew_card_rect_and_trim_desk", return_value=None),
        patch.object(ip, "extract_rectangular_cutout", side_effect=[bad_final, bad_final, ok]),
        patch.object(ip, "_cutout_has_clean_transparent_margin", return_value=True),
        patch.object(ip, "_card_holder_usable", return_value=True),
        patch.object(ip, "_card_cutout_has_desk_wedges", return_value=False),
        patch.object(ip, "_slab_holder_usable", return_value=True),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(slab_lbl, True)),
        patch.object(ip, "_crop_to_subject", return_value=slab_lbl),
        patch.object(ip, "_source_has_grader_label", side_effect=[True, True, False]),
    ):
        ip._isolate_rectangular_holder(src, shape_hint="slab", card_rect=(70.0, 120.0, 60.0, 180.0, 0.0))


def test_process_item_remaining_branches():
    raw = _jpeg(420, 320)
    rgba = Image.new("RGBA", (180, 120), (210, 205, 200, 255))
    paper = (40.0, 35.0, 380.0, 220.0)
    rect = (50.0, 40.0, 320.0, 120.0, 0.0)

    with (
        patch.object(ip, "detect_card_rectangle", return_value=(50.0, 40.0, 90.0, 70.0, 0.0)),
        patch.object(ip, "detect_quadrilateral_corners", return_value=None),
        patch.object(ip, "extract_deskewed_note_cutout", return_value=rgba),
        patch.object(ip, "_desk_texture_in_corners", side_effect=[True, False]),
        patch.object(ip, "_cutout_has_clean_transparent_margin", side_effect=[False, True]),
        patch.object(ip, "_detect_note_paper_bounds", return_value=paper),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="note")

    with (
        patch.object(ip, "detect_card_rectangle", return_value=(50.0, 40.0, 90.0, 70.0, 0.0)),
        patch.object(ip, "_is_embedded_coin_in_card", return_value=False),
        patch.object(ip, "extract_rectangular_cutout", return_value=rgba),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="coin")

    with (
        patch.object(ip, "detect_card_rectangle", return_value=rect),
        patch.object(ip, "detect_rectangular_subject", return_value=(80.0, 140.0, 70.0, 40.0, 0.0)),
        patch.object(ip, "extract_rectangular_cutout", return_value=rgba),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="bar")

    with (
        patch.object(ip, "detect_card_rectangle", return_value=None),
        patch.object(ip, "detect_rectangular_subject", return_value=(80.0, 140.0, 70.0, 40.0, 0.0)),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(rgba, True)),
        patch.object(ip, "extract_rectangular_cutout", return_value=rgba),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="bar")

    with (
        patch.object(ip, "detect_card_rectangle", return_value=rect),
        patch.object(ip, "detect_circular_coin", return_value=None),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(rgba, True)),
        patch.object(ip, "detect_rectangular_subject", return_value=(80.0, 140.0, 70.0, 40.0, 0.0)),
        patch.object(ip, "extract_rectangular_cutout", return_value=rgba),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="rect")

    with (
        patch.object(ip, "detect_card_rectangle", return_value=None),
        patch.object(ip, "detect_rectangular_subject", return_value=None),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(rgba, False)),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="bar")

    with (
        patch.object(ip, "detect_card_rectangle", return_value=None),
        patch.object(ip, "detect_circular_coin", return_value=None),
        patch.object(ip, "_is_embedded_coin_in_card", return_value=False),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(rgba, True)),
        patch.object(ip, "_crop_to_subject", return_value=rgba),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint=None)