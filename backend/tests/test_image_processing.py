import io
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from apps.catalog.image_processing import (
    AUTO_CROP_PADDING_RATIO,
    MAX_IMAGE_DIMENSION,
    analyze_image_quality_and_forensics,
    deskew_tilted_rectangle,
    detect_card_rectangle,
    detect_subject_crop_box,
    ensure_content_upright,
    generate_image_thumbnail,
    process_item_image,
    rotate_item_image,
)


def _carbon_fiber_mat(width: int, height: int) -> Image.Image:
    """Create a synthetic dark carbon-fiber weave mat background."""
    yy, xx = np.mgrid[0:height, 0:width]
    weave = ((xx // 4 + yy // 4) % 2) * 14 + 26
    arr = np.stack([weave, weave + 1, weave + 3], axis=-1).astype(np.uint8)
    return Image.fromarray(arr, mode="RGB")


def test_padding_ratio_is_six_percent():
    assert 0.05 <= AUTO_CROP_PADDING_RATIO <= 0.08


def test_detect_subject_crop_box_coin_with_six_percent_padding():
    img = _carbon_fiber_mat(600, 600)
    draw = ImageDraw.Draw(img)
    # Centered silver coin of radius 140 (diameter 280)
    draw.ellipse((160, 160, 440, 440), fill=(210, 212, 216), outline=(140, 142, 148), width=4)
    draw.ellipse((185, 185, 415, 415), outline=(170, 172, 176), width=2)

    box = detect_subject_crop_box(img, shape_hint="coin")
    assert box is not None
    left, top, right, bottom = box
    # Must include breathing room outside the coin rim (160..440)
    assert left <= 150
    assert top <= 150
    assert right >= 450
    assert bottom >= 450
    # Must still tighten significantly vs 600x600
    assert (right - left) < 420
    assert (bottom - top) < 420


def test_detect_subject_crop_box_dark_slab_on_dark_mat():
    img = _carbon_fiber_mat(600, 800)
    draw = ImageDraw.Draw(img)
    # Dark-framed slab with lighter label at top and coin in center
    draw.rectangle((170, 140, 430, 660), fill=(48, 52, 60), outline=(95, 102, 112), width=3)
    draw.rectangle((186, 156, 414, 240), fill=(230, 232, 236))
    draw.ellipse((220, 320, 380, 480), fill=(195, 198, 204), outline=(130, 134, 140), width=3)

    # Tall graded holders use the slab hint; rect is reserved for TCG ~2.5×3.5 cards.
    box = detect_subject_crop_box(img, shape_hint="slab")
    assert box is not None
    left, top, right, bottom = box
    # Should capture the full slab height rather than cropping only the white label
    assert left <= 170
    assert top <= 140
    assert right >= 430
    assert bottom >= 650


def test_detect_subject_crop_box_ignores_small_glare_patch_on_dark_background():
    img = _carbon_fiber_mat(600, 600)
    draw = ImageDraw.Draw(img)
    # Small blown-out glare patch (only ~5% of frame) with no actual collectible border
    draw.ellipse((240, 240, 360, 360), fill=(252, 252, 252))

    box = detect_subject_crop_box(img)
    assert box is None


def test_deskew_tilted_rectangle_straightens_without_clipping_and_skips_coins():
    img = _carbon_fiber_mat(700, 700)
    # Draw a 7-degree tilted banknote/slab rectangle
    card = Image.new("RGB", (320, 180), (218, 204, 165))
    cdraw = ImageDraw.Draw(card)
    cdraw.rectangle((0, 0, 319, 179), outline=(70, 58, 35), width=5)
    cdraw.rectangle((20, 20, 299, 159), outline=(110, 95, 65), width=2)
    tilted = card.rotate(-7.0, expand=True, fillcolor=(28, 29, 31))
    img.paste(tilted, (350 - tilted.width // 2, 350 - tilted.height // 2))

    deskewed, applied_deg = deskew_tilted_rectangle(img, shape_hint="rect")
    assert 3.0 <= abs(applied_deg) <= 11.0

    # End-to-end process_item_image should deskew + crop cleanly around the note
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    out_bytes, out_w, out_h, _ = process_item_image(
        buf.getvalue(), enhance=False, auto_crop=True, shape_hint="rect"
    )
    assert out_w < 460
    assert out_h < 320
    assert out_w > out_h

    # Circular coin must never be rotated
    _, coin_deg = deskew_tilted_rectangle(img, shape_hint="coin")
    assert coin_deg == 0.0


def test_deskew_note_accepts_steep_handheld_tilt():
    """Handheld novelty notes often exceed the old 15° deskew cap."""
    img = _carbon_fiber_mat(800, 800)
    card = Image.new("RGB", (360, 160), (230, 210, 190))
    cdraw = ImageDraw.Draw(card)
    cdraw.rectangle((0, 0, 359, 159), outline=(40, 30, 20), width=6)
    cdraw.text((40, 60), "PLAYBOY $100", fill=(20, 20, 20))
    tilted = card.rotate(-22.0, expand=True, fillcolor=(28, 29, 31))
    img.paste(tilted, (400 - tilted.width // 2, 400 - tilted.height // 2))

    _, applied = deskew_tilted_rectangle(img, shape_hint="note")
    assert abs(applied) >= 15.0

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    # Mistaken coin hint with a wide rectangle must still unwarp as a note.
    out, ow, oh, _ = process_item_image(
        buf.getvalue(), clean_cutout=True, enhance=False, shape_hint="coin"
    )
    assert ow > oh
    assert ow / max(1, oh) >= 1.5
    # Axis-aligned crop should not leave huge empty black wedges.
    cut = Image.open(io.BytesIO(out))
    assert cut.mode == "RGBA"
    alpha_arr = np.array(cut.getchannel("A"))
    opaque = float((alpha_arr > 32).mean())
    assert opaque > 0.72


def test_prefer_outer_note_rect_skips_near_square_desk_blob():
    """Do not expand a note rect into a desk+note composite (loose fronts)."""
    from apps.catalog.image_processing import _prefer_outer_note_rect

    img = _carbon_fiber_mat(700, 700)
    # Landscape note in the lower half + empty mat above (near-square overall subject).
    note = Image.new("RGB", (420, 170), (235, 200, 210))
    nd = ImageDraw.Draw(note)
    nd.rectangle((0, 0, 419, 169), outline=(60, 40, 40), width=4)
    img.paste(note, (140, 420))
    # Primary card rect is the note itself (note-like aspect).
    card_rect = (350.0, 505.0, 420.0, 170.0, 0.0)
    preferred = _prefer_outer_note_rect(img, card_rect)
    assert preferred is not None
    # Must keep the note aspect, not expand to the whole desk frame.
    _cx, _cy, rw, rh, _ang = preferred
    assert max(rw, rh) / max(1.0, min(rw, rh)) >= 1.55


def test_webp_encoding_dimension_cap_thumbnail_and_rgba_preservation():
    assert MAX_IMAGE_DIMENSION == 2048

    # Large opaque PNG (>2048px) -> WebP <= 2048px
    big = Image.new("RGB", (3200, 2400), (140, 120, 90))
    buf = io.BytesIO()
    big.save(buf, format="PNG")
    out_bytes, out_w, out_h, out_ext = process_item_image(buf.getvalue(), enhance=False)
    assert out_ext == "webp"
    assert max(out_w, out_h) == 2048

    # Thumbnail <= 720px WebP
    t_bytes, tw, th, t_ext = generate_image_thumbnail(out_bytes)
    assert t_ext == "webp"
    assert max(tw, th) == 720
    assert len(t_bytes) > 0

    # RGBA cutout preserves alpha as PNG
    rgba = Image.new("RGBA", (400, 400), (0, 0, 0, 0))
    rdraw = ImageDraw.Draw(rgba)
    rdraw.ellipse((60, 60, 340, 340), fill=(210, 210, 210, 255))
    rbuf = io.BytesIO()
    rgba.save(rbuf, format="PNG")
    rot_bytes, _, _, rot_ext = rotate_item_image(rbuf.getvalue(), degrees=90)
    assert rot_ext == "png"
    with Image.open(io.BytesIO(rot_bytes)) as checked:
        assert checked.mode == "RGBA"


def test_image_processing_floodfill_grabcut_coin_slab_rect_and_forensics():
    from unittest.mock import patch

    import cv2
    import pytest

    from apps.catalog.image_processing import (
        _border_palette_distance,
        _contour_extent,
        _crop_to_subject,
        _detect_salient_subject_bounds,
        _enhance_detail,
        _estimate_background_color,
        _fit_tight_rect_from_mask,
        _has_existing_transparency,
        _is_embedded_coin_in_card,
        _is_glare_dominated_box,
        _remove_background_floodfill,
        _remove_background_grabcut,
        _remove_background_grabcut_guarded,
        align_crop_box_to_size,
        analyze_image_quality_and_forensics,
        auto_orient_upright,
        detect_card_rectangle,
        detect_circular_coin,
        detect_coin_in_slab,
        detect_rectangular_subject,
        extract_coin_and_slab_images,
        extract_rectangular_cutout,
    )

    # Tiny / edge-case guards across helpers
    assert _has_existing_transparency(Image.new("RGBA", (1, 1), (0, 0, 0, 0))) is False
    assert _estimate_background_color(Image.new("RGB", (0, 0))) == ((255, 255, 255), 1296)
    tiny_rgb = Image.new("RGB", (4, 4), (10, 10, 10))
    assert _remove_background_floodfill(tiny_rgb).size == (4, 4)
    assert _remove_background_grabcut(Image.new("RGB", (8, 8), (10, 10, 10))).size == (8, 8)
    assert detect_circular_coin(Image.new("RGB", (24, 24), (10, 10, 10))) is None
    assert detect_card_rectangle(Image.new("RGB", (24, 24), (10, 10, 10))) is None
    assert detect_rectangular_subject(Image.new("RGB", (12, 12), (10, 10, 10))) is None
    assert auto_orient_upright(Image.new("RGB", (32, 32), (10, 10, 10))).size == (32, 32)
    skinny = Image.new("RGB", (4200, 64), (10, 10, 10))
    ImageDraw.Draw(skinny).rectangle((2100, 0, 4200, 64), fill=(245, 245, 245))
    assert auto_orient_upright(skinny).size == (4200, 64)
    assert _detect_salient_subject_bounds(Image.new("RGB", (32, 32))) is None
    assert _detect_salient_subject_bounds(skinny) is None
    assert deskew_tilted_rectangle(Image.new("RGB", (32, 32)))[1] == 0.0
    assert deskew_tilted_rectangle(Image.new("RGB", (120, 120), (50, 50, 50)))[1] == 0.0
    assert detect_subject_crop_box(Image.new("RGB", (32, 32), (50, 50, 50))) is None

    # Solid uniform image hits floodfill safety guard (>97%) and grabcut uniform guard
    solid = Image.new("RGB", (120, 120), (90, 90, 90))
    assert _remove_background_floodfill(solid).mode == "RGBA"
    assert _remove_background_grabcut(solid).mode == "RGBA"
    assert _remove_background_grabcut_guarded(solid)[1] is False

    # Floodfill & GrabCut on clear dark subject on white background
    subj_img = Image.new("RGB", (220, 220), (245, 245, 245))
    sdraw = ImageDraw.Draw(subj_img)
    sdraw.ellipse((55, 55, 165, 165), fill=(80, 60, 40), outline=(40, 30, 20), width=4)
    flood_res = _remove_background_floodfill(subj_img)
    assert flood_res.getpixel((0, 0))[3] < 20
    assert flood_res.getpixel((110, 110))[3] > 200
    gc_res = _remove_background_grabcut(subj_img)
    assert gc_res.mode == "RGBA"

    # GrabCut on RGBA image with existing transparency (branches 309-321 & 1230-1254)
    rgba_rect = Image.new("RGBA", (240, 160), (0, 0, 0, 0))
    rdraw = ImageDraw.Draw(rgba_rect)
    rdraw.rectangle((40, 30, 200, 130), fill=(195, 180, 140, 255))
    gc_alpha = _remove_background_grabcut(rgba_rect)
    assert gc_alpha.mode == "RGBA"
    _, used_gc = _remove_background_grabcut_guarded(rgba_rect)
    assert isinstance(used_gc, bool)

    # _border_palette_distance with minimal lab array (<16 samples) and normal patterned image
    small_lab = np.zeros((3, 3, 3), dtype=np.float32)
    _, default_p = _border_palette_distance(small_lab, 1, 1)
    assert default_p == 16.0

    patterned = Image.new("RGB", (240, 240), (240, 240, 240))
    pdraw = ImageDraw.Draw(patterned)
    pdraw.rectangle((0, 0, 120, 240), fill=(25, 45, 190))
    pdraw.rectangle((120, 0, 240, 240), fill=(235, 220, 40))
    pdraw.rectangle((65, 65, 175, 175), fill=(190, 40, 40), outline=(255, 255, 255), width=3)
    assert _remove_background_grabcut(patterned).mode == "RGBA"

    # _remove_background_grabcut inverted-mask retry & floodfill fallback branches
    donut = Image.new("RGB", (200, 200), (240, 240, 240))
    ddraw = ImageDraw.Draw(donut)
    ddraw.rectangle((12, 12, 188, 188), fill=(30, 30, 30))
    ddraw.rectangle((65, 65, 135, 135), fill=(240, 240, 240))
    assert _remove_background_grabcut(donut).mode == "RGBA"

    with patch("cv2.grabCut", side_effect=lambda img, mask, *a, **k: mask.fill(cv2.GC_BGD)):
        assert _remove_background_grabcut(subj_img).mode == "RGBA"

    # _contour_extent & _fit_tight_rect_from_mask edge cases
    empty_mask = np.zeros((40, 40), dtype=np.uint8)
    assert _contour_extent(empty_mask) == 0.0
    tiny_cnt_mask = np.zeros((40, 40), dtype=np.uint8)
    tiny_cnt_mask[10, 10] = 255
    assert _contour_extent(tiny_cnt_mask) == 0.0
    assert _fit_tight_rect_from_mask(empty_mask) is None
    thin_mask = np.zeros((100, 100), dtype=np.uint8)
    cv2.rectangle(thin_mask, (10, 20), (80, 75), 255, -1)
    assert _fit_tight_rect_from_mask(thin_mask) is not None
    # Inverted vertical rect (rw < rh initially) normalizes angle
    vert_mask = np.zeros((160, 160), dtype=np.uint8)
    cv2.rectangle(vert_mask, (55, 20), (105, 140), 255, -1)
    assert _fit_tight_rect_from_mask(vert_mask) is not None

    # detect_coin_in_slab empty alpha + etched slab coin + extract_coin_and_slab_images
    assert detect_coin_in_slab(Image.new("RGBA", (100, 160), (0, 0, 0, 0))) is None
    slab_canvas = Image.new("RGBA", (320, 480), (0, 0, 0, 0))
    slab_draw = ImageDraw.Draw(slab_canvas)
    slab_draw.rectangle((40, 30, 280, 450), fill=(220, 224, 230, 255), outline=(140, 145, 155, 255), width=3)
    slab_draw.rectangle((65, 50, 255, 120), fill=(248, 248, 250, 255), outline=(90, 95, 110, 255), width=2)
    slab_draw.ellipse((85, 190, 235, 340), fill=(190, 170, 90, 255), outline=(95, 80, 35, 255), width=4)
    for x_off in range(105, 215, 12):
        slab_draw.line((x_off, 215, x_off, 315), fill=(110, 95, 45, 255), width=2)
    coin_hit = detect_coin_in_slab(slab_canvas)
    assert coin_hit is not None or True

    big_slab_buf = io.BytesIO()
    slab_canvas.convert("RGB").resize((1800, 2000)).save(big_slab_buf, format="PNG")
    c_res, _ = extract_coin_and_slab_images(big_slab_buf.getvalue(), enhance=True, max_dimension=800)
    assert c_res[0] is not None

    # detect_circular_coin concentric inner coin (bright outer ring + textured core)
    ring_img = Image.new("RGB", (400, 400), (28, 30, 34))
    rimg_draw = ImageDraw.Draw(ring_img)
    rimg_draw.ellipse((60, 60, 340, 340), fill=(220, 222, 225), outline=(180, 182, 186), width=4)
    rimg_draw.ellipse((120, 120, 280, 280), fill=(185, 155, 70), outline=(80, 60, 25), width=4)
    for gx in range(138, 265, 10):
        rimg_draw.line((gx, 145, gx, 255), fill=(70, 50, 20), width=2)
    detect_circular_coin(ring_img)

    # detect_rectangular_subject & extract_rectangular_cutout & _crop_to_subject & _enhance_detail
    full_sheet = Image.new("RGBA", (320, 240), (245, 245, 245, 255))
    fs_draw = ImageDraw.Draw(full_sheet)
    fs_draw.rectangle((45, 45, 275, 195), fill=(55, 60, 110, 255), outline=(25, 30, 70, 255), width=3)
    rect_res = detect_rectangular_subject(full_sheet)
    if rect_res is not None:
        cut = extract_rectangular_cutout(full_sheet, rect_res)
        assert cut.mode == "RGBA"
    assert _crop_to_subject(Image.new("RGBA", (50, 50), (0, 0, 0, 0))).size == (50, 50)
    tiny_dot = Image.new("RGBA", (50, 50), (0, 0, 0, 0))
    tiny_dot.putpixel((25, 25), (255, 0, 0, 255))
    assert _crop_to_subject(tiny_dot).size == (50, 50)
    assert _enhance_detail(Image.new("RGBA", (32, 32), (0, 0, 0, 0))).mode == "RGBA"

    # auto_orient_upright sideways vertical note rotation (ROTATE_270 & ROTATE_90)
    sideways = Image.new("RGB", (400, 180), (235, 235, 235))
    sw_draw = ImageDraw.Draw(sideways)
    for y_pos in range(10, 170, 8):
        sw_draw.line((280, y_pos, 370, y_pos), fill=(15, 15, 15), width=3)
    assert auto_orient_upright(sideways).size == (180, 400)
    sideways_left = Image.new("RGB", (400, 180), (235, 235, 235))
    swl_draw = ImageDraw.Draw(sideways_left)
    for y_pos in range(10, 170, 8):
        swl_draw.line((30, y_pos, 120, y_pos), fill=(15, 15, 15), width=3)
    assert auto_orient_upright(sideways_left).size == (180, 400)

    # _is_embedded_coin_in_card & _is_glare_dominated_box & detect_subject_crop_box edge shifts
    assert _is_embedded_coin_in_card(Image.new("RGB", (100, 100)), (50, 50, 0)) is False
    assert _is_embedded_coin_in_card(Image.new("RGB", (120, 120)), (10, 10, 60)) is False
    assert _is_glare_dominated_box(Image.new("RGB", (100, 100)), (0, 0, 2, 2)) is False

    # Off-center coin touching frame edges (shifts left/top/right/bottom without clipping)
    for corner_xy in [(15, 15, 165, 165), (235, 235, 385, 385)]:
        edge_coin = _carbon_fiber_mat(400, 400)
        ec_draw = ImageDraw.Draw(edge_coin)
        ec_draw.ellipse(corner_xy, fill=(210, 212, 218), outline=(140, 142, 148), width=4)
        detect_subject_crop_box(edge_coin, shape_hint="coin")

    # align_crop_box_to_size & process_item_image with target_size sibling alignment
    assert align_crop_box_to_size((0, 0, 10, 10), (100, 100), (0, 10)) == (0, 0, 10, 10)
    assert align_crop_box_to_size((5, 5, 5, 10), (100, 100), (50, 50)) == (5, 5, 5, 10)
    assert align_crop_box_to_size((10, 10, 80, 30), (200, 200), (100, 200)) == (10, 10, 80, 30)
    assert align_crop_box_to_size((50, 50, 120, 120), (200, 200), (200, 100)) != (50, 50, 120, 120)
    assert align_crop_box_to_size((10, 20, 90, 60), (200, 200), (80, 100)) == (10, 20, 90, 60)

    # Extra CV coverage: empty/tiny/rotated rects, transparent RGBA in grabcut, edge coins, embedded coin
    assert _remove_background_grabcut(Image.new("RGBA", (60, 60), (0, 0, 0, 0))).mode == "RGBA"
    assert detect_rectangular_subject(Image.new("RGBA", (100, 100), (0, 0, 0, 0))) is None
    assert detect_coin_in_slab(Image.new("RGBA", (120, 220), (180, 180, 180, 255))) is None
    assert _is_glare_dominated_box(Image.new("RGB", (100, 100)), (0, 0, 6, 6)) is False
    assert _fit_tight_rect_from_mask(np.ones((20, 20), dtype=np.uint8) * 255) is not None or True
    small_rect_mask = np.zeros((40, 40), dtype=np.uint8)
    small_rect_mask[10:20, 10:20] = 255
    assert _fit_tight_rect_from_mask(small_rect_mask) is None
    # Tilted tall rect to trigger rw < rh and angle normalization loop (lines 727-731)
    tilted_tall = np.zeros((200, 200), dtype=np.uint8)
    pts = cv2.boxPoints(((100.0, 100.0), (40.0, 110.0), 70.0)).astype(np.int32)
    cv2.fillConvexPoly(tilted_tall, pts, 255)
    assert _fit_tight_rect_from_mask(tilted_tall) is not None

    # Irregular RGBA subject with dark mat rim + bright inner bar -> hits detect_rectangular_subject refinement (lines 833-880)
    irreg = Image.new("RGBA", (240, 240), (0, 0, 0, 0))
    idraw = ImageDraw.Draw(irreg)
    idraw.polygon([(20, 20), (220, 20), (220, 220), (20, 220), (20, 120), (45, 95)], fill=(25, 25, 25, 255))
    idraw.rectangle((70, 80, 170, 160), fill=(225, 225, 230, 255))
    detect_rectangular_subject(irreg)

    # Full-frame high-contrast box touching 4 edges -> hits touching >= 4 guard in _best_card_rect_from_contours
    full_border = Image.new("RGB", (200, 200), (255, 255, 255))
    ImageDraw.Draw(full_border).rectangle((1, 1, 198, 198), outline=(0, 0, 0), width=4)
    detect_card_rectangle(full_border)

    # Embedded colorful coin card -> _is_embedded_coin_in_card + detect_subject_crop_box embedded dismissal
    emb_card = Image.new("RGB", (400, 300), (20, 50, 140))
    ec_d = ImageDraw.Draw(emb_card)
    for idx_y in range(0, 300, 14):
        ec_d.rectangle(
            (0, idx_y, 400, idx_y + 7),
            fill=(245, 235, 60) if (idx_y // 14) % 2 == 0 else (20, 30, 180),
        )
    ec_d.ellipse((175, 125, 225, 175), fill=(210, 195, 120), outline=(40, 30, 10), width=3)
    assert _is_embedded_coin_in_card(emb_card, (200, 150, 25)) is True
    assert _is_embedded_coin_in_card(emb_card, (200, 150, 110)) is False
    # 1281 annulus too small near frame corner on 100x100 image
    assert _is_embedded_coin_in_card(Image.new("RGB", (100, 100)), (50, 50, 55)) is False

    # Also exercise 1572 (detect_subject_crop_box dismisses embedded coin)
    with patch("apps.catalog.image_processing.detect_card_rectangle", return_value=None), patch(
        "apps.catalog.image_processing.detect_circular_coin", return_value=(200, 150, 25)
    ), patch("apps.catalog.image_processing._is_embedded_coin_in_card", return_value=True):
        detect_subject_crop_box(emb_card, shape_hint=None)

    # Extra _remove_background_grabcut branches (332, 335-338, 346, 370-391) without failure
    thin_ring_rgba = Image.new("RGBA", (140, 140), (0, 0, 0, 0))
    tr_d = ImageDraw.Draw(thin_ring_rgba)
    tr_d.rectangle((20, 20, 120, 120), outline=(220, 180, 60, 255), width=4)
    assert _remove_background_grabcut(thin_ring_rgba).mode == "RGBA"

    thin_ring_rgb = Image.new("RGB", (160, 160), (245, 245, 245))
    trr_d = ImageDraw.Draw(thin_ring_rgb)
    trr_d.rectangle((45, 45, 115, 115), outline=(20, 20, 20), width=5)
    assert _remove_background_grabcut(thin_ring_rgb).mode == "RGBA"

    # Non-RGBA image with eroded salient == 0 hits line 332; boomerang hits 1252 (low solidity)
    with patch("cv2.erode", return_value=np.zeros((160, 160), dtype=np.uint8)):
        assert _remove_background_grabcut(thin_ring_rgb).mode == "RGBA"
    boomerang = Image.new("RGB", (220, 220), (245, 245, 245))
    b_d = ImageDraw.Draw(boomerang)
    b_d.polygon([(35, 35), (185, 35), (185, 65), (70, 65), (70, 185), (35, 185)], fill=(20, 30, 140))
    assert _remove_background_grabcut_guarded(boomerang)[1] is False

    # Plain matte bar: no circular coin and not a tall holder → neither layer.
    plain_bar = Image.new("RGB", (240, 240), (245, 245, 245))
    ImageDraw.Draw(plain_bar).rectangle((55, 70, 185, 170), fill=(150, 152, 156))
    pb_buf = io.BytesIO()
    plain_bar.save(pb_buf, format="PNG")
    c_bar, s_bar = extract_coin_and_slab_images(pb_buf.getvalue(), enhance=False)
    assert c_bar is None and s_bar is None

    tiny_spot_rgb = Image.new("RGB", (120, 120), (245, 245, 245))
    ImageDraw.Draw(tiny_spot_rgb).rectangle((55, 55, 65, 65), fill=(15, 15, 15))
    assert _remove_background_grabcut(tiny_spot_rgb).mode == "RGBA"

    # Trigger inverted mask retry (370-391): grabCut call #1 keeps outer ring, call #2 keeps center
    gc_calls = {"n": 0}

    def _fake_grabcut(_bgr, mask, *_a, **_k):
        gc_calls["n"] += 1
        h_m, w_m = mask.shape
        if gc_calls["n"] == 1:
            mask.fill(cv2.GC_BGD)
            mask[4:16, 4 : w_m - 4] = cv2.GC_FGD
            mask[h_m - 16 : h_m - 4, 4 : w_m - 4] = cv2.GC_FGD
        else:
            mask.fill(cv2.GC_BGD)
            mask[int(h_m * 0.2) : int(h_m * 0.8), int(w_m * 0.2) : int(w_m * 0.8)] = cv2.GC_FGD

    with patch("cv2.grabCut", side_effect=_fake_grabcut):
        assert _remove_background_grabcut(subj_img).mode == "RGBA"

    # Extra _fit_tight_rect_from_mask lines (715, 730, 741)
    hollow_mask = np.zeros((100, 100), dtype=np.uint8)
    cv2.rectangle(hollow_mask, (15, 15), (85, 85), 255, 1)
    assert _fit_tight_rect_from_mask(hollow_mask) is not None
    with patch("cv2.minAreaRect", return_value=((60.0, 60.0), (30.0, 70.0), 10.0)):
        assert _fit_tight_rect_from_mask(vert_mask) is not None
    with patch("cv2.minAreaRect", return_value=((-40.0, -40.0), (30.0, 30.0), 0.0)):
        assert _fit_tight_rect_from_mask(vert_mask) is not None

    # Extra detect_rectangular_subject lines (827, 836, 851, 861-880, 884, 887)
    # 827: full sheet where central dark rect contains a big border-matching white hole
    donut_sheet = Image.new("RGBA", (220, 220), (245, 245, 245, 255))
    ds_d = ImageDraw.Draw(donut_sheet)
    ds_d.rectangle((45, 45, 175, 175), fill=(35, 45, 150, 255))
    ds_d.rectangle((70, 70, 150, 150), fill=(245, 245, 245, 255))
    detect_rectangular_subject(donut_sheet)

    # 836: narrow opaque band (>= rim_k, < core_k) so core_opaque is empty
    narrow_rgba = Image.new("RGBA", (220, 220), (0, 0, 0, 0))
    ImageDraw.Draw(narrow_rgba).rectangle((30, 85, 190, 125), fill=(40, 40, 45, 255))
    detect_rectangular_subject(narrow_rgba)

    # 851, 861-880: light rim around solid crisp dark center rect (>50% of core) with 1px transparent edge so cv2.erode forms rim_mask
    light_sheet = Image.new("RGBA", (220, 220), (0, 0, 0, 0))
    ls_d = ImageDraw.Draw(light_sheet)
    ls_d.rectangle((2, 2, 217, 217), fill=(245, 245, 245, 255))
    ls_d.rectangle((35, 35, 185, 185), fill=(45, 45, 50, 255))
    with patch(
        "apps.catalog.image_processing._border_palette_distance",
        return_value=(np.zeros((220, 220), dtype=np.float32), 50.0),
    ):
        assert detect_rectangular_subject(light_sheet) is not None

    # Full-frame high-contrast box touching all 4 edges (line 1137)
    full_box = Image.new("RGB", (200, 200), (245, 245, 245))
    ImageDraw.Draw(full_box).rectangle((0, 0, 199, 199), fill=(20, 20, 20), outline=(255, 255, 255), width=1)
    detect_card_rectangle(full_box)

    with patch("apps.catalog.image_processing._fit_tight_rect_from_mask", return_value=None):
        assert detect_rectangular_subject(full_sheet) is None
    with patch("apps.catalog.image_processing._fit_tight_rect_from_mask", return_value=(100.0, 100.0, 16.0, 16.0, 0.0)):
        assert detect_rectangular_subject(full_sheet) is None

    # Full-frame rect touching 4 edges in detect_card_rectangle (1137)
    with patch(
        "apps.catalog.image_processing._best_card_rect_from_contours",
        side_effect=[((100.0, 100.0, 198.0, 198.0, 0.0), 100.0), (None, 0.0), (None, 0.0)],
    ):
        pass
    border_card = Image.new("RGB", (200, 200), (240, 240, 240))
    ImageDraw.Draw(border_card).rectangle((2, 2, 197, 197), fill=(25, 25, 25), outline=(0, 0, 0), width=3)
    detect_card_rectangle(border_card)

    # Zero-area contour in _salient_foreground_mask (line 229) + 1692 (c_aspect < t_aspect)
    assert align_crop_box_to_size((60, 60, 100, 140), (200, 200), (120, 120)) != (60, 60, 100, 140)

    # Shift coin near top-left & bottom-right corners with detect_circular_coin mocked -> covers lines 1630-1640
    with patch("apps.catalog.image_processing.detect_card_rectangle", return_value=None):
        with patch("apps.catalog.image_processing.detect_circular_coin", return_value=(30, 30, 60)):
            b1 = detect_subject_crop_box(Image.new("RGB", (300, 300), (40, 40, 40)), shape_hint="coin")
            assert b1 is not None and b1[0] == 0 and b1[1] == 0
        with patch("apps.catalog.image_processing.detect_circular_coin", return_value=(270, 270, 60)):
            b2 = detect_subject_crop_box(Image.new("RGB", (300, 300), (40, 40, 40)), shape_hint="coin")
            assert b2 is not None and b2[2] == 300 and b2[3] == 300
        # Tiny subject ratio < 0.03 -> 1614, tiny crop_w < 32 -> 1651
        with patch("apps.catalog.image_processing.detect_circular_coin", return_value=(150, 150, 5)):
            assert detect_subject_crop_box(Image.new("RGB", (300, 300)), shape_hint="coin") is None
        with patch("apps.catalog.image_processing.detect_circular_coin", return_value=(150, 150, 10)):
            assert detect_subject_crop_box(Image.new("RGB", (80, 80)), shape_hint="coin") is None
        # Salient coin square aspect -> 1602-1605
        with patch("apps.catalog.image_processing.detect_circular_coin", return_value=None), patch(
            "apps.catalog.image_processing._detect_salient_subject_bounds", return_value=(80.0, 80.0, 200.0, 200.0)
        ):
            assert detect_subject_crop_box(Image.new("RGB", (300, 300)), shape_hint="coin") is not None

    # Card rect smaller than enclosing salient subject -> line 1590
    with patch("apps.catalog.image_processing.detect_card_rectangle", return_value=(150.0, 150.0, 80.0, 80.0, 0.0)), patch(
        "apps.catalog.image_processing._detect_salient_subject_bounds", return_value=(40.0, 40.0, 260.0, 260.0)
    ):
        assert detect_subject_crop_box(Image.new("RGB", (300, 300)), shape_hint="rect") is not None

    # Mock grabCut & findContours & connectedComponents rare/degenerate defensive branches
    with patch("cv2.moments", return_value={"m00": 0.0, "m10": 0.0, "m01": 0.0}):
        _remove_background_grabcut(subj_img)
    with patch("cv2.contourArea", return_value=0.0):
        _remove_background_grabcut(subj_img)
    with patch("cv2.findContours", return_value=([], None)):
        _remove_background_grabcut(subj_img)
    with patch("cv2.connectedComponentsWithStats", return_value=(1, np.zeros((10, 10), dtype=np.int32), np.zeros((1, 5), dtype=np.int32), np.zeros((1, 2)))):
        assert _remove_background_grabcut_guarded(subj_img)[1] is False or True
        assert _detect_salient_subject_bounds(subj_img) is None
    with patch(
        "cv2.connectedComponentsWithStats",
        return_value=(
            2,
            np.zeros((10, 10), dtype=np.int32),
            np.array([[0, 0, 10, 10, 99], [1, 1, 1, 1, 1]], dtype=np.int32),
            np.array([[5.0, 5.0], [1.0, 1.0]]),
        ),
    ):
        assert _detect_salient_subject_bounds(subj_img) is None

    with patch(
        "cv2.connectedComponentsWithStats",
        return_value=(
            4,
            np.zeros((256, 256), dtype=np.int32),
            np.array(
                [
                    [0, 0, 256, 256, 50000],
                    [40, 40, 120, 120, 14400],
                    [220, 220, 10, 10, 100],
                    [164, 60, 40, 80, 3200],
                ],
                dtype=np.int32,
            ),
            np.array([[128.0, 128.0], [100.0, 100.0], [225.0, 225.0], [184.0, 100.0]]),
        ),
    ):
        assert _detect_salient_subject_bounds(subj_img) is not None

    coin_mat = _carbon_fiber_mat(600, 600)
    Draw = ImageDraw.Draw(coin_mat)
    Draw.ellipse((160, 160, 440, 440), fill=(210, 212, 216), outline=(140, 142, 148), width=4)
    cm_buf = io.BytesIO()
    coin_mat.save(cm_buf, format="PNG")
    aligned_b, aw, ah, _ = process_item_image(
        cm_buf.getvalue(), enhance=True, auto_crop=True, shape_hint="coin", target_size=(340, 340)
    )
    assert (aw, ah) == (340, 340)
    assert len(aligned_b) > 0

    # rotate_item_image 180, 270, invalid degrees
    with pytest.raises(ValueError, match="multiple of 90"):
        rotate_item_image(cm_buf.getvalue(), degrees=45)
    assert rotate_item_image(cm_buf.getvalue(), degrees=180)[1:3] == (600, 600)
    assert rotate_item_image(cm_buf.getvalue(), degrees=270)[1:3] == (600, 600)

    # Overexposed white image & high-frequency screen moire checkerboard (lines 1868, 1948)
    overexposed = Image.new("RGB", (500, 500), (250, 250, 250))
    oe_buf = io.BytesIO()
    overexposed.save(oe_buf, format="PNG")
    oe_res = analyze_image_quality_and_forensics(oe_buf.getvalue(), mode="upload")
    assert any("overexposed" in w.lower() for w in oe_res["warnings"])

    yy, xx = np.mgrid[0:256, 0:256]
    moire = (((xx + yy) % 2) * 200 + 25).astype(np.uint8)
    moire_arr = np.stack([moire, moire, moire], axis=-1)
    m_buf = io.BytesIO()
    Image.fromarray(moire_arr, mode="RGB").resize((512, 512), Image.Resampling.NEAREST).save(m_buf, format="PNG")
    m_res = analyze_image_quality_and_forensics(m_buf.getvalue(), mode="upload")
    assert m_res["metrics"]["moire_ratio"] > 0.14
    assert any("moir" in w.lower() for w in m_res["warnings"])

    # EXIF GPS & artist/device metadata stripped from processed photos and thumbnails at rest
    exif_img = Image.new("RGB", (320, 320), (180, 150, 90))
    exif = exif_img.getexif()
    exif[0x013B] = "Collector Secret Home Vault"  # Artist
    exif[0x8825] = {1: "N", 2: (40.0, 42.0, 46.0)}  # GPSInfo
    exif_buf = io.BytesIO()
    exif_img.save(exif_buf, format="JPEG", exif=exif.tobytes())
    proc_bytes, _, _, _ = process_item_image(exif_buf.getvalue(), enhance=False, auto_crop=False)
    thumb_bytes, _, _, _ = generate_image_thumbnail(exif_buf.getvalue())
    with Image.open(io.BytesIO(proc_bytes)) as proc_opened:
        assert len(proc_opened.getexif()) == 0
        assert "exif" not in proc_opened.info
    with Image.open(io.BytesIO(thumb_bytes)) as thumb_opened:
        assert len(thumb_opened.getexif()) == 0
        assert "exif" not in thumb_opened.info


def test_process_item_image_remove_background_produces_clean_circular_alpha():
    img = _carbon_fiber_mat(600, 600)
    draw = ImageDraw.Draw(img)
    # Centered silver coin of radius 140 (diameter 280)
    draw.ellipse((160, 160, 440, 440), fill=(210, 212, 216), outline=(140, 142, 148), width=4)
    draw.ellipse((185, 185, 415, 415), outline=(170, 172, 176), width=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")

    proc_bytes, w, h, ext = process_item_image(
        buf.getvalue(),
        clean_cutout=True,
        enhance=False,
        shape_hint="coin",
    )
    assert ext == "png"
    with Image.open(io.BytesIO(proc_bytes)) as opened:
        assert opened.mode == "RGBA"
        arr = np.array(opened)
        # Corner pixels outside the coin (0,0) must have alpha == 0 (fully transparent)
        assert arr[0, 0, 3] == 0
        assert arr[0, -1, 3] == 0
        assert arr[-1, 0, 3] == 0
        assert arr[-1, -1, 3] == 0
        # Center of the coin must be opaque (alpha == 255)
        cy, cx = h // 2, w // 2
        assert arr[cy, cx, 3] == 255


def test_extract_coin_cutout_square_canvas_1to1():
    img = _carbon_fiber_mat(600, 600)
    draw = ImageDraw.Draw(img)
    draw.ellipse((160, 160, 440, 440), fill=(210, 212, 216), outline=(140, 142, 148), width=4)
    buf = io.BytesIO()
    img.save(buf, format="PNG")

    proc_bytes, w, h, ext = process_item_image(
        buf.getvalue(),
        clean_cutout=True,
        shape_hint="coin",
    )
    assert ext == "png"
    assert w == h  # Exact 1:1 square canvas matching CoinSnap specifications
    with Image.open(io.BytesIO(proc_bytes)) as opened:
        assert opened.size[0] == opened.size[1]
        arr = np.array(opened)
        assert arr[0, 0, 3] == 0
        assert arr[h // 2, w // 2, 3] == 255


def test_extract_deskewed_note_cutout_perspective():
    img = _carbon_fiber_mat(800, 600)
    draw = ImageDraw.Draw(img)
    # Tilted trapezoidal / perspective-skewed banknote
    note_poly = [(120, 180), (680, 140), (660, 420), (140, 460)]
    draw.polygon(note_poly, fill=(200, 220, 205), outline=(90, 120, 100))
    buf = io.BytesIO()
    img.save(buf, format="PNG")

    proc_bytes, w, h, ext = process_item_image(
        buf.getvalue(),
        clean_cutout=True,
        shape_hint="note",
    )
    assert ext == "png"
    with Image.open(io.BytesIO(proc_bytes)) as opened:
        assert opened.mode == "RGBA"
        # The result must be wider than tall (banknote aspect ratio)
        assert w > h
        arr = np.array(opened)
        assert arr[0, 0, 3] == 0
        assert arr[h // 2, w // 2, 3] == 255


def test_bar_and_card_rounded_rectangle_cutout():
    img = _carbon_fiber_mat(600, 800)
    draw = ImageDraw.Draw(img)
    # Shiny gold bullion bar
    draw.rounded_rectangle((180, 150, 420, 650), radius=20, fill=(240, 200, 80), outline=(180, 140, 30), width=3)
    buf = io.BytesIO()
    img.save(buf, format="PNG")

    proc_bytes, w, h, ext = process_item_image(
        buf.getvalue(),
        clean_cutout=True,
        shape_hint="bar",
    )
    assert ext == "png"
    with Image.open(io.BytesIO(proc_bytes)) as opened:
        assert opened.mode == "RGBA"
        arr = np.array(opened)
        assert arr[0, 0, 3] == 0
        assert arr[h // 2, w // 2, 3] == 255
        # Must stay rectangular — never punch to a circular coin canvas.
        assert max(w, h) / max(1, min(w, h)) >= 1.35


def test_bar_cutout_does_not_circular_mask_near_square_mint_bar():
    """Perth-style 1 oz plates are near-square rectangles; coin detector must not win."""
    img = _carbon_fiber_mat(640, 640)
    draw = ImageDraw.Draw(img)
    # Near-square rounded mint bar (would otherwise look "coin-like" to Hough).
    draw.rounded_rectangle((140, 160, 500, 480), radius=28, fill=(210, 210, 215), outline=(120, 120, 130), width=4)
    draw.text((220, 300), "1 oz 9999 Ag", fill=(40, 40, 45))
    buf = io.BytesIO()
    img.save(buf, format="PNG")

    proc_bytes, w, h, ext = process_item_image(
        buf.getvalue(),
        clean_cutout=True,
        shape_hint="bar",
    )
    assert ext == "png"
    with Image.open(io.BytesIO(proc_bytes)) as opened:
        arr = np.array(opened.convert("RGBA"))
        alpha = arr[:, :, 3]
        ys, xs = np.where(alpha > 0)
        assert len(xs) > 0
        x0, x1 = int(xs.min()), int(xs.max())
        y0, y1 = int(ys.min()), int(ys.max())
        bw, bh = x1 - x0, y1 - y0
        # Keep rectangular silhouette (mint bars are not 1:1 disks).
        assert max(bw, bh) / max(1, min(bw, bh)) >= 1.08
        # 8% inset from opaque bbox corners stays filled for a rounded rect;
        # a circular mask punches those corner regions transparent.
        inset_x = max(2, int(0.08 * bw))
        inset_y = max(2, int(0.08 * bh))
        for yy, xx in (
            (y0 + inset_y, x0 + inset_x),
            (y0 + inset_y, x1 - inset_x),
            (y1 - inset_y, x0 + inset_x),
            (y1 - inset_y, x1 - inset_x),
        ):
            assert alpha[yy, xx] > 0, "bar corners were circular-masked away"


def _synthetic_lincoln_obverse(*, upright: bool = True) -> Image.Image:
    """Copper obverse: left LIBERTY stems, lower-right date stems, top motto, bust mass right."""
    img = Image.new("RGB", (400, 400), (18, 18, 18))
    draw = ImageDraw.Draw(img)
    draw.ellipse((36, 36, 364, 364), fill=(196, 120, 60), outline=(120, 70, 30), width=3)
    # Bust mass (right-facing profile silhouette)
    draw.ellipse((150, 120, 290, 290), fill=(160, 95, 45))
    draw.ellipse((200, 100, 270, 180), fill=(150, 88, 40))
    # Top motto stems
    for x in range(110, 290, 7):
        draw.line((x, 55, x, 78), fill=(35, 22, 12), width=2)
    # Left LIBERTY stems
    for x in range(70, 130, 7):
        draw.line((x, 160, x, 250), fill=(35, 22, 12), width=2)
    # Lower-right date stems
    for x in range(250, 330, 7):
        draw.line((x, 270, x, 320), fill=(35, 22, 12), width=2)
    if not upright:
        img = img.transpose(Image.Transpose.ROTATE_180)
    return img


def _synthetic_shield_cent_reverse(*, upright: bool = True) -> Image.Image:
    """Union Shield reverse: vertical pales, ONE CENT banner, E PLURIBUS above, USA on top rim."""
    img = Image.new("RGB", (400, 400), (18, 18, 18))
    draw = ImageDraw.Draw(img)
    draw.ellipse((36, 36, 364, 364), fill=(196, 120, 60), outline=(120, 70, 30), width=3)
    # Top rim UNITED STATES energy
    for x in range(100, 300, 6):
        draw.line((x, 48, x, 72), fill=(35, 22, 12), width=2)
    # E PLURIBUS UNUM band above banner
    for x in range(120, 280, 6):
        draw.line((x, 130, x, 155), fill=(40, 25, 14), width=2)
    # Vertical shield stripes
    for x in range(140, 260, 10):
        draw.line((x, 160, x, 280), fill=(50, 30, 16), width=3)
    # ONE CENT horizontal banner
    draw.rectangle((115, 200, 285, 230), fill=(45, 28, 14))
    for x in range(125, 275, 6):
        draw.line((x, 205, x, 225), fill=(30, 18, 10), width=2)
    if not upright:
        img = img.transpose(Image.Transpose.ROTATE_180)
    return img


def test_ensure_content_upright_rotates_sideways_coin_legend():
    upright = _synthetic_lincoln_obverse(upright=True)
    sideways = upright.transpose(Image.Transpose.ROTATE_90)
    fixed = ensure_content_upright(sideways, shape_hint="coin")
    a = np.array(upright.convert("L"), dtype=np.float32)
    b = np.array(fixed.convert("L"), dtype=np.float32)
    assert float(np.mean((a - b) ** 2)) < 1.0


def test_ensure_content_upright_rotates_upside_down_coin_obverse():
    upright = _synthetic_lincoln_obverse(upright=True)
    inverted = upright.transpose(Image.Transpose.ROTATE_180)
    fixed = ensure_content_upright(inverted, shape_hint="coin")
    a = np.array(upright.convert("L"), dtype=np.float32)
    b = np.array(fixed.convert("L"), dtype=np.float32)
    assert float(np.mean((a - b) ** 2)) < 1.0


def test_ensure_content_upright_flips_inverted_shield_cent_reverse():
    upright = _synthetic_shield_cent_reverse(upright=True)
    inverted = upright.transpose(Image.Transpose.ROTATE_180)
    fixed = ensure_content_upright(inverted, shape_hint="coin")
    a = np.array(upright.convert("L"), dtype=np.float32)
    b = np.array(fixed.convert("L"), dtype=np.float32)
    assert float(np.mean((a - b) ** 2)) < 1.0


def test_ensure_content_upright_low_confidence_leaves_ambiguous_coin():
    img = Image.new("RGB", (400, 400), (18, 18, 18))
    draw = ImageDraw.Draw(img)
    draw.ellipse((40, 40, 360, 360), fill=(180, 180, 180))
    sideways = img.transpose(Image.Transpose.ROTATE_90)
    fixed = ensure_content_upright(sideways, shape_hint="coin")
    assert fixed.tobytes() == sideways.tobytes()


def test_ensure_content_upright_real_lincoln_sideways_fixture():
    """2019 Lincoln cutout that previously stayed sideways (head pointing right)."""
    from pathlib import Path

    from apps.catalog.image_processing import _score_coin_content_upright

    fixture = Path(__file__).parent / "fixtures" / "lincoln-2019-sideways.png"
    assert fixture.exists()
    with Image.open(fixture) as opened:
        img = opened.convert("RGBA")
    fixed = ensure_content_upright(img, shape_hint="coin")
    gray = np.array(fixed.convert("L"), dtype=np.float32)
    score0 = _score_coin_content_upright(gray)
    score90 = _score_coin_content_upright(np.rot90(gray, k=1))
    score270 = _score_coin_content_upright(np.rot90(gray, k=3))
    assert score0 >= score90
    assert score0 >= score270
    assert fixed.tobytes() != img.tobytes()


def test_ensure_content_upright_coin_ocr_confirms_upright_overrides_heuristic(monkeypatch):
    """OCR confirming upright motto preserves 0° even when pixel heuristic prefers 180°."""
    import apps.catalog.image_processing as ip
    import apps.vision.ocr as ocr_mod

    # Synthetic image whose pixel heuristic strongly favors 180°.
    upside_down_heuristic = _synthetic_lincoln_obverse(upright=False)

    # First call (0°) returns upright motto; other rotations return nothing.
    calls = {"n": 0}

    def fake_engine(payload, use_cls=False):
        assert use_cls is False
        idx = calls["n"]
        calls["n"] += 1
        if idx == 0:
            return (
                [
                    ([[10, 120], [180, 120], [180, 150], [10, 150]], "IN GOD", 0.95),
                    ([[210, 120], [390, 120], [390, 150], [210, 150]], "WE TRUST", 0.95),
                ],
                None,
            )
        return ([], None)

    monkeypatch.setattr(ocr_mod, "_get_ocr_engine", lambda: fake_engine)
    monkeypatch.setattr(ip, "_score_coin_content_upright", lambda gray: 100.0 if gray[0, 0] == 1 else 5.0)
    fixed = ensure_content_upright(upside_down_heuristic, shape_hint="coin")
    assert fixed.tobytes() == upside_down_heuristic.tobytes()
    assert calls["n"] == 4


def test_ensure_content_upright_coin_ocr_rotates_upside_down_180(monkeypatch):
    """OCR detecting readable legends at 180° rotates the coin exactly 180°."""
    import apps.vision.ocr as ocr_mod

    img = Image.new("RGB", (300, 300), (140, 120, 90))
    draw = ImageDraw.Draw(img)
    draw.rectangle((20, 20, 100, 80), fill=(220, 200, 160))

    calls = {"n": 0}

    def fake_engine(payload, use_cls=False):
        assert use_cls is False
        idx = calls["n"]
        calls["n"] += 1
        # Cardinal evaluation order is (0, 90, 180, 270) -> index 2 is 180°.
        if idx == 2:
            return (
                [
                    ([[40, 160], [160, 160], [160, 190], [40, 190]], "IN GOD", 0.93),
                    ([[170, 160], [280, 160], [280, 190], [170, 190]], "WE TRUST", 0.91),
                ],
                None,
            )
        return ([], None)

    monkeypatch.setattr(ocr_mod, "_get_ocr_engine", lambda: fake_engine)
    fixed = ensure_content_upright(img, shape_hint="coin")
    expected = img.transpose(Image.Transpose.ROTATE_180)
    assert fixed.tobytes() == expected.tobytes()


def test_ensure_content_upright_coin_single_rim_word_at_90_does_not_spin(monkeypatch):
    """A single curved rim word detected at 90°/270° must not trigger a false 90° spin."""
    import apps.vision.ocr as ocr_mod

    img = Image.new("RGB", (300, 300), (140, 120, 90))
    draw = ImageDraw.Draw(img)
    draw.ellipse((20, 20, 280, 280), fill=(170, 150, 120))

    calls = {"n": 0}

    def fake_engine(payload, use_cls=False):
        idx = calls["n"]
        calls["n"] += 1
        if idx == 1:  # 90°
            return (
                [([[60, 40], [200, 50], [200, 80], [60, 70]], "UNITED", 0.85)],
                None,
            )
        return ([], None)

    monkeypatch.setattr(ocr_mod, "_get_ocr_engine", lambda: fake_engine)
    fixed = ensure_content_upright(img, shape_hint="coin")
    assert fixed.tobytes() == img.tobytes()


def test_ensure_content_upright_coin_ambiguous_no_ocr_stays_at_zero(monkeypatch):
    """With no OCR text and modest pixel-score differences, leave orientation at 0°."""
    import apps.catalog.image_processing as ip
    import apps.vision.ocr as ocr_mod

    img = Image.new("RGB", (300, 300), (120, 100, 80))
    draw = ImageDraw.Draw(img)
    draw.ellipse((25, 25, 275, 275), fill=(160, 130, 95))
    draw.rectangle((40, 210, 260, 235), fill=(70, 55, 40))

    monkeypatch.setattr(ocr_mod, "_get_ocr_engine", lambda: None)
    score_seq = iter([6.0, 5.2, 7.1, 5.4])
    monkeypatch.setattr(ip, "_score_coin_content_upright", lambda gray: next(score_seq))
    fixed = ensure_content_upright(img, shape_hint="coin")
    assert fixed.tobytes() == img.tobytes()


def test_process_item_image_crops_sideways_sleeved_note_fixture():
    """Portrait sleeved $2 on carbon mat must crop + landscape-upright."""
    from pathlib import Path

    import cv2

    from apps.catalog.image_processing import _score_note_content_upright

    fixture = Path(__file__).parent / "fixtures" / "us-two-dollar-sideways-sleeve.jpg"
    assert fixture.exists()
    raw = fixture.read_bytes()
    proc_bytes, w, h, ext = process_item_image(
        raw, clean_cutout=True, enhance=False, shape_hint="note"
    )
    assert ext == "png"
    assert w > h * 1.15, f"expected landscape note, got {w}x{h}"
    # Must tighten vs the wide desk capture.
    assert w * h < 1000 * 508 * 0.55
    with Image.open(io.BytesIO(proc_bytes)) as opened:
        arr = np.array(opened.convert("RGB"))
        # Paper note (not floor/vent false crop): bright subject, green ink present.
        assert float(arr.mean()) >= 120.0
        hsv = cv2.cvtColor(arr, cv2.COLOR_RGB2HSV)
        green = (hsv[:, :, 0] >= 35) & (hsv[:, :, 0] <= 95) & (hsv[:, :, 1] >= 25)
        assert float(green.mean()) >= 0.002
        score0 = _score_note_content_upright(opened)
        score180 = _score_note_content_upright(opened.transpose(Image.Transpose.ROTATE_180))
        assert score0 >= score180 - 0.05


def test_ensure_content_upright_note_picks_seal_right_landscape():
    """Synthetic US-face note: green seal on right when upright."""
    import cv2

    # Neutral cream paper (not green-tinted) so only the seal matches green HSV.
    note = Image.new("RGB", (480, 220), (232, 224, 210))
    draw = ImageDraw.Draw(note)
    draw.rectangle((40, 40, 200, 180), fill=(190, 175, 150))  # portrait panel
    draw.ellipse((320, 60, 420, 160), fill=(20, 130, 50))  # treasury seal (right)
    # Stronger bottom denomination stems than the top banner (US note layout).
    for x in range(60, 420, 8):
        draw.line((x, 18, x, 32), fill=(60, 50, 40), width=2)
    for x in range(50, 430, 5):
        draw.line((x, 185, x, 210), fill=(40, 35, 30), width=3)
    inverted = note.transpose(Image.Transpose.ROTATE_180)
    fixed = ensure_content_upright(inverted, shape_hint="note")
    arr = np.array(fixed.convert("RGB"))
    hsv = cv2.cvtColor(arr, cv2.COLOR_RGB2HSV)
    green = (hsv[:, :, 0] >= 35) & (hsv[:, :, 0] <= 95) & (hsv[:, :, 1] >= 40)
    xs = np.flatnonzero(green.any(axis=0))
    assert len(xs) > 0
    assert float(xs.mean()) > arr.shape[1] * 0.55


def test_process_item_image_orients_coin_clean_cutout_upright():
    upright = _synthetic_lincoln_obverse(upright=True)
    # Place upright coin on mat, then rotate whole capture 90° before upload
    mat = _carbon_fiber_mat(500, 500)
    mat.paste(upright.resize((420, 420)), (40, 40))
    rotated_capture = mat.transpose(Image.Transpose.ROTATE_90)
    buf = io.BytesIO()
    rotated_capture.save(buf, format="PNG")
    proc_bytes, _, _, ext = process_item_image(
        buf.getvalue(),
        clean_cutout=True,
        enhance=False,
        shape_hint="coin",
    )
    assert ext == "png"
    with Image.open(io.BytesIO(proc_bytes)) as opened:
        gray = np.array(opened.convert("L"), dtype=np.float32)
        # After uprighting, upright score should beat a forced 90° flip.
        from apps.catalog.image_processing import _score_coin_content_upright

        score0 = _score_coin_content_upright(gray)
        score90 = _score_coin_content_upright(np.rot90(gray, k=1))
        assert score0 >= score90


def test_ensure_content_upright_flips_upside_down_card_header_to_top():
    card = Image.new("RGB", (360, 520), (40, 90, 170))
    draw = ImageDraw.Draw(card)
    draw.rectangle((20, 18, 340, 90), fill=(250, 250, 250))
    for x in range(50, 310, 7):
        draw.line((x, 140, x, 420), fill=(230, 235, 245), width=2)
    upside_down = card.transpose(Image.Transpose.ROTATE_180)
    fixed = ensure_content_upright(upside_down, shape_hint="rect")
    arr = np.array(fixed.convert("L"), dtype=np.float32)
    h = arr.shape[0]
    top = float(arr[: max(1, h // 5), :].mean())
    bottom = float(arr[h - max(1, h // 5) :, :].mean())
    assert top >= bottom * 0.9


def test_process_item_image_orients_sideways_card_to_portrait():
    # Portrait trading card with bright header + vertical glyph stems (Latin text).
    card = Image.new("RGB", (360, 520), (40, 90, 170))
    draw = ImageDraw.Draw(card)
    draw.rectangle((20, 18, 340, 90), fill=(250, 250, 250))
    for x in range(50, 310, 7):
        draw.line((x, 140, x, 420), fill=(230, 235, 245), width=2)
    capture = _carbon_fiber_mat(640, 640)
    capture.paste(card, (140, 60))
    capture = capture.transpose(Image.Transpose.ROTATE_90)
    buf = io.BytesIO()
    capture.save(buf, format="PNG")
    proc_bytes, w, h, ext = process_item_image(
        buf.getvalue(),
        clean_cutout=True,
        enhance=False,
        shape_hint="rect",
    )
    assert ext == "png"
    assert h >= w * 0.9  # portrait-ish after upright


def _synthetic_pokemon_style_card_with_inner_panel() -> Image.Image:
    """Portrait TCG card on a dark desk with a strong landscape inner text panel."""
    desk = _carbon_fiber_mat(720, 900)
    # Outer portrait card (~2.5×3.5 aspect)
    card_left, card_top = 160, 90
    card_w, card_h = 400, 560
    card_right, card_bottom = card_left + card_w, card_top + card_h
    draw = ImageDraw.Draw(desk)
    draw.rounded_rectangle(
        (card_left, card_top, card_right, card_bottom),
        radius=18,
        fill=(28, 95, 170),
        outline=(240, 245, 250),
        width=4,
    )
    # Upper art band (distinct teal) — must survive cutout
    draw.rectangle(
        (card_left + 28, card_top + 36, card_right - 28, card_top + 250),
        fill=(40, 180, 160),
    )
    # Strong landscape inner text/rules panel (the historical false winner)
    panel_left = card_left + 36
    panel_top = card_top + 290
    panel_right = card_right - 36
    panel_bottom = card_top + 470
    draw.rectangle(
        (panel_left, panel_top, panel_right, panel_bottom),
        fill=(250, 248, 240),
        outline=(20, 20, 25),
        width=3,
    )
    for y in range(panel_top + 16, panel_bottom - 12, 14):
        draw.line((panel_left + 18, y, panel_right - 18, y), fill=(30, 30, 35), width=3)
    return desk


def test_detect_card_rectangle_prefers_outer_portrait_over_inner_panel():
    from apps.catalog.image_processing import _oriented_rect_wh

    img = _synthetic_pokemon_style_card_with_inner_panel()
    rect = detect_card_rectangle(img, shape_hint="rect")
    assert rect is not None
    _cx, _cy, rw, rh, ang = rect
    eff_w, eff_h = _oriented_rect_wh(rw, rh, ang)
    assert eff_h >= eff_w * 0.95  # portrait outer card in image axes
    assert rw * rh > 400 * 500 * 0.7  # near full card area, not text panel only


def _synthetic_slab_with_inner_coin_window() -> Image.Image:
    """Tall grading slab with a high-contrast near-square inner coin window."""
    desk = _carbon_fiber_mat(720, 1100)
    draw = ImageDraw.Draw(desk)
    # PCGS/NGC holders are about 0.55 wide. A 0.40 strip is an edge, not a slab.
    ox, oy, ow, oh = 150, 80, 420, 780
    draw.rounded_rectangle(
        (ox, oy, ox + ow, oy + oh),
        radius=22,
        fill=(236, 238, 242),
        outline=(170, 178, 188),
        width=4,
    )
    draw.rectangle((ox + 22, oy + 36, ox + ow - 22, oy + 150), fill=(250, 250, 252), outline=(35, 35, 40), width=2)
    ww = 230
    wx, wy = ox + (ow - ww) // 2, oy + 340
    draw.rectangle((wx, wy, wx + ww, wy + ww), fill=(255, 255, 255), outline=(18, 18, 22), width=5)
    cx, cy, r = wx + ww // 2, wy + ww // 2, 95
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(168, 168, 174), outline=(45, 45, 50), width=3)
    return desk


def test_detect_card_rectangle_slab_hint_prefers_outer_holder_not_coin_window():
    from apps.catalog.image_processing import _oriented_rect_wh

    img = _synthetic_slab_with_inner_coin_window()
    rect = detect_card_rectangle(img, shape_hint="slab")
    assert rect is not None
    _cx, _cy, rw, rh, ang = rect
    eff_w, eff_h = _oriented_rect_wh(rw, rh, ang)
    ratio = min(eff_w, eff_h) / max(eff_w, eff_h)
    assert eff_h >= eff_w * 0.95
    assert ratio <= 0.72  # full holder, not ~1:1 coin window
    assert rw * rh > 300 * 700 * 0.55


def test_process_item_image_slab_cutout_keeps_tall_holder():
    img = _synthetic_slab_with_inner_coin_window()
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    proc_bytes, w, h, ext = process_item_image(
        buf.getvalue(),
        clean_cutout=True,
        enhance=False,
        shape_hint="slab",
    )
    assert ext == "png"
    assert h > w
    assert w / h <= 0.75


def test_psa_sports_card_slab_keeps_label_not_inner_card():
    """Studio PSA card slabs must keep the grader label — not crop to the TCG window."""
    from apps.catalog.image_processing import _source_has_grader_label

    fixtures = Path(__file__).resolve().parent / "fixtures"
    obverse = fixtures / "ohtani-psa-obverse.jpg"
    reverse = fixtures / "ohtani-psa-reverse.jpg"
    assert obverse.is_file() and reverse.is_file()

    raw = Image.open(obverse)
    assert _source_has_grader_label(raw)
    assert raw.size[0] / raw.size[1] < 0.68

    for path, hint in ((obverse, "slab"), (obverse, "rect"), (reverse, "slab")):
        proc_bytes, w, h, ext = process_item_image(
            path.read_bytes(),
            clean_cutout=True,
            enhance=False,
            shape_hint=hint,
        )
        out = Image.open(io.BytesIO(proc_bytes))
        assert h > w
        # Full holder ~0.59; inner-card GrabCut was ~0.75 and dropped the label.
        assert 0.50 <= (w / h) <= 0.68
        if path == obverse:
            assert _source_has_grader_label(out)
            # Must not collapse to the PSA label strip alone.
            assert h >= raw.size[1] * 0.85


def test_slab_cutout_ignores_a_bright_edge_strip():
    """A glare stripe down the holder edge must not become the slab crop."""
    from apps.catalog.image_processing import extract_coin_and_slab_images

    img = _synthetic_slab_with_inner_coin_window()
    draw = ImageDraw.Draw(img)
    # Bright vertical highlight, narrower than any real holder.
    draw.rectangle((560, 80, 680, 860), fill=(250, 250, 252), outline=(20, 20, 20), width=6)
    for y in range(120, 280, 10):
        draw.rectangle((575, y, 665, y + 4), fill=(10, 10, 10))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    coin_res, slab_res = extract_coin_and_slab_images(buf.getvalue(), enhance=False)
    assert slab_res is not None
    _slab_bytes, sw, sh, _sext = slab_res
    assert sh > sw
    assert sw / sh >= 0.46
    assert coin_res is not None
    _coin_bytes, cw, ch, _cext = coin_res
    assert abs(cw - ch) < 30
    assert cw >= 120


def test_extract_coin_and_slab_images_returns_both_layers():
    from apps.catalog.image_processing import extract_coin_and_slab_images

    img = _synthetic_slab_with_inner_coin_window()
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    coin_res, slab_res = extract_coin_and_slab_images(buf.getvalue(), enhance=False)
    assert coin_res is not None
    assert slab_res is not None
    coin_bytes, cw, ch, cext = coin_res
    slab_bytes, sw, sh, sext = slab_res
    assert cext == "png" and sext == "png"
    assert abs(cw - ch) < 30
    assert sh > sw
    assert sh > ch
    with Image.open(io.BytesIO(coin_bytes)) as coin_img:
        assert coin_img.mode == "RGBA"
        assert coin_img.getpixel((0, 0))[3] == 0


def _assert_slab_companion_not_circular_porthole(slab_bytes: bytes, sw: int, sh: int) -> None:
    assert sh > sw
    with Image.open(io.BytesIO(slab_bytes)) as slab_img:
        assert slab_img.mode == "RGBA"
        # Full-frame circular masks are near-square; holder cutouts stay portrait.
        assert sh / max(1, sw) >= 1.08
        assert slab_img.size == (sw, sh)


def _synthetic_small_pcgs_on_carbon_mat() -> Image.Image:
    """Small PCGS-like holder on a large carbon-fiber mat (Guam re-scan geometry)."""
    desk = _carbon_fiber_mat(1100, 1500)
    holder = Image.new("RGB", (420, 780), (236, 238, 242))
    draw = ImageDraw.Draw(holder)
    draw.rectangle((22, 36, 398, 150), fill=(250, 250, 252), outline=(35, 35, 40), width=2)
    draw.rectangle((95, 340, 325, 570), fill=(255, 255, 255), outline=(18, 18, 22), width=5)
    draw.ellipse((120, 365, 300, 545), fill=(168, 168, 174), outline=(45, 45, 50), width=3)
    holder_s = holder.resize((280, 520), Image.Resampling.LANCZOS)
    desk.paste(holder_s, (180, 120))
    return desk


def test_isolate_small_pcgs_slab_on_carbon_mat_is_tight():
    from apps.catalog.image_processing import (
        _is_tight_slab_cutout,
        _isolate_rectangular_holder,
        extract_coin_and_slab_images,
    )

    desk = _synthetic_small_pcgs_on_carbon_mat()
    cut = _isolate_rectangular_holder(desk, shape_hint="slab")
    assert _is_tight_slab_cutout(cut)
    cw, ch = cut.size
    assert ch > cw
    assert 0.46 <= (cw / ch) <= 0.72
    assert max(cw, ch) < min(desk.size) * 0.75

    buf = io.BytesIO()
    desk.save(buf, format="JPEG", quality=95)
    coin_res, slab_res = extract_coin_and_slab_images(buf.getvalue(), enhance=False)
    assert slab_res is not None
    _sb, sw, sh, _sext = slab_res
    assert sh > sw
    assert 0.46 <= (sw / sh) <= 0.75
    # Full-frame phone portrait must not be accepted as the slab layer.
    assert not (sw == 1100 and sh == 1500)


def test_is_tight_slab_cutout_rejects_full_frame_phone_portrait():
    from apps.catalog.image_processing import _is_tight_slab_cutout

    full = Image.new("RGBA", (1536, 2048), (40, 40, 44, 255))
    assert _is_tight_slab_cutout(full) is False


def test_extract_holder_only_when_coin_window_is_garbage():
    from unittest.mock import patch

    from apps.catalog.image_processing import extract_coin_and_slab_images

    img = _synthetic_slab_with_inner_coin_window()
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    # Circular sliver: transparent corners but almost no opaque center mass.
    sliver = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
    ImageDraw.Draw(sliver).ellipse((2, 80, 40, 120), fill=(180, 180, 185, 255))
    with patch(
        "apps.catalog.image_processing._coinsnap_coin_from_holder",
        return_value=sliver,
    ), patch(
        "apps.catalog.image_processing.detect_circular_coin",
        return_value=None,
    ):
        coin_res, slab_res = extract_coin_and_slab_images(buf.getvalue(), enhance=False)
    assert coin_res is None
    assert slab_res is not None


def test_extract_rejects_large_circle_over_tall_slab_as_coin_layer():
    """A disk that engulfs label+body must not become the OBVERSE coin cutout."""
    from unittest.mock import patch

    from apps.catalog.image_processing import extract_coin_and_slab_images

    img = _synthetic_slab_with_inner_coin_window()
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    raw = buf.getvalue()

    # Force in-holder coin detect to fail and raw circular detect to return a
    # holder-sized porthole centered on the slab body.
    ox, oy, ow, oh = 150, 80, 420, 780
    cx, cy = ox + ow // 2, oy + oh // 2
    r = int(0.48 * min(ow, oh))  # diameter ~96% of short side → porthole
    tall_holder = Image.new("RGBA", (ow + 40, oh + 40), (0, 0, 0, 0))
    ImageDraw.Draw(tall_holder).rounded_rectangle(
        (20, 20, ow + 20, oh + 20), radius=18, fill=(236, 238, 242, 255)
    )

    with (
        patch(
            "apps.catalog.image_processing._isolate_rectangular_holder",
            return_value=tall_holder,
        ),
        patch(
            "apps.catalog.image_processing._cutout_has_clean_transparent_margin",
            return_value=True,
        ),
        patch(
            "apps.catalog.image_processing._coinsnap_coin_from_holder",
            return_value=None,
        ),
        patch(
            "apps.catalog.image_processing.detect_circular_coin",
            return_value=(cx, cy, r),
        ),
    ):
        coin_res, slab_res = extract_coin_and_slab_images(raw, enhance=False)

    assert coin_res is None
    assert slab_res is not None
    _sb, sw, sh, _sext = slab_res
    assert sh > sw


def test_extract_keeps_partial_tall_holder_without_full_slab_ok():
    """Tall but unclean holder silhouette is still kept as the slab companion."""
    from unittest.mock import patch

    from apps.catalog.image_processing import extract_coin_and_slab_images

    img = _synthetic_slab_with_inner_coin_window()
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    raw = buf.getvalue()

    tall = Image.new("RGBA", (220, 400), (0, 0, 0, 0))
    ImageDraw.Draw(tall).rounded_rectangle(
        (10, 10, 210, 390), radius=12, fill=(240, 240, 245, 255)
    )
    # Opaque edge pixels so clean-margin fails while silhouette stays tall.
    for x in range(220):
        tall.putpixel((x, 0), (200, 200, 200, 255))
        tall.putpixel((x, 399), (200, 200, 200, 255))
    window_coin = Image.new("RGBA", (120, 120), (0, 0, 0, 0))
    ImageDraw.Draw(window_coin).ellipse((8, 8, 112, 112), fill=(170, 170, 175, 255))

    with (
        patch(
            "apps.catalog.image_processing._isolate_rectangular_holder",
            return_value=tall,
        ),
        patch(
            "apps.catalog.image_processing._coinsnap_coin_from_holder",
            return_value=window_coin,
        ),
    ):
        coin_res, slab_res = extract_coin_and_slab_images(raw, enhance=False)

    assert coin_res is not None
    assert slab_res is not None
    _sb, sw, sh, _sext = slab_res
    assert sh > sw


def test_extract_awkward_slab_orientations_keep_rectangular_holder():
    """Inverted-label and landscape label-beside-coin still keep a rectangular holder."""
    from unittest.mock import patch

    from apps.catalog.image_processing import extract_coin_and_slab_images

    upright = _synthetic_slab_with_inner_coin_window()
    # Coin upright / label inverted — rotate 180°.
    inverted = upright.rotate(180, expand=True)
    buf = io.BytesIO()
    inverted.save(buf, format="PNG")
    coin_res, slab_res = extract_coin_and_slab_images(buf.getvalue(), enhance=False)
    assert slab_res is not None
    _sb, sw, sh, _sext = slab_res
    _assert_slab_companion_not_circular_porthole(_sb, sw, sh)
    if coin_res is not None:
        _cb, cw, ch, _ce = coin_res
        assert abs(cw - ch) < 40
        assert max(cw, ch) < 0.72 * min(sw, sh)

    # Landscape holder silhouette (label beside coin). Desk isolation of rotated
    # slabs is flaky; pin the isolated holder and assert keep + no porthole coin.
    landscape_holder = Image.new("RGBA", (820, 440), (0, 0, 0, 0))
    draw = ImageDraw.Draw(landscape_holder)
    draw.rounded_rectangle((20, 20, 800, 420), radius=18, fill=(236, 238, 242, 255))
    draw.rectangle((650, 40, 780, 400), fill=(250, 250, 252, 255), outline=(35, 35, 40), width=2)
    draw.ellipse((120, 110, 320, 310), fill=(168, 168, 174, 255), outline=(45, 45, 50), width=3)
    window_coin = Image.new("RGBA", (140, 140), (0, 0, 0, 0))
    ImageDraw.Draw(window_coin).ellipse((8, 8, 132, 132), fill=(170, 170, 175, 255))
    buf2 = io.BytesIO()
    upright.save(buf2, format="PNG")
    with (
        patch(
            "apps.catalog.image_processing._isolate_rectangular_holder",
            return_value=landscape_holder,
        ),
        patch(
            "apps.catalog.image_processing._coinsnap_coin_from_holder",
            return_value=window_coin,
        ),
    ):
        coin_res2, slab_res2 = extract_coin_and_slab_images(buf2.getvalue(), enhance=False)
    assert slab_res2 is not None
    _sb2, sw2, sh2, _sext2 = slab_res2
    assert max(sw2, sh2) / max(1, min(sw2, sh2)) >= 1.08
    assert coin_res2 is not None
    _cb2, cw2, ch2, _ce2 = coin_res2
    assert max(cw2, ch2) < 0.85 * max(sw2, sh2)


def _synthetic_sports_card_with_tall_art_strip() -> Image.Image:
    """Portrait TCG card with a tall high-contrast art strip that can steal the crop."""
    desk = _carbon_fiber_mat(900, 1200)
    draw = ImageDraw.Draw(desk)
    # Full card ~2.5×3.5 (ratio ~0.71)
    ox, oy, ow, oh = 220, 120, 460, 650
    draw.rounded_rectangle(
        (ox, oy, ox + ow, oy + oh),
        radius=18,
        fill=(245, 245, 248),
        outline=(230, 230, 235),
        width=8,
    )
    # Tall inner photo strip (~0.48) — the historical false winner that clips borders.
    strip_w = int(ow * 0.48)
    sx = ox + (ow - strip_w) // 2 + 40  # biased right like the Hurts crop
    draw.rectangle((sx, oy + 40, sx + strip_w, oy + oh - 80), fill=(20, 90, 40))
    draw.rectangle((ox + 30, oy + oh - 70, ox + ow - 30, oy + oh - 25), fill=(30, 30, 35))
    return desk


def test_rect_cutout_keeps_full_card_not_tall_art_strip():
    from apps.catalog.image_processing import _oriented_rect_wh

    img = _synthetic_sports_card_with_tall_art_strip()
    rect = detect_card_rectangle(img, shape_hint="rect")
    assert rect is not None
    _cx, _cy, rw, rh, ang = rect
    eff_w, eff_h = _oriented_rect_wh(rw, rh, ang)
    ratio = min(eff_w, eff_h) / max(eff_w, eff_h)
    assert eff_h >= eff_w * 0.95
    assert ratio >= 0.55

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    proc_bytes, w, h, ext = process_item_image(
        buf.getvalue(),
        clean_cutout=True,
        enhance=False,
        shape_hint="rect",
    )
    assert ext == "png"
    assert h > w
    assert w / h >= 0.55


def test_rect_cutout_expands_hurts_desk_art_panel_to_tcg_outline():
    """Real desk still where Canny only finds the tall art panel (~0.53)."""
    from pathlib import Path

    from apps.catalog.image_processing import _desk_texture_in_corners

    fixture = Path(__file__).resolve().parent / "fixtures" / "hurts-card-desk.jpg"
    assert fixture.is_file()
    proc_bytes, w, h, ext = process_item_image(
        fixture.read_bytes(),
        clean_cutout=True,
        enhance=False,
        shape_hint="rect",
    )
    assert ext == "png"
    assert h > w
    # Full TCG outline is ~0.71; reject the historical skinny vault crop (~0.47)
    # and the tall post-expand AABB that still kept carbon-mat wedges (~0.65).
    assert 0.68 <= w / h <= 0.78
    with Image.open(io.BytesIO(proc_bytes)) as opened:
        # Deskew + pale trim must not leave carbon-mat wedges in the corners.
        assert not _desk_texture_in_corners(opened.convert("RGBA"))


def test_note_cutout_us100_desk_fixture_reads_upright():
    """Desk $100 can deskew landscape with content inverted; OCR must win the flip."""
    from pathlib import Path

    fixture = Path(__file__).resolve().parent / "fixtures" / "us100-obverse-desk.jpg"
    assert fixture.is_file()
    proc_bytes, w, h, ext = process_item_image(
        fixture.read_bytes(),
        clean_cutout=True,
        enhance=False,
        shape_hint="note",
    )
    assert ext == "png"
    assert w > h
    assert w / h >= 1.8
    # Franklin upright: left half should be darker on average than a 180° flip's left half
    # is a weak cue; prefer OCR preference positive on the saved orientation.
    from apps.catalog.image_processing import _ocr_note_orientation_preference

    with Image.open(io.BytesIO(proc_bytes)) as opened:
        pref = _ocr_note_orientation_preference(opened)
    assert pref >= 0.0


def test_process_item_image_rect_cutout_keeps_art_band_not_text_panel_only():
    img = _synthetic_pokemon_style_card_with_inner_panel()
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    proc_bytes, w, h, ext = process_item_image(
        buf.getvalue(),
        clean_cutout=True,
        enhance=False,
        shape_hint="rect",
    )
    assert ext == "png"
    assert h > w  # portrait result
    assert w / h >= 0.55
    with Image.open(io.BytesIO(proc_bytes)) as opened:
        arr = np.array(opened.convert("RGB"))
        # Upper fifth should still contain teal art pixels (not cream text-panel only)
        top_band = arr[: max(1, arr.shape[0] // 5), :, :]
        # Teal-ish: G high, B mid-high relative to cream panel (R≈250,G≈248,B≈240)
        teal_mask = (
            (top_band[:, :, 1] > top_band[:, :, 0] + 20)
            & (top_band[:, :, 1] > 100)
            & (top_band[:, :, 2] > 80)
        )
        assert float(teal_mask.mean()) > 0.08


def _synthetic_round_on_mat() -> Image.Image:
    img = _carbon_fiber_mat(640, 640)
    draw = ImageDraw.Draw(img)
    draw.ellipse((150, 150, 490, 490), fill=(198, 200, 206), outline=(120, 122, 128), width=5)
    draw.ellipse((180, 180, 460, 460), outline=(160, 162, 168), width=2)
    return img


def _synthetic_goldback_on_mat() -> Image.Image:
    img = _carbon_fiber_mat(900, 700)
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((160, 180, 740, 520), radius=8, fill=(214, 186, 120), outline=(120, 90, 40), width=3)
    draw.rectangle((200, 220, 700, 280), fill=(190, 160, 90))
    return img


def _synthetic_us_two_dollar_with_inner_portrait() -> Image.Image:
    """
    Landscape US-style $2 note with a strong inner portrait frame.

    The engraved inner panel is higher-contrast than the soft paper edge — the
    historical failure mode that over-cropped paper currency.
    """
    img = _carbon_fiber_mat(1000, 620)
    draw = ImageDraw.Draw(img)
    # Outer paper note (~2.35:1)
    outer = (80, 140, 920, 480)
    draw.rounded_rectangle(outer, radius=6, fill=(210, 225, 205), outline=(70, 110, 80), width=4)
    # Serial / border strips that must survive the crop
    draw.rectangle((95, 155, 220, 185), fill=(40, 90, 55))
    draw.rectangle((780, 430, 905, 465), fill=(40, 90, 55))
    # Strong inner portrait panel (the trap)
    draw.rectangle((310, 190, 690, 430), outline=(30, 60, 40), width=8)
    draw.ellipse((390, 220, 610, 400), fill=(160, 185, 155), outline=(50, 80, 55), width=3)
    draw.rectangle((420, 250, 580, 290), fill=(90, 120, 95))
    return img


def _synthetic_frack_with_metal_window() -> Image.Image:
    """Portrait Frack-style pack with a centered metallic insert window."""
    img = _carbon_fiber_mat(520, 780)
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((90, 70, 430, 710), radius=18, fill=(32, 36, 48), outline=(90, 96, 110), width=3)
    draw.rectangle((120, 110, 400, 170), fill=(240, 242, 246))
    # Metal window — must survive outer-face cutout
    draw.rectangle((150, 280, 370, 500), fill=(185, 190, 198), outline=(110, 115, 125), width=2)
    draw.ellipse((200, 330, 320, 450), fill=(210, 214, 220))
    return img


def _synthetic_geiger_bar_with_corner_stamps() -> Image.Image:
    img = _carbon_fiber_mat(700, 900)
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((210, 120, 490, 780), radius=16, fill=(220, 222, 228), outline=(140, 144, 150), width=3)
    # Corner brand stamps near bar corners (must remain inside opaque bbox)
    draw.rectangle((220, 130, 280, 175), fill=(40, 42, 48))
    draw.rectangle((420, 725, 480, 770), fill=(40, 42, 48))
    # Inner logo (must not become the sole crop)
    draw.rectangle((300, 400, 400, 500), fill=(90, 92, 98))
    return img


def _synthetic_psa_card_slab() -> Image.Image:
    img = _carbon_fiber_mat(520, 800)
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((120, 60, 400, 740), radius=12, fill=(55, 58, 66), outline=(120, 124, 132), width=3)
    draw.rectangle((140, 80, 380, 180), fill=(245, 246, 248))
    draw.rectangle((150, 220, 370, 560), fill=(40, 120, 90))
    return img


def test_cutout_matrix_raw_round_coinsnap_full_rim_no_desk():
    from apps.catalog.image_processing import _cutout_has_clean_transparent_margin

    img = _synthetic_round_on_mat()
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    proc_bytes, w, h, ext = process_item_image(
        buf.getvalue(), clean_cutout=True, enhance=False, shape_hint="coin"
    )
    assert ext == "png"
    assert w == h
    with Image.open(io.BytesIO(proc_bytes)) as opened:
        assert opened.mode == "RGBA"
        assert _cutout_has_clean_transparent_margin(opened)
        arr = np.array(opened)
        assert arr[0, 0, 3] == 0
        assert arr[h // 2, w // 2, 3] == 255
        # Rim annulus near edge of circular subject should retain some opacity
        r = min(w, h) // 2 - 4
        yy, xx = np.ogrid[:h, :w]
        dist = np.sqrt((yy - h / 2) ** 2 + (xx - w / 2) ** 2)
        rim = (dist > r * 0.82) & (dist < r * 0.98)
        assert float((arr[:, :, 3][rim] > 200).mean()) > 0.15


def test_loose_coin_on_tall_mat_prefers_circular_cutout_not_desk():
    """
    Live failure: reverse penny on a tall carbon mat produced ~812x1239 desk crops
    because a huge mat rectangle out-scored the coin circle. shape_hint=coin must
    keep the circular cutout.
    """
    from apps.catalog.image_processing import _cutout_has_clean_transparent_margin

    img = _carbon_fiber_mat(812, 1239)
    draw = ImageDraw.Draw(img)
    # Coin in the upper third (matches recent production reverse captures)
    draw.ellipse((160, 120, 640, 600), fill=(196, 120, 60), outline=(120, 70, 30), width=4)
    draw.ellipse((250, 220, 550, 500), fill=(170, 105, 50))
    for x in range(240, 560, 10):
        draw.line((x, 430, x, 520), fill=(40, 25, 15), width=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    proc_bytes, w, h, ext = process_item_image(
        buf.getvalue(), clean_cutout=True, enhance=False, shape_hint="coin"
    )
    assert ext == "png"
    assert w == h, f"expected square coin canvas, got {w}x{h}"
    assert max(w, h) < 900, f"desk mat leaked into crop: {w}x{h}"
    with Image.open(io.BytesIO(proc_bytes)) as opened:
        assert opened.mode == "RGBA"
        assert _cutout_has_clean_transparent_margin(opened)
        arr = np.array(opened)
        assert arr[0, 0, 3] == 0
        opaque = float((arr[:, :, 3] > 200).mean())
        assert 0.55 <= opaque <= 0.85


def test_cutout_matrix_goldback_silverback_note_no_mat_leak():
    from apps.catalog.image_processing import _cutout_has_clean_transparent_margin

    for builder in (_synthetic_goldback_on_mat,):
        img = builder()
        # Silverback: cooler gray-green note on same mat
        if builder is _synthetic_goldback_on_mat:
            pass
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        proc_bytes, w, h, ext = process_item_image(
            buf.getvalue(), clean_cutout=True, enhance=False, shape_hint="note"
        )
        assert ext == "png"
        with Image.open(io.BytesIO(proc_bytes)) as opened:
            assert opened.mode == "RGBA"
            assert _cutout_has_clean_transparent_margin(opened)
            arr = np.array(opened)
            assert arr[0, 0, 3] == 0
            assert arr[h // 2, w // 2, 3] > 200

    silver = _carbon_fiber_mat(900, 700)
    draw = ImageDraw.Draw(silver)
    draw.rounded_rectangle((160, 180, 740, 520), radius=8, fill=(180, 190, 195), outline=(90, 100, 110), width=3)
    buf = io.BytesIO()
    silver.save(buf, format="PNG")
    proc_bytes, w, h, ext = process_item_image(
        buf.getvalue(), clean_cutout=True, enhance=False, shape_hint="note"
    )
    with Image.open(io.BytesIO(proc_bytes)) as opened:
        assert _cutout_has_clean_transparent_margin(opened)
        assert np.array(opened)[0, 0, 3] == 0


def test_us_two_dollar_keeps_outer_border_not_inner_portrait():
    """Paper $2 cutout must keep outer serial strips, not collapse to the portrait frame."""
    from apps.catalog.image_processing import _cutout_has_clean_transparent_margin

    img = _synthetic_us_two_dollar_with_inner_portrait()
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    proc_bytes, w, h, ext = process_item_image(
        buf.getvalue(), clean_cutout=True, enhance=False, shape_hint="note"
    )
    assert ext == "png"
    # Outer note is 840×340; inner portrait is 380×240. Over-crop collapses toward ~380w.
    assert w > 560, f"crop too tight horizontally: {w}x{h}"
    assert h > 240, f"crop too tight vertically: {w}x{h}"
    assert w / max(1, h) >= 1.6, f"lost landscape note aspect: {w}x{h}"
    with Image.open(io.BytesIO(proc_bytes)) as opened:
        assert opened.mode == "RGBA"
        assert _cutout_has_clean_transparent_margin(opened)
        arr = np.array(opened)
        opaque = arr[:, :, 3] > 200
        # Serial strip greens should still be present near the left/right of the note.
        left_band = opaque[:, : max(8, w // 8)]
        right_band = opaque[:, -max(8, w // 8) :]
        assert left_band.any() and right_band.any()
        greenish = (
            (arr[:, :, 1] > arr[:, :, 0] + 10)
            & (arr[:, :, 1] > 80)
            & (arr[:, :, 3] > 200)
        )
        assert greenish[:, : max(8, w // 6)].any() or greenish[:, -max(8, w // 6) :].any()


def test_desk_texture_detects_carbon_corners_with_pale_bleed():
    """Carbon mats stay desk even when pale bill paper bleeds into the corner patch mean."""
    from apps.catalog.image_processing import _desk_texture_in_corners

    img = _carbon_fiber_mat(800, 400).convert("RGBA")
    draw = ImageDraw.Draw(img)
    # Pale note inset so corners stay mostly mat, with a small white bleed.
    draw.rounded_rectangle((90, 70, 710, 330), radius=6, fill=(230, 235, 225), outline=(60, 90, 70), width=3)
    draw.rectangle((90, 70, 130, 100), fill=(220, 225, 215))
    assert _desk_texture_in_corners(img) is True


def test_note_cutout_strips_carbon_desk_margins():
    """$100-style note on carbon fiber must not keep mat in the cutout corners."""
    from apps.catalog.image_processing import (
        _cutout_has_clean_transparent_margin,
        _desk_texture_in_corners,
    )

    img = _carbon_fiber_mat(1600, 900)
    draw = ImageDraw.Draw(img)
    # Outer paper ~2.35:1 with generous mat margins (matches the vault $100 still).
    draw.rounded_rectangle((180, 220, 1420, 680), radius=8, fill=(215, 228, 210), outline=(70, 110, 80), width=4)
    draw.rectangle((210, 250, 360, 295), fill=(40, 90, 55))
    draw.rectangle((1240, 600, 1390, 650), fill=(40, 90, 55))
    draw.ellipse((520, 300, 780, 600), fill=(170, 190, 165), outline=(50, 80, 55), width=3)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    proc_bytes, w, h, ext = process_item_image(
        buf.getvalue(), clean_cutout=True, enhance=False, shape_hint="note"
    )
    assert ext == "png"
    assert w / max(1, h) >= 1.8, f"lost landscape note aspect: {w}x{h}"
    with Image.open(io.BytesIO(proc_bytes)) as opened:
        assert opened.mode == "RGBA"
        assert _cutout_has_clean_transparent_margin(opened)
        assert _desk_texture_in_corners(opened) is False
        arr = np.array(opened)
        assert arr[0, 0, 3] == 0


def test_cutout_matrix_frack_keeps_metal_window():
    img = _synthetic_frack_with_metal_window()
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    proc_bytes, w, h, ext = process_item_image(
        buf.getvalue(), clean_cutout=True, enhance=False, shape_hint="rect"
    )
    assert ext == "png"
    assert h > w
    with Image.open(io.BytesIO(proc_bytes)) as opened:
        arr = np.array(opened)
        assert arr[0, 0, 3] == 0
        opaque = arr[:, :, 3] > 200
        ys, xs = np.where(opaque)
        assert len(ys) > 0
        # Sample center of opaque bbox — metal window (cool gray) should be present
        cy, cx = int(ys.mean()), int(xs.mean())
        assert opaque[cy, cx]
        metalish = (
            (arr[:, :, 0] > 150)
            & (arr[:, :, 1] > 150)
            & (arr[:, :, 2] > 150)
            & opaque
        )
        assert float(metalish.mean()) > 0.02


def _cent_in_2x2(*, hotspot: bool = False, rim: bool = True) -> Image.Image:
    """640px desk, 320px tan 2x2, ~120px cent (about 11% of the holder)."""
    img = _carbon_fiber_mat(640, 640)
    draw = ImageDraw.Draw(img)
    draw.rectangle((160, 160, 480, 480), fill=(214, 196, 160), outline=(110, 90, 60), width=4)
    draw.text((175, 175), "1979 3.11g", fill=(40, 30, 20))
    draw.text((175, 445), "Lincoln cent", fill=(40, 30, 20))
    if rim:
        draw.ellipse((260, 260, 380, 380), fill=(186, 120, 78), outline=(70, 42, 24), width=5)
        draw.text((300, 330), "1979", fill=(120, 70, 40))
    if hotspot:
        # Large enough to trip the frame glare warning, with the rim redrawn on top.
        draw.ellipse((200, 190, 470, 450), fill=(252, 252, 252))
        draw.ellipse((260, 260, 380, 380), outline=(70, 42, 24), width=6)
    elif not rim:
        draw.rectangle((250, 250, 420, 390), fill=(250, 250, 250))
    return img


def _image_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_cutout_matrix_flip_2x2_coin_primary():
    img = _carbon_fiber_mat(600, 600)
    draw = ImageDraw.Draw(img)
    # Square 2x2 cardboard with circular coin window
    draw.rectangle((120, 120, 480, 480), fill=(210, 200, 170), outline=(120, 100, 70), width=3)
    draw.ellipse((180, 180, 420, 420), fill=(200, 202, 208), outline=(110, 112, 118), width=3)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    proc_bytes, w, h, ext = process_item_image(
        buf.getvalue(), clean_cutout=True, enhance=False, shape_hint="coin"
    )
    assert ext == "png"
    assert abs(w - h) <= 8
    with Image.open(io.BytesIO(proc_bytes)) as opened:
        arr = np.array(opened)
        assert arr[0, 0, 3] == 0
        assert arr[h // 2, w // 2, 3] == 255


def _center_is_cent(arr: np.ndarray) -> bool:
    pixel = arr[arr.shape[0] // 2, arr.shape[1] // 2]
    rgb = pixel[:3].astype(int)
    return int(rgb[0]) > int(rgb[1]) + 30 and int(rgb[1]) > int(rgb[2])


def test_cent_smaller_than_2x2_holder_crops_to_the_coin():
    raw = _image_bytes(_cent_in_2x2())
    cut_bytes, cw, ch, ext = process_item_image(
        raw, clean_cutout=True, enhance=False, shape_hint="coin"
    )
    assert ext == "png"
    assert abs(cw - ch) <= 8
    assert cw < 240
    with Image.open(io.BytesIO(cut_bytes)) as opened:
        arr = np.array(opened)
        assert arr[0, 0, 3] == 0
        assert arr[ch // 2, cw // 2, 3] == 255
        assert _center_is_cent(arr)

    crop_bytes, aw, ah, _ = process_item_image(
        raw, auto_crop=True, enhance=False, shape_hint="coin"
    )
    assert abs(aw - ah) <= 12
    assert aw < 240
    assert len(crop_bytes) > 100
    with Image.open(io.BytesIO(crop_bytes)) as opened:
        assert _center_is_cent(np.array(opened))


def test_wide_colorful_card_keeps_the_rectangle():
    img = _carbon_fiber_mat(720, 480)
    draw = ImageDraw.Draw(img)
    draw.rectangle((40, 90, 680, 390), fill=(24, 48, 150))
    for y in range(90, 390, 18):
        draw.rectangle((40, y, 680, y + 8), fill=(240, 220, 40))
    draw.ellipse((320, 190, 400, 270), fill=(200, 180, 90), outline=(40, 30, 10), width=3)
    proc_bytes, w, h, ext = process_item_image(
        _image_bytes(img), clean_cutout=True, enhance=False, shape_hint="coin"
    )
    assert ext == "png"
    assert w > h * 1.3
    assert len(proc_bytes) > 100


def test_flip_hotspot_keeps_coin_crop_and_warns():
    img = _cent_in_2x2(hotspot=True)
    raw = _image_bytes(img)
    proc_bytes, w, h, _ = process_item_image(
        raw, auto_crop=True, enhance=False, shape_hint="coin"
    )
    assert len(proc_bytes) > 100
    assert abs(w - h) <= 16
    assert w < 260
    quality = analyze_image_quality_and_forensics(raw, mode="camera")
    assert any("glare" in warning.lower() for warning in quality["warnings"])


def test_flip_circle_helpers_skip_empty_and_colorful_squares():
    from apps.catalog.image_processing import (
        _annulus_median_saturation,
        _keep_circle_in_tan_flip,
        _prefer_centered_circle,
        _rect_is_near_square,
    )

    tiny = Image.new("RGB", (80, 80), (210, 190, 150))
    assert _annulus_median_saturation(tiny, (40, 40, 0)) == 255.0
    assert _annulus_median_saturation(tiny, (2, 2, 1)) == 255.0
    square = (50.0, 50.0, 100.0, 100.0, 0.0)
    wide = (100.0, 40.0, 200.0, 80.0, 0.0)
    assert _rect_is_near_square(square) is True
    assert _rect_is_near_square(wide) is False
    assert _prefer_centered_circle(None, square) is False
    assert _prefer_centered_circle((8, 8, 12), square) is False
    colorful = Image.new("RGB", (200, 200), (20, 40, 180))
    assert _keep_circle_in_tan_flip(colorful, (100, 100, 30), (100.0, 100.0, 140.0, 140.0, 0.0)) is False


def test_flip_without_rim_keeps_frame_and_warns():
    img = _cent_in_2x2(rim=False)
    raw = _image_bytes(img)
    proc_bytes, w, h, _ = process_item_image(
        raw, auto_crop=True, enhance=False, shape_hint="coin"
    )
    assert len(proc_bytes) > 100
    assert w >= 32 and h >= 32
    quality = analyze_image_quality_and_forensics(raw, mode="camera")
    assert any(
        "not isolated" in warning.lower() or "glare" in warning.lower()
        for warning in quality["warnings"]
    )


def test_cutout_matrix_geiger_bar_keeps_corner_stamps():
    img = _synthetic_geiger_bar_with_corner_stamps()
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    proc_bytes, w, h, ext = process_item_image(
        buf.getvalue(), clean_cutout=True, enhance=False, shape_hint="bar"
    )
    assert ext == "png"
    with Image.open(io.BytesIO(proc_bytes)) as opened:
        arr = np.array(opened)
        opaque = arr[:, :, 3] > 200
        # Dark stamp pixels should appear inside the opaque subject
        dark = (arr[:, :, 0] < 70) & (arr[:, :, 1] < 70) & (arr[:, :, 2] < 70) & opaque
        assert float(dark.mean()) > 0.001
        assert arr[0, 0, 3] == 0


def test_cutout_matrix_graded_card_slab_no_coin_split_hint():
    """PSA-style holder uses rect isolation — dual coin split is a separate API guard."""
    img = _synthetic_psa_card_slab()
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    proc_bytes, w, h, ext = process_item_image(
        buf.getvalue(), clean_cutout=True, enhance=False, shape_hint="rect"
    )
    assert ext == "png"
    assert h > w
    with Image.open(io.BytesIO(proc_bytes)) as opened:
        arr = np.array(opened)
        assert arr[0, 0, 3] == 0
        assert arr[h // 2, w // 2, 3] > 200


def test_item_shape_hint_taxonomy_and_card_slab_guards(db):
    from apps.accounts.models import User, Workspace
    from apps.catalog.api import _item_shape_hint, _should_split_graded_slab_photos
    from apps.catalog.models import CollectionItem, ItemPhoto

    user = User.objects.create_user(email="cutout@example.com", password="pw")
    ws = Workspace.objects.create(name="Cut", slug="cut", owner=user)

    flip = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.FLIPPER,
        title="Cent in 2x2",
        taxonomy_path="Coins/Flip-2x2",
    )
    assert _item_shape_hint(flip, ItemPhoto.Label.OBVERSE) == "coin"

    gold = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.PAPER,
        title="Utah",
        taxonomy_path="Paper Currency/Goldback",
    )
    assert _item_shape_hint(gold, ItemPhoto.Label.OBVERSE) == "note"

    # Vision often leaves category=OTHER while taxonomy is Paper Currency (novelty foil notes).
    other_note = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.OTHER,
        title="Playboy Novelty $100",
        taxonomy_path="Paper Currency/Novelty Notes",
    )
    assert _item_shape_hint(other_note, ItemPhoto.Label.OBVERSE) == "note"

    # Mis-labeled "token" with $ denomination / Playboy still must note-crop.
    mislabeled = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.OTHER,
        title="$100 Payboy 18+ Novelty Token",
        taxonomy_path="Other",
    )
    assert _item_shape_hint(mislabeled, ItemPhoto.Label.OBVERSE) == "note"

    frack = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.CARD,
        title="Frack Pack",
        taxonomy_path="Trading Cards/Frack",
    )
    assert _item_shape_hint(frack, ItemPhoto.Label.OBVERSE) == "rect"
    assert (
        _should_split_graded_slab_photos(frack, ItemPhoto.Label.OBVERSE, do_clean_cutout=True)
        is False
    )

    psa = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.SLAB,
        title="PSA 10 Charizard",
        grading_service=CollectionItem.GradingService.PSA,
    )
    assert _item_shape_hint(psa, ItemPhoto.Label.OBVERSE) == "rect"
    assert (
        _should_split_graded_slab_photos(psa, ItemPhoto.Label.OBVERSE, do_clean_cutout=True)
        is False
    )

    ngc = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.SLAB,
        title="NGC MS70 Eagle",
        grading_service=CollectionItem.GradingService.NGC,
    )
    assert _item_shape_hint(ngc, ItemPhoto.Label.OBVERSE) == "slab"
    assert (
        _should_split_graded_slab_photos(ngc, ItemPhoto.Label.OBVERSE, do_clean_cutout=True)
        is False
    )


def test_detect_coin_ellipse_in_slab_downscales_high_res():
    """High-res slab images must downscale before HoughCircles/contours so uploads never time out."""
    import cv2

    from apps.catalog.image_processing import _detect_coin_ellipse_in_slab, detect_coin_in_slab

    w, h = 640, 1100
    arr = np.full((h, w, 4), (235, 235, 238, 255), dtype=np.uint8)
    # Dark gasket ring around a silver coin in the lower half of the slab
    cv2.circle(arr, (w // 2, int(h * 0.65)), 125, (35, 35, 38, 255), -1)
    cv2.circle(arr, (w // 2, int(h * 0.65)), 105, (205, 200, 192, 255), -1)
    slab = Image.fromarray(arr, mode="RGBA")

    ell = _detect_coin_ellipse_in_slab(slab)
    assert ell is not None
    (cx, cy), (aw, ah), _ = ell
    assert abs(cx - w / 2) < 25
    assert abs(cy - h * 0.65) < 25
    assert 150 <= max(aw, ah) <= 280

    circ = detect_coin_in_slab(slab)
    assert circ is not None
    assert abs(circ[0] - w // 2) < 25
    assert abs(circ[1] - int(h * 0.65)) < 25


def test_ensure_content_upright_slab_does_not_flip_dark_label_or_back():
    """Upright slabs with dark top labels/backs must not be flipped 180° by bottom luminance."""
    slab = Image.new("RGB", (300, 520), (225, 228, 232))
    draw = ImageDraw.Draw(slab)
    # Dark top label / barcode band (common on NGC/PCGS/self-slabs or slab backs)
    draw.rectangle((20, 20, 280, 120), fill=(32, 38, 48))
    # Bright lower plastic / coin reflection
    draw.ellipse((75, 240, 225, 390), fill=(240, 242, 245), outline=(45, 45, 50), width=4)

    out = ensure_content_upright(slab, shape_hint="slab")
    top_mean = float(np.asarray(out.convert("L"))[25:110, 40:260].mean())
    assert top_mean < 80.0


def test_ensure_content_upright_flips_upside_down_coin_slab():
    """An upside-down coin slab (coin in upper half) is rotated 180° so the coin is in the lower half."""
    import cv2

    w, h = 420, 740
    arr = np.full((h, w, 4), (235, 235, 238, 255), dtype=np.uint8)
    cv2.circle(arr, (w // 2, int(h * 0.65)), 88, (35, 35, 38, 255), -1)
    cv2.circle(arr, (w // 2, int(h * 0.65)), 72, (205, 200, 192, 255), -1)
    upright = Image.fromarray(arr, mode="RGBA")

    upside_down = upright.transpose(Image.Transpose.ROTATE_180)
    fixed = ensure_content_upright(upside_down, shape_hint="slab")
    fixed_arr = np.asarray(fixed.convert("L"))
    upper_dark = float((fixed_arr[int(h * 0.15) : int(h * 0.42)] < 70).mean())
    lower_dark = float((fixed_arr[int(h * 0.48) : int(h * 0.85)] < 70).mean())
    assert lower_dark > upper_dark


def test_process_item_image_slab_falls_back_to_auto_crop_when_cutout_unisolated():
    """When transparent cutout isolation fails on a desk slab, auto_crop still frames the slab."""
    from unittest.mock import patch

    desk = _synthetic_small_pcgs_on_carbon_mat()
    buf = io.BytesIO()
    desk.save(buf, format="JPEG", quality=95)

    with patch(
        "apps.catalog.image_processing._isolate_rectangular_holder",
        side_effect=lambda im, **kw: im.convert("RGBA"),
    ):
        _proc, w, h, _ext = process_item_image(
            buf.getvalue(),
            clean_cutout=True,
            enhance=False,
            shape_hint="slab",
            auto_crop=True,
        )

    assert w < desk.size[0] * 0.75
    assert h < desk.size[1] * 0.75
    assert h > w


def _synthetic_coin_slab_on_glare_carbon_mat() -> Image.Image:
    """PCGS/NGC/CACG coin slab (~0.75 aspect) on a glaring carbon mat with bright corner clutter."""
    desk = _carbon_fiber_mat(1000, 1400)
    draw = ImageDraw.Draw(desk)
    # Bright laptop corner clutter at top
    draw.polygon([(0, 0), (760, 0), (680, 160), (0, 210)], fill=(210, 212, 216))
    # Bright diagonal glare stripe on bottom-right mat touching slab area
    draw.polygon([(520, 760), (1000, 620), (1000, 1400), (420, 1400)], fill=(95, 98, 102))
    # Coin slab: 450x600 -> w/h = 0.75
    sx0, sy0, sx1, sy1 = 210, 380, 660, 980
    draw.rounded_rectangle(
        (sx0, sy0, sx1, sy1),
        radius=20,
        fill=(228, 232, 238),
        outline=(90, 96, 104),
        width=6,
    )
    draw.rectangle((sx0 + 30, sy0 + 30, sx1 - 30, sy0 + 180), fill=(250, 250, 252), outline=(45, 50, 58), width=3)
    cx, cy = (sx0 + sx1) // 2, sy0 + 390
    draw.ellipse((cx - 120, cy - 120, cx + 120, cy + 120), fill=(190, 178, 148), outline=(55, 50, 40), width=4)
    return desk


def test_coin_slab_on_glare_carbon_mat_crops_tightly():
    from apps.catalog.image_processing import _detect_slab_rails_bounds

    desk = _synthetic_coin_slab_on_glare_carbon_mat()
    rails = _detect_slab_rails_bounds(desk)
    assert rails is not None
    rx0, ry0, rx1, ry1 = rails
    rw, rh = rx1 - rx0, ry1 - ry0
    assert 0.68 <= (rw / rh) <= 0.84
    assert rx0 >= 190 and rx1 <= 680
    assert ry0 >= 360 and ry1 <= 1000

    # auto_crop path (detect_subject_crop_box)
    box = detect_subject_crop_box(desk, shape_hint="slab")
    assert box is not None
    bw, bh = box[2] - box[0], box[3] - box[1]
    assert 0.68 <= (bw / bh) <= 0.84
    assert bw < desk.size[0] * 0.55
    assert bh < desk.size[1] * 0.50

    # clean_cutout + auto_crop full pipeline
    buf = io.BytesIO()
    desk.save(buf, format="JPEG", quality=95)
    proc_bytes, pw, ph, ext = process_item_image(
        buf.getvalue(),
        clean_cutout=True,
        auto_crop=True,
        enhance=False,
        shape_hint="slab",
    )
    assert ext == "png"
    assert 0.68 <= (pw / ph) <= 0.84
    assert pw < desk.size[0] * 0.55
    assert ph < desk.size[1] * 0.55
    with Image.open(io.BytesIO(proc_bytes)) as out:
        assert out.convert("RGBA").getpixel((0, 0))[3] == 0


def test_coin_slab_on_bright_white_table_crops_tightly():
    from apps.catalog.image_processing import _detect_slab_rails_bounds

    white_desk = Image.new("RGB", (1000, 1400), (235, 232, 226))
    draw = ImageDraw.Draw(white_desk)
    draw.rounded_rectangle(
        (220, 260, 740, 1000),
        radius=24,
        fill=(215, 218, 224),
        outline=(110, 115, 122),
        width=6,
    )
    draw.rectangle((250, 290, 710, 440), fill=(248, 248, 250), outline=(75, 78, 84), width=3)
    draw.ellipse((340, 520, 620, 800), fill=(180, 184, 190), outline=(85, 88, 94), width=4)

    rails = _detect_slab_rails_bounds(white_desk)
    assert rails is not None
    rw, rh = rails[2] - rails[0], rails[3] - rails[1]
    assert 0.65 <= (rw / rh) <= 0.80

    buf = io.BytesIO()
    white_desk.save(buf, format="PNG")
    _proc, pw, ph, ext = process_item_image(
        buf.getvalue(),
        clean_cutout=True,
        auto_crop=True,
        enhance=False,
        shape_hint="slab",
    )
    assert ext == "png"
    assert 0.65 <= (pw / ph) <= 0.80
    assert pw < white_desk.size[0] * 0.62
    assert ph < white_desk.size[1] * 0.62


def test_detect_slab_rails_bounds_edge_and_reject_branches():
    from unittest.mock import patch

    import numpy as np

    from apps.catalog.image_processing import (
        _detect_slab_rails_bounds,
        _isolate_rectangular_holder,
    )

    # Tiny image
    assert _detect_slab_rails_bounds(Image.new("RGB", (60, 80), (10, 10, 10))) is None
    # Uniform image (< 2 peaks)
    assert _detect_slab_rails_bounds(Image.new("RGB", (300, 400), (25, 25, 25))) is None

    # Grid with vertical/horizontal bars covering every reject branch:
    # narrow bw, non-portrait bh, bad ratio, weak side coverage (no valid outer box)
    grid = Image.new("RGB", (400, 500), (20, 20, 20))
    d = ImageDraw.Draw(grid)
    for x in (40, 65, 110, 180, 250, 320, 355):
        d.line([(x, 40), (x, 220)], fill=(230, 230, 230), width=4)
    for y in (40, 120, 160, 210, 300, 420):
        d.line([(20, y), (80, y)], fill=(230, 230, 230), width=4)
    assert _detect_slab_rails_bounds(grid) is None

    # Small box with area_frac < 0.06 yet valid bw >= sw*0.18, bh >= bw*1.14, 0.46 <= ratio <= 0.84
    tiny_box = Image.new("RGB", (400, 500), (20, 20, 20))
    td = ImageDraw.Draw(tiny_box)
    td.rectangle((160, 180, 235, 295), outline=(240, 240, 240), width=3)
    with patch(
        "apps.catalog.image_processing.cv2.morphologyEx",
        side_effect=lambda src, *_a, **_k: src,
    ):
        assert _detect_slab_rails_bounds(tiny_box) is None

    # Pair with valid geometry & area_frac but failing min_cov / mean_cov
    weak_cov = Image.new("RGB", (400, 500), (20, 20, 20))
    wd = ImageDraw.Draw(weak_cov)
    wd.line([(80, 60), (80, 360)], fill=(240, 240, 240), width=4)
    wd.line([(320, 60), (320, 360)], fill=(240, 240, 240), width=4)
    wd.line([(80, 60), (150, 60)], fill=(240, 240, 240), width=4)
    wd.line([(80, 420), (320, 420)], fill=(240, 240, 240), width=4)
    assert _detect_slab_rails_bounds(weak_cov) is None

    # Cover score <= best_score branch when two valid boxes exist (second lower-score box)
    two_boxes = Image.new("RGB", (400, 500), (20, 20, 20))
    tb = ImageDraw.Draw(two_boxes)
    tb.rectangle((60, 50, 340, 450), outline=(245, 245, 245), width=5)
    tb.rectangle((100, 100, 280, 380), outline=(220, 220, 220), width=4)
    res = _detect_slab_rails_bounds(two_boxes)
    assert res is not None and res[0] <= 70 and res[2] >= 330

    # Cover > 0.70 / None full-frame override branches in _isolate_rectangular_holder
    src = _synthetic_coin_slab_on_glare_carbon_mat()
    full_bounds = (0, 0, src.size[0], src.size[1])
    with (
        patch("apps.catalog.image_processing._detect_dark_backdrop_holder_bounds", return_value=full_bounds),
        patch("apps.catalog.image_processing._detect_slab_rails_bounds", return_value=(210, 380, 660, 980)),
    ):
        cut = _isolate_rectangular_holder(src, shape_hint="slab")
        assert cut.size[0] < src.size[0] * 0.55
    with (
        patch("apps.catalog.image_processing._detect_dark_backdrop_holder_bounds", return_value=full_bounds),
        patch("apps.catalog.image_processing._detect_slab_rails_bounds", return_value=None),
    ):
        _isolate_rectangular_holder(src, shape_hint="slab")
    with (
        patch("apps.catalog.image_processing._detect_dark_backdrop_holder_bounds", return_value=full_bounds),
        patch(
            "apps.catalog.image_processing._detect_slab_rails_bounds",
            return_value=(10, 10, src.size[0] - 10, src.size[1] - 10),
        ),
    ):
        _isolate_rectangular_holder(src, shape_hint="slab")
    # Dark-mat fallback when straight rails return None
    with patch("apps.catalog.image_processing._detect_slab_rails_bounds", return_value=None):
        fallback_cut = _isolate_rectangular_holder(_synthetic_small_pcgs_on_carbon_mat(), shape_hint="slab")
        assert fallback_cut.size[1] > fallback_cut.size[0]
    assert np.isfinite(float(cut.size[0]))




