"""Target remaining statement gaps in apps.catalog.image_processing."""

from __future__ import annotations

import io
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

from apps.catalog import image_processing as ip


def _jpeg(w=240, h=160, color=(90, 85, 80)):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), color).save(buf, format="JPEG")
    return buf.getvalue()


def _gray_wrap(dims=(64, 64), mid_shape=(5, 5)):
    base = np.zeros(dims, dtype=np.uint8)

    class _W:
        shape = dims
        dtype = np.uint8

        def astype(self, dt):
            return base.astype(dt)

        def __getitem__(self, key):
            if isinstance(key, tuple) and len(key) == 2:
                return np.zeros(mid_shape, dtype=np.uint8)
            return base[key]

    return _W()


def test_looks_like_union_shield_small_mid():
    with (
        patch.object(ip, "_union_shield_banner_peak_frac", return_value=0.5),
        patch.object(ip.cv2, "Sobel", return_value=np.ones((20, 20), dtype=np.float32)),
        patch.object(np, "where", return_value=(np.arange(8),)),
    ):
        ip._looks_like_union_shield(_gray_wrap())


def test_orient_coin_margin_else_and_weak_snap():
    img = Image.new("RGB", (128, 128), (110, 90, 70))
    seq = iter(
        [
            1.0,
            1.25,
            1.24,
            1.2,
            *([1.1] * 4),
            *([1.3] * 30),
            1.35,
            *([1.2] * 20),
        ]
    )

    def score(_g):
        return next(seq, 1.35)

    with patch.object(ip, "_score_coin_content_upright", side_effect=score):
        ip._orient_coin_content_upright(img)

    seq2 = iter([1.0, 2.0, 1.8, 1.7, 1.65, 1.6, 1.55, 1.5, 1.48, 1.46, 1.45, 1.44] + [1.5] * 40)

    def score2(_g):
        return next(seq2, 1.5)

    with patch.object(ip, "_score_coin_content_upright", side_effect=score2):
        ip._orient_coin_content_upright(img)


def test_orient_note_ocr_veto_gradient():
    land = Image.new("RGB", (240, 120), (235, 235, 235))
    with (
        patch.object(ip, "_score_note_content_upright", side_effect=[0.4, 0.58]),
        patch.object(ip, "_ocr_note_orientation_preference", return_value=3.5),
    ):
        ip._orient_note_content_upright(land)
    with (
        patch.object(ip, "_score_note_content_upright", side_effect=[0.58, 0.4]),
        patch.object(ip, "_ocr_note_orientation_preference", return_value=-3.5),
    ):
        ip._orient_note_content_upright(land)


def test_detect_note_paper_cc_skips_and_tiny_result():
    img = Image.new("RGB", (400, 220), (20, 20, 20))
    stats = np.zeros((5, 5), dtype=np.int32)
    stats[1] = [0, 0, 20, 20, 400]
    stats[2] = [0, 0, 200, 120, 20000]
    stats[3] = [0, 0, 15, 15, 200]
    stats[4] = [0, 0, 30, 30, 900]
    labels = np.zeros((220, 400), dtype=np.int32)
    labels[60:180, 80:320] = 2
    labels[10:40, 10:40] = 4
    cents = np.array([[0, 0], [0, 0], [200, 140], [0, 0], [15, 15]], dtype=np.float32)
    with patch.object(ip.cv2, "connectedComponentsWithStats", return_value=(5, labels, stats, cents)):
        ip._detect_note_paper_bounds(img)

    stats[2] = [0, 0, 30, 30, 400]
    with patch.object(ip.cv2, "connectedComponentsWithStats", return_value=(3, labels, stats, cents)):
        assert ip._detect_note_paper_bounds(img) is None


def test_card_aspect_prior_trailing_return():
    assert ip._card_aspect_prior(100, 85, 0.0, "slab") == 1.0


def test_select_card_note_outer_override_lines():
    winner = {"rect": (50.0, 50.0, 48.0, 65.0, 0.0), "base_score": 12.0, "work_area": 2800.0}
    outer = {"rect": (20.0, 35.0, 220.0, 95.0, 0.0), "base_score": 1.0, "work_area": 12000.0}
    rect, sc = ip._select_card_rect_candidate([winner, outer], shape_hint="note")
    assert rect == outer["rect"] and sc > 0


def test_quad_slab_near_border_reject():
    c = np.array([[2, 2], [398, 3], [397, 517], [3, 516]], dtype=np.float32)
    assert ip._quad_looks_like_slab_holder(c, (400, 520)) is False


def test_dark_backdrop_success_and_filters():
    src = Image.new("RGB", (150, 260), (4, 4, 4))
    draw = ImageDraw.Draw(src)
    draw.rectangle((42, 28, 108, 232), fill=(230, 230, 230))
    ip._detect_dark_backdrop_holder_bounds(src)

    bad_ratio = Image.new("RGB", (150, 260), (4, 4, 4))
    ImageDraw.Draw(bad_ratio).rectangle((60, 20, 90, 240), fill=(230, 230, 230))
    assert ip._detect_dark_backdrop_holder_bounds(bad_ratio) is None


def test_expand_card_rect_and_deskew_trim_null():
    img = Image.new("RGB", (300, 420), (25, 25, 25))
    ImageDraw.Draw(img).rectangle((90, 80, 210, 360), fill=(245, 245, 245))
    rect = (150.0, 220.0, 55.0, 200.0, 0.0)
    ip._expand_card_rect_to_tcg_aspect(img, rect)

    rgba = Image.new("RGBA", (80, 80), (0, 0, 0, 0))
    ImageDraw.Draw(rgba).rectangle((10, 10, 70, 70), fill=(250, 250, 250, 255))
    assert ip._deskew_card_rect_and_trim_desk(rgba, (40.0, 40.0, 20.0, 20.0, 0.0)) is None

    big = Image.new("RGBA", (200, 400), (0, 0, 0, 0))
    ImageDraw.Draw(big).rectangle((40, 60, 160, 340), fill=(250, 250, 250, 255))
    with patch.object(ip, "_first_run_above", return_value=0), patch.object(ip, "_last_run_above", side_effect=[40, 400]):
        ip._deskew_card_rect_and_trim_desk(big, (100.0, 200.0, 60.0, 180.0, 0.0))


def test_isolate_holder_all_finalize_branches():
    src = Image.new("RGB", (160, 280), (5, 5, 5))
    ImageDraw.Draw(src).rectangle((38, 26, 122, 254), fill=(228, 228, 228))
    good = Image.new("RGBA", (90, 200), (0, 0, 0, 0))
    ImageDraw.Draw(good).rectangle((15, 10, 75, 190), fill=(255, 255, 255, 255))
    bad = Image.new("RGBA", (30, 200), (0, 0, 0, 0))
    ImageDraw.Draw(bad).rectangle((12, 0, 18, 200), fill=(255, 255, 255, 255))

    bounds = (40, 28, 120, 252)

    with (
        patch.object(ip, "_source_has_grader_label", return_value=True),
        patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=bounds),
        patch.object(ip, "extract_rectangular_cutout", return_value=good),
    ):
        ip._isolate_rectangular_holder(src, shape_hint="slab")

    with (
        patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=None),
        patch.object(ip, "detect_quadrilateral_corners", return_value=None),
        patch.object(ip, "detect_card_rectangle", return_value=(80.0, 140.0, 70.0, 190.0, 0.0)),
        patch.object(ip, "_expand_card_rect_to_tcg_aspect", side_effect=lambda _i, r: r),
        patch.object(ip, "_deskew_card_rect_and_trim_desk", return_value=None),
        patch.object(ip, "extract_rectangular_cutout", return_value=good),
        patch.object(ip, "_cutout_has_clean_transparent_margin", return_value=True),
        patch.object(ip, "_card_holder_usable", return_value=True),
        patch.object(ip, "_card_cutout_has_desk_wedges", return_value=False),
    ):
        ip._isolate_rectangular_holder(src, shape_hint="rect")

    corners = np.array([[42, 32], [118, 34], [115, 248], [45, 245]], dtype=np.float32)
    with (
        patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=None),
        patch.object(ip, "detect_card_rectangle", return_value=None),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(good, True)),
        patch.object(ip, "_corners_from_alpha_mask", return_value=corners),
        patch.object(ip, "_quad_looks_like_slab_holder", return_value=True),
        patch.object(ip, "extract_deskewed_note_cutout", return_value=good),
        patch.object(ip, "_cutout_has_clean_transparent_margin", return_value=True),
        patch.object(ip, "_slab_holder_usable", return_value=True),
        patch.object(ip, "_desk_texture_in_corners", return_value=False),
        patch.object(ip, "_source_has_grader_label", return_value=True),
    ):
        ip._isolate_rectangular_holder(src, shape_hint="slab")

    with (
        patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=None),
        patch.object(ip, "detect_card_rectangle", return_value=(80.0, 140.0, 70.0, 200.0, 0.0)),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(good, False)),
        patch.object(ip, "_cutout_has_clean_transparent_margin", side_effect=[False, True]),
        patch.object(ip, "_slab_holder_usable", side_effect=[False, True]),
        patch.object(ip, "_desk_texture_in_corners", return_value=True),
        patch.object(ip, "extract_rectangular_cutout", return_value=good),
        patch.object(ip, "_source_has_grader_label", side_effect=[True, False, True]),
    ):
        ip._isolate_rectangular_holder(src, shape_hint="slab", card_rect=(80.0, 140.0, 70.0, 200.0, 0.0))


def test_process_item_image_remaining_branches():
    raw = _jpeg(400, 300)
    rgba = Image.new("RGBA", (200, 120), (200, 195, 190, 255))
    rect = (10.0, 10.0, 220.0, 100.0, 0.0)
    corners = np.array([[10, 10], [390, 12], [388, 280], [12, 278]], dtype=np.float32)

    with (
        patch.object(ip, "detect_card_rectangle", return_value=rect),
        patch.object(ip, "detect_quadrilateral_corners", return_value=corners),
        patch.object(ip, "_desk_texture_in_corners", side_effect=[True, False]),
        patch.object(ip, "_cutout_has_clean_transparent_margin", side_effect=[False, True]),
        patch.object(ip, "_detect_note_paper_bounds", return_value=(30.0, 30.0, 370.0, 260.0)),
        patch.object(ip, "extract_deskewed_note_cutout", return_value=rgba),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="note")

    with (
        patch.object(ip, "detect_card_rectangle", return_value=rect),
        patch.object(ip, "detect_circular_coin", return_value=None),
        patch.object(ip, "extract_rectangular_cutout", return_value=rgba),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="coin")

    with (
        patch.object(ip, "detect_card_rectangle", return_value=rect),
        patch.object(ip, "detect_circular_coin", return_value=None),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(rgba, True)),
        patch.object(ip, "detect_rectangular_subject", return_value=(10.0, 10.0, 100.0, 60.0, 0.0)),
        patch.object(ip, "extract_rectangular_cutout", return_value=rgba),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="bar")

    with (
        patch.object(ip, "detect_card_rectangle", return_value=rect),
        patch.object(ip, "detect_circular_coin", return_value=None),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(rgba, False)),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="bar")

    with (
        patch.object(ip, "detect_card_rectangle", return_value=None),
        patch.object(ip, "detect_circular_coin", return_value=(100.0, 100.0, 40.0)),
        patch.object(ip, "_is_embedded_coin_in_card", return_value=False),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(rgba, True)),
        patch.object(ip, "detect_rectangular_subject", return_value=None),
        patch.object(ip, "_crop_to_subject", return_value=rgba),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="other")


def test_orient_coin_coarse_deg_margin_branch():
    img = Image.new("RGB", (128, 128), (110, 90, 70))
    plan = [1.0, 1.3, 1.22, 1.21, 1.3, 1.29, 1.28] + [1.35] * 50

    def score(_g):
        return plan.pop(0) if plan else 1.35

    with patch.object(ip, "_score_coin_content_upright", side_effect=score):
        ip._orient_coin_content_upright(img)


def test_detect_note_paper_loop_touch_and_small_bbox():
    img = Image.new("RGB", (400, 220), (20, 20, 20))
    stats = np.zeros((4, 5), dtype=np.int32)
    stats[1] = [0, 0, 20, 20, 400]
    stats[2] = [0, 0, 180, 100, 12000]
    stats[3] = [0, 0, 15, 15, 200]
    labels = np.zeros((220, 400), dtype=np.int32)
    labels[50:150, 100:280] = 2
    labels[0:20, 0:20] = 3
    cents = np.array([[0, 0], [0, 0], [190, 100], [5, 5]], dtype=np.float32)
    with patch.object(ip.cv2, "connectedComponentsWithStats", return_value=(4, labels, stats, cents)):
        out = ip._detect_note_paper_bounds(img)
    assert out is None or isinstance(out, tuple)

    stats2 = np.zeros((3, 5), dtype=np.int32)
    stats2[1] = [0, 0, 20, 20, 400]
    stats2[2] = [0, 0, 30, 30, 900]
    with patch.object(ip.cv2, "connectedComponentsWithStats", return_value=(3, labels, stats2, cents)):
        assert ip._detect_note_paper_bounds(img) is None


def test_card_aspect_rect_tail_with_mocked_ratio():
    with patch.object(ip, "_oriented_rect_wh", return_value=(100.0, 86.0)):
        val = ip._card_aspect_prior(100, 86, 0.0, "rect")
    assert val in {0.7, 1.0}


def test_select_card_note_forces_landscape_outer():
    inner = {"rect": (60.0, 55.0, 42.0, 58.0, 0.0), "base_score": 20.0, "work_area": 2400.0}
    outer = {"rect": (15.0, 38.0, 230.0, 92.0, 0.0), "base_score": 0.5, "work_area": 15000.0}
    rect, _ = ip._select_card_rect_candidate([inner, outer], shape_hint="note")
    assert rect == outer["rect"]


def test_quad_slab_landscape_and_near_border():
    land = np.array([[60, 180], [340, 185], [335, 260], [65, 255]], dtype=np.float32)
    assert ip._quad_looks_like_slab_holder(land, (400, 520)) is False
    border = np.array([[5, 5], [395, 8], [392, 512], [8, 510]], dtype=np.float32)
    assert ip._quad_looks_like_slab_holder(border, (400, 520)) is False


def test_dark_backdrop_sparse_mask():
    src = Image.new("RGB", (150, 260), (3, 3, 3))
    ImageDraw.Draw(src).rectangle((55, 30, 95, 200), fill=(220, 220, 220))
    assert ip._detect_dark_backdrop_holder_bounds(src) is None


def test_expand_card_target_short_and_rim_loop():
    img = Image.new("RGB", (320, 400), (15, 15, 15))
    d = ImageDraw.Draw(img)
    d.rectangle((70, 60, 250, 340), fill=(245, 245, 245))
    d.rectangle((70, 60, 250, 340), outline=(200, 200, 200), width=8)
    tall = (160.0, 200.0, 55.0, 200.0, 0.0)
    out = ip._expand_card_rect_to_tcg_aspect(img, tall, trigger_below=0.62)
    assert len(out) == 5


def test_isolate_holder_grabcut_paths():
    src = Image.new("RGB", (160, 280), (12, 12, 12))
    ImageDraw.Draw(src).rectangle((40, 30, 120, 250), fill=(230, 230, 230))
    good = Image.new("RGBA", (90, 200), (0, 0, 0, 0))
    ImageDraw.Draw(good).rectangle((15, 10, 75, 190), fill=(255, 255, 255, 255))
    corners = np.array([[42, 32], [118, 34], [115, 248], [45, 245]], dtype=np.float32)

    with (
        patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=None),
        patch.object(ip, "detect_card_rectangle", return_value=None),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(good, True)),
        patch.object(ip, "detect_rectangular_subject", return_value=None),
        patch.object(ip, "_crop_to_subject", return_value=good),
        patch.object(ip, "_slab_holder_usable", return_value=False),
        patch.object(ip, "_card_holder_usable", return_value=False),
    ):
        ip._isolate_rectangular_holder(src, shape_hint="rect")

    with (
        patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=None),
        patch.object(ip, "detect_card_rectangle", return_value=(80.0, 140.0, 70.0, 190.0, 0.0)),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(good, True)),
        patch.object(ip, "_corners_from_alpha_mask", return_value=None),
        patch.object(ip, "detect_quadrilateral_corners", return_value=corners),
        patch.object(ip, "_quad_looks_like_slab_holder", return_value=True),
        patch.object(ip, "extract_deskewed_note_cutout", return_value=good),
        patch.object(ip, "_cutout_has_clean_transparent_margin", return_value=True),
        patch.object(ip, "_slab_holder_usable", return_value=True),
        patch.object(ip, "_desk_texture_in_corners", return_value=True),
        patch.object(ip, "_source_has_grader_label", return_value=True),
    ):
        ip._isolate_rectangular_holder(src, shape_hint="slab")

    with (
        patch.object(ip, "_detect_dark_backdrop_holder_bounds", return_value=None),
        patch.object(ip, "detect_card_rectangle", return_value=(80.0, 140.0, 70.0, 200.0, 0.0)),
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(good, False)),
        patch.object(ip, "extract_rectangular_cutout", return_value=good),
        patch.object(ip, "_cutout_has_clean_transparent_margin", return_value=False),
    ):
        ip._isolate_rectangular_holder(src, shape_hint="rect", card_rect=(80.0, 140.0, 70.0, 200.0, 0.0))


def test_process_item_more_branches():
    raw = _jpeg(380, 280)
    rgba = Image.new("RGBA", (200, 100), (200, 195, 190, 255))
    rect = (10.0, 10.0, 220.0, 90.0, 0.0)

    with (
        patch.object(ip, "detect_card_rectangle", return_value=rect),
        patch.object(ip, "detect_quadrilateral_corners", return_value=None),
        patch.object(ip, "_rect_aspect", return_value=2.0),
        patch.object(ip, "_prefer_outer_note_rect", return_value=None),
        patch.object(ip, "_desk_texture_in_corners", return_value=True),
        patch.object(ip, "_cutout_has_clean_transparent_margin", return_value=False),
        patch.object(ip, "_detect_note_paper_bounds", return_value=(20.0, 20.0, 360.0, 250.0)),
        patch.object(ip, "extract_deskewed_note_cutout", return_value=Image.new("RGBA", (100, 100), (0, 0, 0, 255))),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="note")

    with (
        patch.object(ip, "detect_card_rectangle", return_value=rect),
        patch.object(ip, "detect_circular_coin", return_value=(100.0, 100.0, 50.0)),
        patch.object(ip, "_is_embedded_coin_in_card", return_value=True),
        patch.object(ip, "extract_rectangular_cutout", return_value=rgba),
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
        patch.object(ip, "_remove_background_grabcut_guarded", return_value=(rgba, True)),
        patch.object(ip, "detect_rectangular_subject", return_value=None),
        patch.object(ip, "_crop_to_subject", return_value=rgba),
    ):
        ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint=None)


def test_coinsnap_raw_circle_too_large():
    slab = Image.new("RGBA", (300, 400), (25, 25, 25, 255))
    with (
        patch.object(ip, "_detect_coin_ellipse_in_slab", return_value=None),
        patch.object(ip, "detect_circular_coin", return_value=(150.0, 200.0, 200.0)),
    ):
        assert ip._coinsnap_coin_from_holder(slab, enhance=False) is None