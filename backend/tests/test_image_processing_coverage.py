import io
from unittest.mock import patch

import cv2
import numpy as np
from PIL import Image

from apps.catalog import image_processing as ip


def _png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_deskew_orientation_and_card_prior_branches():
    # extract_deskewed_note_cutout with corners=None -> card_rect fallback & None fallback & small max_w
    solid = Image.new("RGBA", (120, 80), (20, 20, 20, 255))
    with patch("apps.catalog.image_processing.detect_quadrilateral_corners", return_value=None):
        with patch("apps.catalog.image_processing.detect_card_rectangle", return_value=(60.0, 40.0, 80.0, 50.0, 0.0)):
            out = ip.extract_deskewed_note_cutout(solid)
            assert out.size[0] > 0
        with patch("apps.catalog.image_processing.detect_card_rectangle", return_value=None):
            assert ip.extract_deskewed_note_cutout(solid).size == (120, 80)
    small_corners = np.array([[10, 10], [20, 10], [20, 20], [10, 20]], dtype=np.float32)
    assert ip.extract_deskewed_note_cutout(solid, small_corners).size == (120, 80)

    # _score_coin_content_upright small band (< 8), _orient_coin_content_upright small (< 64)
    assert isinstance(ip._score_coin_content_upright(np.zeros((10, 10), dtype=np.float32)), float)
    assert ip._orient_coin_content_upright(Image.new("RGB", (32, 32))).size == (32, 32)

    # _looks_like_sideways_text_landscape & _orient_rect_content_upright
    assert ip._looks_like_sideways_text_landscape(Image.new("RGB", (80, 80))) is False
    # High horizontal stripes -> v_mean high, uniform columns -> fails col_energy peak (lines 1330-1333)
    stripes = np.zeros((100, 160), dtype=np.uint8)
    for r in range(0, 100, 4):
        stripes[r : r + 2, :] = 240
    assert ip._looks_like_sideways_text_landscape(Image.fromarray(stripes, mode="L").convert("RGB")) is False
    with patch("apps.catalog.image_processing._looks_like_sideways_text_landscape", return_value=True):
        with patch("apps.catalog.image_processing.auto_orient_upright", side_effect=lambda im: im) as mock_ao:
            ip._orient_rect_content_upright(Image.new("RGB", (160, 100)))
            mock_ao.assert_called_once()

    # _card_aspect_prior & _select_card_rect_candidate & _best_card_rect_from_contours
    assert ip._card_aspect_prior(100, 140, 0.0, None) == 1.0
    assert ip._card_aspect_prior(78, 100, 0.0, "slab") == 1.25
    cands = [
        {"rect": (50.0, 50.0, 60.0, 100.0, 0.0), "work_area": 6000.0, "base_score": 1.0},
        {"rect": (50.0, 50.0, 80.0, 50.0, 0.0), "work_area": 2000.0, "base_score": 100.0},
    ]
    sel, _ = ip._select_card_rect_candidate(cands, shape_hint="slab")
    assert sel == cands[0]["rect"]
    edge = np.zeros((40, 40), dtype=np.uint8)
    assert ip._best_card_rect_from_contours(edge, edge, 40, 40, 1.0, shape_hint="rect") == (None, -1.0)


def test_process_item_image_clean_cutout_fallbacks():
    raw = _png_bytes(Image.new("RGB", (120, 120), (30, 30, 30)))
    rgba = Image.new("RGBA", (120, 120), (200, 200, 200, 255))

    with (
        patch("apps.catalog.image_processing.detect_card_rectangle", return_value=None),
        patch("apps.catalog.image_processing._remove_background_grabcut_guarded", return_value=(rgba, True)),
    ):
        assert ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="note")[0]

    with (
        patch("apps.catalog.image_processing.detect_card_rectangle", return_value=(60.0, 60.0, 100.0, 100.0, 0.0)),
        patch("apps.catalog.image_processing.detect_circular_coin", return_value=(60, 60, 10)),
    ):
        assert ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="coin")[0]

    with (
        patch("apps.catalog.image_processing.detect_card_rectangle", return_value=None),
        patch("apps.catalog.image_processing.detect_circular_coin", return_value=None),
        patch("apps.catalog.image_processing._remove_background_grabcut_guarded", return_value=(rgba, False)),
    ):
        assert ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="coin")[0]

    # shape_hint="bar" with GrabCut used_gc=True (rect found / None) and used_gc=False
    with (
        patch("apps.catalog.image_processing.detect_card_rectangle", return_value=None),
        patch("apps.catalog.image_processing.detect_circular_coin", return_value=None),
        patch("apps.catalog.image_processing._remove_background_grabcut_guarded", return_value=(rgba, True)),
        patch("apps.catalog.image_processing.detect_rectangular_subject", return_value=(60.0, 60.0, 80.0, 50.0, 0.0)),
    ):
        assert ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="bar")[0]
    with (
        patch("apps.catalog.image_processing.detect_card_rectangle", return_value=None),
        patch("apps.catalog.image_processing.detect_circular_coin", return_value=None),
        patch("apps.catalog.image_processing._remove_background_grabcut_guarded", return_value=(rgba, True)),
        patch("apps.catalog.image_processing.detect_rectangular_subject", return_value=None),
    ):
        assert ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="bar")[0]
    with (
        patch("apps.catalog.image_processing.detect_card_rectangle", return_value=None),
        patch("apps.catalog.image_processing.detect_circular_coin", return_value=None),
        patch("apps.catalog.image_processing._remove_background_grabcut_guarded", return_value=(rgba, False)),
    ):
        assert ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="bar")[0]

    # shape_hint="other" (neither note/coin/slab/rect/bar) -> lines 2226, 2241
    with (
        patch("apps.catalog.image_processing.detect_card_rectangle", return_value=None),
        patch("apps.catalog.image_processing.detect_circular_coin", return_value=(60, 60, 25)),
    ):
        assert ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="other")[0]
    with (
        patch("apps.catalog.image_processing.detect_card_rectangle", return_value=None),
        patch("apps.catalog.image_processing.detect_circular_coin", return_value=None),
        patch("apps.catalog.image_processing._remove_background_grabcut_guarded", return_value=(rgba, True)),
    ):
        assert ip.process_item_image(raw, clean_cutout=True, enhance=False, shape_hint="other")[0]


def test_holder_quad_alpha_gasket_and_slab_extraction():
    # _quad_looks_like_slab_holder rejections
    assert ip._quad_looks_like_slab_holder(np.array([[0, 0], [10, 0], [10, 10], [0, 10]], dtype=np.float32), (200, 300)) is False
    assert ip._quad_looks_like_slab_holder(np.array([[0, 0], [100, 0], [100, 105], [0, 105]], dtype=np.float32), (200, 300)) is False
    assert ip._quad_looks_like_slab_holder(np.array([[0, 0], [45, 0], [45, 70], [0, 70]], dtype=np.float32), (200, 300)) is False
    assert ip._quad_looks_like_slab_holder(np.array([[10, 10], [195, 10], [195, 290], [10, 290]], dtype=np.float32), (200, 300)) is False
    assert ip._quad_looks_like_slab_holder(np.array([[2, 2], [120, 2], [120, 295], [2, 295]], dtype=np.float32), (200, 300)) is False

    # _cutout_has_clean_transparent_margin small image
    assert ip._cutout_has_clean_transparent_margin(Image.new("RGBA", (8, 8))) is False

    # _corners_from_alpha_mask: tiny alpha, tiny contour area, convex 4-pt quad
    assert ip._corners_from_alpha_mask(Image.new("RGBA", (100, 100), (0, 0, 0, 0))) is None
    tiny_cnt = np.zeros((200, 200, 4), dtype=np.uint8)
    tiny_cnt[10:35, 10:35, 3] = 255
    assert ip._corners_from_alpha_mask(Image.fromarray(tiny_cnt, mode="RGBA")) is None
    rect_cnt = np.zeros((200, 200, 4), dtype=np.uint8)
    rect_cnt[30:170, 50:150, 3] = 255
    assert ip._corners_from_alpha_mask(Image.fromarray(rect_cnt, mode="RGBA")) is not None
    with patch("cv2.findContours", return_value=([], None)):
        assert ip._corners_from_alpha_mask(Image.fromarray(rect_cnt, mode="RGBA")) is None

    # _desk_texture_in_corners
    tex = np.zeros((120, 120, 4), dtype=np.uint8)
    rng = np.random.default_rng(42)
    tex[:, :, :3] = rng.integers(0, 70, size=(120, 120, 3), dtype=np.uint8)
    tex[:, :, 3] = 255
    assert ip._desk_texture_in_corners(Image.fromarray(tex, mode="RGBA")) is True

    # _isolate_rectangular_holder GrabCut branches (lines 2437-2456)
    src = Image.new("RGB", (120, 160), (80, 80, 80))
    clean_rgba = Image.new("RGBA", (120, 160), (0, 0, 0, 0))
    arr_c = np.array(clean_rgba)
    arr_c[20:140, 20:100, :] = [180, 180, 180, 255]
    clean_rgba = Image.fromarray(arr_c, mode="RGBA")
    valid_quad = np.array([[20, 20], [100, 20], [100, 140], [20, 140]], dtype=np.float32)

    with (
        patch("apps.catalog.image_processing.detect_quadrilateral_corners", side_effect=[None, valid_quad]),
        patch("apps.catalog.image_processing.detect_card_rectangle", return_value=None),
        patch("apps.catalog.image_processing._remove_background_grabcut_guarded", return_value=(clean_rgba, True)),
        patch("apps.catalog.image_processing._corners_from_alpha_mask", return_value=None),
        patch("apps.catalog.image_processing._cutout_has_clean_transparent_margin", return_value=True),
        patch("apps.catalog.image_processing._desk_texture_in_corners", return_value=False),
    ):
        assert ip._isolate_rectangular_holder(src, shape_hint="slab").size[0] > 0

    with (
        patch("apps.catalog.image_processing.detect_quadrilateral_corners", return_value=None),
        patch("apps.catalog.image_processing.detect_card_rectangle", side_effect=[None, (60.0, 80.0, 70.0, 100.0, 0.0)]),
        patch("apps.catalog.image_processing._remove_background_grabcut_guarded", return_value=(clean_rgba, True)),
        patch("apps.catalog.image_processing._corners_from_alpha_mask", return_value=None),
        patch("apps.catalog.image_processing._cutout_has_clean_transparent_margin", return_value=True),
        patch("apps.catalog.image_processing._desk_texture_in_corners", return_value=False),
    ):
        assert ip._isolate_rectangular_holder(src, shape_hint="slab").size[0] > 0

    with (
        patch("apps.catalog.image_processing.detect_quadrilateral_corners", return_value=None),
        patch("apps.catalog.image_processing.detect_card_rectangle", return_value=None),
        patch("apps.catalog.image_processing._remove_background_grabcut_guarded", return_value=(clean_rgba, True)),
        patch("apps.catalog.image_processing._corners_from_alpha_mask", return_value=None),
        patch("apps.catalog.image_processing.detect_rectangular_subject", return_value=None),
    ):
        assert ip._isolate_rectangular_holder(src, shape_hint="slab").size[0] > 0

    with (
        patch("apps.catalog.image_processing.detect_quadrilateral_corners", return_value=None),
        patch("apps.catalog.image_processing.detect_card_rectangle", return_value=None),
        patch("apps.catalog.image_processing._remove_background_grabcut_guarded", return_value=(clean_rgba, False)),
    ):
        assert ip._isolate_rectangular_holder(src, shape_hint="slab").size[0] > 0

    with (
        patch("apps.catalog.image_processing.detect_quadrilateral_corners", return_value=None),
        patch("apps.catalog.image_processing.detect_card_rectangle", return_value=(60.0, 80.0, 70.0, 100.0, 0.0)),
        patch("apps.catalog.image_processing._cutout_has_clean_transparent_margin", return_value=True),
        patch("apps.catalog.image_processing._desk_texture_in_corners", return_value=True),
        patch("apps.catalog.image_processing._remove_background_grabcut_guarded", return_value=(clean_rgba, False)),
    ):
        assert ip._isolate_rectangular_holder(src, shape_hint="slab").size[0] > 0

    with (
        patch("apps.catalog.image_processing.detect_quadrilateral_corners", return_value=None),
        patch("apps.catalog.image_processing.detect_card_rectangle", return_value=None),
        patch("apps.catalog.image_processing._remove_background_grabcut_guarded", return_value=(clean_rgba, True)),
        patch("apps.catalog.image_processing._corners_from_alpha_mask", return_value=None),
        patch("apps.catalog.image_processing.detect_rectangular_subject", return_value=(60.0, 80.0, 70.0, 100.0, 0.0)),
        patch("apps.catalog.image_processing._cutout_has_clean_transparent_margin", return_value=False),
    ):
        assert ip._isolate_rectangular_holder(src, shape_hint="slab").size[0] > 0

    # _ellipse_from_radial_gasket_rim & _snap_radius_to_gasket_rim & _detect_coin_ellipse_in_slab
    coin_on_dark = np.full((120, 120, 3), 20, dtype=np.uint8)
    cv2.circle(coin_on_dark, (60, 60), 35, (200, 190, 160), -1)
    ell = ip._ellipse_from_radial_gasket_rim(Image.fromarray(coin_on_dark), 60.0, 60.0, 35.0)
    assert ell is not None
    ip._ellipse_from_radial_gasket_rim(Image.new("RGB", (40, 40), (100, 100, 100)), 20.0, 20.0, 28.0)
    ip._snap_radius_to_gasket_rim(Image.new("RGB", (50, 50), (10, 10, 10)), 25.0, 25.0, 8.0)
    ip._snap_radius_to_gasket_rim(Image.new("RGB", (120, 120), (10, 10, 10)), 60.0, 60.0, 30.0)
    with patch("cv2.fitEllipse", side_effect=RuntimeError("fit err")):
        assert ip._ellipse_from_radial_gasket_rim(Image.fromarray(coin_on_dark), 60.0, 60.0, 35.0) is None
    with patch("cv2.fitEllipse", return_value=((60.0, 60.0), (10.0, 10.0), 0.0)):
        assert ip._ellipse_from_radial_gasket_rim(Image.fromarray(coin_on_dark), 60.0, 60.0, 35.0) is None
    with patch("cv2.fitEllipse", return_value=((60.0, 60.0), (70.0, 20.0), 0.0)):
        assert ip._ellipse_from_radial_gasket_rim(Image.fromarray(coin_on_dark), 60.0, 60.0, 35.0) is None

    assert ip._snap_radius_to_gasket_rim(Image.fromarray(coin_on_dark), 5.0, 5.0, 35.0) == 35.0
    assert ip._snap_radius_to_gasket_rim(Image.fromarray(coin_on_dark), 60.0, 60.0, 35.0) > 0
    assert ip._detect_coin_ellipse_in_slab(Image.new("RGBA", (40, 40))) is None

    # _coinsnap_coin_from_holder & extract_coin_and_slab_images branches
    slab_rgb = Image.new("RGB", (200, 300), (220, 220, 220))
    with (
        patch("apps.catalog.image_processing._detect_coin_ellipse_in_slab", return_value=((100.0, 200.0), (100.0, 80.0), 0.0)),
        patch("apps.catalog.image_processing.detect_coin_in_slab", return_value=None),
        patch("apps.catalog.image_processing._ellipse_from_radial_gasket_rim", return_value=None),
    ):
        c_ell = ip._coinsnap_coin_from_holder(slab_rgb, enhance=True)
        assert c_ell is not None

    with (
        patch("apps.catalog.image_processing._detect_coin_ellipse_in_slab", return_value=((100.0, 200.0), (100.0, 75.0), 0.0)),
        patch("apps.catalog.image_processing.detect_coin_in_slab", return_value=(100, 200, 50)),
        patch("apps.catalog.image_processing._ellipse_from_radial_gasket_rim", return_value=None),
        patch("apps.catalog.image_processing.ensure_content_upright", side_effect=RuntimeError("orient")),
    ):
        assert ip._coinsnap_coin_from_holder(slab_rgb.convert("RGBA"), enhance=True) is not None

    with (
        patch("apps.catalog.image_processing._detect_coin_ellipse_in_slab", return_value=((100.0, 200.0), (100.0, 96.0), 0.0)),
        patch("apps.catalog.image_processing.detect_coin_in_slab", return_value=None),
        patch("apps.catalog.image_processing.detect_circular_coin", return_value=None),
        patch("apps.catalog.image_processing.ensure_content_upright", side_effect=RuntimeError("orient")),
    ):
        c_fb = ip._coinsnap_coin_from_holder(slab_rgb.convert("RGBA"), enhance=True)
        assert c_fb is not None

    with (
        patch("apps.catalog.image_processing._detect_coin_ellipse_in_slab", return_value=None),
        patch("apps.catalog.image_processing.detect_coin_in_slab", return_value=None),
        patch("apps.catalog.image_processing.detect_circular_coin", return_value=(100, 150, 50)),
    ):
        assert ip._coinsnap_coin_from_holder(slab_rgb.convert("RGBA"), enhance=False) is not None

    large_slab = Image.new("RGBA", (600, 900), (220, 220, 220, 255))
    with (
        patch("apps.catalog.image_processing._detect_coin_ellipse_in_slab", return_value=None),
        patch("apps.catalog.image_processing.detect_coin_in_slab", return_value=(300, 500, 150)),
        patch("apps.catalog.image_processing._ellipse_from_radial_gasket_rim", return_value=((300.0, 500.0), (240.0, 220.0), 0.0)),
    ):
        assert ip._coinsnap_coin_from_holder(large_slab, enhance=False) is not None
    with (
        patch("apps.catalog.image_processing._detect_coin_ellipse_in_slab", return_value=None),
        patch("apps.catalog.image_processing.detect_coin_in_slab", return_value=(300, 500, 150)),
        patch("apps.catalog.image_processing._ellipse_from_radial_gasket_rim", return_value=None),
        patch("apps.catalog.image_processing._snap_radius_to_gasket_rim", return_value=140.0),
    ):
        assert ip._coinsnap_coin_from_holder(large_slab, enhance=False) is not None

    with (
        patch("apps.catalog.image_processing._isolate_rectangular_holder", return_value=Image.new("RGBA", (200, 300), (0, 0, 0, 0))),
        patch("apps.catalog.image_processing._cutout_has_clean_transparent_margin", return_value=True),
        patch("apps.catalog.image_processing._coinsnap_coin_from_holder", return_value=Image.new("RGBA", (100, 100), (0, 0, 0, 255))),
        patch("apps.catalog.image_processing.ensure_content_upright", side_effect=RuntimeError("orient")),
    ):
        c_enc, _ = ip.extract_coin_and_slab_images(_png_bytes(slab_rgb), enhance=True)
        assert c_enc is not None

    with (
        patch("apps.catalog.image_processing._detect_coin_ellipse_in_slab", return_value=None),
        patch("apps.catalog.image_processing.detect_coin_in_slab", return_value=None),
        patch("apps.catalog.image_processing.detect_circular_coin", return_value=(100, 150, 95)),
    ):
        assert ip._coinsnap_coin_from_holder(slab_rgb.convert("RGBA"), enhance=False) is None

    opaque_slab = Image.new("RGBA", (220, 320), (0, 0, 0, 0))
    from PIL import ImageDraw

    ImageDraw.Draw(opaque_slab).rectangle((10, 10, 210, 310), fill=(220, 220, 220, 255))
    with (
        patch("apps.catalog.image_processing._isolate_rectangular_holder", return_value=opaque_slab),
        patch("apps.catalog.image_processing._cutout_has_clean_transparent_margin", return_value=True),
        patch("apps.catalog.image_processing._coinsnap_coin_from_holder", return_value=None),
        patch("apps.catalog.image_processing.detect_circular_coin", return_value=None),
        patch("apps.catalog.image_processing.ensure_content_upright", side_effect=RuntimeError("orient")),
    ):
        c_enc, s_enc = ip.extract_coin_and_slab_images(_png_bytes(slab_rgb), enhance=True)
        assert c_enc is None and s_enc is not None


def test_rotate_and_forensics_branches():
    # rotate_item_image large thumbnail + L mode
    large_l = Image.new("L", (400, 200), 120)
    out_b, w, h, _ = ip.rotate_item_image(_png_bytes(large_l), degrees=90, max_dimension=200)
    assert out_b and max(w, h) <= 200

    # analyze_image_quality_and_forensics: invalid bytes, oversized dims, low res, dark, glare, software marker
    assert ip.analyze_image_quality_and_forensics(b"not-an-image")["status"] == "FLAGGED"
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    big_mock = MagicMock()
    big_mock.__enter__.return_value = SimpleNamespace(size=(9000, 100))
    with patch("PIL.Image.open", return_value=big_mock):
        assert ip.analyze_image_quality_and_forensics(_png_bytes(Image.new("RGB", (20, 20))))["status"] == "FLAGGED"

    low_res = ip.analyze_image_quality_and_forensics(_png_bytes(Image.new("RGB", (200, 200), (120, 120, 120))))
    assert any("Low resolution" in w for w in low_res["warnings"])

    dark_img = Image.new("RGB", (450, 450), (10, 10, 10))
    res_dark = ip.analyze_image_quality_and_forensics(_png_bytes(dark_img))
    assert any("too dark" in w for w in res_dark["warnings"])

    glare_arr = np.full((450, 450, 3), 100, dtype=np.uint8)
    glare_arr[100:350, 100:350] = [250, 250, 250]
    res_glare = ip.analyze_image_quality_and_forensics(_png_bytes(Image.fromarray(glare_arr)))
    assert any("glare" in w for w in res_glare["warnings"])

    exif = Image.Exif()
    exif[0x0131] = "Adobe Photoshop 2026"
    buf = io.BytesIO()
    Image.new("RGB", (450, 450), (140, 140, 140)).save(buf, format="JPEG", exif=exif)
    res_exif = ip.analyze_image_quality_and_forensics(buf.getvalue(), mode="upload")
    assert any("software editing" in w for w in res_exif["warnings"])

    # Remaining tiny branches: square_canvas=False, small quad, auto_orient_upright, ensure_content_upright("other"), _looks_like_sideways_text_landscape True
    assert ip.extract_coin_cutout(Image.new("RGBA", (120, 120), (200, 200, 200, 255)), 60, 60, 30, square_canvas=False).size[0] > 0
    assert ip.detect_quadrilateral_corners(Image.new("RGB", (32, 32))) is None
    assert ip.auto_orient_upright(Image.new("RGB", (120, 120), (100, 100, 100))).size == (120, 120)
    checker = np.zeros((100, 100), dtype=np.uint8)
    checker[::2, ::2] = 250
    assert ip.auto_orient_upright(Image.fromarray(checker, mode="L").convert("RGB")).size == (100, 100)
    assert ip.ensure_content_upright(Image.new("RGB", (100, 100)), shape_hint="other").size == (100, 100)

    peaked = np.zeros((100, 160), dtype=np.uint8)
    for r in range(10, 90, 6):
        peaked[r : r + 2, 70:90] = 250
    assert ip._looks_like_sideways_text_landscape(Image.fromarray(peaked, mode="L").convert("RGB")) is True

    # _detect_coin_ellipse_in_slab contour filters (lines 2619, 2621)
    slab_test = np.full((300, 200, 4), [220, 220, 220, 255], dtype=np.uint8)
    # y0 = 96; rw=200, rh=204 -> 0.20*rw=40, 0.48*rw=96, 0.18*rw=36
    # 1) thin oval: axes (35, 8) -> maj=70, minr=16 (minr/maj=0.23 < 0.55), centered at (100, 60)
    cv2.ellipse(slab_test[96:], (100, 60), (35, 8), 0, 0, 360, (10, 10, 10, 255), -1)
    # 2) off-center circle: r=28 -> maj=56, centered at (32, 140) -> |32-100|=68 > 36
    cv2.ellipse(slab_test[96:], (32, 140), (28, 28), 0, 0, 360, (10, 10, 10, 255), -1)
    # 3) top-edge contour: cy=20 < 0.15*204=30.6 (line 2618)
    cv2.ellipse(slab_test[96:], (100, 20), (24, 18), 0, 0, 360, (10, 10, 10, 255), -1)
    ip._detect_coin_ellipse_in_slab(Image.fromarray(slab_test, mode="RGBA"))
    with patch("cv2.HoughCircles", return_value=np.array([[[100.0, 10.0, 40.0]]], dtype=np.float32)):
        ip._detect_coin_ellipse_in_slab(Image.fromarray(slab_test, mode="RGBA"))

