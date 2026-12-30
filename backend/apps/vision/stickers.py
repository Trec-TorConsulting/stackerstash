"""Secondary slab sticker detection via OCR text cues and OpenCV border heuristics."""

from __future__ import annotations

import re
from typing import Any

from apps.catalog.image_io import safe_open_image
from apps.catalog.reference_data.slab_stickers import (
    load_slab_sticker_catalog,
    normalize_slab_stickers,
)


def _detect_stickers_from_ocr(ocr_text: str) -> list[dict[str, Any]]:
    upper = (ocr_text or "").upper()
    if not upper.strip():
        return []

    found: list[dict[str, Any]] = []

    if re.search(r"\bCMQ[-\s]?X\b", upper):
        found.append({"service": "CMQ", "tier": "CMQ_X", "source": "OCR", "confidence": 0.90})
    elif re.search(r"\bCMQ\b|\bCOLLECTIBLE\s+MARKET\s+QUALIFIED\b", upper):
        found.append({"service": "CMQ", "tier": "STANDARD", "source": "OCR", "confidence": 0.88})

    if re.search(r"\bEAGLE\s*EYE\b|\bPHOTO\s*SEAL\b|\bRICK\s*SNOW\b|\bEEPS\b", upper):
        found.append({"service": "EAGLE_EYE", "tier": "STANDARD", "source": "OCR", "confidence": 0.90})

    if re.search(r"\bQA\s*GOLD\b", upper):
        found.append({"service": "QA_CHECK", "tier": "GOLD", "source": "OCR", "confidence": 0.88})
    elif re.search(r"\bQA\s*CHECK\b|\bQACHECK\b|\bJAMES\s*SEGO\b", upper):
        found.append({"service": "QA_CHECK", "tier": "STANDARD", "source": "OCR", "confidence": 0.86})

    if re.search(r"\bMAC\s*(?:APPROVED|SPOTLESS)\b|\bMODERN\s+APPROVED\s+COIN\b", upper):
        tier = "SPOTLESS" if "SPOTLESS" in upper else "STANDARD"
        found.append({"service": "MAC", "tier": tier, "source": "OCR", "confidence": 0.82})

    if re.search(r"\b(?:MIKE\s*BAKER|MBA)\b", upper):
        if "BLACK DIAMOND" in upper:
            tier = "BLACK_DIAMOND"
        elif "GOLD DIAMOND" in upper:
            tier = "GOLD_DIAMOND"
        else:
            tier = "SILVER_DIAMOND"
        found.append({"service": "MBA", "tier": tier, "source": "OCR", "confidence": 0.86})

    if re.search(r"\b(?:PWCC|FANATICS\s+COLLECT)\b", upper):
        if "TOP 5" in upper:
            tier = "TOP_5"
        elif "TOP 15" in upper:
            tier = "TOP_15"
        elif "TOP 30" in upper:
            tier = "TOP_30"
        else:
            tier = "EXCEPTIONAL" if "EXCEPTIONAL" in upper else "ABOVE_AVG"
        found.append({"service": "FANATICS_EYE_APPEAL", "tier": tier, "source": "OCR", "confidence": 0.85})

    if re.search(r"\bFANATICS\s+AUTHENTIC\b|\bFANSECURE\b", upper):
        found.append({"service": "FANATICS_AUTHENTIC", "tier": "HOLOGRAM", "source": "OCR", "confidence": 0.88})

    if re.search(r"\bGOLDIN\b", upper):
        found.append({"service": "GOLDIN", "tier": "VAULT_SEAL", "source": "OCR", "confidence": 0.82})

    # Explicit CAC text (on green/gold bean or CACG/CAC Verified text)
    if re.search(r"\bCAC\s*GOLD\b|\bGOLD\s*BEAN\b", upper):
        found.append({"service": "CAC", "tier": "GOLD", "source": "OCR", "confidence": 0.90})
    elif re.search(r"\bCAC\b(?!G)", upper):
        found.append({"service": "CAC", "tier": "GREEN", "source": "OCR", "confidence": 0.86})

    return found


def _detect_cac_bean_from_image(img_bytes: bytes) -> dict[str, Any] | None:
    """
    Bounded OpenCV HSV contour check on the outer slab border (excluding central 55% coin/card)
    to detect CAC Green or Gold oval bean stickers when tiny text is unreadable.
    """
    try:
        import cv2
        import numpy as np

        img, _ = safe_open_image(img_bytes, draft_max_dimension=800)
        img = img.convert("RGB")
        if max(img.size) > 800:
            img.thumbnail((800, 800))
        arr = np.array(img)
        h, w = arr.shape[:2]
        if h < 120 or w < 120:
            return None

        hsv = cv2.cvtColor(arr, cv2.COLOR_RGB2HSV)
        # Mask out central coin/card area (keep outer border where slab stickers are placed)
        border_mask = np.ones((h, w), dtype=np.uint8) * 255
        cx0, cy0 = int(w * 0.22), int(h * 0.25)
        cx1, cy1 = int(w * 0.78), int(h * 0.78)
        border_mask[cy0:cy1, cx0:cx1] = 0

        min_area = max(36.0, (h * w) * 0.00025)
        max_area = (h * w) * 0.025

        # Green CAC bean HSV range
        green_mask = cv2.inRange(hsv, np.array([38, 65, 55]), np.array([85, 255, 255]))
        green_mask = cv2.bitwise_and(green_mask, border_mask)
        # Gold CAC bean HSV range
        gold_mask = cv2.inRange(hsv, np.array([15, 95, 110]), np.array([34, 255, 255]))
        gold_mask = cv2.bitwise_and(gold_mask, border_mask)

        for tier, mask in (("GREEN", green_mask), ("GOLD", gold_mask)):
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for cnt in contours:
                area = cv2.contourArea(cnt)
                if not (min_area <= area <= max_area):
                    continue
                x, y, bw, bh = cv2.boundingRect(cnt)
                if bh == 0 or bw == 0:
                    continue
                aspect = bw / float(bh)
                if 0.45 <= aspect <= 2.4:
                    return {
                        "service": "CAC",
                        "tier": tier,
                        "source": "CV",
                        "confidence": 0.68,
                    }
    except Exception:
        return None
    return None


def detect_slab_stickers(
    ocr_text: str,
    images: list[tuple[bytes, str]] | None = None,
    *,
    grading_service: str = "",
    category: str = "",
) -> tuple[list[dict[str, Any]], str]:
    """
    Detect secondary slab stickers from OCR cues and (for slabs) bounded OpenCV border heuristics.
    Returns ``(normalized_stickers, cac_sticker)``.
    """
    raw_found = _detect_stickers_from_ocr(ocr_text)

    svc = (grading_service or "").strip().upper()
    cat = (category or "").strip().upper()
    is_slab_ctx = svc in {"PCGS", "NGC", "CACG", "ANACS", "ICG", "PSA", "BGS", "CGC", "SGC"} or cat == "SLAB"
    has_cac = any(s["service"] == "CAC" for s in raw_found)

    if images and is_slab_ctx and not has_cac and svc in {"PCGS", "NGC", ""}:
        for img_bytes, _ in images[:2]:
            cv_hit = _detect_cac_bean_from_image(img_bytes)
            if cv_hit is not None:
                raw_found.append(cv_hit)
                break

    # Ensure catalog is loaded so metadata is enriched
    load_slab_sticker_catalog()
    return normalize_slab_stickers(raw_found)
