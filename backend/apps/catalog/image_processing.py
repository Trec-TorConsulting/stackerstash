from __future__ import annotations

import io
import logging
import math
import re
from collections import deque
from typing import Any

import cv2
import numpy as np
from PIL import ExifTags, Image, ImageEnhance, ImageFilter, ImageOps, ImageStat

from .image_io import (
    ALLOWED_IMAGE_FORMATS,
    configure_image_decoders,
    safe_open_image,
    strip_image_metadata,
)

configure_image_decoders()

logger = logging.getLogger(__name__)

MAX_IMAGE_DIMENSION = 2048
CROP_PADDING_RATIO = 0.015
# Paper notes need more margin than coins/slabs — US bills have high-contrast
# inner portrait/treasury frames that otherwise eat the outer border/serials.
# Slightly generous so holographic novelty notes keep serials / $ corners after
# Canny locks onto the inner ink frame; still tight enough to avoid desk mats.
NOTE_CROP_PADDING_RATIO = 0.07


def _color_distance_sq(c1: tuple[int, int, int], c2: tuple[int, int, int]) -> int:
    dr = c1[0] - c2[0]
    dg = c1[1] - c2[1]
    db = c1[2] - c2[2]
    return dr * dr + dg * dg + db * db


def _has_existing_transparency(img: Image.Image) -> bool:
    """Return True if the image already has a meaningful transparent border."""
    if img.mode not in ("RGBA", "LA"):
        return False
    rgba = img.convert("RGBA")
    w, h = rgba.size
    if w < 2 or h < 2:
        return False
    corners = [
        rgba.getpixel((0, 0))[3],
        rgba.getpixel((w - 1, 0))[3],
        rgba.getpixel((0, h - 1))[3],
        rgba.getpixel((w - 1, h - 1))[3],
    ]
    return sum(1 for a in corners if a < 20) >= 3


def _estimate_background_color(rgb_img: Image.Image) -> tuple[tuple[int, int, int], int]:
    """Sample border pixels to estimate the dominant background color and adaptive threshold."""
    w, h = rgb_img.size
    px = rgb_img.load()
    samples: list[tuple[int, int, int]] = []

    step_x = max(1, w // 32)
    step_y = max(1, h // 32)
    for x in range(0, w, step_x):
        samples.append(px[x, 0])
        samples.append(px[x, h - 1])
    for y in range(0, h, step_y):
        samples.append(px[0, y])
        samples.append(px[w - 1, y])

    if not samples:
        return (255, 255, 255), 36 * 36

    # Use median per channel for robustness against small foreground edge touches
    rs = sorted(c[0] for c in samples)
    gs = sorted(c[1] for c in samples)
    bs = sorted(c[2] for c in samples)
    mid = len(samples) // 2
    bg = (rs[mid], gs[mid], bs[mid])

    # Estimate border spread to adapt tolerance for slightly textured surfaces
    dists = sorted(_color_distance_sq(c, bg) for c in samples)
    p75_dist = dists[int(len(dists) * 0.75)]
    # Clamp squared distance threshold between 28^2 (784) and 68^2 (4624)
    threshold_sq = max(28 * 28, min(68 * 68, int(p75_dist * 2.2) + 32 * 32))
    return bg, threshold_sq


def _remove_background_floodfill(img: Image.Image) -> Image.Image:
    """Remove connected exterior background using edge-seeded flood fill on a downsampled mask."""
    rgba = img.convert("RGBA")
    orig_w, orig_h = rgba.size
    if orig_w < 8 or orig_h < 8:
        return rgba

    # Work on a bounded working copy for fast flood-fill, then upscale mask smoothly
    work_max = 480
    scale = min(1.0, work_max / max(orig_w, orig_h))
    work_w = max(8, int(round(orig_w * scale)))
    work_h = max(8, int(round(orig_h * scale)))

    work_rgb = rgba.convert("RGB").resize((work_w, work_h), Image.Resampling.BILINEAR)
    bg_color, threshold_sq = _estimate_background_color(work_rgb)
    wpx = work_rgb.load()

    visited = bytearray(work_w * work_h)
    is_bg = bytearray(work_w * work_h)
    queue: deque[tuple[int, int]] = deque()

    def try_seed(x: int, y: int) -> None:
        idx = y * work_w + x
        if visited[idx]:
            return
        visited[idx] = 1
        if _color_distance_sq(wpx[x, y], bg_color) <= threshold_sq:
            is_bg[idx] = 1
            queue.append((x, y))

    for x in range(work_w):
        try_seed(x, 0)
        try_seed(x, work_h - 1)
    for y in range(work_h):
        try_seed(0, y)
        try_seed(work_w - 1, y)

    while queue:
        cx, cy = queue.popleft()
        cur_rgb = wpx[cx, cy]
        for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
            if 0 <= nx < work_w and 0 <= ny < work_h:
                nidx = ny * work_w + nx
                if not visited[nidx]:
                    visited[nidx] = 1
                    nrgb = wpx[nx, ny]
                    # Match either global border color or smooth local gradient
                    if (
                        _color_distance_sq(nrgb, bg_color) <= threshold_sq
                        or _color_distance_sq(nrgb, cur_rgb) <= 18 * 18
                    ):
                        is_bg[nidx] = 1
                        queue.append((nx, ny))

    # Build alpha mask: 0 for background, 255 for foreground
    bg_count = sum(is_bg)
    total_px = work_w * work_h
    # Safety guard: if flood fill removed < 1% or > 97% of the image, keep original alpha
    if bg_count < total_px * 0.01 or bg_count > total_px * 0.97:
        return rgba

    mask_data = bytes(0 if b else 255 for b in is_bg)
    small_mask = Image.frombytes("L", (work_w, work_h), mask_data)
    full_mask = small_mask.resize((orig_w, orig_h), Image.Resampling.BILINEAR)
    # Subtle feathering for clean anti-aliased coin/slab edges
    full_mask = full_mask.filter(ImageFilter.GaussianBlur(radius=1.0))

    r, g, b, _ = rgba.split()
    return Image.merge("RGBA", (r, g, b, full_mask))


def _border_palette_distance(
    lab: np.ndarray,
    bx: int,
    by: int,
    border_mask: np.ndarray | None = None,
) -> tuple[np.ndarray, float]:
    """
    Compute minimum chroma-weighted LAB distance to a 4-quartile border color palette.
    Handles two-color printed/patterned backgrounds and shadowed white paper sheets.
    """
    h, w = lab.shape[:2]
    if border_mask is None or not border_mask.any():
        bw = max(bx, int(w * 0.05))
        bh = max(by, int(h * 0.05))
        border_mask = np.zeros((h, w), dtype=bool)
        border_mask[:bh, :] = True
        border_mask[-bh:, :] = True
        border_mask[:, :bw] = True
        border_mask[:, -bw:] = True
    bp = lab[border_mask]
    if len(bp) < 16:
        bg = np.median(lab, axis=(0, 1))
        d = np.linalg.norm(lab - bg, axis=2)
        return d, 16.0

    qs = np.percentile(bp[:, 0], [25, 50, 75])
    masks = [
        bp[:, 0] <= qs[0],
        (bp[:, 0] > qs[0]) & (bp[:, 0] <= qs[1]),
        (bp[:, 0] > qs[1]) & (bp[:, 0] <= qs[2]),
        bp[:, 0] > qs[2],
    ]
    clusters = [np.median(bp[m], axis=0) for m in masks if m.any()]
    weights = np.array([0.55, 1.55, 1.55], dtype=np.float32)
    min_d = np.min([np.linalg.norm((lab - c) * weights, axis=2) for c in clusters], axis=0)
    p92 = float(np.percentile(min_d[border_mask], 92))
    return min_d, p92


def _salient_foreground_mask(
    lab: np.ndarray,
    border_lab: np.ndarray,
    bx: int,
    by: int,
) -> np.ndarray:
    """Build a hole-filled binary saliency mask from LAB distance to the border distribution."""
    h, w = lab.shape[:2]
    bg_lab = np.median(border_lab, axis=0)
    lab_dist = np.linalg.norm(lab - bg_lab, axis=2)
    border_dists = np.linalg.norm(border_lab - bg_lab, axis=1)
    bg_spread = float(np.percentile(border_dists, 90)) if len(border_dists) else 0.0

    # If the border has a wide spread (patterned / two-color printed sheet), use 4-quartile palette distance
    if bg_spread > 28.0:
        min_d, p92 = _border_palette_distance(lab, bx, by)
        thresh = max(14.0, p92 * 1.35)
        salient = (min_d > thresh).astype(np.uint8) * 255
    else:
        dist_u8 = np.clip(lab_dist, 0, 255).astype(np.uint8)
        otsu_t, _ = cv2.threshold(dist_u8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        thresh = max(16.0, min(55.0, max(float(otsu_t), bg_spread * 1.45)))
        salient = (lab_dist > thresh).astype(np.uint8) * 255

    salient[:by, :] = 0
    salient[-by:, :] = 0
    salient[:, :bx] = 0
    salient[:, -bx:] = 0

    # Erode/open slightly so disconnected background speckles don't bridge to the main subject
    open_k = 5 if bg_spread > 28.0 else 3
    salient = cv2.morphologyEx(salient, cv2.MORPH_OPEN, np.ones((open_k, open_k), np.uint8))
    if bg_spread > 28.0:
        salient = cv2.morphologyEx(salient, cv2.MORPH_CLOSE, np.ones((11, 11), np.uint8))
    cnts, _ = cv2.findContours(salient, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    filled = np.zeros_like(salient)
    if cnts:
        img_cx, img_cy = w / 2.0, h / 2.0

        def _score_cnt(c: np.ndarray) -> float:
            x, y, cw, ch = cv2.boundingRect(c)
            area = float(cv2.contourArea(c))
            if area <= 0.0:
                return 0.0
            m = cv2.moments(c)
            if m["m00"] > 0:
                mcx = m["m10"] / m["m00"]
                mcy = m["m01"] / m["m00"]
            else:
                mcx = x + cw / 2.0
                mcy = y + ch / 2.0
            dx = (mcx - img_cx) / max(1.0, w * 0.35)
            dy = (mcy - img_cy) / max(1.0, h * 0.35)
            center_weight = float(np.exp(-(dx * dx + dy * dy)))
            border_touches = (
                int(x <= bx + 1)
                + int(y <= by + 1)
                + int(x + cw >= w - bx - 1)
                + int(y + ch >= h - by - 1)
            )
            border_penalty = 0.25 if border_touches >= 2 else (0.6 if border_touches == 1 else 1.0)
            return area * (0.2 + 1.8 * center_weight) * border_penalty

        best_cnt = max(cnts, key=_score_cnt)
        cv2.drawContours(filled, [best_cnt], -1, 255, thickness=cv2.FILLED)
    return filled


def _contour_extent(mask_u8: np.ndarray) -> float:
    """Return area / minAreaRect_area for the largest contour in mask_u8."""
    cnts, _ = cv2.findContours(mask_u8, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cnts:
        return 0.0
    cnt = max(cnts, key=cv2.contourArea)
    area = float(cv2.contourArea(cnt))
    _, (rw, rh), _ = cv2.minAreaRect(cnt)
    rect_area = float(rw * rh)
    if rect_area <= 1.0:
        return 0.0
    return area / rect_area


def _remove_background_grabcut(img: Image.Image) -> Image.Image:
    """
    Remove exterior background (including textured/patterned surfaces) using OpenCV GrabCut,
    largest-connected-component filtering to eliminate speckles, and exterior contour hole-filling.
    """
    rgba = img.convert("RGBA")
    orig_w, orig_h = rgba.size
    if orig_w < 16 or orig_h < 16:
        return rgba

    arr = np.array(rgba)
    has_alpha = img.mode in ("RGBA", "LA") and bool((arr[:, :, 3] < 240).any())

    work_max = 360
    scale = min(1.0, work_max / max(orig_w, orig_h))
    work_w = max(16, int(round(orig_w * scale)))
    work_h = max(16, int(round(orig_h * scale)))

    work_rgba = np.array(rgba.resize((work_w, work_h), Image.Resampling.BILINEAR))
    work_rgb = work_rgba[:, :, :3]
    work_alpha = work_rgba[:, :, 3]
    work_bgr = cv2.cvtColor(work_rgb, cv2.COLOR_RGB2BGR)

    # Estimate border color in LAB space for color-distance saliency
    lab = cv2.cvtColor(work_bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    border_lab = np.concatenate([lab[0, :], lab[-1, :], lab[:, 0], lab[:, -1]], axis=0)
    bg_lab = np.median(border_lab, axis=0)
    lab_dist = np.linalg.norm(lab - bg_lab, axis=2)

    # Guard against uniform solid-color images (nothing distinct from border to segment)
    if not has_alpha and float((lab_dist > 12).mean()) < 0.01:
        return rgba

    gc_mask = np.full((work_h, work_w), cv2.GC_PR_BGD, dtype=np.uint8)
    bx = max(2, int(work_w * 0.02))
    by = max(2, int(work_h * 0.02))
    gc_mask[:by, :] = cv2.GC_BGD
    gc_mask[-by:, :] = cv2.GC_BGD
    gc_mask[:, :bx] = cv2.GC_BGD
    gc_mask[:, -bx:] = cv2.GC_BGD

    if has_alpha:
        gc_mask[work_alpha < 20] = cv2.GC_BGD
        opaque = (work_alpha >= 20).astype(np.uint8)
        num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(opaque, connectivity=8)
        if num_labels > 1:
            largest_lbl = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
            main_comp = labels == largest_lbl
            kernel = np.ones((7, 7), np.uint8)
            eroded = cv2.erode(main_comp.astype(np.uint8), kernel, iterations=3)
            gc_mask[main_comp] = cv2.GC_PR_FGD
            if (eroded > 0).sum() >= 16:
                gc_mask[eroded > 0] = cv2.GC_FGD
            gc_mask[~main_comp] = cv2.GC_BGD
    else:
        salient = _salient_foreground_mask(lab, border_lab, bx, by)
        salient_ratio = float((salient > 0).mean())
        if 0.02 <= salient_ratio <= 0.95:
            gc_mask[(salient > 0) & (gc_mask != cv2.GC_BGD)] = cv2.GC_PR_FGD
            kernel = np.ones((5, 5), np.uint8)
            eroded = cv2.erode((salient > 0).astype(np.uint8), kernel, iterations=2)
            if (eroded > 0).sum() >= 16:
                gc_mask[eroded > 0] = cv2.GC_FGD
            else:
                gc_mask[salient > 0] = cv2.GC_FGD
        else:
            # Conservative fallback for very low-contrast or full-frame subjects
            gc_mask[(lab_dist > 18) & (gc_mask != cv2.GC_BGD)] = cv2.GC_PR_FGD
            cy1, cy2 = int(work_h * 0.35), int(work_h * 0.65)
            cx1, cx2 = int(work_w * 0.35), int(work_w * 0.65)
            gc_mask[cy1:cy2, cx1:cx2] = cv2.GC_FGD

    if (gc_mask == cv2.GC_BGD).any() and (
        (gc_mask == cv2.GC_FGD).any() or (gc_mask == cv2.GC_PR_FGD).any()
    ):
        bgd_model = np.zeros((1, 65), np.float64)
        fgd_model = np.zeros((1, 65), np.float64)
        if not (gc_mask == cv2.GC_FGD).any():
            gc_mask[work_h // 2, work_w // 2] = cv2.GC_FGD
        cv2.grabCut(work_bgr, gc_mask, None, bgd_model, fgd_model, 3, cv2.GC_INIT_WITH_MASK)
        fg_mask = np.where((gc_mask == cv2.GC_FGD) | (gc_mask == cv2.GC_PR_FGD), 255, 0).astype(
            np.uint8
        )
    else:
        return _remove_background_floodfill(img)

    fg_ratio = float((fg_mask > 0).mean())
    if fg_ratio < 0.01 or fg_ratio > 0.97:
        return _remove_background_floodfill(img)

    # Keep only the largest connected component to eliminate disconnected background speckles
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(fg_mask, connectivity=8)
    if num_labels > 1:
        largest_lbl = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        fg_mask = np.where(labels == largest_lbl, 255, 0).astype(np.uint8)

    # Guard against inverted masks (e.g. outer mat/flip kept while center subject was cut out)
    if not has_alpha:
        cy1, cy2 = int(work_h * 0.35), int(work_h * 0.65)
        cx1, cx2 = int(work_w * 0.35), int(work_w * 0.65)
        center_fg = float((fg_mask[cy1:cy2, cx1:cx2] > 0).mean())
        if center_fg < 0.15:
            retry_mask = np.full((work_h, work_w), cv2.GC_PR_BGD, dtype=np.uint8)
            rbx = max(2, int(work_w * 0.04))
            rby = max(2, int(work_h * 0.04))
            retry_mask[:rby, :] = cv2.GC_BGD
            retry_mask[-rby:, :] = cv2.GC_BGD
            retry_mask[:, :rbx] = cv2.GC_BGD
            retry_mask[:, -rbx:] = cv2.GC_BGD
            retry_mask[(lab_dist > 18) & (retry_mask != cv2.GC_BGD)] = cv2.GC_PR_FGD
            retry_mask[cy1:cy2, cx1:cx2] = cv2.GC_FGD
            bgd_model2 = np.zeros((1, 65), np.float64)
            fgd_model2 = np.zeros((1, 65), np.float64)
            cv2.grabCut(work_bgr, retry_mask, None, bgd_model2, fgd_model2, 3, cv2.GC_INIT_WITH_MASK)
            retry_fg = np.where(
                (retry_mask == cv2.GC_FGD) | (retry_mask == cv2.GC_PR_FGD), 255, 0
            ).astype(np.uint8)
            retry_ratio = float((retry_fg > 0).mean())
            if 0.02 <= retry_ratio <= 0.96 and float((retry_fg[cy1:cy2, cx1:cx2] > 0).mean()) > center_fg:
                fg_mask = retry_fg
                # retry_ratio >= 0.02 guarantees at least one foreground component.
                _, labels, stats, _ = cv2.connectedComponentsWithStats(fg_mask, connectivity=8)
                largest_lbl = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
                fg_mask = np.where(labels == largest_lbl, 255, 0).astype(np.uint8)

    # Fill interior holes so white slab inserts/labels are preserved
    contours, _ = cv2.findContours(fg_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    filled_mask = np.zeros_like(fg_mask)
    if contours:
        largest_cnt = max(contours, key=cv2.contourArea)
        cv2.drawContours(filled_mask, [largest_cnt], -1, 255, thickness=cv2.FILLED)
    else:
        filled_mask = fg_mask

    full_mask = cv2.resize(filled_mask, (orig_w, orig_h), interpolation=cv2.INTER_LINEAR)
    full_mask = cv2.GaussianBlur(full_mask, (3, 3), 0.8)

    out_arr = arr.copy()
    out_arr[:, :, 3] = full_mask
    return Image.fromarray(out_arr, mode="RGBA")


def detect_coin_in_slab(rgba: Image.Image) -> tuple[int, int, int] | None:
    """
    Detect a circular coin (cx, cy, r) inside a tall slabbed coin image.
    Returns None if the image does not appear to be a coin inside a rectangular slab.
    """
    arr = np.array(rgba.convert("RGBA"))
    alpha = arr[:, :, 3]
    ys, xs = np.where(alpha > 24)
    if len(xs) == 0:
        return None
    x0, x1 = int(xs.min()), int(xs.max())
    y0, y1 = int(ys.min()), int(ys.max())
    slab_w = x1 - x0
    slab_h = y1 - y0
    aspect = slab_h / max(1, slab_w)
    # Real PCGS/NGC holders are about 1.7–2.1 tall. A 3:1 strip is the plastic
    # edge or barcode column, not the holder, and it slices the coin.
    if slab_w < 60 or slab_h < 60 or aspect < 1.15 or aspect > 2.35:
        return None

    rgb = arr[:, :, :3].copy()
    rgb[alpha < 24] = 255
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)

    crop = gray[y0:y1, x0:x1]
    target_w = 260.0
    scale = min(1.0, target_w / slab_w)
    sw = max(32, int(round(slab_w * scale)))
    sh = max(32, int(round(slab_h * scale)))
    small = cv2.resize(crop, (sw, sh), interpolation=cv2.INTER_AREA)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(small)
    blurred = cv2.GaussianBlur(clahe, (5, 5), 1.2)
    gx = cv2.Sobel(blurred, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(blurred, cv2.CV_32F, 0, 1, ksize=3)
    mag = np.hypot(gx, gy) + 1e-5
    edges = cv2.Canny(blurred, 40, 125)

    min_r = max(8, int(sw * 0.11))
    max_r = max(min_r + 4, int(sw * 0.43))

    # Skip the top label/barcode band (circles with cy - r < 0.24 * sh are rejected below).
    y_hough = int(sh * 0.22)
    hough_roi = blurred[y_hough:, :]

    candidates: list[tuple[float, float, float]] = []
    for p1, p2 in ((90, 24), (80, 18)):
        circles = cv2.HoughCircles(
            hough_roi,
            cv2.HOUGH_GRADIENT,
            dp=1.2,
            minDist=sw * 0.08,
            param1=p1,
            param2=p2,
            minRadius=min_r,
            maxRadius=max_r,
        )
        if circles is not None:
            for c in circles[0]:
                candidates.append((float(c[0]), float(c[1]) + y_hough, float(c[2])))

    # Concentric sweep in lower-half slab region so outer plastic rings never suppress inner small coins
    for cy_grid in np.linspace(0.54 * sh, 0.74 * sh, 7):
        for cx_grid in np.linspace(0.44 * sw, 0.56 * sw, 5):
            for r_grid in range(min_r, max_r + 1, 3):
                candidates.append((float(cx_grid), float(cy_grid), float(r_grid)))

    angles = np.linspace(0, 2 * np.pi, 72, endpoint=False)
    cos_a = np.cos(angles)
    sin_a = np.sin(angles)
    yy, xx = np.ogrid[:sh, :sw]

    best: tuple[float, float, float] | None = None
    best_score = -1e9
    for cx_s, cy_s, r_s in candidates:
        horiz_err = abs(cx_s - 0.5 * sw) / sw
        if horiz_err > 0.14:
            continue
        if cy_s < 0.46 * sh or cy_s > 0.85 * sh:
            continue
        if cy_s - r_s < 0.24 * sh or cy_s + r_s > 0.97 * sh:
            continue
        if cx_s - r_s < 0.03 * sw or cx_s + r_s > 0.97 * sw:
            continue

        aligned = np.zeros(72, dtype=bool)
        for dr in (-1.0, 0.0, 1.0):
            rr = r_s + dr
            px = np.clip(np.round(cx_s + rr * cos_a).astype(int), 0, sw - 1)
            py = np.clip(np.round(cy_s + rr * sin_a).astype(int), 0, sh - 1)
            dot = np.abs(gx[py, px] * cos_a + gy[py, px] * sin_a) / mag[py, px]
            aligned |= (edges[py, px] > 0) & (dot >= 0.74)
        aligned_cov = int(aligned.sum())
        if aligned_cov < 36:
            continue

        dist = np.sqrt((xx - cx_s) ** 2 + (yy - cy_s) ** 2)
        core_mask = dist <= 0.82 * r_s
        annulus_mask = (dist >= 1.12 * r_s) & (dist <= min(0.45 * sw, 1.60 * r_s))
        core_grad = float(mag[core_mask].mean()) if core_mask.any() else 0.0
        annulus_grad = float(mag[annulus_mask].mean()) if annulus_mask.any() else core_grad

        # Reward coins whose interior relief is much richer than a smooth surrounding gasket/ring
        relief_ratio_bonus = 0.0
        if annulus_grad > 1.0 and core_grad > annulus_grad * 1.25:
            relief_ratio_bonus = min(36.0, (core_grad / annulus_grad - 1.0) * 28.0)

        # Prefer coin-sized radii (~22–34% of slab width). Tiny device circles and
        # oversized gasket rings both score poorly vs CoinSnap full-rim crops.
        r_frac = r_s / max(1.0, float(sw))
        size_bonus = 0.0
        if 0.18 <= r_frac <= 0.36:
            size_bonus = 42.0 - abs(r_frac - 0.27) * 120.0
        else:
            size_bonus = -abs(r_frac - 0.27) * 160.0

        score = (
            aligned_cov * 1.8
            + min(24.0, core_grad * 0.25)
            + relief_ratio_bonus
            + size_bonus
            - horiz_err * 95.0
        )
        if score > best_score:
            best_score = score
            best = (cx_s, cy_s, r_s)

    if best is None:
        return None

    cx = int(round(x0 + best[0] / scale))
    cy = int(round(y0 + best[1] / scale))
    r = int(round(best[2] / scale))
    return cx, cy, r


def _annulus_lab_diff(lab_crop: np.ndarray, inner_mask: np.ndarray, outer_mask: np.ndarray) -> float:
    """LAB distance between inner-rim and outside-rim mean colours (0.0 when either ring is empty)."""
    if not (inner_mask.any() and outer_mask.any()):
        return 0.0
    return float(np.linalg.norm(lab_crop[inner_mask].mean(axis=0) - lab_crop[outer_mask].mean(axis=0)))


def detect_circular_coin(img: Image.Image) -> tuple[int, int, int] | None:
    """
    Detect a centered circular coin or round (cx, cy, r) directly from an image.
    Uses CLAHE + Sobel radial-normal alignment + concentric inner-coin disambiguation
    so small coins in assay cards/holder rings are extracted accurately while never
    hallucinating off-center circles over text or sub-cropping already-cutout coins.
    """
    orig_w, orig_h = img.size
    if orig_w < 48 or orig_h < 48:
        return None

    already_cutout = (
        _has_existing_transparency(img)
        and abs(orig_w - orig_h) <= 0.08 * max(orig_w, orig_h)
    )

    work_max = 480.0
    scale = min(1.0, work_max / max(orig_w, orig_h))
    sw = max(32, int(round(orig_w * scale)))
    sh = max(32, int(round(orig_h * scale)))

    rgb = np.array(img.convert("RGB").resize((sw, sh), Image.Resampling.BILINEAR))
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)

    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
    blurred = cv2.GaussianBlur(clahe, (5, 5), 1.2)
    gx = cv2.Sobel(blurred, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(blurred, cv2.CV_32F, 0, 1, ksize=3)
    mag = np.hypot(gx, gy) + 1e-5
    edges = cv2.Canny(blurred, 40, 120)

    min_dim = min(sw, sh)
    min_r = max(10, int(min_dim * 0.065))
    max_r = max(min_r + 6, int(min_dim * 0.49))

    hough_candidates: set[tuple[int, int, int]] = set()
    candidates: list[tuple[float, float, float]] = []
    for p1, p2 in ((90, 26), (80, 18)):
        circles = cv2.HoughCircles(
            blurred,
            cv2.HOUGH_GRADIENT,
            dp=1.2,
            minDist=min_dim * 0.10,
            param1=p1,
            param2=p2,
            minRadius=min_r,
            maxRadius=max_r,
        )
        if circles is not None:
            for c in circles[0]:
                cx_c, cy_c, r_c = float(c[0]), float(c[1]), float(c[2])
                candidates.append((cx_c, cy_c, r_c))
                hough_candidates.add((int(round(cx_c)), int(round(cy_c)), int(round(r_c))))

    # Concentric sweep near image center so outer capsule/card borders never suppress inner small coins
    for dy in range(-18, 19, 6):
        for dx in range(-18, 19, 6):
            cx_g = 0.5 * sw + dx
            cy_g = 0.5 * sh + dy
            for r_g in range(min_r, max_r + 1, 3):
                candidates.append((float(cx_g), float(cy_g), float(r_g)))

    angles = np.linspace(0, 2 * np.pi, 72, endpoint=False)
    cos_a = np.cos(angles)
    sin_a = np.sin(angles)

    best_inner: tuple[float, float, float] | None = None
    best_inner_score = -1e9
    best_outer: tuple[float, float, float] | None = None
    best_outer_score = -1e9

    shortlist: list[tuple[int, float, float, float]] = []
    for cx_s, cy_s, r_s in candidates:
        is_hough = (int(round(cx_s)), int(round(cy_s)), int(round(r_s))) in hough_candidates
        max_dx = 0.22 * sw if is_hough else 0.18 * sw
        max_dy = 0.28 * sh if is_hough else 0.20 * sh
        if abs(cx_s - 0.5 * sw) > max_dx or abs(cy_s - 0.5 * sh) > max_dy:
            continue
        if (
            cx_s - r_s < -0.03 * sw
            or cx_s + r_s > 1.03 * sw
            or cy_s - r_s < -0.03 * sh
            or cy_s + r_s > 1.03 * sh
        ):
            continue

        aligned = np.zeros(72, dtype=bool)
        for dr in (-1.0, 0.0, 1.0):
            rr = r_s + dr
            px = np.clip(np.round(cx_s + rr * cos_a).astype(int), 0, sw - 1)
            py = np.clip(np.round(cy_s + rr * sin_a).astype(int), 0, sh - 1)
            dot = np.abs(gx[py, px] * cos_a + gy[py, px] * sin_a) / mag[py, px]
            aligned |= (edges[py, px] > 0) & (dot >= 0.72)
        aligned_cov = int(aligned.sum())
        min_cov = 48 if (is_hough and (abs(cx_s - 0.5 * sw) > 0.18 * sw or abs(cy_s - 0.5 * sh) > 0.20 * sh)) else 38
        if aligned_cov >= min_cov:
            shortlist.append((aligned_cov, cx_s, cy_s, r_s))

    shortlist.sort(key=lambda item: item[0], reverse=True)
    for aligned_cov, cx_s, cy_s, r_s in shortlist[:25]:
        max_annulus = min(0.44 * min_dim, 1.65 * r_s)
        pad = int(math.ceil(max(1.25 * r_s, max_annulus))) + 1
        bx0 = max(0, int(math.floor(cx_s)) - pad)
        bx1 = min(sw, int(math.ceil(cx_s)) + pad + 1)
        by0 = max(0, int(math.floor(cy_s)) - pad)
        by1 = min(sh, int(math.ceil(cy_s)) + pad + 1)
        yy_c, xx_c = np.ogrid[by0:by1, bx0:bx1]
        dist_sq = (xx_c.astype(np.float32) - np.float32(cx_s)) ** 2 + (
            yy_c.astype(np.float32) - np.float32(cy_s)
        ) ** 2
        r2 = r_s * r_s
        inner_mask = (dist_sq >= (0.65 * 0.65) * r2) & (dist_sq <= (0.92 * 0.92) * r2)
        outer_mask = (dist_sq >= (1.06 * 1.06) * r2) & (dist_sq <= (1.25 * 1.25) * r2)
        lab_crop = lab[by0:by1, bx0:bx1]
        mag_crop = mag[by0:by1, bx0:bx1]
        gray_crop = gray[by0:by1, bx0:bx1]
        lab_diff = _annulus_lab_diff(lab_crop, inner_mask, outer_mask)

        core_mask = dist_sq <= (0.82 * 0.82) * r2
        core_grad = float(mag_crop[core_mask].mean()) if core_mask.any() else 0.0
        interior_std = float(gray_crop[core_mask].std()) if core_mask.any() else 0.0
        center_err = float(np.hypot((cx_s - 0.5 * sw) / sw, (cy_s - 0.5 * sh) / sh))

        annulus_mask = (dist_sq >= (1.15 * 1.15) * r2) & (dist_sq <= max_annulus * max_annulus)
        annulus_grad = float(mag_crop[annulus_mask].mean()) if annulus_mask.any() else core_grad

        # Check if this is a distinct smaller coin nested inside a gasket/assay card/holder ring
        is_distinct_inner_coin = (
            r_s <= 0.34 * min_dim
            and center_err <= 0.11
            and aligned_cov >= 48
            and core_grad >= 48.0
            and annulus_mask.any()
            and core_grad >= annulus_grad * 1.45
        )
        if is_distinct_inner_coin:
            inner_score = (
                aligned_cov * 2.0
                + min(35.0, (core_grad / max(1.0, annulus_grad) - 1.0) * 30.0)
                + min(20.0, lab_diff * 0.5)
                - center_err * 90.0
            )
            if inner_score > best_inner_score:
                best_inner_score = inner_score
                best_inner = (cx_s, cy_s, r_s)

        if not already_cutout:
            outer_score = (
                aligned_cov * 1.6
                + min(30.0, lab_diff * 0.6)
                + min(15.0, interior_std * 0.25)
                + min(18.0, (r_s / min_dim) * 36.0)
                - center_err * 65.0
            )
            if outer_score > best_outer_score:
                best_outer_score = outer_score
                best_outer = (cx_s, cy_s, r_s)

    chosen = best_inner if best_inner is not None else best_outer
    if chosen is None:
        return None

    cx = int(round(chosen[0] / scale))
    cy = int(round(chosen[1] / scale))
    r = int(round(chosen[2] / scale))
    return cx, cy, r


def extract_coin_cutout(
    rgba: Image.Image,
    cx: int,
    cy: int,
    r: int,
    *,
    square_canvas: bool = True,
) -> Image.Image:
    """Crop tightly around a detected circular coin and apply a clean anti-aliased circular alpha mask.
    When square_canvas is True, centers the coin in an exact 1:1 square canvas matching CoinSnap specifications."""
    w, h = rgba.size
    pad = max(2, int(round(r * CROP_PADDING_RATIO)))
    left = max(0, cx - r - pad)
    top = max(0, cy - r - pad)
    right = min(w, cx + r + pad)
    bottom = min(h, cy + r + pad)

    cropped = rgba.convert("RGBA").crop((left, top, right, bottom))
    cw, ch = cropped.size
    ccx = cx - left
    ccy = cy - top

    yy, xx = np.ogrid[:ch, :cw]
    dist = np.sqrt((xx - ccx) ** 2 + (yy - ccy) ** 2)
    mask = np.clip((r + 0.75 - dist) / 1.5, 0.0, 1.0) * 255.0
    mask_u8 = mask.astype(np.uint8)

    arr = np.array(cropped)
    arr[:, :, 3] = np.minimum(arr[:, :, 3], mask_u8)
    cropped_subj = _crop_to_subject(Image.fromarray(arr, mode="RGBA"))

    if not square_canvas:
        return cropped_subj

    sw, sh = cropped_subj.size
    dim = max(sw, sh)
    pad_out = max(2, int(round(dim * 0.01)))
    canvas_dim = dim + 2 * pad_out
    canvas = Image.new("RGBA", (canvas_dim, canvas_dim), (0, 0, 0, 0))
    paste_x = (canvas_dim - sw) // 2
    paste_y = (canvas_dim - sh) // 2
    canvas.paste(cropped_subj, (paste_x, paste_y), cropped_subj)
    return canvas


def _fit_tight_rect_from_mask(mask_u8: np.ndarray) -> tuple[float, float, float, float, float] | None:
    """Fit an oriented rectangle (cx, cy, rw, rh, angle) tightly to a binary mask, trimming low-occupancy fringes."""
    h, w = mask_u8.shape
    k = max(3, int(min(h, w) * 0.025) | 1)
    opened = cv2.morphologyEx(mask_u8, cv2.MORPH_OPEN, np.ones((k, k), np.uint8))
    if int((opened > 0).sum()) < int((mask_u8 > 0).sum() * 0.5):
        opened = mask_u8

    cnts, _ = cv2.findContours(opened, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cnts:
        return None
    cnt = max(cnts, key=cv2.contourArea)
    (cx, cy), (rw, rh), angle = cv2.minAreaRect(cnt)
    if rw < 16 or rh < 16:
        return None

    # Normalize so rw >= rh and angle is in [-45, 45]
    if rw < rh:
        rw, rh = rh, rw
        angle += 90.0
    while angle > 45.0:
        angle -= 90.0
    while angle < -45.0:
        angle += 90.0

    rot_mat = cv2.getRotationMatrix2D((cx, cy), angle, 1.0)
    aligned = cv2.warpAffine(mask_u8, rot_mat, (w, h), flags=cv2.INTER_NEAREST)
    x0 = max(0, int(round(cx - rw / 2.0)))
    x1 = min(w, int(round(cx + rw / 2.0)))
    y0 = max(0, int(round(cy - rh / 2.0)))
    y1 = min(h, int(round(cy + rh / 2.0)))
    if x1 <= x0 or y1 <= y0:
        return float(cx), float(cy), float(rw), float(rh), float(angle)

    roi = (aligned[y0:y1, x0:x1] > 127).astype(np.float32)
    row_occ = roi.mean(axis=1)
    col_occ = roi.mean(axis=0)
    valid_rows = np.where(row_occ >= 0.62)[0]
    valid_cols = np.where(col_occ >= 0.62)[0]
    if len(valid_rows) <= 8 or len(valid_cols) <= 8:
        valid_rows = np.where(row_occ >= 0.45)[0]
        valid_cols = np.where(col_occ >= 0.45)[0]
    if len(valid_rows) > 8 and len(valid_cols) > 8:
        ny0 = y0 + int(valid_rows[0])
        ny1 = y0 + int(valid_rows[-1]) + 1
        nx0 = x0 + int(valid_cols[0])
        nx1 = x0 + int(valid_cols[-1]) + 1
        dcx_aligned = (nx0 + nx1) / 2.0 - cx
        dcy_aligned = (ny0 + ny1) / 2.0 - cy
        rad = np.deg2rad(angle)
        cx += dcx_aligned * np.cos(rad) - dcy_aligned * np.sin(rad)
        cy += dcx_aligned * np.sin(rad) + dcy_aligned * np.cos(rad)
        rw = float(nx1 - nx0)
        rh = float(ny1 - ny0)

    return float(cx), float(cy), float(rw), float(rh), float(angle)


def detect_rectangular_subject(
    rgba: Image.Image,
) -> tuple[float, float, float, float, float] | None:
    """
    Detect a rectangular bar or banknote (cx, cy, rw, rh, angle) from an RGBA image.
    If the opaque region is irregular (e.g. leftover dark mat), refines it using Otsu luminance/LAB
    separation before fitting the tight oriented rectangle.
    """
    arr = np.array(rgba.convert("RGBA"))
    h, w = arr.shape[:2]
    if w < 24 or h < 24:
        return None

    alpha = arr[:, :, 3]
    fg_mask = np.where(alpha > 32, 255, 0).astype(np.uint8)
    fg_area = int((fg_mask > 0).sum())
    if fg_area < w * h * 0.03:
        return None

    extent = _contour_extent(fg_mask)
    bgr = cv2.cvtColor(arr[:, :, :3], cv2.COLOR_RGB2BGR)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    L = lab[:, :, 0]

    # If the foreground mask still covers almost the entire image (>=75%, e.g. white paper sheet or
    # patterned sheet) or has an irregular border, test 4-quartile chroma-weighted border palette first.
    opaque = alpha > 128
    is_full_sheet = fg_area >= w * h * 0.75
    rim_k = max(7, int(min(h, w) * 0.08) | 1)
    eroded_opaque = cv2.erode(opaque.astype(np.uint8), np.ones((rim_k, rim_k), np.uint8)) > 0
    rim_mask = opaque & ~eroded_opaque
    thin_eroded = cv2.erode(opaque.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0

    bx = max(4, int(w * 0.05))
    by = max(4, int(h * 0.05))
    palette_border = rim_mask if (is_full_sheet and int(rim_mask.sum()) >= 32) else None
    min_d, p92 = _border_palette_distance(lab, bx, by, border_mask=palette_border)
    palette_raw = ((min_d > max(13.0, p92 * 1.32)) & (thin_eroded if is_full_sheet else np.ones_like(opaque))).astype(
        np.uint8
    ) * 255
    palette_raw[:by, :] = 0
    palette_raw[-by:, :] = 0
    palette_raw[:, :bx] = 0
    palette_raw[:, -bx:] = 0
    palette_opened = cv2.morphologyEx(palette_raw, cv2.MORPH_OPEN, np.ones((7, 7), np.uint8))
    palette_fg = cv2.morphologyEx(palette_opened, cv2.MORPH_CLOSE, np.ones((17, 17), np.uint8))
    p_cnts, _ = cv2.findContours(palette_fg, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    palette_matched = False
    if p_cnts and (is_full_sheet or extent < 0.88):
        p_best = max(p_cnts, key=cv2.contourArea)
        p_filled = np.zeros_like(palette_fg)
        cv2.drawContours(p_filled, [p_best], -1, 255, thickness=cv2.FILLED)
        p_area = int((p_filled > 0).sum())
        p_extent = _contour_extent(p_filled)
        min_extent = 0.76 if is_full_sheet else 0.82
        if 0.08 * w * h <= p_area <= 0.88 * w * h and p_extent >= min_extent:
            trimmed = np.where((p_filled > 0) & (palette_raw > 0), 255, 0).astype(np.uint8)
            if not is_full_sheet or int((trimmed > 0).sum()) >= p_area * 0.88:
                fg_mask = trimmed
            else:
                fg_mask = p_filled
            extent = p_extent
            fg_area = p_area
            palette_matched = True

    if not palette_matched and int(opaque.sum()) >= 64 and eroded_opaque.any() and rim_mask.any():
        core_k = max(15, int(min(h, w) * 0.22) | 1)
        core_opaque = cv2.erode(opaque.astype(np.uint8), np.ones((core_k, core_k), np.uint8)) > 0
        if not core_opaque.any():
            core_opaque = eroded_opaque
        rim_med_l = float(np.median(L[rim_mask]))
        eroded_med_l = float(np.median(L[eroded_opaque]))
        core_med_l = float(np.median(L[core_opaque]))
        rim_med_lab = np.median(lab[rim_mask], axis=0)
        core_med_lab = np.median(lab[core_opaque], axis=0)
        rim_core_lab_dist = float(np.linalg.norm(rim_med_lab - core_med_lab))

        has_dark_rim = rim_med_l < eroded_med_l - 8.0
        has_light_sheet_rim = is_full_sheet and (
            (rim_med_l > core_med_l + 8.0) or (rim_core_lab_dist >= 14.0)
        )
        has_distinct_rim = has_dark_rim or has_light_sheet_rim

        if has_light_sheet_rim and not has_dark_rim:
            bg_lab = rim_med_lab
        else:
            dark_thresh = float(np.percentile(L[opaque], 20))
            dark_mask = opaque & (L <= dark_thresh)
            bg_lab = np.median(lab[dark_mask], axis=0) if dark_mask.any() else np.median(lab[opaque], axis=0)

        ldist = np.linalg.norm(lab - bg_lab, axis=2)
        ldist_u8 = np.clip(ldist, 0, 255).astype(np.uint8)
        otsu_t, _ = cv2.threshold(ldist_u8[opaque], 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        if extent < 0.85 or (extent < 0.92 and otsu_t >= 32.0) or has_distinct_rim or otsu_t >= 45.0:
            cand = np.where((ldist_u8 > otsu_t) & (thin_eroded if is_full_sheet else opaque), 255, 0).astype(
                np.uint8
            )
            open_k = max(7, int(min(h, w) * 0.02) | 1)
            cand = cv2.morphologyEx(cand, cv2.MORPH_OPEN, np.ones((open_k, open_k), np.uint8))
            k = max(5, int(min(h, w) * 0.02) | 1)
            cand = cv2.morphologyEx(cand, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8))
            cnts, _ = cv2.findContours(cand, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if cnts:
                largest = max(cnts, key=cv2.contourArea)
                filled = np.zeros_like(cand)
                cv2.drawContours(filled, [largest], -1, 255, thickness=cv2.FILLED)
                cand_area = int((filled > 0).sum())
                cand_extent = _contour_extent(filled)
                area_ratio = cand_area / max(1, fg_area)
                if 0.12 <= area_ratio <= 0.94 and (
                    cand_extent > extent
                    or ((otsu_t >= 45.0 or has_distinct_rim) and cand_extent >= 0.78 and area_ratio <= 0.88)
                ):
                    fg_mask = filled

    rect = _fit_tight_rect_from_mask(fg_mask)
    if rect is None:
        return None
    _, _, rw, rh, _ = rect
    if rw < 24 or rh < 24 or (rw * rh) < (w * h * 0.04):
        return None
    return rect


def extract_rectangular_cutout(
    rgba: Image.Image,
    rect: tuple[float, float, float, float, float],
    *,
    corner_ratio: float = 0.04,
    padding_ratio: float | None = None,
) -> Image.Image:
    """Apply a clean anti-aliased rounded-rectangle alpha mask and crop tightly around the subject."""
    cx, cy, rw, rh, angle = rect
    arr = np.array(rgba.convert("RGBA"))
    h, w = arr.shape[:2]
    pad_ratio = CROP_PADDING_RATIO if padding_ratio is None else float(padding_ratio)

    yy, xx = np.ogrid[:h, :w]
    dx = (xx - cx).astype(np.float32)
    dy = (yy - cy).astype(np.float32)
    rad = np.deg2rad(-angle)
    rx = dx * np.cos(rad) - dy * np.sin(rad)
    ry = dx * np.sin(rad) + dy * np.cos(rad)

    pad = max(2.0, min(rw, rh) * pad_ratio)
    hw = (rw / 2.0) + pad
    hh = (rh / 2.0) + pad
    cr = max(1.0, min(hw, hh) * corner_ratio * 2.0)

    qx = np.abs(rx) - (hw - cr)
    qy = np.abs(ry) - (hh - cr)
    sdf = (
        np.sqrt(np.maximum(qx, 0.0) ** 2 + np.maximum(qy, 0.0) ** 2)
        + np.minimum(np.maximum(qx, qy), 0.0)
        - cr
    )
    mask = np.clip((0.75 - sdf) / 1.5, 0.0, 1.0) * 255.0
    arr[:, :, 3] = np.minimum(arr[:, :, 3], mask.astype(np.uint8))
    return _crop_to_subject(Image.fromarray(arr, mode="RGBA"), padding_ratio=0.0)


def _crop_to_subject(
    rgba: Image.Image,
    *,
    padding_ratio: float | None = None,
) -> Image.Image:
    """Crop tightly around non-transparent subject with minimal padding."""
    alpha = rgba.getchannel("A")
    # Threshold faint feathering noise when computing bounding box
    hard_mask = alpha.point(lambda a: 255 if a > 32 else 0)
    bbox = hard_mask.getbbox()
    if not bbox:
        return rgba

    left, top, right, bottom = bbox
    subj_w = right - left
    subj_h = bottom - top
    if subj_w < 8 or subj_h < 8:
        return rgba

    pad_ratio = CROP_PADDING_RATIO if padding_ratio is None else float(padding_ratio)
    pad_x = max(2, int(round(subj_w * pad_ratio)))
    pad_y = max(2, int(round(subj_h * pad_ratio)))

    w, h = rgba.size
    crop_box = (
        max(0, left - pad_x),
        max(0, top - pad_y),
        min(w, right + pad_x),
        min(h, bottom + pad_y),
    )
    return rgba.crop(crop_box)


def _order_quad_points(pts: np.ndarray) -> np.ndarray:
    """Sort rectangle corners into clockwise order: [top-left, top-right, bottom-right, bottom-left]."""
    rect = np.zeros((4, 2), dtype=np.float32)
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]  # Top-left has smallest sum
    rect[2] = pts[np.argmax(s)]  # Bottom-right has largest sum
    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]  # Top-right has smallest difference
    rect[3] = pts[np.argmax(diff)]  # Bottom-left has largest difference
    return rect


def detect_quadrilateral_corners(img: Image.Image) -> np.ndarray | None:
    """
    Detect the 4 physical corners of a paper banknote, card, or flat rectangular document
    under camera perspective keystone. Returns ordered (4, 2) array of [TL, TR, BR, BL] in original coordinates,
    or None if no convex 4-point polygon is confidently detected.
    """
    orig_w, orig_h = img.size
    if orig_w < 64 or orig_h < 64:
        return None

    work_max = 640.0
    scale = min(1.0, work_max / max(orig_w, orig_h))
    sw = max(32, int(round(orig_w * scale)))
    sh = max(32, int(round(orig_h * scale)))

    rgb = np.array(img.convert("RGB").resize((sw, sh), Image.Resampling.BILINEAR))
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
    blurred = cv2.GaussianBlur(clahe, (5, 5), 1.2)
    edges = cv2.Canny(blurred, 30, 110)
    dilated = cv2.dilate(edges, np.ones((3, 3), np.uint8))

    contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    work_area = float(sw * sh)
    best_quad = None
    best_area = 0.0

    for cnt in sorted(contours, key=cv2.contourArea, reverse=True)[:10]:
        area = float(cv2.contourArea(cnt))
        if area < 0.10 * work_area or area > 0.96 * work_area:
            continue
        peri = cv2.arcLength(cnt, True)
        approx = cv2.approxPolyDP(cnt, 0.025 * peri, True)
        if len(approx) == 4 and cv2.isContourConvex(approx):
            pts = approx.reshape(4, 2).astype(np.float32)
            ordered = _order_quad_points(pts)
            w_top = np.linalg.norm(ordered[1] - ordered[0])
            w_bot = np.linalg.norm(ordered[2] - ordered[3])
            h_left = np.linalg.norm(ordered[3] - ordered[0])
            h_right = np.linalg.norm(ordered[2] - ordered[1])
            avg_w = (w_top + w_bot) / 2.0
            avg_h = (h_left + h_right) / 2.0
            aspect = max(avg_w, avg_h) / max(1.0, min(avg_w, avg_h))
            if 1.15 <= aspect <= 3.5:
                if area > best_area:
                    best_area = area
                    best_quad = ordered / scale

    return best_quad


def _corners_from_card_rect(
    rect: tuple[float, float, float, float, float],
) -> np.ndarray:
    """Convert OpenCV minAreaRect tuple to ordered TL/TR/BR/BL corners."""
    cx, cy, rw, rh, angle = rect
    box = cv2.boxPoints(((float(cx), float(cy)), (float(rw), float(rh)), float(angle)))
    return _order_quad_points(box.astype(np.float32))


def _rect_aspect(rect: tuple[float, float, float, float, float]) -> float:
    _cx, _cy, rw, rh, _angle = rect
    return max(float(rw), float(rh)) / max(1.0, min(float(rw), float(rh)))


def extract_deskewed_note_cutout(
    rgba: Image.Image,
    corners: np.ndarray | None = None,
    *,
    expand_ratio: float | None = None,
) -> Image.Image:
    """
    Perspective-unwarp and crop a rectangular banknote/currency note flat onto a transparent canvas.
    """
    if corners is None:
        corners = detect_quadrilateral_corners(rgba)
    if corners is None:
        card_rect = detect_card_rectangle(rgba, shape_hint="note")
        if card_rect is not None:
            # Always unwarp via the rotated rect — axis-aligned masking leaves
            # tilted foil notes with black corner wedges (Playboy novelty scans).
            return extract_deskewed_note_cutout(
                rgba, _corners_from_card_rect(card_rect), expand_ratio=expand_ratio
            )
        return rgba

    # Expand corners slightly outward from the quad centroid so soft paper edges
    # and serial strips are not clipped when Canny locked onto the ink border.
    # Desk-retry callers pass expand_ratio≈0 so pale-paper bounds do not pull the mat back in.
    pad = NOTE_CROP_PADDING_RATIO if expand_ratio is None else max(0.0, float(expand_ratio))
    center = corners.mean(axis=0)
    expand = 1.0 + pad
    corners = center + (corners.astype(np.float32) - center) * expand

    tl, tr, br, bl = corners
    width_top = np.linalg.norm(tr - tl)
    width_bot = np.linalg.norm(br - bl)
    max_w = int(max(width_top, width_bot))

    height_left = np.linalg.norm(bl - tl)
    height_right = np.linalg.norm(br - tr)
    max_h = int(max(height_left, height_right))

    if max_w < 32 or max_h < 32:
        return rgba

    dst = np.array(
        [
            [0, 0],
            [max_w - 1, 0],
            [max_w - 1, max_h - 1],
            [0, max_h - 1],
        ],
        dtype=np.float32,
    )

    M = cv2.getPerspectiveTransform(corners.astype(np.float32), dst)
    arr = np.array(rgba.convert("RGBA"))
    warped = cv2.warpPerspective(
        arr,
        M,
        (max_w, max_h),
        flags=cv2.INTER_LANCZOS4,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(0, 0, 0, 0),
    )
    # 1px transparent edge for anti-aliasing against the mat. Keep the inner ring
    # mostly opaque so serial strips on US notes are not eaten.
    h, w = warped.shape[:2]
    mask = np.ones((h, w), dtype=np.float32)
    mask[0, :] = 0.0
    mask[-1, :] = 0.0
    mask[:, 0] = 0.0
    mask[:, -1] = 0.0
    mask[1, 1:-1] = 0.85
    mask[-2, 1:-1] = 0.85
    mask[1:-1, 1] = 0.85
    mask[1:-1, -2] = 0.85
    warped[:, :, 3] = np.minimum(warped[:, :, 3], (mask * 255.0).astype(np.uint8))
    return Image.fromarray(warped, mode="RGBA")


def _enhance_detail(img: Image.Image) -> Image.Image:
    """
    Apply studio-style numismatic lighting enhancement:
    1. Subject-scoped highlight-safe shadow/midtone gamma lift in CIE LAB space
       (measuring only opaque subject pixels so underexposed coins/Goldbacks/notes pop).
    2. Subtle chroma recovery when lifting deep shadows so gold/copper/ink tones stay rich.
    3. Local relief & engraving contrast via CLAHE on the L channel.
    4. Crisp edge sharpening via UnsharpMask while preserving alpha transparency.
    """
    has_alpha = img.mode == "RGBA"
    rgba = img.convert("RGBA")
    arr = np.array(rgba)
    rgb = arr[:, :, :3]
    alpha = arr[:, :, 3]
    fg = alpha > 32
    if not int(fg.sum()):
        fg = np.ones_like(alpha, dtype=bool)

    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    L = lab[:, :, 0]
    a = lab[:, :, 1]
    b = lab[:, :, 2]

    med_l = float(np.median(L[fg]))
    p30_l = float(np.percentile(L[fg], 30))
    ref_l = min(med_l, p30_l * 1.12)
    if ref_l < 152.0:
        gamma = max(
            0.56,
            min(0.92, float(np.log(148.0 / 255.0) / np.log(max(25.0, ref_l) / 255.0))),
        )
        l_norm = np.clip(L / 255.0, 0.0, 1.0)
        l_gamma = (l_norm**gamma) * 255.0
        highlight_guard = np.clip((248.0 - L) / 55.0, 0.20, 1.0)
        L = L + (l_gamma - L) * highlight_guard

        chroma_boost = 1.0 + (1.0 - gamma) * 0.40
        a = 128.0 + (a - 128.0) * chroma_boost
        b = 128.0 + (b - 128.0) * chroma_boost

    clahe = cv2.createCLAHE(clipLimit=1.9, tileGridSize=(8, 8))
    l_clahe = clahe.apply(np.clip(L, 0, 255).astype(np.uint8)).astype(np.float32)
    L = np.clip(0.65 * L + 0.35 * np.maximum(L, l_clahe), 0, 255)

    lab_out = np.stack([L, np.clip(a, 0, 255), np.clip(b, 0, 255)], axis=2).astype(np.uint8)
    rgb_out = cv2.cvtColor(cv2.cvtColor(lab_out, cv2.COLOR_LAB2BGR), cv2.COLOR_BGR2RGB)
    pil_rgb = Image.fromarray(rgb_out, mode="RGB")

    # Adaptive crisp numismatic sharpening: gently boost soft captures, dial back ultra-sharp ones.
    sharp_pct = 68
    try:
        work = pil_rgb.convert("L")
        if max(work.size) > 480:
            work.thumbnail((480, 480), Image.Resampling.BILINEAR)
        lap_var = float(cv2.Laplacian(np.array(work, dtype=np.uint8), cv2.CV_64F).var())
        if lap_var < 60.0:
            sharp_pct = 90
        elif lap_var > 280.0:
            sharp_pct = 48
    except Exception:
        sharp_pct = 68

    pil_rgb = pil_rgb.filter(ImageFilter.UnsharpMask(radius=1.2, percent=sharp_pct, threshold=3))
    pil_rgb = ImageEnhance.Contrast(pil_rgb).enhance(1.04)

    if has_alpha:
        er, eg, eb = pil_rgb.split()
        return Image.merge("RGBA", (er, eg, eb, Image.fromarray(alpha, mode="L")))
    return pil_rgb


def auto_orient_upright(img: Image.Image) -> Image.Image:
    """
    Fast (< 25ms) pure-OpenCV upright orientation detector using Sobel typography stroke
    anisotropy. Avoids loading ONNX/RapidOCR inside image processing workers.
    In upright Latin/numeric text, vertical character stems (|dx|) dominate horizontal
    bars (|dy|); when a vertical note/Goldback/slab is lying on its side (w > h * 1.15),
    rotated character stems cause |dy| to strongly dominate |dx|.
    """
    w, h = img.size
    if w < 64 or h < 64:
        return img

    work = img.convert("L")
    if max(work.size) > 420:
        work = work.copy()
        work.thumbnail((420, 420), Image.Resampling.BILINEAR)

    g = np.array(work, dtype=np.float32)
    wh, ww = g.shape
    if float(g.std()) < 12.0:
        return img

    bx = max(4, int(ww * 0.10))
    by = max(4, int(wh * 0.10))
    roi = g[by : wh - by, bx : ww - bx]
    if roi.size < 256:
        return img

    gx = np.abs(cv2.Sobel(roi, cv2.CV_32F, 1, 0, ksize=3))
    gy = np.abs(cv2.Sobel(roi, cv2.CV_32F, 0, 1, ksize=3))
    h_grad = np.clip(gx - 0.65 * gy, 0.0, None)
    v_grad = np.clip(gy - 0.65 * gx, 0.0, None)
    h_mean = float(h_grad.mean())
    v_mean = float(v_grad.mean())

    if w > h * 1.15 and v_mean > max(18.0, h_mean * 1.55):
        rw = roi.shape[1]
        left_v = float(v_grad[:, : max(1, int(rw * 0.38))].mean())
        right_v = float(v_grad[:, min(rw - 1, int(rw * 0.62)) :].mean())
        if right_v > left_v * 1.35:
            return img.transpose(Image.Transpose.ROTATE_270)
        return img.transpose(Image.Transpose.ROTATE_90)
    return img


_TRANSPOSE_BY_DEG = {
    0: None,
    90: Image.Transpose.ROTATE_90,
    180: Image.Transpose.ROTATE_180,
    270: Image.Transpose.ROTATE_270,
}


def _union_shield_banner_peak_frac(gray: np.ndarray) -> float | None:
    """Return fractional Y of the strongest horizontal banner, or None if weak."""
    h, w = gray.shape
    if min(h, w) < 64:
        return None
    x0, x1 = int(w * 0.22), int(w * 0.78)
    strip = gray[:, x0:x1].astype(np.float32)
    gy = np.abs(cv2.Sobel(strip, cv2.CV_32F, 0, 1, ksize=3)).mean(axis=1)
    gx = np.abs(cv2.Sobel(strip, cv2.CV_32F, 1, 0, ksize=3)).mean(axis=1)
    y0, y1 = int(h * 0.25), int(h * 0.75)
    score_row = gy[y0:y1] / (gx[y0:y1] + 1.0)
    if len(score_row) < 10:
        return None
    smooth = np.convolve(score_row, np.ones(7, dtype=np.float64) / 7.0, mode="same")
    peak_val = float(smooth.max())
    if peak_val < 0.95:
        return None
    peak_y = float(y0 + int(np.argmax(smooth)))
    return peak_y / float(h)


def _looks_like_union_shield(gray: np.ndarray) -> bool:
    """True when the central field has periodic vertical stripes + a mid-height banner."""
    h, w = gray.shape
    if min(h, w) < 64:
        return False
    mid = gray[int(h * 0.32) : int(h * 0.72), int(w * 0.30) : int(w * 0.70)]
    if mid.size < 200:
        return False
    gx = np.abs(cv2.Sobel(mid.astype(np.float32), cv2.CV_32F, 1, 0, ksize=3))
    gy = np.abs(cv2.Sobel(mid.astype(np.float32), cv2.CV_32F, 0, 1, ksize=3))
    stripe_ratio = float(gx.mean() / max(1.0, float(gy.mean())))
    if stripe_ratio < 1.12:
        return False
    col = gx.mean(axis=0)
    col = col - float(col.mean())
    thr = float(col.mean() + 0.55 * col.std())
    peaks = np.where(
        (col[1:-1] > col[:-2]) & (col[1:-1] > col[2:]) & (col[1:-1] > thr)
    )[0]
    # Union Shield has many vertical pales; require a clear periodic set.
    if len(peaks) < 5:
        return False
    # ONE CENT sits near mid-height when upright; reject peaks stuck on the
    # shield chief / inverted denomination which false-trigger diagonal flips.
    peak_frac = _union_shield_banner_peak_frac(gray)
    return peak_frac is not None and 0.42 <= float(peak_frac) <= 0.65


def _shield_banner_order_score(gray: np.ndarray) -> float:
    """
    Positive when text-like energy sits above a strong horizontal banner
    (E PLURIBUS UNUM above ONE CENT on an upright Shield Cent).
    """
    h, w = gray.shape
    x0, x1 = int(w * 0.22), int(w * 0.78)
    strip = gray[:, x0:x1].astype(np.float32)
    gy = np.abs(cv2.Sobel(strip, cv2.CV_32F, 0, 1, ksize=3)).mean(axis=1)
    gx = np.abs(cv2.Sobel(strip, cv2.CV_32F, 1, 0, ksize=3)).mean(axis=1)
    y0, y1 = int(h * 0.25), int(h * 0.75)
    region = np.arange(y0, y1)
    score_row = gy[y0:y1] / (gx[y0:y1] + 1.0)
    if len(score_row) < 10:
        return 0.0
    smooth = np.convolve(score_row, np.ones(7, dtype=np.float64) / 7.0, mode="same")
    peak_i = int(np.argmax(smooth))
    peak_y = int(region[peak_i])
    peak_val = float(smooth[peak_i])
    if peak_val < 0.85:
        return 0.0
    win = max(4, int(h * 0.12))
    above = float(gx[max(0, peak_y - win) : peak_y].mean()) if peak_y > 5 else 0.0
    below = float(gx[peak_y : min(h, peak_y + win)].mean()) if peak_y < h - 5 else 0.0
    return (above - below) / max(1.0, (above + below) / 2.0) * peak_val


def _score_coin_content_upright(gray: np.ndarray) -> float:
    """Higher score = more likely reading-upright for a circular coin face."""
    h, w = gray.shape
    if h < 24 or w < 24 or float(gray.std()) < 8.0:
        return 0.0
    # Mild local contrast helps washed-out copper scans without inventing edges.
    work = np.clip(gray, 0, 255).astype(np.uint8)
    work = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(work)
    gx = np.abs(cv2.Sobel(work, cv2.CV_32F, 1, 0, ksize=3))
    gy = np.abs(cv2.Sobel(work, cv2.CV_32F, 0, 1, ksize=3))
    # Upright Latin legends: vertical stems (gx) dominate horizontal bars (gy)
    stem = float(np.clip(gx - 0.55 * gy, 0.0, None).mean())
    bar = float(np.clip(gy - 0.55 * gx, 0.0, None).mean())
    anisotropy = stem / max(1.0, bar)

    # Horizontal text bands create peaked row energy from vertical edges
    row_energy = gx.mean(axis=1)
    y0, y1 = int(h * 0.12), int(h * 0.88)
    band = row_energy[y0:y1]
    band_peak = float(band.max() / max(1.0, float(band.mean())))

    # Prefer motto / UNITED STATES along the top rim (strong 180° cue).
    top = float(gx[int(h * 0.04) : int(h * 0.18), int(w * 0.15) : int(w * 0.85)].mean())
    bot = float(gx[int(h * 0.82) : int(h * 0.96), int(w * 0.15) : int(w * 0.85)].mean())
    top_bias = top / max(1.0, bot)

    # LIBERTY tends to sit on the left; date mass lower-right.
    left = float(gx[int(h * 0.35) : int(h * 0.68), int(w * 0.05) : int(w * 0.28)].mean())
    right = float(gx[int(h * 0.35) : int(h * 0.68), int(w * 0.72) : int(w * 0.95)].mean())
    left_bias = left / max(1.0, right)
    date = float(gx[int(h * 0.58) : int(h * 0.88), int(w * 0.58) : int(w * 0.92)].mean())
    date_bias = date / max(1.0, float(gx.mean()))

    # Mild lower-half bias for denomination bands (kept weak so it cannot
    # overpower the shield banner-order term on inverted reverses).
    lower = float(row_energy[int(h * 0.55) : int(h * 0.92)].mean())
    upper = float(row_energy[int(h * 0.08) : int(h * 0.42)].mean())
    lower_bias = lower / max(1.0, upper)

    # left_bias is the strongest 90° cue for Lincoln/liberty legends; top_bias alone
    # misfires when LIBERTY is stacked along the top edge of a sideways capture.
    score = (
        anisotropy * 1.20
        + band_peak * 0.70
        + top_bias * 1.00
        + left_bias * 1.15
        + date_bias * 0.45
        + lower_bias * 0.20
    )

    # Geometry extras for real US cents (shield point-down + portrait mass).
    cy, cx = (h - 1) / 2.0, (w - 1) / 2.0
    yy, xx = np.mgrid[0:h, 0:w]
    rad = np.sqrt((yy - cy) ** 2 + (xx - cx) ** 2)
    r_max = min(h, w) * 0.48
    core = (rad <= r_max * 0.55) & (rad >= r_max * 0.05)
    if int(core.sum()) >= 48:
        thr = float(np.percentile(work[core], 42))
        dark = core & (work <= thr)
        if int(dark.sum()) >= 24:
            mx = float(xx[dark].mean())
            my = float(yy[dark].mean())
            # US portraits face right; neck/date mass sits slightly low.
            score += float(np.clip((mx - cx) / r_max, -0.4, 0.5)) * 0.35
            score += float(np.clip((my - cy) / r_max, -0.4, 0.5)) * 0.30

            y0t = int(max(0, cy - 0.32 * r_max))
            y1t = int(min(h, cy + 0.48 * r_max))
            widths: list[float] = []
            y_pos: list[float] = []
            step = max(1, (y1t - y0t) // 14)
            for y in range(y0t, y1t, step):
                row = dark[y]
                if not bool(row.any()):
                    continue
                xs_row = np.flatnonzero(row)
                widths.append(float(xs_row[-1] - xs_row[0] + 1))
                y_pos.append(float(y))
            if len(widths) >= 5:
                corr = float(np.corrcoef(np.asarray(y_pos), np.asarray(widths))[0, 1])
                if np.isfinite(corr):
                    # Negative corr => tapers downward (Union Shield / chin).
                    score += float(np.clip(-corr, -0.6, 0.6)) * 0.55

    # Shield Cent 180°: E PLURIBUS UNUM must sit above the ONE CENT banner.
    if _looks_like_union_shield(work.astype(np.float32)):
        score += _shield_banner_order_score(work.astype(np.float32)) * 2.5

    return score


def _rotate_image_keep_canvas(img: Image.Image, degrees: float) -> Image.Image:
    """Rotate about center; keep original canvas size (transparent fill for RGBA)."""
    d = float(degrees) % 360.0
    if abs(d) < 0.01 or abs(d - 360.0) < 0.01:
        return img
    # Exact cardinal flips avoid interpolation/fill artifacts on square cutouts.
    if abs(d - 90.0) < 0.01:
        return img.transpose(Image.Transpose.ROTATE_90)
    if abs(d - 180.0) < 0.01:
        return img.transpose(Image.Transpose.ROTATE_180)
    if abs(d - 270.0) < 0.01:
        return img.transpose(Image.Transpose.ROTATE_270)
    fill = (0, 0, 0, 0) if img.mode == "RGBA" else (0, 0, 0)
    return img.rotate(d, resample=Image.Resampling.BICUBIC, expand=False, fillcolor=fill)


_COIN_OCR_TOP_RIM_KEYS = ("UNITED", "STATES", "AMERICA", "LIBERTY", "LIBER", "UNIT", "STAT", "AMER")
_COIN_OCR_BOT_RIM_KEYS = ("DOLLAR", "HALF", "QUARTER", "DIME", "CENT", "CENTS", "DOLL", "QUAR")
_COIN_OCR_CENTER_KEYS = (
    "INGOD",
    "WETRUST",
    "INCOD",
    "WETRUS",
    "TRUST",
    "GOD",
    "PLURIBUS",
    "PLURIB",
    "UNUM",
    "INDEPENDENCE",
    "DEPEN",
    "HALL",
    "FREEDOM",
    "FREED",
    "YEARS",
    "YEAR",
    "MONTICELLO",
    "MEMORIAL",
)


def _ocr_coin_orientation_scores(
    img: Image.Image,
) -> dict[int, tuple[float, int, bool]] | None:
    """
    Score the 4 cardinal orientations (0, 90, 180, 270 deg CCW) of a coin cutout
    using RapidOCR with ``use_cls=False`` and a horizontal-box filter.

    Returns ``{deg: (score, token_count, has_center_motto)}`` or ``None`` if OCR
    is unavailable.
    """
    try:
        from apps.vision.ocr import _get_ocr_engine
    except Exception:
        return None
    engine = _get_ocr_engine()
    if engine is None:
        return None

    def _score_candidate(candidate: Image.Image) -> tuple[float, int, bool]:
        work = candidate.convert("RGB")
        if max(work.size) > 512:
            work = work.copy()
            work.thumbnail((512, 512), Image.Resampling.BILINEAR)
        gray = ImageOps.autocontrast(ImageOps.grayscale(work), cutoff=1).convert("RGB")
        buf = io.BytesIO()
        gray.save(buf, format="JPEG", quality=88)
        payload = buf.getvalue()
        try:
            result, _ = engine(payload, use_cls=False)
        except TypeError:
            try:
                result, _ = engine(payload)
            except Exception:
                return (0.0, 0, False)
        except Exception:
            return (0.0, 0, False)
        if not result:
            return (0.0, 0, False)

        _, h_img = work.size
        total = 0.0
        token_count = 0
        has_center_motto = False
        for entry in result:
            if not isinstance(entry, (list, tuple)) or len(entry) < 3:
                continue
            box, text, raw_conf = entry[0], entry[1], entry[2]
            try:
                conf = float(raw_conf)
            except (TypeError, ValueError):
                continue
            t = str(text).strip().upper()
            if conf < 0.45 or len(t) < 2:
                continue
            compact = re.sub(r"[^A-Z0-9]", "", t)
            non_space_len = len(t.replace(" ", ""))
            if len(compact) < 2 or len(compact) < non_space_len * 0.6:
                continue
            try:
                xs = [float(pt[0]) for pt in box]
                ys = [float(pt[1]) for pt in box]
                p0, p1 = box[0], box[1]
            except (TypeError, ValueError, IndexError):
                continue
            span_x = max(xs) - min(xs)
            span_y = max(ys) - min(ys)
            # Reject vertical boxes so RapidOCR's internal 90° vertical rotation
            # cannot reward sideways rim legends.
            if span_y > span_x * 1.15:
                continue
            cy = (min(ys) + max(ys)) / (2.0 * max(1.0, float(h_img)))
            slope = abs(float(p1[1]) - float(p0[1])) / max(1.0, abs(float(p1[0]) - float(p0[0])))

            bonus = 1.0
            if re.fullmatch(r"\d{4}", compact):
                yr = int(compact)
                if 1770 <= yr <= 2035:
                    bonus = 3.0
                    if cy < 0.35:
                        bonus *= 0.25
                else:
                    # Reject inverted years such as "6102" (upside-down 2019).
                    continue
            elif any(k in compact for k in _COIN_OCR_CENTER_KEYS):
                bonus = 3.5
                has_center_motto = True
            elif any(k in compact for k in _COIN_OCR_TOP_RIM_KEYS):
                bonus = 2.8 if cy <= 0.60 else 0.35
            elif any(k in compact for k in _COIN_OCR_BOT_RIM_KEYS):
                bonus = 2.8 if cy >= 0.40 else 0.35
            elif re.search(r"(1776|19\d\d|20\d\d)", compact):
                bonus = 2.5 if cy >= 0.35 else 0.4
            elif len(compact) < 3:
                bonus = 0.25

            if slope > 0.7:
                bonus *= 0.4
            total += conf * bonus * min(10.0, float(len(compact)))
            token_count += 1
        return (total, token_count, has_center_motto)

    scores: dict[int, tuple[float, int, bool]] = {}
    for deg in (0, 90, 180, 270):
        cand = img if deg == 0 else _rotate_image_keep_canvas(img, float(deg))
        scores[deg] = _score_candidate(cand)
    return scores


def _orient_coin_content_upright(img: Image.Image) -> Image.Image:
    """
    Rotate a coin cutout to reading-upright cardinal orientation (0/90/180/270).

    1) OCR-first across the 4 cardinal rotations (``use_cls=False``) using
       horizontal-text filtering and coin legend/year position priors.
    2) Strict cardinal-only pixel-heuristic fallback when OCR is unavailable or
       inconclusive. Never spins ambiguous coins to 15° diagonals.
    """
    w, h = img.size
    if w < 64 or h < 64:
        return img

    # Stage 1: OCR across 4 cardinal rotations.
    ocr_scores = _ocr_coin_orientation_scores(img)
    if ocr_scores is not None:
        ranked = sorted(ocr_scores.items(), key=lambda kv: kv[1][0], reverse=True)
        best_d, (best_s, best_n, best_center) = ranked[0]
        sec_s = ranked[1][1][0]
        s0 = ocr_scores[0][0]
        if best_d == 0 and s0 >= 6.0:
            return img
        if best_d == 180:
            if (
                best_s >= 8.0
                and best_s >= max(s0 * 1.6, s0 + 5.0)
                and best_s >= sec_s * 1.35
            ):
                return _rotate_image_keep_canvas(img, 180.0)
        elif best_d in (90, 270):
            if (
                best_s >= 15.0
                and (best_n >= 2 or best_center)
                and best_s >= max(s0 * 1.8, s0 + 8.0)
                and best_s >= sec_s * 1.35
            ):
                return _rotate_image_keep_canvas(img, float(best_d))

    # Stage 2: Strict cardinal-only pixel heuristic fallback.
    work = img.convert("L")
    if max(work.size) > 360:
        work = work.copy()
        work.thumbnail((360, 360), Image.Resampling.BILINEAR)

    base = np.array(work, dtype=np.float32)

    def _score_quad(deg: int) -> float:
        rotated = base if deg == 0 else np.rot90(base, k=deg // 90)
        return _score_coin_content_upright(rotated)

    quadrant_scores = [(float(d), _score_quad(d)) for d in (0, 90, 180, 270)]
    quadrant_scores.sort(key=lambda t: t[1], reverse=True)
    q_best_deg, q_best_score = quadrant_scores[0]
    q_second = quadrant_scores[1][1]
    upright_score = next(s for d, s in quadrant_scores if d == 0.0)

    if (
        q_best_deg != 0.0
        and q_best_score >= 10.0
        and (q_best_score - upright_score) >= 2.5
        and (q_best_score - q_second) >= 1.5
    ):
        return _rotate_image_keep_canvas(img, q_best_deg)
    return img


def _looks_like_sideways_text_landscape(img: Image.Image) -> bool:
    """True only when a landscape frame likely contains sideways Latin text (not just borders)."""
    w, h = img.size
    if w < h * 1.15 or min(w, h) < 64:
        return False
    work = img.convert("L")
    if max(work.size) > 420:
        work = work.copy()
        work.thumbnail((420, 420), Image.Resampling.BILINEAR)
    g = np.array(work, dtype=np.float32)
    if float(g.std()) < 12.0:
        return False
    gx = np.abs(cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3))
    gy = np.abs(cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3))
    h_grad = np.clip(gx - 0.65 * gy, 0.0, None)
    v_grad = np.clip(gy - 0.65 * gx, 0.0, None)
    h_mean = float(h_grad.mean())
    v_mean = float(v_grad.mean())
    # Stricter than auto_orient_upright alone so thick card borders do not force portrait.
    if v_mean <= max(22.0, h_mean * 2.05):
        return False
    # Sideways glyph columns create peaked column energy; plain rectangles do not.
    col_energy = v_grad.mean(axis=0)
    if float(col_energy.max() / max(1.0, float(col_energy.mean()))) < 1.55:
        return False
    return True


def _score_note_content_upright(img: Image.Image) -> float:
    """
    Higher = more likely reading-upright landscape banknote.

    Cues: concentrated US-style green treasury seal on the right (face), and
    stronger denomination letterforms along the bottom edge than the top banner
    (ONE/TWO DOLLARS is larger than THE UNITED STATES OF AMERICA).
    """
    w, h = img.size
    if w < 64 or h < 32:
        return 0.0
    rgb = img.convert("RGB")
    if max(rgb.size) > 480:
        rgb = rgb.copy()
        rgb.thumbnail((480, 480), Image.Resampling.BILINEAR)
    arr = np.array(rgb, dtype=np.uint8)
    hh, ww = arr.shape[:2]
    gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY).astype(np.float32)
    hsv = cv2.cvtColor(arr, cv2.COLOR_RGB2HSV)

    score = 0.0
    # Green treasury seal is a compact right-half blob on the face — ignore
    # reverse faces where green ink floods the whole vignette.
    green = (
        (hsv[:, :, 0] >= 35)
        & (hsv[:, :, 0] <= 95)
        & (hsv[:, :, 1] >= 40)
        & (hsv[:, :, 2] >= 40)
    )
    green_frac = float(green.mean())
    if 40 <= int(green.sum()) and green_frac <= 0.08:
        xs = np.flatnonzero(green.any(axis=0))
        if len(xs) >= 2:
            gx = float(xs.mean())
            score += float(np.clip((gx - ww / 2.0) / max(1.0, ww / 2.0), -1.0, 1.0)) * 1.45

    gx = np.abs(cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3))
    top = float(gx[int(hh * 0.04) : int(hh * 0.20), int(ww * 0.08) : int(ww * 0.92)].mean())
    bot = float(gx[int(hh * 0.80) : int(hh * 0.96), int(ww * 0.08) : int(ww * 0.92)].mean())
    # Prefer larger denomination stems at the bottom.
    score += float(np.clip((bot - top) / max(1.0, (top + bot) / 2.0), -1.0, 1.0)) * 1.25
    return score


def _ocr_note_orientation_preference(img: Image.Image) -> float:
    """
    Return positive when OCR reads better upright, negative when 180° is better.
    Novelty holographic notes defeat seal/edge heuristics; readable Latin glyphs
    (PLAYBOY, $100, serials) are a reliable 0-vs-180 cue. Returns 0.0 when OCR
    is unavailable or inconclusive.
    """
    try:
        from apps.vision.ocr import _get_ocr_engine
    except Exception:
        return 0.0
    engine = _get_ocr_engine()
    if engine is None:
        return 0.0

    def _text_score(candidate: Image.Image) -> float:
        work = candidate.convert("RGB")
        if max(work.size) > 640:
            work = work.copy()
            work.thumbnail((640, 640), Image.Resampling.BILINEAR)
        buf = io.BytesIO()
        work.save(buf, format="JPEG", quality=85)
        try:
            result, _ = engine(buf.getvalue())
        except Exception:
            return 0.0
        if not result:
            return 0.0
        score = 0.0
        for entry in result:
            if not isinstance(entry, (list, tuple)) or len(entry) < 2:
                continue
            text = str(entry[1]).strip().upper()
            if len(text) < 2:
                continue
            try:
                conf = float(entry[2]) if len(entry) > 2 and entry[2] is not None else 0.7
            except (TypeError, ValueError):
                conf = 0.7
            if conf < 0.35:
                continue
            # Prefer real words / currency tokens over noise glyphs.
            bonus = 1.0
            if text in {"PLAYBOY", "CURRENCY", "FEDERAL", "RESERVE", "STATES", "DOLLAR", "DOLLARS"}:
                bonus = 3.5
            elif any(tok in text for tok in ("PLAYBOY", "CURRENCY", "DOLLAR", "FEDERAL", "RESERVE", "STATES")):
                bonus = 2.5
            elif "$" in text or text.startswith("NO") or any(ch.isdigit() for ch in text):
                bonus = 2.0
            # Upside-down OCR often mashes banner lines into one long token.
            if len(text) >= 14 and " " not in text and not text.startswith("NO"):
                bonus *= 0.35
            score += conf * bonus * min(8.0, float(len(text)))
        return score

    upright = _text_score(img)
    flipped = _text_score(img.transpose(Image.Transpose.ROTATE_180))
    if upright <= 0.0 and flipped <= 0.0:
        return 0.0
    return upright - flipped


def _orient_note_content_upright(img: Image.Image) -> Image.Image:
    """
    Banknotes are inherently landscape. Never leave them portrait — engraved
    horizontal lines frequently fool the sideways-text heuristic used for cards.
    Recover landscape via the better of 90°/270°, then allow a scored 180° flip.
    """
    w, h = img.size
    oriented = img
    if h > w * 1.15:
        # Portrait capture of a note: pick the landscape rotation that reads upright.
        cand_90 = img.transpose(Image.Transpose.ROTATE_90)
        cand_270 = img.transpose(Image.Transpose.ROTATE_270)
        s90 = _score_note_content_upright(cand_90)
        s270 = _score_note_content_upright(cand_270)
        oriented = cand_90 if s90 >= s270 else cand_270
        w, h = oriented.size

    if w <= h * 1.05 or min(w, h) < 64:
        return oriented

    upright = _score_note_content_upright(oriented)
    flipped = oriented.transpose(Image.Transpose.ROTATE_180)
    flipped_score = _score_note_content_upright(flipped)
    ocr_pref = _ocr_note_orientation_preference(oriented)

    # Very strong OCR (readable UNITED/STATES/serials) beats a misleading
    # seal/edge gradient — sideways deskewed bills can score "upright" on
    # luminance while OCR is ~20 points happier after a 180° flip.
    if ocr_pref <= -8.0:
        return flipped
    if ocr_pref >= 8.0:
        return oriented

    # Strong US seal / denomination gradient wins next (protects real banknotes).
    if flipped_score >= upright + 0.12:
        # Allow a strong OCR veto when gradient barely clears the gate.
        if ocr_pref >= 3.0 and (flipped_score - upright) < 0.25:
            return oriented
        return flipped
    if upright >= flipped_score + 0.12:
        if ocr_pref <= -3.0 and (upright - flipped_score) < 0.25:
            return flipped
        return oriented

    # Weak / tied gradient (holographic novelty): lean on OCR.
    if ocr_pref <= -0.6:
        return flipped
    if ocr_pref >= 0.6:
        return oriented
    return oriented


def _detect_note_paper_bounds(img: Image.Image) -> tuple[float, float, float, float] | None:
    """
    Find pale paper / sleeved-note bounds when Canny rectangle detection fails
    (textured carbon mats, clear sleeves, portrait captures of landscape notes).
    Returns (left, top, right, bottom) in original pixels, or None.
    """
    orig_w, orig_h = img.size
    if orig_w < 64 or orig_h < 64:
        return None

    work_max = 560.0
    scale = min(1.0, work_max / max(orig_w, orig_h))
    sw = max(32, int(round(orig_w * scale)))
    sh = max(32, int(round(orig_h * scale)))
    rgb = np.array(img.convert("RGB").resize((sw, sh), Image.Resampling.BILINEAR), dtype=np.uint8)
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)

    # Dark woven mats: subtract the border palette, then keep bright paper-like pixels.
    band = max(2, int(round(min(sw, sh) * 0.03)))
    border_mask = np.zeros((sh, sw), dtype=bool)
    border_mask[:band, :] = True
    border_mask[-band:, :] = True
    border_mask[:, :band] = True
    border_mask[:, -band:] = True
    border_med = np.median(rgb[border_mask], axis=0).astype(np.float32)
    dist = np.abs(rgb.astype(np.float32) - border_med).sum(axis=2)
    # Pale paper/sleeves (low sat) OR chromatic holographic foil (pink/gold novelty).
    # Foil must be saturated so carbon-mat weave is not treated as paper.
    pale = (hsv[:, :, 2] >= 130) & (hsv[:, :, 1] <= 110)
    foil = (hsv[:, :, 2] >= 145) & (hsv[:, :, 1] >= 45) & (hsv[:, :, 1] <= 190)
    paper = (((dist >= 55.0) & pale) | ((dist >= 70.0) & foil)).astype(np.uint8) * 255
    # Erode after open so sleeve glare bridges do not merge the note into a
    # near-square blob that fails the banknote aspect gate.
    paper = cv2.morphologyEx(paper, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    paper = cv2.erode(paper, np.ones((3, 3), np.uint8), iterations=1)
    paper = cv2.morphologyEx(paper, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))

    num_labels, _labels, stats, centroids = cv2.connectedComponentsWithStats(
        (paper > 0).astype(np.uint8), connectivity=8
    )
    if num_labels <= 1:
        return None

    best_idx = -1
    best_score = -1.0
    img_area = float(sw * sh)
    for idx in range(1, num_labels):
        area = float(stats[idx, cv2.CC_STAT_AREA])
        if area < img_area * 0.02 or area > img_area * 0.80:
            continue
        bw = int(stats[idx, cv2.CC_STAT_WIDTH])
        bh = int(stats[idx, cv2.CC_STAT_HEIGHT])
        if bw < 24 or bh < 24:
            continue
        ratio = min(bw, bh) / max(1.0, max(bw, bh))
        # Accept landscape notes and portrait (sideways) captures ~2:1–2.6:1.
        if not (0.28 <= ratio <= 0.72):
            continue
        fill = area / max(1.0, float(bw * bh))
        if fill < 0.42:
            continue
        cx = float(centroids[idx][0]) / sw
        cy = float(centroids[idx][1]) / sh
        # Strong center prior — edge glare / legs / floor vents are common false hits.
        centre = 1.0 - min(0.85, float(np.hypot(cx - 0.5, cy - 0.5)) * 1.35)
        x0 = int(stats[idx, cv2.CC_STAT_LEFT])
        y0 = int(stats[idx, cv2.CC_STAT_TOP])
        touches = (
            int(x0 <= 1)
            + int(y0 <= 1)
            + int(x0 + bw >= sw - 2)
            + int(y0 + bh >= sh - 2)
        )
        if touches >= 3:
            continue
        aspect_boost = 1.55 if 0.32 <= ratio <= 0.55 else 1.05
        score = area * (0.35 + 0.65 * centre) * aspect_boost
        score *= 0.55 if touches == 2 else 0.8 if touches == 1 else 1.0
        score *= 0.70 + 0.30 * min(1.0, fill / 0.70)
        if score > best_score:
            best_score = score
            best_idx = idx

    if best_idx < 0:
        return None

    x0 = int(stats[best_idx, cv2.CC_STAT_LEFT])
    y0 = int(stats[best_idx, cv2.CC_STAT_TOP])
    bw = int(stats[best_idx, cv2.CC_STAT_WIDTH])
    bh = int(stats[best_idx, cv2.CC_STAT_HEIGHT])

    # CLOSE morphology bridges pale paper into nearby mat glare. Tighten to the
    # dense pale core inside the winning component so desk margins drop out.
    component = (_labels == best_idx).astype(np.uint8)
    col_density = component.mean(axis=0)
    row_density = component.mean(axis=1)
    dense_cols = np.where(col_density >= 0.35)[0]
    dense_rows = np.where(row_density >= 0.35)[0]
    if dense_cols.size >= 8 and dense_rows.size >= 8:
        x0 = int(dense_cols[0])
        y0 = int(dense_rows[0])
        bw = int(dense_cols[-1] - dense_cols[0] + 1)
        bh = int(dense_rows[-1] - dense_rows[0] + 1)

    # Tiny pad so sleeve edges / serials survive, without pulling carbon mat back in.
    pad_x = max(1.0, bw * 0.012)
    pad_y = max(1.0, bh * 0.012)
    left = max(0.0, (x0 - pad_x) / scale)
    top = max(0.0, (y0 - pad_y) / scale)
    right = min(float(orig_w), (x0 + bw + pad_x) / scale)
    bottom = min(float(orig_h), (y0 + bh + pad_y) / scale)
    if (right - left) < 48 or (bottom - top) < 48:  # pragma: no cover — synthetic CC mocks rarely shrink this far
        return None  # pragma: no cover
    return (left, top, right, bottom)


def _ocr_bar_orientation_scores(
    img: Image.Image,
) -> dict[int, tuple[float, int, int]] | None:
    """
    Score the 4 cardinal orientations (0, 90, 180, 270 deg CCW) of a bullion bar/assay
    card cutout using RapidOCR with ``use_cls=False`` and a horizontal-box filter.

    Returns ``{deg: (score, token_count, char_count)}`` or ``None`` if OCR is unavailable.
    """
    try:
        from apps.vision.ocr import _get_ocr_engine
    except Exception:
        return None
    engine = _get_ocr_engine()
    if engine is None:
        return None

    def _score_candidate(candidate: Image.Image) -> tuple[float, int, int]:
        work = candidate.convert("RGB")
        if max(work.size) > 512:
            work = work.copy()
            work.thumbnail((512, 512), Image.Resampling.BILINEAR)
        gray = ImageOps.autocontrast(ImageOps.grayscale(work), cutoff=1).convert("RGB")
        buf = io.BytesIO()
        gray.save(buf, format="JPEG", quality=88)
        payload = buf.getvalue()
        try:
            result, _ = engine(payload, use_cls=False)
        except TypeError:
            try:
                result, _ = engine(payload)
            except Exception:
                return (0.0, 0, 0)
        except Exception:
            return (0.0, 0, 0)
        if not result:
            return (0.0, 0, 0)

        total = 0.0
        tokens = 0
        chars = 0
        for entry in result:
            if not isinstance(entry, (list, tuple)) or len(entry) < 3:
                continue
            box, text, raw_conf = entry[0], entry[1], entry[2]
            try:
                conf = float(raw_conf)
            except (TypeError, ValueError):
                continue
            t = str(text).strip().upper()
            if conf < 0.45 or len(t) < 2:
                continue
            compact = re.sub(r"[^A-Z0-9]", "", t)
            if len(compact) < 2:
                continue
            try:
                xs = [float(pt[0]) for pt in box]
                ys = [float(pt[1]) for pt in box]
            except (TypeError, ValueError, IndexError):
                continue
            span_x = max(xs) - min(xs)
            span_y = max(ys) - min(ys)
            if span_y > span_x * 1.15:
                continue
            bonus = 1.0
            if any(
                kw in t
                for kw in (
                    "FINE",
                    "SILVER",
                    "GOLD",
                    "TITANIUM",
                    "COPPER",
                    "PLATINUM",
                    "PALLADIUM",
                    "OUNCE",
                    "TROY",
                    "GRAM",
                    "SUISSE",
                    "VALCAMBI",
                    "PAMP",
                    "GEIGER",
                    "CERTIFICATE",
                    "ASSAY",
                    "999",
                    "1000G",
                    "1OZ",
                    "GRADE",
                )
            ):
                bonus = 1.6
            total += conf * min(len(compact), 14) * bonus
            tokens += 1
            chars += len(compact)
        return (total, tokens, chars)

    scores: dict[int, tuple[float, int, int]] = {}
    for deg in (0, 90, 180, 270):
        rotated = img if deg == 0 else img.rotate(deg, expand=True)
        scores[deg] = _score_candidate(rotated)
    return scores


def _orient_bar_content_upright(img: Image.Image) -> Image.Image:
    """
    Rotate a bullion bar or assay card to upright reading orientation using 4-way OCR.
    Never flips 180° on raw brightness (metallic specular glare flips upright bars).
    """
    w, h = img.size
    if min(w, h) < 48:
        return img
    scores = _ocr_bar_orientation_scores(img)
    if not scores:
        return img
    base_score, _base_toks, _base_chars = scores.get(0, (0.0, 0, 0))
    best_deg = 0
    best_score = base_score
    for deg in (90, 180, 270):
        sc, toks, chars = scores.get(deg, (0.0, 0, 0))
        if toks < 2 and chars < 6:
            continue
        if sc > best_score and sc >= max(base_score * 1.35, 3.0):
            best_score = sc
            best_deg = deg
    if best_deg == 0:
        return img
    return img.rotate(best_deg, expand=True)


def _orient_rect_content_upright(
    img: Image.Image, *, shape_hint: str | None = None
) -> Image.Image:
    """Upright rectangular subjects (cards/slabs), including 180° when needed."""
    if shape_hint == "bar":
        return _orient_bar_content_upright(img)

    w, h = img.size
    oriented = img
    # Only landscape→portrait when sideways-text confidence is high (protects landscape cards).
    if w > h * 1.15 and _looks_like_sideways_text_landscape(img):
        oriented = auto_orient_upright(img)

    ow, oh = oriented.size
    if oh < ow * 1.05 or min(ow, oh) < 64:
        return oriented

    if shape_hint == "slab":
        # Never flip a coin slab 180° on raw top/bottom luminance: dark/colored grader
        # labels, slab backs, and uncropped frames are often darker at the top than the
        # bottom. Only flip 180° when the coin is clearly in the upper half (upside-down
        # slab) and lands in the lower half after a 180° rotation.
        if detect_coin_in_slab(oriented) is None:
            flipped = oriented.transpose(Image.Transpose.ROTATE_180)
            if detect_coin_in_slab(flipped) is not None:
                return flipped
        return oriented

    work = oriented.convert("L")
    alpha = oriented.getchannel("A") if oriented.mode == "RGBA" else None
    if max(work.size) > 420:
        work = work.copy()
        work.thumbnail((420, 420), Image.Resampling.BILINEAR)
        if alpha is not None:
            alpha = alpha.copy()
            alpha.thumbnail((420, 420), Image.Resampling.BILINEAR)
    g = np.array(work, dtype=np.float32)
    hh = g.shape[0]
    top_slice = g[int(hh * 0.05) : int(hh * 0.22), :]
    bot_slice = g[int(hh * 0.78) : int(hh * 0.95), :]
    if alpha is not None:
        a = np.array(alpha, dtype=np.uint8)
        top_mask = a[int(hh * 0.05) : int(hh * 0.22), :] > 128
        bot_mask = a[int(hh * 0.78) : int(hh * 0.95), :] > 128
        top_lum = float(top_slice[top_mask].mean()) if bool(top_mask.any()) else float(top_slice.mean())
        bottom_lum = float(bot_slice[bot_mask].mean()) if bool(bot_mask.any()) else float(bot_slice.mean())
    else:
        # Prefer a brighter top band (common card name/header bars). Edge density alone
        # mis-fires when the body has dense glyph stems and the header is a flat white slab.
        top_lum = float(top_slice.mean())
        bottom_lum = float(bot_slice.mean())
    if bottom_lum > top_lum * 1.22:
        # After a 180° flip the old bottom band becomes the top band, so it is by
        # construction brighter than the old top band; no re-measurement is needed.
        return oriented.transpose(Image.Transpose.ROTATE_180)
    return oriented


def ensure_content_upright(img: Image.Image, *, shape_hint: str | None = None) -> Image.Image:
    """
    Rotate isolated subjects to a content-upright reading orientation.
    Coins use 4-way legend/portrait scoring with a confidence gate; rectangular
    subjects reuse typography anisotropy plus optional 180° correction.
    """
    hint = (shape_hint or "").lower() or None
    if hint == "coin":
        return _orient_coin_content_upright(img)
    if hint == "note":
        return _orient_note_content_upright(img)
    if hint == "bar":
        return _orient_bar_content_upright(img)
    if hint in ("rect", "slab", None):
        return _orient_rect_content_upright(img, shape_hint=hint)
    return auto_orient_upright(img)


def _strip_image_metadata(img: Image.Image) -> Image.Image:
    """Return a pixel-identical image copy with all EXIF, GPS, XMP, and comment metadata stripped."""
    return strip_image_metadata(img)


def _encode_processed_image(
    img: Image.Image,
    *,
    orig_format: str = "PNG",
    force_png: bool = False,
) -> tuple[bytes, int, int, str]:
    del orig_format
    out = io.BytesIO()
    if img.mode == "RGBA" or force_png:
        clean = _strip_image_metadata(img)
        clean.save(out, format="PNG", optimize=True)
        ext = "png"
    else:
        clean = _strip_image_metadata(img.convert("RGB"))
        clean.save(out, format="WEBP", quality=82, method=5)
        ext = "webp"
    width, height = img.size
    return out.getvalue(), width, height, ext


def generate_image_thumbnail(
    raw_or_processed_bytes: bytes,
    *,
    max_dimension: int = 720,
    quality: int = 85,
) -> tuple[bytes, int, int, str]:
    """Generate a compact WebP thumbnail (longest edge <= max_dimension) with metadata stripped."""
    with Image.open(io.BytesIO(raw_or_processed_bytes)) as opened:
        img = ImageOps.exif_transpose(opened)
        if max(img.size) > max_dimension:
            img.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        target = _strip_image_metadata(
            img.convert("RGBA") if img.mode in ("RGBA", "LA") else img.convert("RGB")
        )
        target.save(out, format="WEBP", quality=quality, method=5)
        width, height = target.size
        return out.getvalue(), width, height, "webp"


_RECT_CORNER_RATIOS = {
    "bar": 0.075,
    "note": 0.015,
    "rect": 0.04,
}


def _collect_card_rect_candidates(
    edge_map: np.ndarray,
    closed_map: np.ndarray,
    sw: int,
    sh: int,
    scale: float,
) -> list[dict[str, Any]]:
    """Collect qualifying rectangular contour candidates with base edge scores."""
    edge_support = cv2.dilate(edge_map, np.ones((5, 5), np.uint8))
    contours, _ = cv2.findContours(closed_map, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    work_area = float(sw * sh)
    candidates: list[dict[str, Any]] = []

    for cnt in contours:
        rect = cv2.minAreaRect(cnt)
        (cx, cy), (rw, rh), angle = rect
        if rw < 28 or rh < 28:
            continue
        rect_area = float(rw * rh)
        # Cards often fill only ~8–15% of a phone still (Hurts desk photo ~8%).
        # Keep a low floor so the outer white border can compete with the art panel.
        if rect_area < work_area * 0.045 or rect_area > work_area * 0.96:
            continue
        hull_area = float(cv2.contourArea(cv2.convexHull(cnt)))
        extent = hull_area / max(1.0, rect_area)
        if extent < 0.78:
            continue

        box = cv2.boxPoints(rect)
        if any(
            pt[0] < -sw * 0.05 or pt[0] > sw * 1.05 or pt[1] < -sh * 0.05 or pt[1] > sh * 1.05
            for pt in box
        ):
            continue
        touching = sum(
            1
            for pt in box
            if pt[0] <= 2 or pt[0] >= sw - 3 or pt[1] <= 2 or pt[1] >= sh - 3
        )
        if touching >= 4 and rect_area > work_area * 0.95:
            continue

        side_covs: list[float] = []
        for i in range(4):
            p1 = box[i]
            p2 = box[(i + 1) % 4]
            ts = np.linspace(0.08, 0.92, 24)
            xs = np.clip(np.round(p1[0] + ts * (p2[0] - p1[0])).astype(int), 0, sw - 1)
            ys = np.clip(np.round(p1[1] + ts * (p2[1] - p1[1])).astype(int), 0, sh - 1)
            side_covs.append(float((edge_support[ys, xs] > 0).mean()))

        # Slightly softer mean so thin white TCG borders on dark desks survive.
        if min(side_covs) < 0.28 or float(np.mean(side_covs)) < 0.48:
            continue

        touch_penalty = 0.25 if touching >= 2 else (0.7 if touching == 1 else 1.0)
        edge_mean = float(np.mean(side_covs))
        base_score = float(np.sqrt(rect_area)) * extent * edge_mean * touch_penalty
        candidates.append(
            {
                "rect": (
                    float(cx) / scale,
                    float(cy) / scale,
                    float(rw) / scale,
                    float(rh) / scale,
                    float(angle),
                ),
                "work_area": rect_area,
                "extent": extent,
                "edge_mean": edge_mean,
                "touch_penalty": touch_penalty,
                "base_score": base_score,
            }
        )
    return candidates


def _oriented_rect_wh(rw: float, rh: float, angle: float) -> tuple[float, float]:
    """
    Normalize minAreaRect width/height into image-axis width/height.
    OpenCV may swap rw/rh depending on angle; map to axis-aligned extents.
    """
    box = cv2.boxPoints(((0.0, 0.0), (float(rw), float(rh)), float(angle)))
    aa_w = float(box[:, 0].max() - box[:, 0].min())
    aa_h = float(box[:, 1].max() - box[:, 1].min())
    return max(1.0, aa_w), max(1.0, aa_h)


def _card_aspect_prior(rw: float, rh: float, angle: float, shape_hint: str | None) -> float:
    """Boost TCG/slab/note/bar-like aspects; demote inner printed panels."""
    if shape_hint not in ("rect", "slab", "note", "bar"):
        return 1.0
    eff_w, eff_h = _oriented_rect_wh(rw, rh, angle)
    short = min(eff_w, eff_h)
    long = max(eff_w, eff_h)
    ratio = short / max(1.0, long)
    portrait = eff_h >= eff_w * 0.98
    if shape_hint == "bar":
        # Mint bars are rectangles (portrait poured bars or landscape 1 oz plates).
        # Prefer clear rectangles; demote near-perfect squares that are usually coins.
        if 0.35 <= ratio <= 0.85:
            return 1.55
        if 0.85 < ratio <= 0.95:
            return 1.15
        if ratio > 0.95:
            return 0.65
        return 1.0
    if shape_hint == "note":
        # US / world notes are landscape ~2.0–2.6:1. Demote portrait frames and
        # near-square inner panels that Canny prefers on engraved currency.
        landscape = eff_w > eff_h * 1.05
        if landscape and 0.32 <= ratio <= 0.55:
            return 1.75
        if landscape and 0.55 < ratio <= 0.72:
            return 1.25
        if portrait:
            return 0.40
        if ratio > 0.85:
            return 0.45
        return 1.0
    if shape_hint == "slab":
        # Prefer full coin-holder outline over the near-square inner coin window.
        # A portrait strip narrower than ~0.46 is a plastic edge or barcode column.
        if portrait and ratio < 0.46:
            return 0.15
        if portrait and 0.40 <= ratio <= 0.72:
            return 1.6
        if portrait and 0.72 < ratio <= 0.85:
            return 1.25
        if ratio > 0.85:
            return 0.55  # demote coin-window / gasket squares
        if not portrait and ratio < 0.85:
            return 0.45
        return 1.0
    # Trading cards (shape_hint=rect): standard TCG is ~2.5×3.5 → ratio ~0.71.
    # Tall Frack-style packs sit near ~0.53. Only demote hard below ~0.50
    # (clipped borders / art strips — Hurts vault crop was 0.47).
    if portrait and 0.58 <= ratio <= 0.82:
        return 1.45
    if portrait and ratio < 0.50:
        return 0.20
    if portrait and 0.50 <= ratio < 0.58:
        return 0.95
    if 0.82 <= ratio <= 1.0:
        return 0.70  # near-square metal windows lose to the outer pack
    if not portrait and ratio < 0.85:
        return 0.5
    return 1.0  # pragma: no cover — ratio ≤ 1.0 always hits the 0.82–1.0 branch above


def _select_card_rect_candidate(
    candidates: list[dict[str, Any]],
    *,
    shape_hint: str | None = None,
) -> tuple[tuple[float, float, float, float, float] | None, float]:
    """Pick the best rectangle, applying outer-card/note priors for rect/slab/note hints."""
    if not candidates:
        return None, -1.0

    if shape_hint not in ("rect", "slab", "note", "bar"):
        best = max(candidates, key=lambda c: float(c["base_score"]))
        return best["rect"], float(best["base_score"])

    max_area = max(float(c["work_area"]) for c in candidates)
    # Slab holders: accept slightly smaller outer candidates so faint clear-plastic
    # borders still beat the high-contrast inner coin window.
    # Notes: accept even smaller outers — physical paper edge is often softer than
    # the engraved portrait / treasury frame.
    if shape_hint == "slab":
        outer_area_floor = 0.35
    elif shape_hint == "note":
        outer_area_floor = 0.30
    elif shape_hint == "bar":
        outer_area_floor = 0.40
    else:
        outer_area_floor = 0.50
    portrait_outers: list[dict[str, Any]] = []
    landscape_note_outers: list[dict[str, Any]] = []
    # Cards need the full outline (TCG ~0.71, taller Frack packs ~0.53).
    # Slabs may be a bit taller/narrower.
    portrait_ratio_floor = 0.50 if shape_hint == "rect" else 0.40
    for c in candidates:
        _cx, _cy, rw, rh, ang = c["rect"]
        eff_w, eff_h = _oriented_rect_wh(rw, rh, ang)
        ratio = min(eff_w, eff_h) / max(1.0, max(eff_w, eff_h))
        area = float(c["work_area"])
        if (
            eff_h >= eff_w * 0.98
            and portrait_ratio_floor <= ratio <= 0.85
            and area >= max_area * outer_area_floor
        ):
            portrait_outers.append(c)
        if (
            shape_hint == "note"
            and eff_w > eff_h * 1.05
            and 0.30 <= ratio <= 0.72
            and area >= max_area * outer_area_floor
        ):
            landscape_note_outers.append(c)
    has_portrait_outer = bool(portrait_outers)
    has_note_outer = bool(landscape_note_outers)

    best_rect: tuple[float, float, float, float, float] | None = None
    best_score = -1.0
    best_area = 0.0
    for c in candidates:
        cx, cy, rw, rh, angle = c["rect"]
        area = float(c["work_area"])
        # Prefer area^0.75 over sqrt(area) for outer cards
        area_boost = area ** 0.25  # converts sqrt(area) base → area^0.75
        prior = _card_aspect_prior(rw, rh, angle, shape_hint)
        score = float(c["base_score"]) * area_boost * prior

        eff_w, eff_h = _oriented_rect_wh(rw, rh, angle)
        is_landscape = eff_w > eff_h * 1.05
        ratio = min(eff_w, eff_h) / max(1.0, max(eff_w, eff_h))
        if has_note_outer and (not is_landscape or ratio > 0.78) and area < max_area * 0.70:
            score *= 0.22  # demote portrait / near-square inner currency panels
        elif has_portrait_outer and is_landscape and area < max_area * 0.55:
            score *= 0.2
        elif has_portrait_outer and shape_hint == "slab" and ratio > 0.85 and area < max_area * 0.70:
            score *= 0.25  # demote near-square coin windows when a tall outer exists
        elif shape_hint == "rect" and ratio < 0.50:
            score *= 0.18  # demote tall art-panel / jersey strips that cut card borders
        elif (
            has_portrait_outer
            and shape_hint == "rect"
            and ratio > 0.85
            and area < max_area * 0.55
        ):
            score *= 0.25  # demote near-square metal windows when a tall outer pack exists
        elif area < max_area * 0.45 and ratio < 0.85:
            score *= 0.35

        if score > best_score:
            best_score = score
            best_rect = (cx, cy, rw, rh, angle)
            best_area = area

    # Reject a remaining small inset when a preferred outer silhouette exists
    if best_rect is not None and has_note_outer:
        _cx, _cy, rw, rh, ang = best_rect
        eff_w, eff_h = _oriented_rect_wh(rw, rh, ang)
        ratio = min(eff_w, eff_h) / max(1.0, max(eff_w, eff_h))
        if (eff_h >= eff_w * 0.98 and best_area < max_area * 0.70) or (
            ratio > 0.78 and best_area < max_area * 0.70
        ):
            outer = max(landscape_note_outers, key=lambda c: float(c["work_area"]))
            return (
                outer["rect"],
                float(outer["base_score"]) * (float(outer["work_area"]) ** 0.25) * 1.75,
            )

    if best_rect is not None and has_portrait_outer:
        _cx, _cy, rw, rh, ang = best_rect
        eff_w, eff_h = _oriented_rect_wh(rw, rh, ang)
        ratio = min(eff_w, eff_h) / max(1.0, max(eff_w, eff_h))
        if (eff_w > eff_h * 1.05 and best_area < max_area * 0.55) or (
            shape_hint == "slab" and ratio > 0.85 and best_area < max_area * 0.70
        ):
            outer = max(portrait_outers, key=lambda c: float(c["work_area"]))
            return (
                outer["rect"],
                float(outer["base_score"]) * (float(outer["work_area"]) ** 0.25) * 1.45,
            )

    # PSA label / barcode bands are landscape strips (~0.25). Prefer no rect over
    # that strip so isolation can fall back to a dark-backdrop full-holder crop.
    if best_rect is not None and shape_hint == "slab":
        _cx, _cy, rw, rh, ang = best_rect
        eff_w, eff_h = _oriented_rect_wh(rw, rh, ang)
        ratio = min(eff_w, eff_h) / max(1.0, max(eff_w, eff_h))
        if ratio < 0.46 or eff_h < eff_w * 1.05:
            return None, -1.0

    return best_rect, best_score


def _best_card_rect_from_contours(
    edge_map: np.ndarray,
    closed_map: np.ndarray,
    sw: int,
    sh: int,
    scale: float,
    shape_hint: str | None = None,
) -> tuple[tuple[float, float, float, float, float] | None, float]:
    """Score rectangular contours from an edge map and return (rect, score)."""
    candidates = _collect_card_rect_candidates(edge_map, closed_map, sw, sh, scale)
    return _select_card_rect_candidate(candidates, shape_hint=shape_hint)


def detect_card_rectangle(
    img: Image.Image,
    shape_hint: str | None = None,
) -> tuple[float, float, float, float, float] | None:
    """
    Detect an opaque rectangular card, assay pack, graded slab, proof set, or banknote
    directly from multi-channel edge contours before running pixel-level GrabCut.
    Returns (cx, cy, rw, rh, angle) in original image pixel coordinates, or None.
    When shape_hint is rect/slab, prefers outer card-like aspects over inner text panels.
    """
    orig_w, orig_h = img.size
    if orig_w < 48 or orig_h < 48:
        return None

    work_max = 560.0
    scale = min(1.0, work_max / max(orig_w, orig_h))
    sw = max(32, int(round(orig_w * scale)))
    sh = max(32, int(round(orig_h * scale)))

    rgb = np.array(img.convert("RGB").resize((sw, sh), Image.Resampling.BILINEAR))
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)

    sharp_edges = cv2.Canny(cv2.GaussianBlur(clahe, (5, 5), 1.0), 40, 120)
    for ch in range(3):
        ch_blur = cv2.GaussianBlur(lab[:, :, ch], (5, 5), 1.0)
        sharp_edges = np.maximum(sharp_edges, cv2.Canny(ch_blur, 35, 110))
    sharp_closed = cv2.morphologyEx(
        cv2.dilate(sharp_edges, np.ones((3, 3), np.uint8)),
        cv2.MORPH_CLOSE,
        np.ones((7, 7), np.uint8),
    )
    all_cands = _collect_card_rect_candidates(sharp_edges, sharp_closed, sw, sh, scale)

    # Bilateral-filtered pass suppresses woven mat texture (e.g. carbon fiber under
    # glare) that otherwise merges with the subject in the dilated CLAHE pass.
    smooth_lab = cv2.cvtColor(cv2.bilateralFilter(bgr, 9, 60, 60), cv2.COLOR_BGR2LAB)
    smooth_edges = np.zeros((sh, sw), dtype=np.uint8)
    for ch in range(3):
        smooth_edges = np.maximum(smooth_edges, cv2.Canny(smooth_lab[:, :, ch], 35, 105))
    smooth_closed = cv2.morphologyEx(smooth_edges, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    all_cands.extend(_collect_card_rect_candidates(smooth_edges, smooth_closed, sw, sh, scale))

    # Low-contrast smoothed-CLAHE pass catches dark-on-dark slab outlines while
    # suppressing fine carbon-fiber weave texture.
    smooth_clahe = cv2.bilateralFilter(clahe, 9, 55, 55)
    clahe_edges = cv2.Canny(smooth_clahe, 24, 72)
    clahe_closed = cv2.morphologyEx(clahe_edges, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    all_cands.extend(_collect_card_rect_candidates(clahe_edges, clahe_closed, sw, sh, scale))

    best_rect, _best_score = _select_card_rect_candidate(all_cands, shape_hint=shape_hint)
    return best_rect


def _remove_background_grabcut_guarded(img: Image.Image) -> tuple[Image.Image, bool]:
    """
    Run _remove_background_grabcut and validate that the resulting mask is a coherent,
    non-fragmented subject. Returns (rgba_image, used_grabcut).
    """
    rgba = _remove_background_grabcut(img)
    arr = np.array(rgba)
    alpha = arr[:, :, 3]
    fg = (alpha > 128).astype(np.uint8)
    h, w = fg.shape
    fg_area = int(fg.sum())
    if fg_area < w * h * 0.04 or fg_area > w * h * 0.95:
        return img.convert("RGBA"), False

    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
    if num_labels <= 1:
        return img.convert("RGBA"), False
    largest_idx = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    largest_area = int(stats[largest_idx, cv2.CC_STAT_AREA])
    bw = int(stats[largest_idx, cv2.CC_STAT_WIDTH])
    bh = int(stats[largest_idx, cv2.CC_STAT_HEIGHT])
    bbox_fill = largest_area / max(1, bw * bh)
    comp_mask = (labels == largest_idx).astype(np.uint8)
    comp_cnts, _ = cv2.findContours(comp_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    hull_area = float(cv2.contourArea(cv2.convexHull(comp_cnts[0]))) if comp_cnts else float(largest_area)
    solidity = largest_area / max(1.0, hull_area)
    if largest_area < fg_area * 0.70 or bbox_fill < 0.55 or solidity < 0.90:
        return img.convert("RGBA"), False

    return rgba, True


def _is_embedded_coin_in_card(img: Image.Image, circle: tuple[int, int, int]) -> bool:
    """
    Return True when a detected circle is a small coin embedded inside an assay card,
    CoA card, or proof set (surrounded by colorful artwork/text rather than a uniform desk).
    """
    orig_w, orig_h = img.size
    cx, cy, r = circle
    if r <= 0 or orig_w < 64 or orig_h < 64:
        return False
    if r >= 0.16 * min(orig_w, orig_h) and (2 * r) >= 200:
        return False

    work_max = 480.0
    scale = min(1.0, work_max / max(orig_w, orig_h))
    sw = max(32, int(round(orig_w * scale)))
    sh = max(32, int(round(orig_h * scale)))
    rgb = np.array(img.convert("RGB").resize((sw, sh), Image.Resampling.BILINEAR))
    lab = cv2.cvtColor(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), cv2.COLOR_BGR2LAB).astype(np.float32)

    yy, xx = np.ogrid[:sh, :sw]
    dist = np.sqrt((xx - cx * scale) ** 2 + (yy - cy * scale) ** 2)
    rs = r * scale
    annulus = (dist >= 1.45 * rs) & (dist <= 2.8 * rs)
    if int(annulus.sum()) < 32:
        return False

    lab_std = float(np.linalg.norm(lab[annulus].std(axis=0)))
    luma_vals = lab[:, :, 0][annulus]
    luma_spread = float(np.percentile(luma_vals, 95) - np.percentile(luma_vals, 5))
    return lab_std >= 15.0 or luma_spread >= 65.0


def _rect_is_near_square(rect: tuple[float, float, float, float, float]) -> bool:
    """True for a 2x2-like holder. Trading cards and assay cards are wider."""
    return _rect_aspect(rect) <= 1.18


def _circle_centered_in_rect(
    circle: tuple[int, int, int],
    rect: tuple[float, float, float, float, float],
) -> bool:
    cx, cy, _r = circle
    left, top, right, bottom = _rotated_rect_bounds(rect)
    bw = right - left
    bh = bottom - top
    if bw < 1.0 or bh < 1.0:
        return False
    return abs(cx - (left + right) / 2.0) <= 0.2 * bw and abs(cy - (top + bottom) / 2.0) <= 0.2 * bh


def _is_double_pocket_flip_circle(
    circle: tuple[int, int, int],
    rect: tuple[float, float, float, float, float],
) -> bool:
    """True when a coin circle sits in one half of an unfolded ~2:1 double-pocket 2x2 flip."""
    aspect = _rect_aspect(rect)
    if aspect < 1.65 or aspect > 2.35:
        return False
    cx, cy, _r = circle
    left, top, right, bottom = _rotated_rect_bounds(rect)
    bw = right - left
    bh = bottom - top
    if bw < 1.0 or bh < 1.0:
        return False
    if bw >= bh:
        in_y = abs(cy - (top + bottom) / 2.0) <= 0.25 * bh
        in_left = abs(cx - (left + 0.25 * bw)) <= 0.20 * bw
        in_right = abs(cx - (left + 0.75 * bw)) <= 0.20 * bw
        return in_y and (in_left or in_right)
    in_x = abs(cx - (left + right) / 2.0) <= 0.25 * bw
    in_top = abs(cy - (top + 0.25 * bh)) <= 0.20 * bh
    in_bot = abs(cy - (top + 0.75 * bh)) <= 0.20 * bh
    return in_x and (in_top or in_bot)


def _prefer_centered_circle(
    circle: tuple[int, int, int] | None,
    card_rect: tuple[float, float, float, float, float] | None,
) -> bool:
    """A centered coin inside a near-square or double-pocket 2x2 holder is the subject even when small."""
    if circle is None or card_rect is None:
        return False
    return (
        (_rect_is_near_square(card_rect) and _circle_centered_in_rect(circle, card_rect))
        or _is_double_pocket_flip_circle(circle, card_rect)
    )


def _annulus_median_saturation(img: Image.Image, circle: tuple[int, int, int]) -> float:
    """Median HSV saturation in the ring around a circle. Tan cardboard is low; assay ink is not."""
    orig_w, orig_h = img.size
    cx, cy, r = circle
    if r <= 0 or orig_w < 16 or orig_h < 16:
        return 255.0
    work_max = 480.0
    scale = min(1.0, work_max / max(orig_w, orig_h))
    sw = max(32, int(round(orig_w * scale)))
    sh = max(32, int(round(orig_h * scale)))
    rgb = np.array(img.convert("RGB").resize((sw, sh), Image.Resampling.BILINEAR))
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    yy, xx = np.ogrid[:sh, :sw]
    dist = np.sqrt((xx - cx * scale) ** 2 + (yy - cy * scale) ** 2)
    rs = max(1.0, r * scale)
    annulus = (dist >= 1.45 * rs) & (dist <= 2.8 * rs)
    if int(annulus.sum()) < 32:
        return 255.0
    return float(np.median(hsv[:, :, 1][annulus]))


def _keep_circle_in_tan_flip(
    img: Image.Image,
    circle: tuple[int, int, int] | None,
    card_rect: tuple[float, float, float, float, float] | None,
) -> bool:
    """Handwriting on tan cardboard is not an assay card. A wide colorful card still is."""
    if not _prefer_centered_circle(circle, card_rect) or circle is None:
        return False
    return _annulus_median_saturation(img, circle) <= 90.0


AUTO_CROP_PADDING_RATIO = 0.06
AUTO_CROP_MAX_KEEP_RATIO = 0.90
AUTO_CROP_MIN_SUBJECT_RATIO = 0.03


def _rotated_rect_bounds(
    rect: tuple[float, float, float, float, float],
) -> tuple[float, float, float, float]:
    """Axis-aligned (left, top, right, bottom) bounds of an oriented rectangle."""
    cx, cy, rw, rh, angle = rect
    pts = cv2.boxPoints(((float(cx), float(cy)), (float(rw), float(rh)), float(angle)))
    return float(pts[:, 0].min()), float(pts[:, 1].min()), float(pts[:, 0].max()), float(pts[:, 1].max())


def _axis_aligned_rect_from_bounds(
    bounds: tuple[float, float, float, float],
) -> tuple[float, float, float, float, float]:
    """Convert (left, top, right, bottom) into an oriented-rect tuple with angle 0."""
    left, top, right, bottom = bounds
    return (
        (left + right) / 2.0,
        (top + bottom) / 2.0,
        max(1.0, right - left),
        max(1.0, bottom - top),
        0.0,
    )


def _prefer_outer_note_rect(
    img: Image.Image,
    card_rect: tuple[float, float, float, float, float] | None,
) -> tuple[float, float, float, float, float] | None:
    """
    Prefer the full paper note outline over an inner engraved frame.

    Banknotes (especially US $1/$2) have high-contrast portrait panels that
    outscore the softer physical paper edge. When a salient subject substantially
    encloses the detected card rect, expand to the salient outer bounds.
    """
    if card_rect is None:
        return None
    card_bounds = _rotated_rect_bounds(card_rect)
    salient = _detect_salient_subject_bounds(img)
    if salient is None:
        return card_rect

    c_area = max(1.0, (card_bounds[2] - card_bounds[0]) * (card_bounds[3] - card_bounds[1]))
    s_area = max(1.0, (salient[2] - salient[0]) * (salient[3] - salient[1]))
    ix = max(0.0, min(card_bounds[2], salient[2]) - max(card_bounds[0], salient[0]))
    iy = max(0.0, min(card_bounds[3], salient[3]) - max(card_bounds[1], salient[1]))
    enclosed = (ix * iy) >= 0.80 * c_area and c_area < 0.70 * s_area

    eff_w, eff_h = _oriented_rect_wh(card_rect[2], card_rect[3], card_rect[4])
    card_ratio = min(eff_w, eff_h) / max(1.0, max(eff_w, eff_h))
    card_landscape = eff_w > eff_h * 1.05
    s_w = max(1.0, salient[2] - salient[0])
    s_h = max(1.0, salient[3] - salient[1])
    s_ratio = min(s_w, s_h) / max(s_w, s_h)
    salient_note_like = s_w > s_h * 1.05 and 0.30 <= s_ratio <= 0.72

    # Only expand when the outer salient region itself looks like a banknote.
    # Expanding into a near-square desk+note blob (carbon mats) is what left
    # Playboy novelty fronts looking "loose" with woven mat above the bill.
    if salient_note_like and (enclosed or (not card_landscape or card_ratio > 0.78)):
        return _axis_aligned_rect_from_bounds(salient)
    return card_rect


def _detect_salient_subject_bounds(img: Image.Image) -> tuple[float, float, float, float] | None:
    """
    Fallback subject bounding-box detector using border RGB palette k-means
    and adaptive Sobel luma saliency. Handles textured/woven mats (e.g. carbon
    fiber) where Canny edge contours merge with the background pattern.
    Returns (left, top, right, bottom) in original image pixels, or None.
    """
    orig_w, orig_h = img.size
    if orig_w < 64 or orig_h < 64:
        return None

    work_max = 256.0
    scale = min(1.0, work_max / max(orig_w, orig_h))
    sw = max(16, int(round(orig_w * scale)))
    sh = max(16, int(round(orig_h * scale)))

    rgb_raw = np.array(img.convert("RGB").resize((sw, sh), Image.Resampling.BILINEAR), dtype=np.float32)
    # Light spatial smoothing suppresses high-frequency mat weave (e.g. carbon fiber)
    # before border palette clustering and foreground distance scoring.
    rgb = cv2.GaussianBlur(rgb_raw, (3, 3), 0.9)

    band = max(2, int(round(min(sw, sh) * 0.03)))
    border_mask = np.zeros((sh, sw), dtype=bool)
    border_mask[:band, :] = True
    border_mask[-band:, :] = True
    border_mask[:, :band] = True
    border_mask[:, -band:] = True

    border_pts = rgb[border_mask]
    k = min(3, len(border_pts))
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 10, 1.0)
    _, labels, centers = cv2.kmeans(
        border_pts, k, None, criteria, 3, cv2.KMEANS_PP_CENTERS
    )
    labels_flat = labels.ravel()

    kept_centers: list[np.ndarray] = []
    kept_thresholds: list[float] = []
    for c_idx in range(k):
        pts_c = border_pts[labels_flat == c_idx]
        if len(pts_c) < len(border_pts) * 0.08:
            continue
        dists_c = np.abs(pts_c - centers[c_idx]).sum(axis=1)
        thresh = float(min(120.0, max(30.0, np.percentile(dists_c, 90) * 1.6 + 14.0)))
        kept_centers.append(centers[c_idx])
        kept_thresholds.append(thresh)

    is_bg = np.zeros((sh, sw), dtype=bool)
    for center, thresh in zip(kept_centers, kept_thresholds, strict=True):
        dist_map = np.abs(rgb - center.reshape(1, 1, 3)).sum(axis=2)
        is_bg |= dist_map <= thresh

    luma = cv2.GaussianBlur(
        0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2],
        (5, 5),
        1.2,
    )
    gx = cv2.Sobel(luma, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(luma, cv2.CV_32F, 0, 1, ksize=3)
    grad = (np.abs(gx) + np.abs(gy)) / 4.0
    grad_thresh = float(min(60.0, max(14.0, np.percentile(grad[border_mask], 95) * 1.5 + 6.0)))

    mask = ((~is_bg) | (grad >= grad_thresh)).astype(np.uint8) * 255
    r = max(1, int(round(min(sw, sh) / 128.0)))
    k_open = np.ones((2 * r + 1, 2 * r + 1), np.uint8)
    k_close = np.ones((4 * r + 1, 4 * r + 1), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, k_open)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k_close)

    # Fill enclosed holes from the border.
    padded = cv2.copyMakeBorder(mask, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0)
    ff = padded.copy()
    cv2.floodFill(ff, None, (0, 0), 255)
    holes = cv2.bitwise_not(ff)[1:-1, 1:-1]
    mask = cv2.bitwise_or(mask, holes)

    fg = (mask > 0).astype(np.uint8)
    num_labels, _, stats, centroids = cv2.connectedComponentsWithStats(fg, connectivity=8)
    if num_labels <= 1:
        return None

    min_comp_area = sw * sh * 0.002
    best_idx = -1
    best_score = -1.0
    for idx in range(1, num_labels):
        area = float(stats[idx, cv2.CC_STAT_AREA])
        if area < min_comp_area:
            continue
        x0 = int(stats[idx, cv2.CC_STAT_LEFT])
        y0 = int(stats[idx, cv2.CC_STAT_TOP])
        bw = int(stats[idx, cv2.CC_STAT_WIDTH])
        bh = int(stats[idx, cv2.CC_STAT_HEIGHT])
        cx, cy = float(centroids[idx][0]) / sw, float(centroids[idx][1]) / sh
        centre = 1.0 - min(0.8, float(np.hypot(cx - 0.5, cy - 0.5)) * 1.1)
        touches = int(x0 <= 0) + int(y0 <= 0) + int(x0 + bw >= sw) + int(y0 + bh >= sh)
        score = area * centre * (0.25 if touches >= 2 else 0.7 if touches == 1 else 1.0)
        if score > best_score:
            best_score = score
            best_idx = idx

    if best_idx < 0:
        return None

    min_x = int(stats[best_idx, cv2.CC_STAT_LEFT])
    min_y = int(stats[best_idx, cv2.CC_STAT_TOP])
    max_x = min_x + int(stats[best_idx, cv2.CC_STAT_WIDTH]) - 1
    max_y = min_y + int(stats[best_idx, cv2.CC_STAT_HEIGHT]) - 1
    total_area = float(stats[best_idx, cv2.CC_STAT_AREA])

    changed = True
    while changed:
        changed = False
        pad_x = (max_x - min_x + 1) * 0.08
        pad_y = (max_y - min_y + 1) * 0.08
        for idx in range(1, num_labels):
            if idx == best_idx:
                continue
            c_area = float(stats[idx, cv2.CC_STAT_AREA])
            if c_area < total_area * 0.02:
                continue
            cx0 = int(stats[idx, cv2.CC_STAT_LEFT])
            cy0 = int(stats[idx, cv2.CC_STAT_TOP])
            cx1 = cx0 + int(stats[idx, cv2.CC_STAT_WIDTH]) - 1
            cy1 = cy0 + int(stats[idx, cv2.CC_STAT_HEIGHT]) - 1
            if cx0 >= min_x and cx1 <= max_x and cy0 >= min_y and cy1 <= max_y:
                continue
            if cx1 >= min_x - pad_x and cx0 <= max_x + pad_x and cy1 >= min_y - pad_y and cy0 <= max_y + pad_y:
                min_x = min(min_x, cx0)
                min_y = min(min_y, cy0)
                max_x = max(max_x, cx1)
                max_y = max(max_y, cy1)
                total_area += c_area
                changed = True

    bw = max_x - min_x + 1
    bh = max_y - min_y + 1
    fill_ratio = min(1.0, total_area / max(1.0, float(bw * bh)))
    edges_touched = int(min_x <= 1) + int(min_y <= 1) + int(max_x >= sw - 2) + int(max_y >= sh - 2)
    if edges_touched >= 2 or fill_ratio < 0.45:
        return None

    return (
        min_x / scale,
        min_y / scale,
        (max_x + 1) / scale,
        (max_y + 1) / scale,
    )


def _is_glare_dominated_box(
    img: Image.Image,
    box: tuple[int, int, int, int],
) -> bool:
    """
    Return True when a small candidate crop box is mostly blown-out specular glare
    (near-white, low-saturation pixels) rather than an actual collectible subject.
    """
    w, h = img.size
    crop_area = (box[2] - box[0]) * (box[3] - box[1])
    if w < 1 or h < 1 or crop_area <= 0 or crop_area > w * h * 0.28:
        return False

    patch = img.crop(box).convert("RGB")
    patch.thumbnail((128, 128), Image.Resampling.BILINEAR)
    arr = np.asarray(patch, dtype=np.uint8)
    ph, pw = arr.shape[:2]
    if ph < 8 or pw < 8:
        return False
    # Check the inner 60% core so padding around the candidate doesn't dilute a glare blob.
    inner = arr[int(ph * 0.2) : int(ph * 0.8), int(pw * 0.2) : int(pw * 0.8)]
    hsv = cv2.cvtColor(inner, cv2.COLOR_RGB2HSV)
    # High value + low saturation = specular white glare
    glare_mask = (hsv[:, :, 2] >= 240) & (hsv[:, :, 1] <= 35)
    return float(glare_mask.mean()) >= 0.70


def deskew_tilted_rectangle(
    img: Image.Image,
    *,
    shape_hint: str | None = None,
    min_angle_deg: float = 1.0,
    max_angle_deg: float | None = None,
) -> tuple[Image.Image, float]:
    """
    Straighten a slightly tilted rectangular collectible (slab, note, proof set, flip)
    so its edges align with the image axes before cropping.
    Returns (deskewed_image, applied_angle_deg). Returns (img, 0.0) when skipped.
    """
    if shape_hint == "coin":
        return img, 0.0
    w, h = img.size
    if w < 64 or h < 64:
        return img, 0.0

    # Hand-held novelty foil notes often land at 16–30°; the old 15° cap left them
    # axis-cropped with black corner wedges.
    if max_angle_deg is None:
        max_angle_deg = 35.0 if (shape_hint or "").lower() in ("note", "rect") else 15.0

    card_rect = detect_card_rectangle(img, shape_hint=shape_hint)
    if card_rect is None:
        return img, 0.0

    cx, cy, rw, rh, angle = card_rect
    box = cv2.boxPoints(((float(cx), float(cy)), (float(rw), float(rh)), float(angle)))
    edge = box[1] - box[0]
    raw_deg = math.degrees(math.atan2(float(edge[1]), float(edge[0])))
    tilt = ((raw_deg + 45.0) % 90.0) - 45.0
    if abs(tilt) < min_angle_deg or abs(tilt) > max_angle_deg:
        return img, 0.0

    rgb = np.array(img.convert("RGB"))
    # Sample border median color so expanded corners blend naturally with the mat/surface.
    border_pixels = np.concatenate(
        [rgb[0, :], rgb[-1, :], rgb[:, 0], rgb[:, -1]],
        axis=0,
    )
    fill_color = tuple(int(v) for v in np.median(border_pixels, axis=0))

    rad = math.radians(abs(tilt))
    cos_a = math.cos(rad)
    sin_a = math.sin(rad)
    new_w = int(math.ceil(w * cos_a + h * sin_a))
    new_h = int(math.ceil(w * sin_a + h * cos_a))

    rot_mat = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), tilt, 1.0)
    rot_mat[0, 2] += (new_w - w) / 2.0
    rot_mat[1, 2] += (new_h - h) / 2.0

    rotated = cv2.warpAffine(
        rgb,
        rot_mat,
        (new_w, new_h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=fill_color,
    )
    return Image.fromarray(rotated, mode="RGB"), round(tilt, 2)


def detect_subject_crop_box(
    img: Image.Image,
    *,
    shape_hint: str | None = None,
    padding_ratio: float = AUTO_CROP_PADDING_RATIO,
    max_keep_ratio: float = AUTO_CROP_MAX_KEEP_RATIO,
) -> tuple[int, int, int, int] | None:
    """
    Find the collectible's edges and return a padded, axis-aligned crop box
    (left, top, right, bottom) in image pixels, or None when no confident subject
    is found or cropping would not meaningfully tighten the frame.

    Reuses the geometric detectors (card/slab/note rectangle and circular coin)
    but never removes the background or adds transparency.
    """
    w, h = img.size
    if w < 64 or h < 64:
        return None

    slab_rails = _detect_slab_rails_bounds(img) if shape_hint == "slab" else None
    card_rect = None if slab_rails is not None else detect_card_rectangle(img, shape_hint=shape_hint)
    circle = detect_circular_coin(img) if shape_hint in ("coin", None) else None
    if (
        circle is not None
        and _is_embedded_coin_in_card(img, circle)
        and not _keep_circle_in_tan_flip(img, circle, card_rect)
    ):
        circle = None

    bounds: tuple[float, float, float, float] | None = None
    is_coin = False
    circle_area = 0.0 if circle is None else float(np.pi * (circle[2] ** 2))
    card_area = 0.0 if card_rect is None else float(card_rect[2] * card_rect[3])
    small_circle = circle is None or circle_area < 0.25 * card_area
    # Wide notes, slabs, and assay cards keep the holder. A centered cent in a
    # square 2x2 does not, even when the coin is well under a quarter of the cardboard.
    if slab_rails is not None:
        bounds = (
            float(slab_rails[0]),
            float(slab_rails[1]),
            float(slab_rails[2]),
            float(slab_rails[3]),
        )
    elif card_rect is not None and small_circle and not _prefer_centered_circle(circle, card_rect):
        # A card/slab/note that contains (or dwarfs) any coin: keep the whole holder.
        card_bounds = _rotated_rect_bounds(card_rect)
        # Guard against inner printed artwork boxes (e.g. Goldback/banknote frames)
        # when the full salient subject is substantially larger and encloses it.
        salient = _detect_salient_subject_bounds(img)
        if salient is not None:
            c_area = max(1.0, (card_bounds[2] - card_bounds[0]) * (card_bounds[3] - card_bounds[1]))
            s_area = max(1.0, (salient[2] - salient[0]) * (salient[3] - salient[1]))
            ix = max(0.0, min(card_bounds[2], salient[2]) - max(card_bounds[0], salient[0]))
            iy = max(0.0, min(card_bounds[3], salient[3]) - max(card_bounds[1], salient[1]))
            if (ix * iy) >= 0.80 * c_area and c_area < 0.65 * s_area:
                bounds = salient
            else:
                bounds = card_bounds
        else:
            bounds = card_bounds
    elif circle is not None:
        cx, cy, r = circle
        bounds = (cx - r, cy - r, cx + r, cy + r)
        is_coin = True
    else:
        bounds = _detect_salient_subject_bounds(img)
        if bounds is not None and shape_hint == "coin":
            bw_s = bounds[2] - bounds[0]
            bh_s = bounds[3] - bounds[1]
            if 0.85 <= (bw_s / max(1.0, bh_s)) <= 1.18:
                is_coin = True

    if bounds is None:
        return None

    left, top, right, bottom = bounds
    bw = right - left
    bh = bottom - top
    # A cent in a 2x2 is often under 3% of the desk photo. The holder check
    # already required a centered rim, so that circle is still the crop.
    coin_in_square = _prefer_centered_circle(circle, card_rect)
    if bw <= 0 or bh <= 0 or (
        (bw * bh) < (w * h * AUTO_CROP_MIN_SUBJECT_RATIO) and not coin_in_square
    ):
        return None

    eff_padding = (
        0.005
        if shape_hint == "slab" and padding_ratio == AUTO_CROP_PADDING_RATIO
        else padding_ratio
    )
    pad = max(bw, bh) * eff_padding + 2.0
    left -= pad
    top -= pad
    right += pad
    bottom += pad

    if is_coin:
        side = min(max(right - left, bottom - top), float(w), float(h))
        mx = (left + right) / 2.0
        my = (top + bottom) / 2.0
        left, right = mx - side / 2.0, mx + side / 2.0
        top, bottom = my - side / 2.0, my + side / 2.0
        # Shift (not shrink) the square back inside the frame.
        if left < 0:
            right -= left
            left = 0.0
        if top < 0:
            bottom -= top
            top = 0.0
        if right > w:
            left -= right - w
            right = float(w)
        if bottom > h:
            top -= bottom - h
            bottom = float(h)

    box = (
        max(0, int(round(left))),
        max(0, int(round(top))),
        min(w, int(round(right))),
        min(h, int(round(bottom))),
    )
    crop_w = box[2] - box[0]
    crop_h = box[3] - box[1]
    if crop_w < 32 or crop_h < 32:
        return None
    if (crop_w * crop_h) > (w * h * max_keep_ratio):
        return None
    # A mylar hotspot must not throw away a coin whose rim was found.
    if is_coin and _prefer_centered_circle(circle, card_rect):
        return box
    if not (shape_hint == "slab" and (card_rect is not None or slab_rails is not None)) and _is_glare_dominated_box(img, box):
        return None
    return box


def align_crop_box_to_size(
    box: tuple[int, int, int, int],
    img_size: tuple[int, int],
    target_size: tuple[int, int],
) -> tuple[int, int, int, int]:
    """
    Expand (never shrink) a crop box around its center so its aspect ratio
    matches ``target_size``, clamped within ``img_size``.
    Returns the original ``box`` when orientations are incompatible.
    """
    img_w, img_h = img_size
    tw, th = target_size
    if tw < 1 or th < 1 or img_w < 1 or img_h < 1:
        return box

    left, top, right, bottom = box
    bw = right - left
    bh = bottom - top
    if bw < 1 or bh < 1:
        return box

    t_aspect = tw / th
    c_aspect = bw / bh

    def is_sq(a: float) -> bool:
        return 0.85 <= a <= 1.18

    if (tw >= th) != (bw >= bh) and not (is_sq(t_aspect) or is_sq(c_aspect)):
        return box

    w = float(bw)
    h = float(bh)
    if c_aspect < t_aspect:
        w = min(float(img_w), h * t_aspect)
    elif c_aspect > t_aspect:
        h = min(float(img_h), w / t_aspect)

    cx = (left + right) / 2.0
    cy = (top + bottom) / 2.0
    nx = max(0.0, min(float(img_w) - w, cx - w / 2.0))
    ny = max(0.0, min(float(img_h) - h, cy - h / 2.0))
    return (
        int(round(nx)),
        int(round(ny)),
        min(img_w, int(round(nx + w))),
        min(img_h, int(round(ny + h))),
    )


def process_item_image(
    raw_bytes: bytes,
    *,
    remove_background: bool = False,
    clean_cutout: bool = False,
    enhance: bool = True,
    max_dimension: int = MAX_IMAGE_DIMENSION,
    shape_hint: str | None = None,
    auto_crop: bool = False,
    target_size: tuple[int, int] | None = None,
) -> tuple[bytes, int, int, str]:
    """
    Normalize EXIF orientation, preserve high resolution (capped at max_dimension),
    optionally extract clean transparent cutouts (clean_cutout=True) for coins or slabs,
    optionally crop to the detected subject's edges, optionally align to a sibling photo's dimensions,
    and optionally enhance coin/slab/bar/note detail.
    Returns (processed_bytes, width, height, extension).
    """
    clean_cutout = bool(clean_cutout or remove_background)
    with Image.open(io.BytesIO(raw_bytes)) as opened:
        img = ImageOps.exif_transpose(opened)
        orig_format = (opened.format or "PNG").upper()

        if max(img.size) > max_dimension:
            img.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)

        orig_size = img.size
        orig_img = img
        fell_back_from_cutout = False
        if clean_cutout:
            card_rect = detect_card_rectangle(img, shape_hint=shape_hint)
            if shape_hint == "note":
                note_src = img
                corners = detect_quadrilateral_corners(img)
                # Prefer the physical paper outer edge over an engraved inner frame.
                note_rect = _prefer_outer_note_rect(img, card_rect)
                # Near-square outer candidates are almost always desk+note composites.
                if note_rect is not None and _rect_aspect(note_rect) < 1.55:
                    note_rect = card_rect if (card_rect is not None and _rect_aspect(card_rect) >= 1.55) else None
                if corners is not None:
                    # If a larger outer note rect encloses the quad, prefer that cutout
                    # so portrait/treasury frames do not become the crop.
                    use_outer = False
                    if note_rect is not None and _rect_aspect(note_rect) >= 1.55:
                        nb = _rotated_rect_bounds(note_rect)
                        qs = corners.astype(np.float32)
                        qx0, qy0 = float(qs[:, 0].min()), float(qs[:, 1].min())
                        qx1, qy1 = float(qs[:, 0].max()), float(qs[:, 1].max())
                        q_area = max(1.0, (qx1 - qx0) * (qy1 - qy0))
                        n_area = max(1.0, (nb[2] - nb[0]) * (nb[3] - nb[1]))
                        if q_area < 0.70 * n_area and n_area > q_area * 1.15:
                            use_outer = True
                    if use_outer and note_rect is not None:
                        img = extract_deskewed_note_cutout(
                            img.convert("RGBA"), _corners_from_card_rect(note_rect)
                        )
                    else:
                        img = extract_deskewed_note_cutout(img.convert("RGBA"), corners)
                elif note_rect is not None:
                    img = extract_deskewed_note_cutout(
                        img.convert("RGBA"), _corners_from_card_rect(note_rect)
                    )
                else:
                    # Sleeved notes on woven mats often defeat Canny/GrabCut; fall back
                    # to pale-paper / foil bounds (works for portrait/sideways captures too).
                    paper_bounds = _detect_note_paper_bounds(img)
                    if paper_bounds is not None:
                        img = extract_deskewed_note_cutout(
                            img.convert("RGBA"),
                            _corners_from_card_rect(_axis_aligned_rect_from_bounds(paper_bounds)),
                        )
                    else:
                        rgba, used_gc = _remove_background_grabcut_guarded(img)
                        img = (
                            _crop_to_subject(rgba, padding_ratio=NOTE_CROP_PADDING_RATIO)
                            if used_gc
                            else rgba
                        )
                # If the cutout stayed near-square, or still has desk in the corners,
                # retry foil/paper bounds for a tighter note-shaped crop.
                cut_w, cut_h = float(img.size[0]), float(img.size[1])
                cut_aspect = max(cut_w, cut_h) / max(1.0, min(cut_w, cut_h))
                desk_left = _desk_texture_in_corners(img) or not _cutout_has_clean_transparent_margin(
                    img, max_edge_opaque=0.35
                )
                if (min(cut_w, cut_h) >= 32 and cut_aspect < 1.45) or desk_left:
                    paper_bounds = _detect_note_paper_bounds(note_src)
                    if paper_bounds is not None:
                        pw = paper_bounds[2] - paper_bounds[0]
                        ph = paper_bounds[3] - paper_bounds[1]
                        p_aspect = max(pw, ph) / max(1.0, min(pw, ph))
                        p_area = max(1.0, pw * ph)
                        tighter = p_aspect >= 1.55 and p_area < cut_w * cut_h * 0.98
                        if tighter or desk_left:
                            # No outward expand on desk retry — padding reintroduces the mat.
                            retry = extract_deskewed_note_cutout(
                                note_src.convert("RGBA"),
                                _corners_from_card_rect(
                                    _axis_aligned_rect_from_bounds(paper_bounds)
                                ),
                                expand_ratio=0.0 if desk_left else 0.02,
                            )
                            retry_ok = _cutout_has_clean_transparent_margin(
                                retry, max_edge_opaque=0.35
                            ) and not _desk_texture_in_corners(retry)
                            if retry_ok or (tighter and p_area < cut_w * cut_h * 0.92):
                                img = retry
                            elif desk_left and tighter:  # pragma: no cover — exercised via vision snapshots only
                                # Prefer the tighter paper crop even when a thin desk
                                # ring remains — better than a wide mat border.
                                img = retry  # pragma: no cover
            elif shape_hint == "coin":
                circle = detect_circular_coin(img)
                # Loose coins on large mats: prefer the circle. The old area test treated
                # the whole desk as a "card" and skipped circular cutout (tall mat crops).
                # Tan handwriting around a 2x2 window is not an assay card.
                if circle is not None and (
                    not _is_embedded_coin_in_card(img, circle)
                    or _keep_circle_in_tan_flip(img, circle, card_rect)
                ):
                    img = extract_coin_cutout(img.convert("RGBA"), *circle, square_canvas=True)
                elif card_rect is not None and _rect_aspect(card_rect) >= 1.55:
                    # Vision often labels novelty foil bills as OTHER → client sends
                    # coin hint; wide rectangles must still unwarp as notes.
                    shape_hint = "note"
                    img = extract_deskewed_note_cutout(
                        img.convert("RGBA"), _corners_from_card_rect(card_rect)
                    )
                elif card_rect is not None and _rect_aspect(card_rect) >= 1.35:
                    img = extract_rectangular_cutout(img.convert("RGBA"), card_rect, corner_ratio=0.03)
                else:
                    rgba, used_gc = _remove_background_grabcut_guarded(img)
                    img = _crop_to_subject(rgba) if used_gc else rgba
            elif shape_hint in ("slab", "rect", "bar"):
                # Bars are rectangular (often with rounded corners). Never prefer a
                # circular coin cutout — that punches corners off 1 oz mint bars.
                if shape_hint == "bar":
                    bar_rect = card_rect or detect_rectangular_subject(img.convert("RGBA"))
                    if bar_rect is not None:
                        img = extract_rectangular_cutout(
                            img.convert("RGBA"),
                            bar_rect,
                            corner_ratio=_RECT_CORNER_RATIOS["bar"],
                        )
                    else:
                        rgba, used_gc = _remove_background_grabcut_guarded(img)
                        if used_gc:
                            rect = detect_rectangular_subject(rgba)
                            if rect is not None:
                                img = extract_rectangular_cutout(
                                    rgba, rect, corner_ratio=_RECT_CORNER_RATIOS["bar"]
                                )
                            else:
                                img = _crop_to_subject(rgba)
                        else:
                            img = rgba
                else:
                    img = _isolate_rectangular_holder(
                        img,
                        shape_hint=shape_hint,
                        card_rect=card_rect,
                    )
                    if (
                        auto_crop
                        and img.size == orig_size
                        and not _cutout_has_clean_transparent_margin(img)
                    ):
                        # Cutout isolation returned the uncropped frame; fall back to
                        # rectangular deskew + subject crop so slabs are still framed.
                        img = orig_img
                        fell_back_from_cutout = True
            else:
                circle = detect_circular_coin(img)
                if circle is not None and (
                    card_rect is None
                    or not _is_embedded_coin_in_card(img, circle)
                    or _keep_circle_in_tan_flip(img, circle, card_rect)
                ):
                    img = extract_coin_cutout(img.convert("RGBA"), *circle, square_canvas=True)
                elif shape_hint in (None, "rect") and card_rect is not None:
                    ratio = _RECT_CORNER_RATIOS.get(shape_hint or "rect", 0.04)
                    img = extract_rectangular_cutout(img.convert("RGBA"), card_rect, corner_ratio=ratio)
                else:
                    rgba, used_gc = _remove_background_grabcut_guarded(img)
                    if used_gc and shape_hint in _RECT_CORNER_RATIOS:  # pragma: no cover — note/rect/bar handled above
                        rect = detect_rectangular_subject(rgba)
                        if rect is not None:
                            img = extract_rectangular_cutout(
                                rgba, rect, corner_ratio=_RECT_CORNER_RATIOS[shape_hint]
                            )
                        else:
                            img = _crop_to_subject(rgba)
                    elif used_gc:
                        img = _crop_to_subject(rgba)
                    else:
                        img = rgba
        if (not clean_cutout or fell_back_from_cutout) and auto_crop:
            try:
                img, _ = deskew_tilted_rectangle(img, shape_hint=shape_hint)
            except Exception:  # pragma: no cover - deskew failures must never block upload
                logger.warning("Auto-deskew failed; keeping original orientation", exc_info=True)
            try:
                box = detect_subject_crop_box(img, shape_hint=shape_hint)
            except Exception:  # pragma: no cover - detector failures must never block upload
                logger.warning("Auto-crop detection failed; keeping original framing", exc_info=True)
                box = None
            if box is not None:
                # Align the crop window when possible, but defer the final resize until
                # after ensure_content_upright — upright can swap w/h for notes/Goldbacks.
                if target_size is not None and target_size[0] > 0 and target_size[1] > 0:
                    aligned = align_crop_box_to_size(box, img.size, target_size)
                    img = img.crop(aligned)
                else:
                    img = img.crop(box)

        # Content-upright after subject isolation, BEFORE enhance — enhancement
        # washout/glare destroys the legend and shield cues used for orientation.
        if clean_cutout or auto_crop:
            try:
                img = ensure_content_upright(img, shape_hint=shape_hint)
            except Exception:  # pragma: no cover - orientation must never block upload
                logger.warning("Content upright orientation failed; keeping prior framing", exc_info=True)

        if (
            auto_crop
            and target_size is not None
            and target_size[0] > 0
            and target_size[1] > 0
            and max(target_size) <= max_dimension
            and not (fell_back_from_cutout and box is None)
        ):
            tw, th = int(target_size[0]), int(target_size[1])
            cw, ch = img.size
            if cw > 0 and ch > 0:
                t_asp = tw / th
                c_asp = cw / max(1, ch)
                same_orient = (
                    (tw >= th) == (cw >= ch)
                    or (0.85 <= t_asp <= 1.18)
                    or (0.85 <= c_asp <= 1.18)
                )
                if same_orient and abs(c_asp - t_asp) <= 0.25:
                    img = img.resize((tw, th), Image.Resampling.LANCZOS)

        if enhance:
            img = _enhance_detail(img)

        return _encode_processed_image(img, orig_format=orig_format, force_png=clean_cutout)


def _quad_looks_like_slab_holder(
    corners: np.ndarray, image_size: tuple[int, int]
) -> bool:
    """True when a detected quad matches a graded-holder silhouette (tall / not near-square)."""
    tl, tr, br, bl = corners
    quad_w = float(max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl)))
    quad_h = float(max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr)))
    if quad_w < 40 or quad_h < 40:
        return False
    q_ratio = min(quad_w, quad_h) / max(1.0, max(quad_w, quad_h))
    # Portrait holders and mild perspective trapezoids; reject near-square coin windows
    # and inner TCG art windows (~0.71) when the outer PSA/PCGS holder is taller (~0.55).
    # Reject a skinny edge/barcode column. PSA sits near 0.59; PCGS/NGC/CACG coin slabs sit near 0.71–0.82.
    if q_ratio < 0.46 or q_ratio > 0.84:
        return False
    # Graded slabs are portrait — reject landscape bands (hologram / label strips).
    if quad_h < quad_w * 1.12:
        return False
    img_w, img_h = float(image_size[0]), float(image_size[1])
    img_area = max(1.0, img_w * img_h)
    quad_area = quad_w * quad_h
    if quad_area < 0.12 * img_area:
        return False
    # Reject near-full-frame quads (image border mistaken for holder edge).
    if quad_w >= 0.92 * img_w and quad_h >= 0.92 * img_h:
        return False
    margin = 0.035
    near_border = 0
    for pt in (tl, tr, br, bl):
        if (
            float(pt[0]) <= margin * img_w
            or float(pt[0]) >= (1.0 - margin) * img_w
            or float(pt[1]) <= margin * img_h
            or float(pt[1]) >= (1.0 - margin) * img_h
        ):
            near_border += 1
    if near_border >= 4:  # pragma: no cover — requires a quad hugging all four frame edges
        return False  # pragma: no cover
    return True


def _cutout_has_clean_transparent_margin(rgba: Image.Image, *, max_edge_opaque: float = 0.18) -> bool:
    """Reject 'cutouts' that still contain opaque desk pixels along the frame edge."""
    arr = np.array(rgba.convert("RGBA"))
    h, w = arr.shape[:2]
    if h < 16 or w < 16:
        return False
    edge = np.concatenate(
        [
            arr[0, :, 3],
            arr[-1, :, 3],
            arr[:, 0, 3],
            arr[:, -1, 3],
        ]
    )
    return float((edge > 200).mean()) <= max_edge_opaque


def _corners_from_alpha_mask(rgba: Image.Image) -> np.ndarray | None:
    """Fit an ordered TL/TR/BR/BL quad to the opaque subject silhouette."""
    arr = np.array(rgba.convert("RGBA"))
    alpha = (arr[:, :, 3] > 24).astype(np.uint8) * 255
    if int(alpha.sum()) < 500 * 255:
        return None
    h, w = alpha.shape
    # Close small holes from glare/holes in clear plastic.
    k = max(3, int(min(h, w) * 0.012) | 1)
    alpha = cv2.morphologyEx(alpha, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8))
    cnts, _ = cv2.findContours(alpha, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cnts:
        return None
    cnt = max(cnts, key=cv2.contourArea)
    area = float(cv2.contourArea(cnt))
    if area < 0.08 * float(w * h):
        return None
    peri = cv2.arcLength(cnt, True)
    approx = cv2.approxPolyDP(cnt, 0.02 * peri, True)
    if len(approx) == 4 and cv2.isContourConvex(approx):
        return _order_quad_points(approx.reshape(4, 2).astype(np.float32))
    # Fall back to min-area rect corners (handles rounded slab edges).
    rect = cv2.minAreaRect(cnt)
    box = cv2.boxPoints(rect).astype(np.float32)
    return _order_quad_points(box)


def _desk_texture_in_corners(rgba: Image.Image) -> bool:
    """True when corner patches look like a woven/textured desk still inside the cutout."""
    arr = np.array(rgba.convert("RGBA"))
    h, w = arr.shape[:2]
    bw, bh = max(8, w // 8), max(8, h // 8)
    patches = [
        arr[0:bh, 0:bw],
        arr[0:bh, w - bw : w],
        arr[h - bh : h, 0:bw],
        arr[h - bh : h, w - bw : w],
    ]
    textured = 0
    for patch in patches:
        opaque = patch[:, :, 3] > 200
        if float(opaque.mean()) < 0.35:
            continue
        gray = cv2.cvtColor(patch[:, :, :3], cv2.COLOR_RGB2GRAY).astype(np.float32)
        opaque_gray = gray[opaque]
        lap = cv2.Laplacian(gray, cv2.CV_32F)
        lap_std = float(np.std(lap[opaque]))
        mean = float(np.mean(opaque_gray))
        # Ribbed mats: high mid-frequency energy. Also catch smooth carbon fiber
        # when a large opaque share of the corner is dark desk (mean can sit
        # above 90 once pale bill margins bleed into the same patch).
        dark_frac = float((opaque_gray < 85.0).mean())
        if lap_std > 12.0 and mean < 90.0:
            textured += 1
        elif dark_frac >= 0.35 and lap_std > 8.0 and mean < 140.0:
            textured += 1
        elif dark_frac >= 0.45 and mean < 55.0:
            # Smooth warp-fill / carbon after unwarp can have low Laplacian energy.
            textured += 1
    return textured >= 2


def _slab_holder_usable(cut: Image.Image) -> bool:
    """A graded holder is a portrait rectangle near 0.55 wide, not a thin edge strip."""
    alpha = cut.convert("RGBA").getchannel("A")
    bbox = alpha.point(lambda a: 255 if a > 32 else 0).getbbox()
    if not bbox:
        return False
    left, top, right, bottom = bbox
    width = right - left
    height = bottom - top
    if height < width * 1.12 or width < 40 or height < 40:
        return False
    ratio = width / float(height)
    # Cap at 0.84 to include wider PCGS/NGC/CACG coin slabs while rejecting near-square inner windows.
    return 0.46 <= ratio <= 0.84


def _source_has_grader_label(img: Image.Image) -> bool:
    """True when the top band looks like a PSA/PCGS/NGC white label strip."""
    arr = np.array(img.convert("RGB"))
    h, w = arr.shape[:2]
    if h < 48 or w < 48:
        return False
    top = arr[: max(12, h // 6)]
    white = (top[:, :, 0] > 205) & (top[:, :, 1] > 205) & (top[:, :, 2] > 205)
    if float(white.mean()) < 0.05:
        return False
    # Prefer a wide contiguous label rather than scattered Prizm sparkles.
    # Reverse labels with QR/barcode still leave enough pale columns.
    row = white.mean(axis=0)
    wide = float((row > 0.12).mean())
    return wide >= 0.28


def _detect_dark_backdrop_holder_bounds(img: Image.Image) -> tuple[int, int, int, int] | None:
    """
    Axis-aligned bounds of a portrait holder on a dark studio backdrop.
    Used when Canny only locks onto the PSA label and GrabCut eats clear plastic.
    """
    arr = np.array(img.convert("RGB"))
    h, w = arr.shape[:2]
    if h < 64 or w < 48:
        return None
    gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
    border = np.concatenate([gray[0, :], gray[-1, :], gray[:, 0], gray[:, -1]])
    # Studio backdrops are near-black. Carbon-fiber desks (~26–40) must not qualify
    # or we return the whole mat as the "holder".
    near_black_frac = float((border < 18.0).mean())
    if near_black_frac < 0.50:
        return None
    border_ref = float(np.percentile(border, 25))
    thr = max(14.0, border_ref + 8.0)
    mask = (gray > thr).astype(np.uint8) * 255
    k = max(5, int(min(h, w) * 0.012) | 1)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8))
    ys, xs = np.where(mask > 0)
    if len(xs) < int(w * h * 0.18):
        return None
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    bw, bh = x1 - x0, y1 - y0
    if bw < 40 or bh < 40 or bh < bw * 1.15:
        return None
    ratio = bw / float(bh)
    if ratio < 0.46 or ratio > 0.84:
        return None
    frame_area = float(w * h)
    if bw * bh < 0.28 * frame_area:  # pragma: no cover — rare mask / bbox interaction in unit tests
        return None  # pragma: no cover
    if bw * bh >= 0.85 * frame_area or (bw >= 0.92 * w and bh >= 0.92 * h):
        ko = max(3, k // 2) | 1
        opened = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((ko, ko), np.uint8))
        n_labels, _labels, stats, _centroids = cv2.connectedComponentsWithStats(opened, connectivity=8)
        best: tuple[int, int, int, int] | None = None
        best_area = 0
        for i in range(1, n_labels):
            cx, cy, cbw, cbh, area = stats[i]
            if cbw < 40 or cbh < 40 or cbh < cbw * 1.15:
                continue
            c_ratio = cbw / float(cbh)
            if c_ratio < 0.46 or c_ratio > 0.84:
                continue
            area_frac = float(area) / frame_area
            if area_frac < 0.06 or area_frac > 0.78:
                continue
            bbox_frac = float(cbw * cbh) / frame_area
            if bbox_frac > 0.85 or (cbw >= 0.92 * w and cbh >= 0.92 * h):
                continue
            solidity = float(area) / max(1.0, float(cbw * cbh))
            if solidity < 0.45:
                continue
            if area > best_area:
                best_area = int(area)
                best = (int(cx), int(cy), int(cx + cbw), int(cy + cbh))
        return best
    return x0, y0, x1, y1


def _detect_textured_dark_mat_holder_bounds(img: Image.Image) -> tuple[int, int, int, int] | None:
    """
    Axis-aligned bounds of a small portrait grading holder on a carbon-fiber / dark mat.

    Studio near-black detection intentionally rejects these mats; this path finds the
    brighter plastic+label silhouette without treating the whole desk as the holder.
    """
    arr = np.array(img.convert("RGB"))
    h, w = arr.shape[:2]
    if h < 96 or w < 72:
        return None
    gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
    border = np.concatenate([gray[0, :], gray[-1, :], gray[:, 0], gray[:, -1]])
    border_med = float(np.median(border))
    # Dark textured desk, not a bright table or already-cropped holder.
    if border_med > 70.0 or border_med < 8.0:
        return None
    # Skip true studio black — handled by `_detect_dark_backdrop_holder_bounds`.
    if float((border < 18.0).mean()) >= 0.50:
        return None

    # Holder plastic/label is substantially brighter than the mat border.
    thr = max(border_med + 28.0, float(np.percentile(border, 75)) + 18.0)
    thr = min(thr, 140.0)
    mask = (gray > thr).astype(np.uint8) * 255
    k = max(5, int(min(h, w) * 0.014) | 1)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8))
    ko = max(3, k // 2) | 1
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((ko, ko), np.uint8))

    n_labels, labels, stats, _centroids = cv2.connectedComponentsWithStats(mask, connectivity=8)
    frame_area = float(w * h)
    best: tuple[int, int, int, int] | None = None
    best_area = 0
    for i in range(1, n_labels):
        x, y, bw, bh, area = stats[i]
        if bw < 36 or bh < 48:
            continue
        if bh < int(bw * 1.12):
            continue
        ratio = bw / float(bh)
        if ratio < 0.46 or ratio > 0.84:
            continue
        area_frac = float(area) / frame_area
        # Holders on mats; reject near-full-frame mats.
        if area_frac < 0.035 or area_frac > 0.78:
            continue
        bbox_frac = float(bw * bh) / frame_area
        if bbox_frac > 0.85 or (bw >= 0.92 * w and bh >= 0.92 * h):
            continue
        solidity = float(area) / max(1.0, float(bw * bh))
        if solidity < 0.45:
            continue
        if area > best_area:
            best_area = int(area)
            pad = max(1, int(min(bw, bh) * 0.005))
            best = (
                max(0, int(x) - pad),
                max(0, int(y) - pad),
                min(w, int(x + bw) + pad),
                min(h, int(y + bh) + pad),
            )
    return best


def _detect_slab_rails_bounds_single(img: Image.Image) -> tuple[int, int, int, int] | None:
    """
    Detect a portrait graded slab by its straight vertical and horizontal plastic rails.

    Directional Sobel filtering suppresses 45-degree woven desk mats (e.g. carbon fiber)
    and corner clutter while working across both dark desks and bright tables.
    """
    orig_w, orig_h = img.size
    if orig_w < 72 or orig_h < 96:
        return None
    work_max = 600.0
    scale = min(1.0, work_max / max(orig_w, orig_h))
    sw = max(48, int(round(orig_w * scale)))
    sh = max(48, int(round(orig_h * scale)))
    rgb = np.array(img.convert("RGB").resize((sw, sh), Image.Resampling.BILINEAR))
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    smooth = cv2.bilateralFilter(gray, 7, 45, 45)
    gx = np.abs(cv2.Sobel(smooth, cv2.CV_32F, 1, 0, ksize=3))
    gy = np.abs(cv2.Sobel(smooth, cv2.CV_32F, 0, 1, ksize=3))

    v_thr = max(25.0, float(np.percentile(gx, 85)))
    h_thr = max(25.0, float(np.percentile(gy, 85)))
    v_raw = ((gx > v_thr) & (gx > 1.6 * gy)).astype(np.uint8) * 255
    h_raw = ((gy > h_thr) & (gy > 1.6 * gx)).astype(np.uint8) * 255

    min_v_len = max(18, int(sh * 0.08))
    min_h_len = max(14, int(sw * 0.08))
    v_clean = cv2.morphologyEx(v_raw, cv2.MORPH_CLOSE, np.ones((9, 1), np.uint8))
    v_clean = cv2.morphologyEx(v_clean, cv2.MORPH_OPEN, np.ones((min_v_len, 1), np.uint8))
    h_clean = cv2.morphologyEx(h_raw, cv2.MORPH_CLOSE, np.ones((1, 9), np.uint8))
    h_clean = cv2.morphologyEx(h_clean, cv2.MORPH_OPEN, np.ones((1, min_h_len), np.uint8))

    v_sup = cv2.dilate(v_clean, np.ones((1, 5), np.uint8))
    h_sup = cv2.dilate(h_clean, np.ones((5, 1), np.uint8))
    v_proj = (v_clean > 0).sum(axis=0).astype(np.float32)
    h_proj = (h_clean > 0).sum(axis=1).astype(np.float32)

    def _find_peaks(proj: np.ndarray, min_val: float, min_dist: int) -> list[int]:
        sm = cv2.GaussianBlur(proj.reshape(1, -1), (1, 5), 0).ravel()
        idxs = np.flatnonzero(sm >= min_val)
        order = idxs[np.argsort(sm[idxs])[::-1]]
        chosen: list[int] = []
        for idx in order:
            if all(abs(int(idx) - c) >= min_dist for c in chosen):
                chosen.append(int(idx))
        return sorted(chosen[:18])

    xs = _find_peaks(v_proj, max(12.0, sh * 0.12), max(6, sw // 60))
    ys = _find_peaks(h_proj, max(12.0, sw * 0.12), max(6, sh // 60))
    if len(xs) < 2 or len(ys) < 2:
        return None

    best: tuple[int, int, int, int] | None = None
    best_score = -1.0
    frame_area = float(sw * sh)
    for i, x0 in enumerate(xs):
        for x1 in xs[i + 1 :]:
            bw = x1 - x0
            if bw < sw * 0.18:
                continue
            for j, y0 in enumerate(ys):
                for y1 in ys[j + 1 :]:
                    bh = y1 - y0
                    if bh < bw * 1.14:
                        continue
                    ratio = bw / float(bh)
                    if ratio < 0.46 or ratio > 0.84:
                        continue
                    area_frac = (bw * bh) / frame_area
                    if area_frac < 0.06:
                        continue
                    ym0, ym1 = y0 + max(2, int(bh * 0.08)), y1 - max(2, int(bh * 0.08))
                    xm0, xm1 = x0 + max(2, int(bw * 0.08)), x1 - max(2, int(bw * 0.08))
                    c_left = float((v_sup[ym0:ym1, x0] > 0).mean())
                    c_right = float((v_sup[ym0:ym1, x1] > 0).mean())
                    c_top = float((h_sup[y0, xm0:xm1] > 0).mean())
                    c_bot = float((h_sup[y1, xm0:xm1] > 0).mean())
                    min_cov = min(c_left, c_right, c_top, c_bot)
                    mean_cov = 0.25 * (c_left + c_right + c_top + c_bot)
                    if min_cov < 0.45 or mean_cov < 0.65:
                        continue
                    score = (mean_cov**2) * (min_cov**0.5) * (area_frac**0.65)
                    if score > best_score:
                        best_score = score
                        best = (x0, y0, x1, y1)
    if best is None:
        return None
    x0, y0, x1, y1 = best
    return (
        max(0, int(round(x0 / scale))),
        max(0, int(round(y0 / scale))),
        min(orig_w, int(round(x1 / scale))),
        min(orig_h, int(round(y1 / scale))),
    )


def _detect_slab_rails_bounds(img: Image.Image) -> tuple[int, int, int, int] | None:
    """Detect slab rails on full frame, falling back to centered ROIs to ignore desk/keyboard clutter."""
    direct = _detect_slab_rails_bounds_single(img)
    if direct is not None:
        return direct
    orig_w, orig_h = img.size
    if orig_w < 120 or orig_h < 160:
        return None
    for mx, my_top, my_bot in ((0.12, 0.12, 0.18), (0.22, 0.25, 0.20)):
        x_off = int(orig_w * mx)
        y_off = int(orig_h * my_top)
        x_end = int(orig_w * (1.0 - mx))
        y_end = int(orig_h * (1.0 - my_bot))
        if x_end - x_off < 72 or y_end - y_off < 96:
            continue
        roi_hit = _detect_slab_rails_bounds_single(img.crop((x_off, y_off, x_end, y_end)))
        if roi_hit is not None:
            rx0, ry0, rx1, ry1 = roi_hit
            return (
                max(0, x_off + rx0),
                max(0, y_off + ry0),
                min(orig_w, x_off + rx1),
                min(orig_h, y_off + ry1),
            )
    return None


def _is_tight_slab_cutout(rgba: Image.Image) -> bool:
    """True when cutout looks like an isolated holder, not a full-frame phone portrait."""
    arr = np.array(rgba.convert("RGBA"))
    h, w = arr.shape[:2]
    if h < 40 or w < 32:
        return False
    alpha = arr[:, :, 3]
    opaque = alpha > 200
    opaque_frac = float(opaque.mean())
    if opaque_frac < 0.08:
        return False
    corner_opaque = all(
        int(alpha[r, c]) > 200
        for r, c in ((0, 0), (0, w - 1), (h - 1, 0), (h - 1, w - 1))
    )
    frame_aspect = min(w, h) / float(max(w, h))
    # Uncropped camera frames with dark carbon-fiber / desk borders can have 4
    # tiny transparent rounded corners punched by extract_rectangular_cutout,
    # defeating corner_opaque alone. Reject when opaque borders are mostly dark.
    if opaque_frac >= 0.94:
        rgb = arr[:, :, :3].astype(np.float32)
        lum = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
        bh = max(4, int(h * 0.06))
        bw = max(4, int(w * 0.06))
        strips = (
            (lum[:bh, :], opaque[:bh, :]),
            (lum[-bh:, :], opaque[-bh:, :]),
            (lum[:, :bw], opaque[:, :bw]),
            (lum[:, -bw:], opaque[:, -bw:]),
        )
        edge_dark = [float((s[m] < 55.0).mean()) if m.any() else 0.0 for s, m in strips]
        dark_border_mean = float(np.mean(edge_dark))
        dark_edges_over_50 = sum(1 for d in edge_dark if d > 0.50)
        if (dark_border_mean > 0.48 and dark_edges_over_50 >= 3) or (
            dark_border_mean > 0.55 and dark_edges_over_50 >= 2
        ):
            return False
    # Uncropped camera frames are fully opaque including corners (Guam SLAB_FRONT).
    # Already-cropped solid holder canvases are portrait near ~0.55 and OK only when
    # outer borders do not look like a dark/carbon desk mat.
    if opaque_frac >= 0.98 and corner_opaque:
        if 0.46 <= frame_aspect <= 0.70 and max(w, h) >= int(min(w, h) * 1.15):
            if _desk_texture_in_corners(rgba):
                return False
            rgb = arr[:, :, :3].astype(np.float32)
            lum = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
            bh = max(4, int(h * 0.06))
            bw = max(4, int(w * 0.06))
            dark_border_mean = float(
                np.mean(
                    [
                        (lum[:bh, :] < 55.0).mean(),
                        (lum[-bh:, :] < 55.0).mean(),
                        (lum[:, :bw] < 55.0).mean(),
                        (lum[:, -bw:] < 55.0).mean(),
                    ]
                )
            )
            if dark_border_mean > 0.45:
                return False
            return True
        return False
    # Typical phone still 3:4 / 4:3 with no alpha punch-out.
    if corner_opaque and opaque_frac >= 0.95 and 0.72 <= frame_aspect <= 0.80:
        return False
    ys, xs = np.where(opaque)
    if len(xs) < 80:
        return False
    x0, x1 = int(xs.min()), int(xs.max())
    y0, y1 = int(ys.min()), int(ys.max())
    bw, bh = x1 - x0 + 1, y1 - y0 + 1
    long_side, short_side = max(bw, bh), min(bw, bh)
    if long_side < int(short_side * 1.10):
        return False
    ratio = short_side / float(long_side)
    if ratio < 0.42 or ratio > 0.85:
        return False
    return True


def _card_holder_usable(cut: Image.Image) -> bool:
    """A trading card is portrait near 2.5×3.5, not a tall art-panel strip."""
    alpha = cut.convert("RGBA").getchannel("A")
    bbox = alpha.point(lambda a: 255 if a > 32 else 0).getbbox()
    if not bbox:
        return False
    left, top, right, bottom = bbox
    width = right - left
    height = bottom - top
    if height < width * 1.05 or width < 40 or height < 40:
        return False
    ratio = width / float(height)
    # Standard TCG is ~0.71. Taller Frack-style packs sit near ~0.53.
    # Below ~0.50 is a clipped border or art strip (Hurts vault crop was 0.47).
    return 0.50 <= ratio <= 0.88


_TCG_CARD_ASPECT = 2.5 / 3.5  # standard trading-card short/long


def _expand_card_rect_to_tcg_aspect(
    img: Image.Image,
    rect: tuple[float, float, float, float, float],
    *,
    target_aspect: float = _TCG_CARD_ASPECT,
    trigger_below: float = 0.62,
) -> tuple[float, float, float, float, float]:
    """
    Widen a tall art-panel rect toward a TCG outline when the outer white border
    was missed. Only keeps expansions whose rim stays brighter than the desk.
    """
    cx, cy, rw, rh, ang = rect
    short_is_w = rw <= rh
    short, long_side = (rw, rh) if short_is_w else (rh, rw)
    aspect = short / max(1.0, long_side)
    if aspect >= trigger_below:
        return rect

    rgb = np.array(img.convert("RGB"))
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    height, width = gray.shape
    target_short = long_side * target_aspect
    if target_short <= short * 1.02:
        return rect

    def _rim_desk_diff(tw: float, th: float) -> float | None:
        mask = np.zeros((height, width), dtype=np.uint8)
        box = cv2.boxPoints(((cx, cy), (tw, th), ang)).astype(np.int32)
        cv2.fillConvexPoly(mask, box, 255)
        k = max(5, int(min(tw, th) * 0.04) | 1)
        dil = cv2.dilate(mask, np.ones((k, k), np.uint8))
        ero = cv2.erode(mask, np.ones((k, k), np.uint8))
        rim = (mask > 0) & (ero == 0)
        far = (cv2.dilate(mask, np.ones((k * 4, k * 4), np.uint8)) > 0) & (dil == 0)
        if int(rim.sum()) < 80 or int(far.sum()) < 80:  # pragma: no cover — depends on photo-dependent rim statistics
            return None  # pragma: no cover
        return float(gray[rim].mean()) - float(gray[far].mean())

    # Inner art panels often have *higher* rim-vs-desk contrast than the true
    # white border. Among expansions that still look pale vs desk, prefer the
    # scale closest to a standard TCG outline rather than max contrast.
    best_rect = rect
    best_tcg = -1.0
    for scale in np.linspace(1.05, min(1.55, target_short / short * 1.06), 20):
        ns = short * float(scale)
        tw, th = (ns, long_side) if short_is_w else (long_side, ns)
        cand_aspect = min(tw, th) / max(tw, th)
        if cand_aspect < 0.58 or cand_aspect > 0.84:
            continue
        diff = _rim_desk_diff(tw, th)
        if diff is None or diff < 12.0:
            continue
        tcg = 1.0 - abs(cand_aspect - target_aspect) / target_aspect
        if tcg > best_tcg:
            best_tcg = tcg
            best_rect = (cx, cy, float(tw), float(th), ang)
    return best_rect


def _first_run_above(profile: np.ndarray, thresh: float, run: int = 8) -> int:
    """Index of the first stretch of `run` samples all >= thresh (from the left)."""
    limit = len(profile) - run
    for i in range(max(0, limit + 1)):
        if float(np.min(profile[i : i + run])) >= thresh:
            return i
    return 0


def _last_run_above(profile: np.ndarray, thresh: float, run: int = 8) -> int:
    """One-past-end index of the last stretch of `run` samples all >= thresh."""
    for i in range(len(profile), run - 1, -1):
        if float(np.min(profile[i - run : i])) >= thresh:
            return i
    return len(profile)


def _deskew_card_rect_and_trim_desk(
    rgba: Image.Image,
    rect: tuple[float, float, float, float, float],
    *,
    oversize_w: float = 1.04,
    oversize_h: float = 1.08,
    pale_percentile: float = 15.0,
    pale_thresh: float = 130.0,
) -> Image.Image | None:
    """
    Perspective-unwarp a card rect (slightly oversized), then trim residual dark desk
    with percentile edge profiles so a tilted mat shot does not keep carbon corners.
    """
    cx, cy, rw, rh, ang = rect
    if rw < 40 or rh < 40:
        return None
    over = (
        float(cx),
        float(cy),
        float(rw) * oversize_w,
        float(rh) * oversize_h,
        float(ang),
    )
    warped = extract_deskewed_note_cutout(
        rgba.convert("RGBA"),
        _corners_from_card_rect(over),
        expand_ratio=0.0,
    )
    arr = np.array(warped)
    if arr.size == 0 or arr.shape[0] < 32 or arr.shape[1] < 32:
        return None
    gray = cv2.cvtColor(arr[:, :, :3], cv2.COLOR_RGB2GRAY).astype(np.float32)
    # Low percentile ignores glare streaks when hunting the pale white border.
    col_p = np.percentile(gray, pale_percentile, axis=0)
    row_p = np.percentile(gray, pale_percentile, axis=1)
    thresh = float(pale_thresh)
    left = _first_run_above(col_p, thresh)
    right = _last_run_above(col_p, thresh)
    top = _first_run_above(row_p, thresh)
    bottom = _last_run_above(row_p, thresh)
    if right - left < 40 or bottom - top < 40:
        return None
    aspect = (right - left) / float(bottom - top)
    if aspect < 0.50 or aspect > 0.88:
        return None
    pad = 2
    h, w = gray.shape
    cropped = warped.crop(
        (
            max(0, left - pad),
            max(0, top - pad),
            min(w, right + pad),
            min(h, bottom + pad),
        )
    )
    carr = np.array(cropped)
    cg = cv2.cvtColor(carr[:, :, :3], cv2.COLOR_RGB2GRAY)
    ch, cw = cg.shape
    frame = np.zeros((ch, cw), dtype=bool)
    m = max(4, min(ch, cw) // 12)
    frame[:m, :] = True
    frame[-m:, :] = True
    frame[:, :m] = True
    frame[:, -m:] = True
    deskish = frame & (cg < 95)
    carr[:, :, 3] = np.where(deskish, 0, carr[:, :, 3])
    trimmed = _crop_to_subject(Image.fromarray(carr, mode="RGBA"), padding_ratio=0.008)
    # Crop-to-subject eats the unwarp's 1px clear edge; restore a transparent
    # rim so finalize's margin check accepts a full-bleed white card border.
    out = np.array(trimmed.convert("RGBA"))
    if out.shape[0] >= 8 and out.shape[1] >= 8:
        out[0:2, :, 3] = 0
        out[-2:, :, 3] = 0
        out[:, 0:2, 3] = 0
        out[:, -2:, 3] = 0
    return Image.fromarray(out, mode="RGBA")


def _card_cutout_has_desk_wedges(rgba: Image.Image) -> bool:
    """
    True when an AABB card mask left opaque carbon-mat wedges in the corners.
    Deskewed trims clear the edge alpha, so they return False here.
    """
    if _cutout_has_clean_transparent_margin(rgba, max_edge_opaque=0.08):
        return False
    return _desk_texture_in_corners(rgba)


def _isolate_rectangular_holder(
    img: Image.Image,
    *,
    shape_hint: str,
    card_rect: tuple[float, float, float, float, float] | None = None,
) -> Image.Image:
    """
    Isolate a flat rectangular holder (slab/card) with transparent outside.
    Prefers perspective deskew of a true holder quad, then GrabCut + mask deskew.
    """
    src = img.convert("RGB")
    rgba_src = img.convert("RGBA")
    require_grader_label = shape_hint == "slab" and _source_has_grader_label(src)

    def _finalize_holder(cut: Image.Image) -> Image.Image | None:
        if not _cutout_has_clean_transparent_margin(cut):
            return None
        if shape_hint == "slab" and not _slab_holder_usable(cut):
            return None
        if shape_hint == "rect" and not _card_holder_usable(cut):
            return None
        if shape_hint == "slab" and _desk_texture_in_corners(cut):
            return None
        # Cards: reject AABB masks that still hold opaque carbon wedges in the
        # frame corners. Skip when edges are already cleared (deskewed trim).
        if shape_hint == "rect" and _card_cutout_has_desk_wedges(cut):
            return None
        # GrabCut often deletes clear plastic + the PSA/PCGS label and keeps only
        # the inner trading card. Refuse that when the source clearly had a label.
        if require_grader_label and not _source_has_grader_label(cut):  # pragma: no cover — label detector is stochastic
            return None  # pragma: no cover
        return cut

    def _usable_subject_crop(rgba: Image.Image) -> Image.Image | None:
        cropped = _crop_to_subject(rgba)
        if shape_hint == "slab" and not _slab_holder_usable(cropped):
            return None
        if shape_hint == "slab" and _desk_texture_in_corners(cropped):
            return None
        if shape_hint == "rect" and not _card_holder_usable(cropped):
            return None
        if require_grader_label and not _source_has_grader_label(cropped):  # pragma: no cover
            return None  # pragma: no cover
        return cropped

    def _from_dark_backdrop() -> Image.Image | None:
        # Studio black / charcoal backdrop: Canny often only sees the label, and
        # GrabCut punches through clear plastic. Prefer a luminance AABB of the
        # full holder (label + card window + plastic rim).
        if shape_hint not in ("slab", "rect"):
            return None
        # Plain TCG cards keep the art-panel / TCG expand path below.
        if shape_hint == "rect" and not _source_has_grader_label(src):
            return None
        bounds = _detect_dark_backdrop_holder_bounds(src)
        if bounds is not None and shape_hint == "slab":
            bx0, by0, bx1, by1 = bounds
            bw_d, bh_d = bx1 - bx0, by1 - by0
            dark_area = float(max(1, bw_d * bh_d))
            frame_area = float(max(1, src.size[0] * src.size[1]))
            dark_ratio = bw_d / float(max(1, bh_d))
            bad_aspect = bh_d < bw_d * 1.12 or dark_ratio < 0.46 or dark_ratio > 0.84
            too_large = (dark_area / frame_area) > 0.72
            if bad_aspect or too_large:
                rail_bounds = _detect_slab_rails_bounds(src)
                if rail_bounds is not None:
                    rw = rail_bounds[2] - rail_bounds[0]
                    rh = rail_bounds[3] - rail_bounds[1]
                    rail_area = float(max(1, rw * rh))
                    if bad_aspect or rail_area < dark_area * 0.85:
                        bounds = rail_bounds
                elif (
                    bad_aspect
                    or (dark_area / frame_area) > 0.85
                    or (bw_d >= 0.92 * src.size[0] and bh_d >= 0.92 * src.size[1])
                ):
                    bounds = None
        if bounds is None and shape_hint == "slab":
            # Directional vertical/horizontal rail detector: immune to carbon-fiber weave,
            # glare, corner clutter, and works on both dark desks and light tables.
            bounds = _detect_slab_rails_bounds(src)
        if bounds is None and shape_hint == "slab":
            # Fallback for textured dark mats when straight rails are interrupted/tilted.
            bounds = _detect_textured_dark_mat_holder_bounds(src)
        if bounds is None:
            return None
        x0, y0, x1, y1 = bounds
        bw, bh = x1 - x0, y1 - y0
        if bh < bw * 1.12:
            return None
        ratio = bw / float(bh)
        if ratio < 0.46 or ratio > 0.84:
            return None
        rect = _axis_aligned_rect_from_bounds(bounds)
        cut = extract_rectangular_cutout(
            rgba_src,
            rect,
            corner_ratio=0.015,
            padding_ratio=0.005 if shape_hint == "slab" else None,
        )
        if require_grader_label and not _source_has_grader_label(cut):  # pragma: no cover — label detector is stochastic
            return None  # pragma: no cover
        alpha = cut.convert("RGBA").getchannel("A")
        bbox = alpha.point(lambda a: 255 if a > 32 else 0).getbbox()
        if not bbox:  # pragma: no cover — empty alpha crops are filtered earlier in practice
            return None  # pragma: no cover
        # Reject uncropped phone frames; accept rounded-rect holder cutouts.
        if shape_hint == "slab" and not _is_tight_slab_cutout(cut):
            return None
        return cut

    dark_cut = _from_dark_backdrop()
    if dark_cut is not None:
        return dark_cut

    if shape_hint == "slab":
        corners = detect_quadrilateral_corners(src)
        if corners is not None and _quad_looks_like_slab_holder(corners, src.size):
            cut = _finalize_holder(
                extract_deskewed_note_cutout(rgba_src, corners, expand_ratio=0.005)
            )
            if cut is not None:
                return cut

    if card_rect is None:
        card_rect = detect_card_rectangle(src, shape_hint=shape_hint)

    if card_rect is not None and shape_hint == "rect":
        # Inner art panels (~0.50–0.58) beat faint white TCG borders on carbon mats.
        card_rect = _expand_card_rect_to_tcg_aspect(src, card_rect)
        # Deskew + pale-edge trim removes carbon-mat wedges left by AABB masks.
        deskewed = _deskew_card_rect_and_trim_desk(rgba_src, card_rect)
        finalized = _finalize_holder(deskewed) if deskewed is not None else None
        if finalized is not None:
            return finalized

    if card_rect is not None:
        if shape_hint == "slab":
            _cx, _cy, _rw, _rh, ang = card_rect
            tilt = abs(float(ang)) % 90.0
            if 2.0 <= tilt <= 88.0:
                deskewed_slab = extract_deskewed_note_cutout(
                    rgba_src, _corners_from_card_rect(card_rect), expand_ratio=0.005
                )
                cut = _finalize_holder(deskewed_slab)
                if cut is not None:
                    return cut
        cut = _finalize_holder(
            extract_rectangular_cutout(
                rgba_src,
                card_rect,
                corner_ratio=0.025 if shape_hint == "slab" else 0.04,
                padding_ratio=0.005 if shape_hint == "slab" else None,
            )
        )
        if cut is not None:
            return cut

    rgba, used_gc = _remove_background_grabcut_guarded(src)
    if used_gc:
        # Prefer corners from the GrabCut silhouette — works on angled phone shots
        # where edge detectors latch onto the photo border instead of the holder.
        mask_corners = _corners_from_alpha_mask(rgba) if shape_hint == "slab" else None
        if mask_corners is not None and _quad_looks_like_slab_holder(mask_corners, rgba.size):
            cut = _finalize_holder(extract_deskewed_note_cutout(rgba, mask_corners))
            if cut is not None:
                return cut
        corners = detect_quadrilateral_corners(rgba) if shape_hint == "slab" else None
        if corners is not None and _quad_looks_like_slab_holder(corners, rgba.size):
            cut = _finalize_holder(extract_deskewed_note_cutout(rgba, corners))
            if cut is not None:
                return cut
        rect = detect_card_rectangle(rgba, shape_hint=shape_hint) or detect_rectangular_subject(rgba)
        if rect is not None:
            cut = extract_rectangular_cutout(
                rgba, rect, corner_ratio=_RECT_CORNER_RATIOS.get(shape_hint, 0.04)
            )
            finalized = _finalize_holder(cut)
            if finalized is not None:
                return finalized
            # A thin edge strip is worse than keeping the photo. Skip it.
            cropped = _usable_subject_crop(rgba)
            if cropped is not None:
                return cropped
        else:
            cropped = _usable_subject_crop(rgba)
            if cropped is not None:
                return cropped

    # Never return a rejected strip via the unvalidated card_rect path — a full
    # still is better than a barcode column or clipped art panel.
    if card_rect is not None:
        cut = extract_rectangular_cutout(rgba_src, card_rect, corner_ratio=0.04)
        finalized = _finalize_holder(cut)
        if finalized is not None:  # pragma: no cover — last-chance holder pass; covered in integration photos
            return finalized  # pragma: no cover
    return rgba_src


def _ellipse_from_radial_gasket_rim(
    rgb: Image.Image,
    cx: float,
    cy: float,
    r_hint: float,
) -> tuple[tuple[float, float], tuple[float, float], float] | None:
    """
    Sample metal→gasket transitions around a center hint and fit an ellipse.
    Handles angled phone shots where the coin is oval in the frame.
    """
    arr = np.array(rgb.convert("RGB"))
    gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY).astype(np.float32)
    h, w = gray.shape
    angles = np.linspace(0, 2 * np.pi, 72, endpoint=False)
    pts: list[list[float]] = []
    for ang in angles:
        cos_t, sin_t = float(np.cos(ang)), float(np.sin(ang))
        prev = float(gray[min(h - 1, max(0, int(round(cy)))), min(w - 1, max(0, int(round(cx))))])
        found: float | None = None
        for rr in np.arange(r_hint * 0.72, r_hint * 1.22, 0.75):
            x = int(round(cx + rr * cos_t))
            y = int(round(cy + rr * sin_t))
            if not (0 <= x < w and 0 <= y < h):
                break
            vals = []
            for drr in (-1.0, 0.0, 1.0):
                xx = int(round(cx + (rr + drr) * cos_t))
                yy = int(round(cy + (rr + drr) * sin_t))
                if 0 <= xx < w and 0 <= yy < h:
                    vals.append(float(gray[yy, xx]))
            mean = float(np.mean(vals)) if vals else float(gray[y, x])
            if (mean < 55.0 and prev > 70.0) or (prev - mean > 22.0 and mean < 95.0):
                found = float(rr)
                break
            prev = mean
        pts.append([cx + (found if found is not None else r_hint) * cos_t,
                    cy + (found if found is not None else r_hint) * sin_t])
    try:
        ell = cv2.fitEllipse(np.asarray(pts, dtype=np.float32).reshape(-1, 1, 2))
    except Exception:
        return None
    (ecx, ecy), (aw, ah), ang = ell
    maj, minr = max(aw, ah), min(aw, ah)
    if maj < r_hint * 1.2 or maj > r_hint * 2.6:
        return None
    if minr / max(1.0, maj) < 0.62:
        return None
    # Slight inset so gasket foam stays outside the circularized mask.
    return (float(ecx), float(ecy)), (float(aw) * 0.97, float(ah) * 0.97), float(ang)


def _snap_radius_to_gasket_rim(
    rgb: Image.Image,
    cx: float,
    cy: float,
    r_hint: float,
) -> float:
    """
    Walk outward from a coin-center hint and snap to the metal→dark-gasket transition.
    Returns a refined radius in pixels.
    """
    arr = np.array(rgb.convert("RGB"))
    h, w = arr.shape[:2]
    gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY).astype(np.float32)
    angles = np.linspace(0, 2 * np.pi, 96, endpoint=False)
    cos_a = np.cos(angles)
    sin_a = np.sin(angles)

    def _ring_stats(r: float) -> tuple[float, float]:
        xs = np.clip(np.round(cx + r * cos_a).astype(int), 0, w - 1)
        ys = np.clip(np.round(cy + r * sin_a).astype(int), 0, h - 1)
        vals = gray[ys, xs]
        return float(vals.mean()), float((vals < 55.0).mean())

    r0 = max(8.0, r_hint * 0.55)
    r1 = min(float(min(cx, cy, w - cx, h - cy) - 2), r_hint * 1.45)
    if r1 <= r0 + 4:
        return float(r_hint)

    radii = np.arange(r0, r1 + 1.0, 1.0)
    means = []
    dark_fracs = []
    for r in radii:
        m, d = _ring_stats(float(r))
        means.append(m)
        dark_fracs.append(d)
    means_a = np.asarray(means, dtype=np.float32)
    dark_a = np.asarray(dark_fracs, dtype=np.float32)
    kernel = np.ones(5, dtype=np.float32) / 5.0
    smooth = np.convolve(means_a, kernel, mode="same")
    dark_s = np.convolve(dark_a, kernel, mode="same")

    # Walk outward and take the FIRST metal→gasket transition near the hint.
    # Scoring the global max jump prefers the outer gasket OD and pulls in prongs.
    snapped = float(r_hint)
    for i in range(2, len(smooth) - 2):
        r = float(radii[i])
        if r < r_hint * 0.78 or r > r_hint * 1.08:
            continue
        interior = float(smooth[max(0, i - 6) : i].mean()) if i >= 1 else float(smooth[i])
        ahead = float(smooth[i : min(len(smooth), i + 4)].mean())
        drop = interior - ahead
        dark_jump = float(dark_s[i : min(len(dark_s), i + 3)].mean()) - float(
            dark_s[max(0, i - 3) : i].mean()
        )
        if drop > 8.0 or dark_jump > 0.12:
            snapped = r
            break

    # If the rim ring itself is still mostly gasket foam, shrink until metal dominates.
    # The loop always exits via a break: 0.97**n drops below 0.78 * r_hint within 9 steps.
    for _ in range(24):  # pragma: no branch
        _m, dark_frac = _ring_stats(snapped * 0.97)
        if dark_frac < 0.18:
            break
        snapped *= 0.97
        if snapped < r_hint * 0.78:
            break
    # Never expand past the detector hint — gasket OD is outside the metal rim.
    return min(snapped, float(r_hint) * 1.02)


def _detect_coin_ellipse_in_slab(
    rgba: Image.Image,
) -> tuple[tuple[float, float], tuple[float, float], float] | None:
    """
    Fit an ellipse to the coin (or dark gasket ring) in the lower half of a tall slab.
    Returns OpenCV ellipse ``((cx,cy), (axis_w, axis_h), angle_deg)`` in image coords.
    """
    arr = np.array(rgba.convert("RGBA"))
    h, w = arr.shape[:2]
    if h < 80 or w < 60:
        return None
    y0 = int(h * 0.32)
    roi_rgb = arr[y0:, :, :3]
    roi_a = arr[y0:, :, 3]
    rh, rw = roi_rgb.shape[:2]
    scale = min(1.0, 320.0 / max(1, rw))
    if scale < 1.0:
        sw = max(32, int(round(rw * scale)))
        sh = max(32, int(round(rh * scale)))
        roi_rgb = cv2.resize(roi_rgb, (sw, sh), interpolation=cv2.INTER_AREA)
        roi_a = cv2.resize(roi_a, (sw, sh), interpolation=cv2.INTER_NEAREST)
        rh, rw = sh, sw
    gray = cv2.cvtColor(roi_rgb, cv2.COLOR_RGB2GRAY)
    gray = gray.copy()
    gray[roi_a < 24] = 255
    blur = cv2.GaussianBlur(gray, (7, 7), 1.4)

    candidates: list[tuple[float, tuple]] = []

    # 1) Dark gasket / foam ring (common in NGC/PCGS holders) — strongest CoinSnap prior.
    hsv = cv2.cvtColor(roi_rgb, cv2.COLOR_RGB2HSV)
    dark = ((hsv[:, :, 2] < 78) & (hsv[:, :, 1] < 90) & (roi_a > 24)).astype(np.uint8) * 255
    dark = cv2.morphologyEx(dark, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    cnts, _ = cv2.findContours(dark, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    for c in cnts:
        area = float(cv2.contourArea(c))
        if area < 0.015 * rw * rh or area > 0.45 * rw * rh or len(c) < 40:
            continue
        ell = cv2.fitEllipse(c)
        (cx, cy), (aw, ah), ang = ell
        maj, minr = max(aw, ah), min(aw, ah)
        # Outer gasket ring is larger than the metal; keep coin-sized fits only.
        if maj < 0.20 * rw or maj > 0.48 * rw:
            continue
        if minr / max(1.0, maj) < 0.55:
            continue
        if abs(cx - 0.5 * rw) > 0.18 * rw:
            continue
        if cy < 0.15 * rh or cy > 0.92 * rh:
            continue
        r_frac = (0.5 * maj) / max(1.0, float(rw))
        size_term = 1.0 - abs(r_frac - 0.28) * 3.0
        score = 1000.0 + area * (minr / maj) * max(0.1, size_term)
        # Shrink from gasket OD toward metal rim.
        shrink = 0.86
        ell_adj = ((cx, cy), (aw * shrink, ah * shrink), ang)
        candidates.append((score, ell_adj))

    # 2) Hough circles — capped so holder windows / prong rings cannot win.
    min_r = max(12, int(rw * 0.14))
    max_r = max(min_r + 4, int(rw * 0.30))
    for p2 in (32, 24, 18):
        circles = cv2.HoughCircles(
            blur,
            cv2.HOUGH_GRADIENT,
            dp=1.2,
            minDist=rw * 0.15,
            param1=80,
            param2=p2,
            minRadius=min_r,
            maxRadius=max_r,
        )
        if circles is None:
            continue
        for c in circles[0]:
            cx, cy, r = float(c[0]), float(c[1]), float(c[2])
            if abs(cx - 0.5 * rw) > 0.16 * rw:
                continue
            if cy < 0.12 * rh or cy > 0.90 * rh:
                continue
            r_frac = r / max(1.0, float(rw))
            score = 200.0 + r * r * (1.0 - abs(r_frac - 0.26) * 4.0)
            candidates.append((score, ((cx, cy), (2 * r, 2 * r), 0.0)))

    if not candidates:
        return None
    candidates.sort(key=lambda t: t[0], reverse=True)
    (cx, cy), (aw, ah), ang = candidates[0][1]
    inv = 1.0 / scale
    return (cx * inv, cy * inv + y0), (aw * inv, ah * inv), ang


def _extract_circularized_ellipse_coin(
    rgba: Image.Image,
    ellipse: tuple[tuple[float, float], tuple[float, float], float],
    *,
    canvas: int = 512,
) -> Image.Image:
    """Perspective-free affine circularize: map fitted ellipse → filled circle on transparent canvas."""
    (cx, cy), (aw, ah), ang = ellipse
    aw = max(8.0, float(aw))
    ah = max(8.0, float(ah))
    # Sample destination circle back into source ellipse.
    out = np.zeros((canvas, canvas, 4), dtype=np.uint8)
    src = np.array(rgba.convert("RGBA"))
    yy, xx = np.mgrid[0:canvas, 0:canvas]
    # Normalized coords in circle space [-1,1]
    ndx = (xx + 0.5) / canvas * 2.0 - 1.0
    ndy = (yy + 0.5) / canvas * 2.0 - 1.0
    inside = ndx * ndx + ndy * ndy <= 1.0
    # Ellipse local axes (semi)
    a = aw * 0.5 * 1.02  # slight pad so rim isn't clipped
    b = ah * 0.5 * 1.02
    rad = np.deg2rad(ang)
    cos_t, sin_t = np.cos(rad), np.sin(rad)
    # Circle → axis-aligned ellipse → rotate by ang → translate
    ex = ndx * a
    ey = ndy * b
    sx = cx + ex * cos_t - ey * sin_t
    sy = cy + ex * sin_t + ey * cos_t
    # Bilinear sample
    h, w = src.shape[:2]
    sx_clip = np.clip(sx, 0, w - 1.001)
    sy_clip = np.clip(sy, 0, h - 1.001)
    x0 = np.floor(sx_clip).astype(np.int32)
    y0 = np.floor(sy_clip).astype(np.int32)
    x1 = np.clip(x0 + 1, 0, w - 1)
    y1 = np.clip(y0 + 1, 0, h - 1)
    wx = sx_clip - x0
    wy = sy_clip - y0
    for c in range(4):
        Ia = src[y0, x0, c].astype(np.float32)
        Ib = src[y0, x1, c].astype(np.float32)
        Ic = src[y1, x0, c].astype(np.float32)
        Id = src[y1, x1, c].astype(np.float32)
        val = (
            Ia * (1 - wx) * (1 - wy)
            + Ib * wx * (1 - wy)
            + Ic * (1 - wx) * wy
            + Id * wx * wy
        )
        channel = np.zeros((canvas, canvas), dtype=np.float32)
        channel[inside] = val[inside]
        out[:, :, c] = np.clip(channel, 0, 255).astype(np.uint8)
    # Soft circular alpha edge
    dist = np.sqrt(ndx * ndx + ndy * ndy)
    soft = np.clip((1.0 - dist) / 0.02, 0.0, 1.0)
    out[:, :, 3] = np.minimum(out[:, :, 3], (soft * 255.0).astype(np.uint8))
    out[~inside, 3] = 0
    return Image.fromarray(out, mode="RGBA")


def _coinsnap_coin_from_holder(slab_rgba: Image.Image, *, enhance: bool) -> Image.Image | None:
    """Circular CoinSnap-style coin isolate from a holder (full rim, square canvas)."""
    if slab_rgba.mode != "RGBA":
        slab_rgba = slab_rgba.convert("RGBA")

    sw = max(1, slab_rgba.size[0])
    ell = _detect_coin_ellipse_in_slab(slab_rgba)
    circle = detect_coin_in_slab(slab_rgba)
    if circle is None and not _cutout_has_clean_transparent_margin(slab_rgba):
        arr = np.array(slab_rgba.convert("RGBA"))
        arr[:, :, 3] = 255
        circle = detect_coin_in_slab(Image.fromarray(arr, mode="RGBA"))

    def _circle_size_ok(r: float) -> bool:
        return 0.16 * sw <= r <= 0.36 * sw

    use_ellipse = False
    if ell is not None:
        (ecx, ecy), (aw, ah), eang = ell
        maj, minr = max(aw, ah), min(aw, ah)
        ecc = minr / max(1.0, maj)
        ell_r = 0.5 * maj
        ell_size_ok = _circle_size_ok(ell_r)
        circle_ok = circle is not None and _circle_size_ok(float(circle[2]))
        # Only circularize when the coin is clearly oval AND sized like a coin.
        if ell_size_ok and ecc < 0.88 and not circle_ok:
            use_ellipse = True
        elif ell_size_ok and circle is None:
            use_ellipse = True
        elif ell_size_ok and circle_ok and ecc < 0.82:
            # Strong perspective — ellipse wins even if a circle was also found.
            use_ellipse = True

    if use_ellipse and ell is not None:
        (ecx, ecy), (aw, ah), eang = ell
        # Snap major/minor toward gasket rim using mean axis as hint.
        r_hint = 0.25 * (aw + ah)
        radial = _ellipse_from_radial_gasket_rim(slab_rgba, ecx, ecy, r_hint)
        if radial is not None:
            ell = radial
        else:
            r_snap = _snap_radius_to_gasket_rim(slab_rgba, ecx, ecy, r_hint)
            scale = (2.0 * r_snap) / max(1.0, max(aw, ah))
            ell = ((ecx, ecy), (aw * scale, ah * scale), eang)
        maj = max(ell[1])
        canvas = 512 if maj >= 280 else max(64, int(round(maj * 1.06)))
        coin = _extract_circularized_ellipse_coin(slab_rgba, ell, canvas=canvas)
    else:
        if circle is None:
            raw = detect_circular_coin(slab_rgba.convert("RGB"))
            if raw is None:
                return None
            if raw[2] > 0.42 * sw:
                return None
            circle = raw
        cx, cy, r = float(circle[0]), float(circle[1]), float(circle[2])
        # Prefer radial ellipse circularize on real angled photos (large enough source).
        radial = _ellipse_from_radial_gasket_rim(slab_rgba, cx, cy, r) if r >= 90 else None
        if radial is not None and max(radial[1]) >= 200:
            maj = max(radial[1])
            canvas = 512 if maj >= 280 else max(64, int(round(maj * 1.06)))
            coin = _extract_circularized_ellipse_coin(slab_rgba, radial, canvas=canvas)
        else:
            r_snap = _snap_radius_to_gasket_rim(slab_rgba, cx, cy, r)
            if _circle_size_ok(r_snap):
                r_exp = max(r_snap, r * 0.92)
            else:
                r_exp = max(r + 1.0, r * 1.03)
            coin = extract_coin_cutout(
                slab_rgba, int(round(cx)), int(round(cy)), int(round(r_exp)), square_canvas=True
            )
            side = max(coin.size)
            if 280 <= side < 512 and r_exp >= 120:
                coin = coin.resize((512, 512), Image.Resampling.LANCZOS)

    try:
        coin = ensure_content_upright(coin, shape_hint="coin")
    except Exception:
        logger.debug("Coin upright after slab extract failed", exc_info=True)
    if enhance:
        coin = _enhance_detail(coin)
    return coin


def _circle_engulfs_holder(
    circle: tuple[int, int, int] | tuple[float, float, float] | None,
    holder_rgba: Image.Image | None,
    *,
    diameter_frac: float = 0.78,
) -> bool:
    """True when a detected circle is a porthole over the whole holder (label + body)."""
    if circle is None or holder_rgba is None:
        return False
    _cx, _cy, r = circle
    short = min(holder_rgba.size)
    if short < 16 or r <= 0:
        return False
    # Window coins are ~0.16–0.36 of holder width; portholes often exceed ~0.4 radius.
    return (2.0 * float(r)) >= diameter_frac * float(short)


def _coin_cutout_engulfs_holder(coin_img: Image.Image, holder_rgba: Image.Image | None) -> bool:
    """True when an already-extracted square coin canvas is nearly as large as the holder."""
    if holder_rgba is None:
        return False
    coin_side = max(coin_img.size)
    short = min(holder_rgba.size)
    if short < 16 or coin_side <= 0:
        return False
    return coin_side >= 0.72 * float(short)


def _plausible_slab_holder(
    slab_rgba: Image.Image,
    *,
    slab_clean: bool,
    slab_tall: bool,
) -> bool:
    """Grading-holder silhouette worth keeping as SLAB_FRONT/BACK.

    Accepts landscape crops of tall holders (label beside coin) as long as the
    long/short aspect looks like a slab; square GrabCut mats around loose coins
    and full-frame phone portraits are rejected.
    """
    if not _is_tight_slab_cutout(slab_rgba):
        return False
    w, h = slab_rgba.size
    if h < 32 or w < 32:
        return False
    long_side, short_side = max(w, h), min(w, h)
    if long_side < int(short_side * 1.08):
        return False
    arr = np.array(slab_rgba.convert("RGBA"))
    opaque = float((arr[:, :, 3] > 200).mean())
    if opaque < 0.12 or opaque > 0.985:
        return False
    # Prefer clean or elongated silhouettes (tall in either orientation).
    elongated = long_side >= int(short_side * 1.15)
    return bool(slab_clean or slab_tall or elongated)


def _coin_cutout_is_usable_window(coin_img: Image.Image) -> bool:
    """Reject circular garbage (desk/plastic slivers) that are not a coin window."""
    arr = np.array(coin_img.convert("RGBA"))
    h, w = arr.shape[:2]
    if h < 32 or w < 32:
        return False
    if abs(w - h) > max(48, int(0.2 * max(w, h))):
        return False
    alpha = arr[:, :, 3]
    corners = [int(alpha[0, 0]), int(alpha[0, -1]), int(alpha[-1, 0]), int(alpha[-1, -1])]
    if int(alpha[h // 2, w // 2]) < 180:
        return False
    opaque_frac = float((alpha > 200).mean())
    corners_transparent = all(c < 40 for c in corners)
    if corners_transparent:
        # Inscribed circle ≈ 0.78 of a square; edge slivers are far lower.
        return opaque_frac >= 0.50
    # Solid test canvases / non-masked cutouts: require a filled near-square face.
    return opaque_frac >= 0.70


def extract_coin_and_slab_images(
    raw_bytes: bytes,
    *,
    enhance: bool = True,
    max_dimension: int = MAX_IMAGE_DIMENSION,
) -> tuple[tuple[bytes, int, int, str] | None, tuple[bytes, int, int, str] | None]:
    """
    Dual-layer graded-slab extraction aiming for CoinSnap-like isolation.

    Returns ``(coin_encoded, slab_encoded)`` where each encoded value is
    ``(bytes, width, height, ext)`` or ``None`` when that layer could not be isolated.

    - Full holder: perspective-deskewed rectangular cutout with transparent outside.
    - Inner coin: circular cutout on a square canvas (full rim, no gasket).
    - Raw coins (no holder): circular cutout only → ``(coin, None)``.
    - Never returns a circular porthole of the full holder as the coin layer when a
      rectangular holder silhouette is present.
    """
    with Image.open(io.BytesIO(raw_bytes)) as opened:
        img = ImageOps.exif_transpose(opened)
        if max(img.size) > max_dimension:
            img.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)

    slab_rgba = _isolate_rectangular_holder(img, shape_hint="slab")
    slab_clean = _cutout_has_clean_transparent_margin(slab_rgba)
    slab_tall = slab_rgba.size[1] >= int(slab_rgba.size[0] * 1.15)
    slab_ok = slab_clean and slab_tall
    holder_plausible = _plausible_slab_holder(
        slab_rgba, slab_clean=slab_clean, slab_tall=slab_tall
    )

    # Detect the coin BEFORE slab upright — rotating the holder can move the coin
    # out of the lower-half search band used by detect_coin_in_slab.
    # Loose proof rounds on dark mats often yield an unclean full-frame "holder";
    # gasket-snap coinsnap then latches onto frosted devices and shrinks the rim.
    # Prefer coinsnap only when the cutout looks like a real holder silhouette.
    found_in_holder = False
    coin_img: Image.Image | None = None
    if slab_ok or slab_tall or slab_clean:
        coin_img = _coinsnap_coin_from_holder(slab_rgba, enhance=False)
        found_in_holder = coin_img is not None
        if coin_img is not None and _coin_cutout_engulfs_holder(coin_img, slab_rgba):
            coin_img = None
            found_in_holder = False

    if coin_img is None:
        # Fall back to raw circular detect for loose coins on mats. Reject disks that
        # engulf a plausible rectangular holder (Guam-style circular slab porthole).
        raw_circle = detect_circular_coin(img.convert("RGB"))
        if raw_circle is not None and not (
            holder_plausible and _circle_engulfs_holder(raw_circle, slab_rgba)
        ):
            # Also reject when the circle is huge vs the full frame on a tall holder.
            _cx, _cy, r = raw_circle
            frame_short = min(img.size)
            if not (holder_plausible and (2.0 * float(r)) >= 0.70 * float(frame_short)):
                coin_img = extract_coin_cutout(
                    img.convert("RGBA"), *raw_circle, square_canvas=True
                )
                if coin_img is not None and holder_plausible and _coin_cutout_engulfs_holder(
                    coin_img, slab_rgba
                ):
                    coin_img = None

    try:
        slab_rgba = ensure_content_upright(slab_rgba, shape_hint="slab")
    except Exception:
        logger.debug("Slab upright failed", exc_info=True)

    # Re-evaluate after upright so landscape captures of tall holders still keep.
    slab_tall = slab_rgba.size[1] >= int(slab_rgba.size[0] * 1.15)
    slab_clean = _cutout_has_clean_transparent_margin(slab_rgba)
    slab_ok = slab_clean and slab_tall
    holder_plausible = _plausible_slab_holder(
        slab_rgba, slab_clean=slab_clean, slab_tall=slab_tall
    )

    def _encode_slab() -> tuple[bytes, int, int, str]:
        out = slab_rgba
        if enhance:
            out = _enhance_detail(out)
        return _encode_processed_image(out, force_png=True)

    # Prefer a tight holder over a garbage circular face.
    if coin_img is not None and not _coin_cutout_is_usable_window(coin_img):
        coin_img = None
        found_in_holder = False

    if coin_img is not None:
        try:
            coin_img = ensure_content_upright(coin_img, shape_hint="coin")
        except Exception:
            logger.debug("Coin upright failed", exc_info=True)
        if enhance:
            coin_img = _enhance_detail(coin_img)
        # Re-check after upright/enhance in case orientation exposed a sliver.
        if not _coin_cutout_is_usable_window(coin_img):
            coin_img = None
            found_in_holder = False
        else:
            coin_encoded = _encode_processed_image(coin_img, force_png=True)
            keep_slab = False
            if found_in_holder and (slab_ok or holder_plausible):
                keep_slab = True
            elif slab_ok and not found_in_holder:
                # Raw coin + incidental tall cutout: only keep slab when it's a real holder.
                keep_slab = slab_rgba.size[1] >= max(coin_img.size) * 2.2
            elif holder_plausible and not found_in_holder:
                # Partial isolation still beats dropping the holder for a graded slab path.
                keep_slab = max(slab_rgba.size) >= max(coin_img.size) * 1.6
            if keep_slab and _is_tight_slab_cutout(slab_rgba):
                return coin_encoded, _encode_slab()
            if keep_slab and not _is_tight_slab_cutout(slab_rgba):
                # Do not ship a full-frame faux slab beside a coin.
                return coin_encoded, None
            return coin_encoded, None

    if (slab_ok or holder_plausible) and _is_tight_slab_cutout(slab_rgba):
        return None, _encode_slab()
    return None, None


def rotate_item_image(
    raw_bytes: bytes,
    *,
    degrees: int = 90,
    max_dimension: int = MAX_IMAGE_DIMENSION,
) -> tuple[bytes, int, int, str]:
    """Rotate an item image clockwise by 90, 180, or 270 degrees, preserving alpha transparency."""
    norm = degrees % 360
    if norm not in (90, 180, 270):
        raise ValueError("Rotation degrees must be a multiple of 90 (90, 180, 270, or -90).")

    img, orig_format = safe_open_image(raw_bytes, draft_max_dimension=max_dimension)
    if max(img.size) > max_dimension:
        img.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
    elif img.mode != "RGB":
        img = img.convert("RGB")
    if norm == 90:
        rotated = img.transpose(Image.Transpose.ROTATE_270)
    elif norm == 180:
        rotated = img.transpose(Image.Transpose.ROTATE_180)
    else:
        rotated = img.transpose(Image.Transpose.ROTATE_90)
    return _encode_processed_image(
        rotated, orig_format=orig_format, force_png=(rotated.mode == "RGBA")
    )


_SUSPICIOUS_SOFTWARE_MARKERS = (
    "photoshop",
    "canva",
    "gimp",
    "midjourney",
    "dall-e",
    "stable diffusion",
    "comfyui",
    "screenshot",
    "snipping",
    "figma",
)


def _compute_interior_sharpness_metrics(img: Image.Image) -> dict[str, Any]:
    """
    Measure interior coin/item sharpness on the central 40% ROI normalized to <=400px,
    excluding outer background borders and high-contrast plastic capsule rims.
    """
    w, h = img.size
    if w < 16 or h < 16:
        return {"interior_sharpness": 0.0, "interior_grad_p95": 0.0, "is_severely_blurry": False, "is_soft_blurry": False}
    x0, x1 = int(w * 0.30), max(int(w * 0.30) + 8, int(w * 0.70))
    y0, y1 = int(h * 0.30), max(int(h * 0.30) + 8, int(h * 0.70))
    roi = img.convert("L").crop((x0, y0, x1, y1))
    if max(roi.size) > 400:
        roi.thumbnail((400, 400), Image.Resampling.LANCZOS)
    arr = np.asarray(roi, dtype=np.float32)
    interior_std = float(arr.std())
    smooth = cv2.GaussianBlur(arr, (3, 3), 0.8)
    lap_var = float(cv2.Laplacian(smooth, cv2.CV_32F, ksize=3).var())
    gx = cv2.Sobel(arr, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(arr, cv2.CV_32F, 0, 1, ksize=3)
    grad_p95 = float(np.percentile(np.hypot(gx, gy), 95))
    # Require minimum tonal variation (interior_std >= 5.0) so flat solid-color synthetic
    # test fixtures are not mistaken for camera optical bokeh.
    large_enough = min(w, h) >= 240 and interior_std >= 5.0
    is_severely_blurry = bool(large_enough and lap_var < 120.0 and grad_p95 < 75.0)
    is_soft_blurry = bool(large_enough and lap_var < 180.0 and grad_p95 < 100.0)
    return {
        "interior_sharpness": round(lap_var, 2),
        "interior_grad_p95": round(grad_p95, 2),
        "interior_std": round(interior_std, 2),
        "is_severely_blurry": is_severely_blurry,
        "is_soft_blurry": is_soft_blurry,
    }


def analyze_image_quality_and_forensics(
    raw_bytes: bytes,
    *,
    mode: str = "camera",
) -> dict[str, Any]:
    """
    Evaluate image resolution, sharpness, exposure, and (for uploads) EXIF/moiré forensics.
    Returns {"status": "VERIFIED"|"FLAGGED", "warnings": [...], "metrics": {...}}.
    """
    warnings: list[str] = []
    metrics: dict[str, Any] = {}
    try:
        with Image.open(io.BytesIO(raw_bytes), formats=ALLOWED_IMAGE_FORMATS) as opened:
            ow, oh = opened.size
            if ow <= 0 or oh <= 0 or ow > 8192 or oh > 8192 or ow * oh > 25_000_000:
                raise ValueError("Image dimensions exceed security limits.")
            exif_raw = opened.getexif()
            img = ImageOps.exif_transpose(opened)
            width, height = img.size
            metrics["width"] = width
            metrics["height"] = height

            if min(width, height) < 400:
                warnings.append(
                    f"Low resolution ({width}x{height}px) — capture or upload a sharper close-up."
                )

            gray = img.convert("L")
            gray.thumbnail((512, 512), Image.Resampling.BILINEAR)
            brightness = float(ImageStat.Stat(gray).mean[0])
            p95_brightness = float(np.percentile(np.asarray(gray), 95))
            metrics["brightness"] = round(brightness, 1)
            metrics["p95_brightness"] = round(p95_brightness, 1)
            if brightness < 35 and p95_brightness < 60:
                warnings.append("Image is too dark / underexposed — add more light.")
            elif brightness > 235:
                warnings.append("Image is overexposed / blown out — reduce glare or flash.")

            rgb_small_q = img.convert("RGB")
            rgb_small_q.thumbnail((256, 256), Image.Resampling.BILINEAR)
            arr_q = np.asarray(rgb_small_q, dtype=np.uint8)
            qh, qw = arr_q.shape[:2]
            if qh >= 32 and qw >= 32:
                y0, y1 = int(qh * 0.15), int(qh * 0.85)
                x0, x1 = int(qw * 0.15), int(qw * 0.85)
                center_hsv = cv2.cvtColor(arr_q[y0:y1, x0:x1], cv2.COLOR_RGB2HSV)
                central_glare_ratio = float(
                    ((center_hsv[:, :, 2] >= 242) & (center_hsv[:, :, 1] <= 30)).mean()
                )
                metrics["central_glare_ratio"] = round(central_glare_ratio, 4)
                if central_glare_ratio > 0.08 and brightness <= 235:
                    warnings.append(
                        "Heavy specular glare detected over subject — tilt the item or diffuse lighting."
                    )

                luma_q = cv2.cvtColor(arr_q, cv2.COLOR_RGB2GRAY).astype(np.float32)
                edge_strips = [
                    luma_q[:3, :],
                    luma_q[-3:, :],
                    luma_q[:, :3],
                    luma_q[:, -3:],
                ]
                clipped_edges = sum(1 for strip in edge_strips if float(strip.std()) > 22.0)
                metrics["clipped_edges"] = clipped_edges
                if clipped_edges >= 2:
                    warnings.append(
                        "Subject appears clipped near frame edges — reframe with a small border."
                    )

            edges = gray.filter(ImageFilter.FIND_EDGES)
            ew, eh = edges.size
            inner_edges = edges.crop((2, 2, max(3, ew - 2), max(3, eh - 2)))
            sharpness = float(ImageStat.Stat(inner_edges).stddev[0])
            metrics["sharpness"] = round(sharpness, 2)
            interior = _compute_interior_sharpness_metrics(img)
            metrics.update(interior)
            if sharpness < 8.0 or interior["is_severely_blurry"]:
                warnings.append(
                    "Image appears blurry or out of focus — move camera slightly farther back or tap to focus before retaking."
                )

            # Glare or blur with no rim inside a square holder: keep the frame,
            # and say the coin was not isolated. Wide cards are not this case.
            if any(
                "glare" in w.lower() or "blurry" in w.lower() or "overexposed" in w.lower()
                for w in warnings
            ):
                holder = detect_card_rectangle(img)
                if (
                    holder is not None
                    and _rect_is_near_square(holder)
                    and detect_circular_coin(img) is None
                ):
                    warnings.append(
                        "Coin was not isolated from the holder — retake so the rim is visible."
                    )

            if mode == "upload":
                # Check EXIF software/description markers
                exif_tags = {
                    ExifTags.TAGS.get(k, str(k)): str(v)
                    for k, v in (exif_raw.items() if exif_raw else [])
                }
                software_blob = " ".join(
                    exif_tags.get(k, "")
                    for k in ("Software", "ProcessingSoftware", "ImageDescription", "Artist")
                ).lower()
                if any(marker in software_blob for marker in _SUSPICIOUS_SOFTWARE_MARKERS):
                    warnings.append(
                        "Upload metadata indicates software editing, screenshot, or synthetic generation."
                    )

                # Heuristic moiré / periodic screen-grid check on downscaled sample
                rgb_small = img.convert("RGB")
                rgb_small.thumbnail((256, 256), Image.Resampling.BILINEAR)
                px = (
                    list(rgb_small.get_flattened_data())
                    if hasattr(rgb_small, "get_flattened_data")
                    else list(rgb_small.getdata())
                )
                w_s, h_s = rgb_small.size
                if w_s >= 32 and h_s >= 32:
                    alternating_hits = 0
                    total_checks = 0
                    for y in range(0, h_s, 4):
                        row_off = y * w_s
                        for x in range(2, w_s - 2, 2):
                            c0 = px[row_off + x - 1][1]
                            c1 = px[row_off + x][1]
                            c2 = px[row_off + x + 1][1]
                            if (c1 - c0 > 22 and c1 - c2 > 22) or (c0 - c1 > 22 and c2 - c1 > 22):
                                alternating_hits += 1
                            total_checks += 1
                    moire_ratio = alternating_hits / max(1, total_checks)
                    metrics["moire_ratio"] = round(moire_ratio, 4)
                    if moire_ratio > 0.14:
                        warnings.append(
                            "Periodic pixel grid / screen moiré detected — may be a photo of a screen."
                        )
    except Exception:
        warnings.append("Unable to inspect image quality/metadata.")

    return {
        "status": "FLAGGED" if warnings else "VERIFIED",
        "warnings": warnings,
        "metrics": metrics,
    }

