from __future__ import annotations

import io
import logging
import math
import re
import threading
import time
from typing import Any
from urllib.parse import parse_qs, urlparse

from PIL import Image, ImageOps

from apps.catalog.image_io import safe_open_image

logger = logging.getLogger(__name__)

_OCR_LOCK = threading.Lock()
_OCR_ENGINE: Any = None
_OCR_LAST_FAIL_TS: float = 0.0
_OCR_RETRY_BACKOFF_SECONDS = 60.0


def _get_ocr_engine() -> Any:
    """Lazy-load and cache RapidOCR engine with thread safety and 60s failure backoff."""
    global _OCR_ENGINE, _OCR_LAST_FAIL_TS
    if _OCR_ENGINE is not None:
        return _OCR_ENGINE
    with _OCR_LOCK:
        if _OCR_ENGINE is not None:
            return _OCR_ENGINE
        now = time.monotonic()
        if _OCR_LAST_FAIL_TS and (now - _OCR_LAST_FAIL_TS) < _OCR_RETRY_BACKOFF_SECONDS:
            return None
        try:
            from rapidocr_onnxruntime import RapidOCR

            _OCR_ENGINE = RapidOCR(intra_op_num_threads=1, inter_op_num_threads=1)
            _OCR_LAST_FAIL_TS = 0.0
            return _OCR_ENGINE
        except Exception as exc:
            _OCR_LAST_FAIL_TS = time.monotonic()
            logger.warning("Failed to initialize RapidOCR engine: %s", exc)
            return None


def _preprocess_image_for_ocr(img_bytes: bytes, max_dimension: int = 1280) -> bytes | None:
    """Normalize EXIF orientation, enhance contrast, and resize for local OCR."""
    try:
        img, _ = safe_open_image(img_bytes, draft_max_dimension=max_dimension)
        if max(img.size) > max_dimension:
            img.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)
        gray = ImageOps.grayscale(img)
        enhanced = ImageOps.autocontrast(gray, cutoff=1).convert("RGB")
        out = io.BytesIO()
        enhanced.save(out, format="JPEG", quality=88)
        return out.getvalue()
    except Exception:
        return None


def _preprocess_slab_label_crop(img_bytes: bytes, max_dimension: int = 1600) -> bytes | None:
    """Crop the top 45% slab-label region and upscale/enhance for a high-res OCR pass."""
    try:
        img, _ = safe_open_image(img_bytes, draft_max_dimension=2048)
        w, h = img.size
        if h < 240 or w < 100:
            return None
        crop = img.crop((0, 0, w, int(h * 0.45)))
        if max(crop.size) > max_dimension:
            crop.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)
        elif max(crop.size) < 960:
            scale = min(2.0, 960.0 / max(crop.size))
            crop = crop.resize(
                (max(1, int(crop.width * scale)), max(1, int(crop.height * scale))),
                Image.Resampling.LANCZOS,
            )
        gray = ImageOps.grayscale(crop)
        enhanced = ImageOps.autocontrast(gray, cutoff=1).convert("RGB")
        out = io.BytesIO()
        enhanced.save(out, format="JPEG", quality=90)
        return out.getvalue()
    except Exception:
        return None


def _preprocess_metal_clahe_for_ocr(img_bytes: bytes, max_dimension: int = 1600) -> bytes | None:
    """Apply bilateral denoising + CLAHE to lift stamped metallic serials (e.g., Geiger bar backs)."""
    try:
        img, _ = safe_open_image(img_bytes, draft_max_dimension=max_dimension)
        if max(img.size) > max_dimension:
            img.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)
        try:
            import cv2
            import numpy as np

            arr = np.array(img.convert("RGB"))
            gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
            denoised = cv2.bilateralFilter(gray, d=9, sigmaColor=75, sigmaSpace=75)
            clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8))
            enhanced_gray = clahe.apply(denoised)
            enhanced_rgb = cv2.cvtColor(enhanced_gray, cv2.COLOR_GRAY2RGB)
            out_img = Image.fromarray(enhanced_rgb)
        except Exception:
            gray_pil = ImageOps.grayscale(img)
            out_img = ImageOps.equalize(gray_pil).convert("RGB")
        out = io.BytesIO()
        out_img.save(out, format="JPEG", quality=90)
        return out.getvalue()
    except Exception:
        return None


def _preprocess_bottom_roi_for_ocr(img_bytes: bytes, max_dimension: int = 1600) -> bytes | None:
    """Crop the bottom 42% ROI and upscale for card numbers, banknote serials, and COA footers."""
    try:
        img, _ = safe_open_image(img_bytes, draft_max_dimension=2048)
        w, h = img.size
        if h < 240 or w < 100:
            return None
        crop = img.crop((0, int(h * 0.58), w, h))
        if max(crop.size) > max_dimension:
            crop.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)
        elif max(crop.size) < 960:
            scale = min(2.0, 960.0 / max(crop.size))
            crop = crop.resize(
                (max(1, int(crop.width * scale)), max(1, int(crop.height * scale))),
                Image.Resampling.LANCZOS,
            )
        gray = ImageOps.grayscale(crop)
        enhanced = ImageOps.autocontrast(gray, cutoff=1).convert("RGB")
        out = io.BytesIO()
        enhanced.save(out, format="JPEG", quality=90)
        return out.getvalue()
    except Exception:
        return None


_SLAB_CROP_TRIGGER_RE = re.compile(
    r"\b(?:NGC|PCGS|ANACS|ICG|PMG|PSA|BGS|CGC|SGC|TAG|CACG|SEGS|NGCCOIN|FIRST\s*DAY|ULTRA\s*CAMEO|ULTRACAMEO|DETAILS)\b",
    re.I,
)
_BULLION_CLAHE_TRIGGER_RE = re.compile(
    r"\b(?:GEIGER|EDELMETALLE|FEINSILBER|ASSAY|PAMP|VALCAMBI|HERAEUS|FINE\s+SILVER|FINE\s+GOLD|999\.?9?)\b",
    re.I,
)
_BOTTOM_ROI_TRIGGER_RE = re.compile(
    r"\b(?:CERTIFICATE\s+OF\s+AUTHENTICITY|MINTAGE|EDITION\s+LIMIT|POK[EÉ]MON|TOPPS|PANINI|BOWMAN|UPPER\s+DECK|WIZARDS|FEDERAL\s+RESERVE|SILVER\s+CERTIFICATE|BANKNOTE|PMG)\b",
    re.I,
)
_ANY_YEAR_RE = re.compile(r"\b(?:1[7-9]\d{2}|20[0-3]\d)\b")
_ANY_HYPHEN_CERT_RE = re.compile(r"\b\d{6,8}-\d{3}\b")


def extract_text_from_images(
    images: list[tuple[bytes, str]],
    *,
    deadline: float | None = None,
    max_lines: int = 120,
    max_chars: int = 4000,
) -> str:
    """Run local in-process OCR across uploaded images and return bounded extracted text lines."""
    engine = _get_ocr_engine()
    if engine is None:
        return ""

    lines: list[str] = []
    seen: set[str] = set()
    total_chars = 0

    def _collect_from_bytes(preprocessed: bytes) -> bool:
        nonlocal total_chars
        try:
            result, _ = engine(preprocessed)
        except Exception as exc:
            logger.debug("RapidOCR failed on image: %s", exc)
            return False
        if not result:
            return False
        for entry in result:
            if not isinstance(entry, (list, tuple)) or len(entry) < 2:
                continue
            text = str(entry[1]).strip()
            try:
                conf = float(entry[2]) if len(entry) > 2 and entry[2] is not None else 1.0
            except (TypeError, ValueError):
                continue
            if not math.isfinite(conf) or conf < 0.4:
                continue
            if text and text not in seen:
                seen.add(text)
                lines.append(text)
                total_chars += len(text) + 1
                if len(lines) >= max_lines or total_chars >= max_chars:
                    return True
        return False

    for img_bytes, _ in images:
        if deadline is not None and time.monotonic() >= deadline:
            break
        preprocessed = _preprocess_image_for_ocr(img_bytes)
        if not preprocessed:
            continue
        if _collect_from_bytes(preprocessed):
            return "\n".join(lines)[:max_chars]

    # High-res top-45% slab-label pass whenever slab cues exist (even if year/cert already found).
    combined = "\n".join(lines)
    if (
        combined
        and _SLAB_CROP_TRIGGER_RE.search(combined)
        and (deadline is None or time.monotonic() < deadline)
        and len(lines) < max_lines
        and total_chars < max_chars
    ):
        for img_bytes, _ in images:
            if deadline is not None and time.monotonic() >= deadline:
                break
            cropped = _preprocess_slab_label_crop(img_bytes)
            if not cropped:
                continue
            if _collect_from_bytes(cropped):
                return "\n".join(lines)[:max_chars]

    # CLAHE + bilateral-filter pass across all faces for stamped metallic serials (e.g. Geiger backs).
    combined = "\n".join(lines)
    if (
        combined
        and _BULLION_CLAHE_TRIGGER_RE.search(combined)
        and (deadline is None or time.monotonic() < deadline)
        and len(lines) < max_lines
        and total_chars < max_chars
    ):
        for img_bytes, _ in images:
            if deadline is not None and time.monotonic() >= deadline:
                break
            clahe_bytes = _preprocess_metal_clahe_for_ocr(img_bytes)
            if not clahe_bytes:
                continue
            if _collect_from_bytes(clahe_bytes):
                return "\n".join(lines)[:max_chars]

    # Bottom-42% ROI pass for card numbers, banknote serials/blocks, and COA footers.
    combined = "\n".join(lines)
    if (
        combined
        and _BOTTOM_ROI_TRIGGER_RE.search(combined)
        and (deadline is None or time.monotonic() < deadline)
        and len(lines) < max_lines
        and total_chars < max_chars
    ):
        for img_bytes, _ in images:
            if deadline is not None and time.monotonic() >= deadline:
                break
            bottom_bytes = _preprocess_bottom_roi_for_ocr(img_bytes)
            if not bottom_bytes:
                continue
            if _collect_from_bytes(bottom_bytes):
                return "\n".join(lines)[:max_chars]

    return "\n".join(lines)[:max_chars]


_RETAIL_BARCODE_FORMATS = frozenset({"UPCA", "UPCE", "EAN13", "EAN8"})
_SAFE_TOKEN_RE = re.compile(r"^[A-Za-z0-9-]{4,24}$")
_PURE_CERT_DIGITS_RE = re.compile(r"^\d{7,10}$")
_PURE_HYPHEN_CERT_RE = re.compile(r"^\d{6,8}-\d{3}$")
_PURE_PRODUCT_CODE_RE = re.compile(r"^\d{8,14}$")
_ASSAY_SERIAL_RE = re.compile(r"^[A-Z]{1,3}-?\d{5,10}$")
_LABELED_SERIAL_RE = re.compile(
    r"^(?:S/?N|SERIAL(?:\s*NO\.?)?)\s*[:#-]?\s*([A-Za-z0-9-]{4,24})$",
    re.I,
)
_TAG_CONTEXT_RE = re.compile(
    r"\b(?:TAG|CARD|POK[EÉ]MON|TOPPS|PANINI|BOWMAN|UPPER\s+DECK|MAGIC|MTG|YU-?GI-?OH|LORCANA|ONE\s+PIECE|SPORTS)\b",
    re.I,
)
_ALLOWLISTED_COA_HOSTS: tuple[str, ...] = (
    "pamp.com",
    "veriscan.com",
    "geiger-edelmetalle.de",
    "geiger-edelmetalle.com",
    "valcambi.com",
    "perthmint.com",
    "mint.ca",
    "usmint.gov",
    "royalmint.com",
    "heraeus.com",
    "argor-heraeus.com",
    "scottsdalemint.com",
    "sunshinemint.com",
    "asahirefining.com",
    "goldback.com",
    "apmex.com",
    "jmbullion.com",
)


def _decode_barcodes_from_image(img: Image.Image) -> list[tuple[str, str]]:
    """Decode 1D/2D barcodes and QR codes from a PIL RGB image using zxing-cpp with OpenCV QR fallback."""
    found: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    try:
        import zxingcpp

        results = zxingcpp.read_barcodes(
            img,
            try_rotate=True,
            try_downscale=True,
            try_invert=True,
        )
        for res in results:
            if not getattr(res, "valid", True):
                continue
            txt = str(getattr(res, "text", "") or "").strip()
            fmt = re.sub(r"[^A-Za-z0-9]", "", str(getattr(res, "format", "") or "")).upper()
            if txt and (txt, fmt) not in seen:
                seen.add((txt, fmt))
                found.append((txt, fmt))
    except Exception as exc:
        logger.debug("zxing-cpp barcode decode skipped/failed: %s", exc)

    if found:
        return found

    try:
        import cv2
        import numpy as np

        detector = cv2.QRCodeDetector()
        arr = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
        data, _, _ = detector.detectAndDecode(arr)
        txt = (data or "").strip()
        if txt:
            found.append((txt, "QRCODE"))
    except Exception as exc:
        logger.debug("QR barcode OpenCV fallback failed: %s", exc)

    return found


def _classify_barcode_payload(
    raw_text: str,
    barcode_format: str,
    *,
    context_hint: str = "",
) -> dict[str, Any]:
    """Validate and classify a decoded 1D/2D barcode payload into slab, serial, product code, or COA URL."""
    clean = (raw_text or "").strip()
    if not clean or len(clean) > 512 or ".." in clean or any(ch in clean for ch in ("\r", "\n", "\x00")):
        return {}

    fmt = re.sub(r"[^A-Za-z0-9]", "", barcode_format or "").upper()

    # Retail packaging barcode (UPC/EAN on mint boxes / COAs) — never treat as slab cert_number.
    if fmt in _RETAIL_BARCODE_FORMATS and _PURE_PRODUCT_CODE_RE.fullmatch(clean):
        return {"kind": "product_code", "product_code": clean, "barcode_format": fmt}

    from .barcode_parser import parse_slab_barcode

    parsed = parse_slab_barcode(clean, context_hint=context_hint)
    if parsed is not None:
        bf = parsed.get("barcode_format")
        cert = str(parsed.get("cert_number") or "").strip()
        if bf == "URL" and _SAFE_TOKEN_RE.fullmatch(cert):
            return {
                "kind": "slab",
                "cert_number": cert,
                "grading_service": str(parsed.get("grading_service") or ""),
                "grade": str(parsed.get("grade") or ""),
                "verification_url": str(parsed.get("verification_url") or ""),
                "barcode_format": fmt,
            }
        if bf == "URL_OPAQUE":
            return {
                "kind": "slab",
                "cert_number": "",
                "grading_service": str(parsed.get("grading_service") or "NGC"),
                "grade": "",
                "verification_url": str(parsed.get("verification_url") or ""),
                "barcode_format": fmt,
            }
        if bf == "NGC_CODE128" and _PURE_HYPHEN_CERT_RE.fullmatch(cert):
            return {
                "kind": "slab",
                "cert_number": cert,
                "grading_service": "NGC",
                "grade": "",
                "verification_url": str(parsed.get("verification_url") or ""),
                "barcode_format": fmt,
            }
        if bf == "PCGS_COMPOSITE" and _SAFE_TOKEN_RE.fullmatch(cert):
            return {
                "kind": "slab",
                "cert_number": cert,
                "grading_service": "PCGS",
                "grade": str(parsed.get("grade") or ""),
                "verification_url": str(parsed.get("verification_url") or ""),
                "barcode_format": fmt,
            }
        if bf == "HYPHENATED_NGC_PMG" and _PURE_HYPHEN_CERT_RE.fullmatch(clean):
            return {
                "kind": "slab",
                "cert_number": cert,
                "grading_service": str(parsed.get("grading_service") or ""),
                "grade": "",
                "verification_url": str(parsed.get("verification_url") or ""),
                "barcode_format": fmt,
            }
        if bf == "TAG_ALNUM" and _SAFE_TOKEN_RE.fullmatch(cert):
            # Disambiguate TAG graded card cert vs bullion/COA assay serial (e.g. Geiger A1234567, PAMP C012345).
            if _TAG_CONTEXT_RE.search(context_hint or ""):
                return {
                    "kind": "slab",
                    "cert_number": cert,
                    "grading_service": "TAG",
                    "grade": "",
                    "verification_url": str(parsed.get("verification_url") or ""),
                    "barcode_format": fmt,
                }
            if _ASSAY_SERIAL_RE.fullmatch(clean.upper()):
                return {"kind": "serial", "serial_number": clean.upper(), "barcode_format": fmt}
            return {}
        if bf == "NUMERIC_6" and parsed.get("grading_service") and _SAFE_TOKEN_RE.fullmatch(cert):
            return {
                "kind": "slab",
                "cert_number": cert,
                "grading_service": str(parsed["grading_service"]),
                "grade": "",
                "verification_url": str(parsed.get("verification_url") or ""),
                "barcode_format": fmt,
            }
        if bf == "NUMERIC_AMBIGUOUS" and _PURE_CERT_DIGITS_RE.fullmatch(clean):
            return {
                "kind": "slab",
                "cert_number": cert,
                "grading_service": str(parsed.get("grading_service") or ""),
                "grade": "",
                "verification_url": str(parsed.get("verification_url") or ""),
                "barcode_format": fmt,
            }

    # Explicitly labeled or bullion COA / assay serial barcode.
    labeled_serial = _LABELED_SERIAL_RE.fullmatch(clean)
    if labeled_serial:
        return {
            "kind": "serial",
            "serial_number": labeled_serial.group(1).upper(),
            "barcode_format": fmt,
        }
    if _ASSAY_SERIAL_RE.fullmatch(clean.upper()):
        return {"kind": "serial", "serial_number": clean.upper(), "barcode_format": fmt}

    # Allowlisted mint / refiner HTTPS COA verification QR URL.
    parsed_url = urlparse(clean)
    hostname = (parsed_url.hostname or "").lower()
    if parsed_url.scheme.lower() == "https" and hostname and any(
        hostname == allowed or hostname.endswith(f".{allowed}") for allowed in _ALLOWLISTED_COA_HOSTS
    ):
        query_params = parse_qs(parsed_url.query)
        serial_found = ""
        for param_name in ("serial", "sn", "cert", "code", "id"):
            values = query_params.get(param_name)
            if not values:
                continue
            cand = str(values[0] or "").strip()
            if _SAFE_TOKEN_RE.fullmatch(cand):
                serial_found = cand.upper()
                break
        return {
            "kind": "coa_url",
            "coa_url": clean,
            "serial_number": serial_found,
            "barcode_format": fmt,
        }

    return {}


_BARCODE_HOST_SERVICES: tuple[tuple[str, str], ...] = (
    ("ngccoin.com", "NGC"),
    ("pmgnotes.com", "PMG"),
    ("pcgs.com", "PCGS"),
    ("psacard.com", "PSA"),
    ("cgccards.com", "CGC"),
)


def extract_barcode_payloads(
    images: list[tuple[bytes, str]],
    *,
    context_hint: str = "",
) -> dict[str, Any]:
    """Decode 1D/2D barcodes and QR codes across images and aggregate validated slab/COA metadata."""
    aggregated: dict[str, Any] = {
        "cert_number": "",
        "grading_service": "",
        "grade": "",
        "verification_url": "",
        "serial_number": "",
        "product_code": "",
        "coa_url": "",
        "barcode_format": "",
    }
    decoded_all: list[tuple[str, str]] = []
    inferred_services: list[str] = []
    for img_bytes, _ in images:
        try:
            img, _ = safe_open_image(img_bytes, draft_max_dimension=1600)
            img = img.convert("RGB")
            if max(img.size) > 1600:
                img.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
            decoded = _decode_barcodes_from_image(img)
        except Exception as exc:
            logger.debug("Barcode extraction skipped for image: %s", exc)
            continue

        for raw_text, fmt in decoded:
            decoded_all.append((raw_text, fmt))
            low = (raw_text or "").lower()
            for host, svc in _BARCODE_HOST_SERVICES:
                if host in low and svc not in inferred_services:
                    inferred_services.append(svc)

    effective_hint = f"{context_hint} {' '.join(inferred_services)}".strip()
    has_cert_url = False
    for raw_text, fmt in decoded_all:
        classified = _classify_barcode_payload(raw_text, fmt, context_hint=effective_hint)
        if not classified:
            continue
        if not aggregated["barcode_format"] and classified.get("barcode_format"):
            aggregated["barcode_format"] = classified["barcode_format"]
        cand_cert = str(classified.get("cert_number") or "")
        cand_url = str(classified.get("verification_url") or "")
        if cand_cert and cand_url and not has_cert_url:
            aggregated["verification_url"] = cand_url
            has_cert_url = True
        for field in (
            "cert_number",
            "grading_service",
            "grade",
            "verification_url",
            "serial_number",
            "product_code",
            "coa_url",
        ):
            if not aggregated[field] and classified.get(field):
                aggregated[field] = classified[field]
    return aggregated


def extract_barcode_hint(images: list[tuple[bytes, str]]) -> str:
    """
    Decode 1D/2D barcodes and QR codes from uploaded images (e.g. PCGS/NGC/PMG/PSA slab codes)
    and return any validated certification number. Returns empty string if none found.
    """
    return str(extract_barcode_payloads(images).get("cert_number") or "")


_WORD_DENOM_MAP: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bONE\s+HUNDRED\s+DOLLARS?\b", re.I), "$100"),
    (re.compile(r"\bFIFTY\s+DOLLARS?\b", re.I), "$50"),
    (re.compile(r"\bTWENTY\s+DOLLARS?\b", re.I), "$20"),
    (re.compile(r"\bTEN\s+DOLLARS?\b", re.I), "$10"),
    (re.compile(r"\bFIVE\s+DOLLARS?\b", re.I), "$5"),
    (re.compile(r"\bTWO\s+DOLLARS?\b", re.I), "$2"),
    (re.compile(r"\bONE\s+DOLLAR\b", re.I), "$1"),
    (re.compile(r"\bHALF\s+DOLLAR\b", re.I), "50 Cents"),
    (re.compile(r"\bQUARTER\s+DOLLAR\b", re.I), "25 Cents"),
    (re.compile(r"\bONE\s+DIME\b", re.I), "10 Cents"),
    (re.compile(r"\bFIVE\s+CENTS\b", re.I), "5 Cents"),
    (re.compile(r"\bONE\s+CENT\b", re.I), "1 Cent"),
    (re.compile(r"\bPENNY\b", re.I), "1 Cent"),
    # Bare CENT line when OCR drops "ONE" (do not use CENTS — that matches 5/50 CENTS)
    (re.compile(r"(?<!\d)\bCENT\b", re.I), "1 Cent"),
]


_DETAILS_REASON_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bENVIRONMENTAL\s+DAMAGE\b", re.I), "ENVIRONMENTAL_DAMAGE"),
    (re.compile(r"\bQUESTIONABLE\s+COLOR\b", re.I), "QUESTIONABLE_COLOR"),
    (re.compile(r"\bALTERED\s+SURFACES?\b", re.I), "ALTERED_SURFACES"),
    (re.compile(r"\bCLEANED\b", re.I), "CLEANED"),
    (re.compile(r"\bWHIZZED\b", re.I), "WHIZZED"),
    (re.compile(r"\bSCRATCHED\b", re.I), "SCRATCHED"),
    (re.compile(r"\bTOOLED\b", re.I), "TOOLED"),
    (re.compile(r"\bCORROSION\b|\bCORRODED\b", re.I), "CORROSION"),
    (re.compile(r"\bHOLED\b", re.I), "HOLED"),
    (re.compile(r"\bPLUGGED\b", re.I), "PLUGGED"),
    (re.compile(r"\bBENT\b", re.I), "BENT"),
    (re.compile(r"\bDAMAGED\b", re.I), "DAMAGED"),
    (re.compile(r"\bGENUINE\b", re.I), "GENUINE"),
)

_ERROR_TYPE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bOFF[-\s]?CENTER\b", re.I), "Off-Center"),
    (re.compile(r"\bBROADSTRIKE\b|\bBROADSTRUCK\b", re.I), "Broadstrike"),
    (re.compile(r"\bCLIPPED\s+PLANCHET\b|\bCURVED\s+CLIP\b", re.I), "Clipped Planchet"),
    (re.compile(r"\bSTRUCK\s+THRU\b|\bSTRUCK\s+THROUGH\b", re.I), "Struck Thru"),
    (re.compile(r"\bDOUBLED?\s+DIE\b", re.I), "Doubled Die"),
    (re.compile(r"\bDIE\s+CRACK\b", re.I), "Die Crack"),
    (re.compile(r"\bCUD\b", re.I), "Cud"),
    (re.compile(r"\bWRONG\s+PLANCHET\b", re.I), "Wrong Planchet"),
    (re.compile(r"\bMULE\b", re.I), "Mule"),
    (re.compile(r"\bLAMINATION\b", re.I), "Lamination"),
    (re.compile(r"\bMINT\s+ERROR\b", re.I), "Mint Error"),
)


def _extract_grade_and_surface_modifiers(
    upper: str, grading_service: str, grade: str
) -> dict[str, Any]:
    """Extract strike_designation, color_designation, details_reason, surface_problems, variety, error_type."""
    strike = "NONE"
    for pat, code in (
        (re.compile(r"\b(?:UCAM|ULTRA\s*CAMEO|ULTRACAMEO)\b"), "UCAM"),
        (re.compile(r"\b(?:DCAM|DEEP\s*CAMEO|DEEPCAMEO)\b"), "DCAM"),
        (re.compile(r"\b(?:CAM|CAMEO)\b"), "CAM"),
        (re.compile(r"\bDMPL\b"), "DMPL"),
        (re.compile(r"\bDPL\b"), "DPL"),
        (re.compile(r"\bFSB\b"), "FSB"),
        (re.compile(r"\bFBL\b"), "FBL"),
        (re.compile(r"\bFH\b"), "FH"),
        (re.compile(r"\bFB\b"), "FB"),
    ):
        if pat.search(upper):
            strike = code
            break
    if strike == "NONE" and grading_service != "NONE":
        if re.search(r"\bPL\b", upper):
            strike = "PL"
        elif re.search(r"(?<!-)\bFS\b(?!-?\d)", upper):
            strike = "FS"

    color = "NONE"
    if grading_service != "NONE" or re.search(r"\b(?:MS|PR|PF|AU)\s*\d{2}\s*(?:RD|RB|BN)\b", upper):
        col_m = re.search(r"(?:\b(?:MS|PR|PF|AU|XF|SP)\s*-?\s*\d{2}\s*|\b)(RD|RB|BN)\b", upper)
        if col_m:
            color = col_m.group(1)

    surface_problems: list[str] = []
    for pat, code in _DETAILS_REASON_PATTERNS:
        if pat.search(upper) and code not in surface_problems:
            surface_problems.append(code)
    is_details = bool("DETAILS" in upper or surface_problems)
    details_reason = surface_problems[0] if surface_problems else ("GENUINE" if "GENUINE" in upper else "NONE")

    variety = ""
    var_m = re.search(r"\b(VAM[-\s]?\d+[A-Z]?|FS[-\s]?\d+|DDO|DDR|RPM|WAM)\b", upper)
    if var_m:
        variety = re.sub(r"\s+", "-", var_m.group(1).upper())

    error_type = ""
    for pat, label in _ERROR_TYPE_PATTERNS:
        if pat.search(upper):
            error_type = label
            break

    return {
        "strike_designation": strike,
        "color_designation": color,
        "is_details_grade": is_details,
        "details_reason": details_reason,
        "surface_problems": surface_problems,
        "variety": variety,
        "error_type": error_type,
    }


def _extract_coa_and_mintage(upper: str, *, is_card_context: bool) -> dict[str, Any]:
    """Extract COA mintage, numbered edition serials (e.g. 142/500), and authenticator hints."""
    mintage: int | None = None
    coa_serial = ""
    has_coa_cue = bool(
        re.search(
            r"\b(?:CERTIFICATE\s+OF\s+AUTHENTICITY|\bCOA\b|EDITION\s*(?:LIMIT|SIZE)|LIMITED\s+EDITION|LIMITED\s+TO|MINTAGE|CERTIFIED\s+AUTHENTIC)\b",
            upper,
        )
    )
    mintage_m = re.search(
        r"\b(?:MINTAGE|EDITION\s*(?:LIMIT|SIZE)|LIMITED\s*(?:EDITION\s*)?(?:TO|OF)|RUN\s*OF)\s*[:#]?\s*([\d,]{2,9})\b",
        upper,
    )
    if mintage_m:
        try:
            val = int(mintage_m.group(1).replace(",", ""))
            if 2 <= val <= 500_000_000:
                mintage = val
        except ValueError:
            pass

    if has_coa_cue or not is_card_context:
        ratio_m = re.search(r"(?:#|NO\.?|SERIAL\s*[:#]?\s*)?\b(\d{1,6})\s*/\s*([\d,]{2,7})\b", upper)
        if ratio_m and (has_coa_cue or re.search(r"\b(?:SERIAL|EDITION|LIMITED|#)\b", upper)):
            try:
                num = int(ratio_m.group(1))
                denom = int(ratio_m.group(2).replace(",", ""))
                if 1 <= num <= denom and denom >= 10:
                    coa_serial = f"{num}/{denom}"
                    if mintage is None:
                        mintage = denom
            except ValueError:
                pass

    return {"mintage": mintage, "coa_serial": coa_serial, "has_coa_cue": has_coa_cue}


def parse_ocr_numismatic_hints(
    ocr_text: str, barcode_hint: str | None = None
) -> dict[str, Any]:
    """Parse structured numismatic, paper-currency, slab, and bullion hints from OCR text."""
    text = (ocr_text or "").strip()
    upper = text.upper()

    # 1. Grading service
    grading_service = "NONE"
    if "PCGS" in upper and "BANKNOTE" in upper:
        grading_service = "PCGS_BANKNOTE"
    elif "PCGS" in upper:
        grading_service = "PCGS"
    elif "PMG" in upper:
        grading_service = "PMG"
    elif "NGC" in upper or "NUMISMATIC GUARANTY" in upper:
        grading_service = "NGC"
    elif "CACG" in upper or re.search(
        r"\bCAC\s*(?:MS|PR|PF|AU|XF|EF|VF|VG|F|G|AG|GENUINE)\b", upper
    ):
        grading_service = "CACG"
    elif "ANACS" in upper:
        grading_service = "ANACS"
    elif "ICG" in upper:
        grading_service = "ICG"
    elif re.search(r"\bSEGS\b", upper) or "SOVEREIGN ENTITIES" in upper:
        grading_service = "SEGS"
    elif re.search(r"\bPSA\b", upper):
        grading_service = "PSA"
    elif re.search(r"\b(?:BGS|BECKETT)\b", upper):
        grading_service = "BGS"
    elif re.search(r"\bCGC\b", upper):
        grading_service = "CGC"
    elif re.search(r"\bSGC\b", upper):
        grading_service = "SGC"
    elif re.search(r"\bTAG\b", upper):
        grading_service = "TAG"

    # 2. Grade
    grade = ""
    slab_designation = ""
    if grading_service in {"PSA", "BGS", "CGC", "SGC", "TAG"}:
        card_grade_match = re.search(
            r"\b(?:GEM\s*MT|GEM\s*MINT|PRISTINE|MINT|NM-MT|NM|EX-MT|EX|VG-EX|VG|GOOD|PR)\s*(10|9\.5|9|8\.5|8|7\.5|7|6\.5|6|5|4|3|2|1)\b",
            upper,
        )
        if card_grade_match:
            grade = card_grade_match.group(1)
        else:
            svc_grade_match = re.search(
                rf"\b{grading_service}\s*[-]?\s*(10|9\.5|9|8\.5|8|7\.5|7|6|5|4|3|2|1)\b",
                upper,
            )
            if svc_grade_match:
                grade = svc_grade_match.group(1)
    elif grading_service != "NONE":
        grade_match = re.search(
            r"\b(CAC\s+)?(MS|PR|PF|SP|AU|XF|EF|VF|VG|F|G|AG|FR|PO)\s*-?\s*([1-7][0-9O]|[1-9])(?:\s*(ULTRA\s*CAMEO|DEEP\s*CAMEO|CAMEO|UCAM|DCAM|CAM|UC|DMPL|PL|EPQ|PPQ|\+|★)|\b)",
            upper,
        )
        if grade_match:
            cac_prefix = (grade_match.group(1) or "").strip()
            g_prefix = grade_match.group(2)
            g_num_raw = grade_match.group(3)
            g_num = g_num_raw.replace("O", "0")
            desig_raw = re.sub(r"\s+", " ", (grade_match.group(4) or "")).strip()
            if desig_raw == "ULTRACAMEO":
                desig_raw = "ULTRA CAMEO"
                slab_designation = "Ultra Cameo"
            elif desig_raw == "DEEPCAMEO":
                desig_raw = "DEEP CAMEO"
                slab_designation = "Deep Cameo"
            elif desig_raw == "ULTRA CAMEO":
                slab_designation = "Ultra Cameo"
            elif desig_raw == "DEEP CAMEO":
                slab_designation = "Deep Cameo"
            elif desig_raw == "CAMEO":
                slab_designation = "Cameo"
            core = (
                f"{g_prefix} {g_num}"
                if ("O" in g_num_raw or desig_raw in {"ULTRA CAMEO", "DEEP CAMEO", "CAMEO"})
                else f"{g_prefix}{g_num}"
            )
            grade = " ".join(p for p in (cac_prefix, core, desig_raw) if p).strip()
        else:
            note_grade = re.search(r"\b([1-7]\d\s*(?:EPQ|PPQ))\b", upper)
            if note_grade:
                grade = re.sub(r"\s+", " ", note_grade.group(1)).strip()
            elif "BRILLIANT UNCIRCULATED" in upper:
                grade = "BU"
            elif re.search(r"\bGENUINE\b", upper):
                grade = "Genuine"
    else:
        sheldon_match = re.search(
            r"\b(MS|PR|PF)\s*-?\s*([1-7][0-9O])(?:\s*(ULTRA\s*CAMEO|DEEP\s*CAMEO|CAMEO|UCAM|DCAM|CAM|UC|DMPL|PL|\+|★)|\b)",
            upper,
        )
        if sheldon_match:
            g_prefix = sheldon_match.group(1)
            g_num_raw = sheldon_match.group(2)
            g_num = g_num_raw.replace("O", "0")
            desig_raw = re.sub(r"\s+", " ", (sheldon_match.group(3) or "")).strip()
            if desig_raw == "ULTRACAMEO":
                desig_raw = "ULTRA CAMEO"
                slab_designation = "Ultra Cameo"
            elif desig_raw == "DEEPCAMEO":
                desig_raw = "DEEP CAMEO"
                slab_designation = "Deep Cameo"
            elif desig_raw == "ULTRA CAMEO":
                slab_designation = "Ultra Cameo"
            elif desig_raw == "DEEP CAMEO":
                slab_designation = "Deep Cameo"
            elif desig_raw == "CAMEO":
                slab_designation = "Cameo"
            core = (
                f"{g_prefix} {g_num}"
                if ("O" in g_num_raw or desig_raw in {"ULTRA CAMEO", "DEEP CAMEO", "CAMEO"})
                else f"{g_prefix}{g_num}"
            )
            grade = " ".join(p for p in (core, desig_raw) if p).strip()

    # 3. Cert number. PCGS labels print spec/cert (5875.64/53646429); store the cert only.
    from .barcode_parser import is_valid_cert_number_for_service

    cert_number = (barcode_hint or "").strip()
    hinted_slash = re.fullmatch(r"\d{3,7}\.\d{1,2}/(\d{7,10})", cert_number)
    if hinted_slash:
        cert_number = hinted_slash.group(1)
    if (
        cert_number
        and grading_service in {"NGC", "PMG"}
        and not is_valid_cert_number_for_service(grading_service, cert_number)
    ):
        cert_number = ""
    if not cert_number and grading_service != "NONE":
        pcgs_slash = re.search(r"\b\d{4,7}\.\d{1,2}/(\d{7,10})\b", upper)
        ngc_dash = re.search(r"\b(\d{6,8})[-–—](\d{3})\b", upper)
        ngc_dot = (
            re.search(r"(?<!\d)(\d{6,8})\.(\d{3})(?!\d|/)", upper)
            if grading_service in {"NGC", "PMG"}
            else None
        )
        cert_match = re.search(r"(?:CERT(?:\s*#|\s*NO\.?)?|#)\s*:?\s*(\d{6,8}-\d{3}|\d{7,10})\b", upper)
        if pcgs_slash:
            cert_number = pcgs_slash.group(1)
        elif ngc_dash:
            cert_number = f"{ngc_dash.group(1)}-{ngc_dash.group(2)}"
        elif ngc_dot:
            cert_number = f"{ngc_dot.group(1)}-{ngc_dot.group(2)}"
        elif cert_match and is_valid_cert_number_for_service(grading_service, cert_match.group(1)):
            cert_number = cert_match.group(1)
        elif grading_service not in {"NGC", "PMG"}:
            # Look for standalone 7-10 digit slab registry number (NEVER for NGC/PMG,
            # where 8-digit reverse hologram security serials sit under the QR code).
            digits_match = re.search(r"\b(\d{7,10})\b", upper)
            if digits_match:
                cert_number = digits_match.group(1)

    # 4. Bullion/Geiger cues and serial numbers (banknote vs bar)
    is_bullion_or_geiger = any(
        kw in upper
        for kw in (
            "GEIGER",
            "EDELMETALLE",
            "FEINSILBER",
            "FINE SILVER",
            "FINE GOLD",
            "TROY OZ",
            ".999",
            "BULLION",
            "ASSAY",
            "BAR",
        )
    )
    serial_number = ""
    has_banknote_serial = False
    if not is_bullion_or_geiger:
        serial_match = re.search(r"\b([A-Z]{1,2}\s?\d{8}\s?[A-Z\*★])(?![A-Z0-9*★])", upper)
        if serial_match:
            candidate_sn = re.sub(r"\s+", "", serial_match.group(1))
            if not candidate_sn.startswith(("MS", "PR", "PF", "AU", "VF", "XF")):
                serial_number = candidate_sn
        if not serial_number:
            alt_serial = re.search(r"\b([A-Z]{1,2}\d{7,9}[A-Z\*]?)\b", upper)
            if alt_serial and not alt_serial.group(1).startswith(("MS", "PR", "PF", "AU", "VF", "XF")):
                serial_number = alt_serial.group(1)
        has_banknote_serial = bool(serial_number)
    if not serial_number:
        labeled_serial = re.search(
            r"\b(?:SERIAL\s*(?:NO\.?|NUM(?:BER)?|#)?|S/N|SN)\s*[:#]?\s*([A-Z0-9][A-Z0-9\-/]{3,23})\b",
            upper,
        )
        if labeled_serial:
            serial_number = labeled_serial.group(1)
    if not serial_number and is_bullion_or_geiger:
        _grade_prefixes = ("MS", "PR", "PF", "AU", "VF", "XF", "SP", "AG", "VG", "GD", "FR", "PO")
        for bar_match in re.finditer(r"\b([A-Z]\s?\d{6,8})\b", upper):
            cand = re.sub(r"\s+", "", bar_match.group(1))
            if not cand.startswith(_grade_prefixes):
                serial_number = cand
                break

    is_paper = (
        any(
            kw in upper
            for kw in (
                "FEDERAL RESERVE",
                "SILVER CERTIFICATE",
                "UNITED STATES NOTE",
                "TREASURY",
                "SERIES",
                "LEGAL TENDER",
                "BANKNOTE",
                "PMG",
                "PCGS BANKNOTE",
                "GOLDBACK",
                "NEGOTIABLE INSTRUMENT",
            )
        )
        or has_banknote_serial
    )

    # 5. Year / Series
    year = ""
    series_match = re.search(r"\bSERIES\s+(1[7-9]\d{2}|20[0-2]\d)\s*([A-Z])?\b", upper)
    if series_match:
        year = f"{series_match.group(1)}{series_match.group(2) or ''}"
    else:
        # Dual commemorative dates (1776 ~ 2026 / 1776-2026): prefer the modern issue year
        dual = re.search(r"\b(1[7-9]\d{2})\s*[~\-–—]\s*(20[0-3]\d)\b", upper)
        if dual:
            year = dual.group(2)
        else:
            year_matches = re.findall(r"(?<![0-9])(1[7-9]\d{2}|20[0-3]\d)(?![0-9])", upper)
            if year_matches:
                # Prefer the latest modern year when both founding + issue years appear
                modern = [y for y in year_matches if y.startswith("20")]
                year = max(modern) if modern else year_matches[0]

    mint_mark = ""
    mm_match = (
        re.search(r"(?<![0-9])(?:18|19|20)\d{2}\s*[-–—]\s*([PDSCOW])(?![A-Z0-9])", upper)
        or re.search(
            r"(?<![0-9])(?:18|19|20)\d{2}\s*([PDSCOW])(?=$|[^A-Z0-9]|(?:CLAD|SILVER|GOLD|PROOF|50C|25C|10C|5C|1C|S1\b|AUSTR|VDB|RD|RB|BN))",
            upper,
        )
        or re.search(r"\bMINT\s*MARK\s*[:#]?\s*([PDSCOW])\b", upper)
    )
    if mm_match:
        mint_mark = mm_match.group(1)

    friedberg_number = ""
    fr_match = re.search(r"\bFR\.?\s*(\d{1,4}[A-Z]?(?:-[A-Z0-9]+)?)\b", upper)
    if fr_match:
        friedberg_number = f"Fr. {fr_match.group(1)}"

    pick_number = ""
    pick_match = re.search(r"\b(?:PICK\s*#?\s*|P-)(\d{1,4}[A-Z]{0,2})\b", upper)
    if pick_match:
        pick_number = f"P-{pick_match.group(1)}"

    # 6. Denomination
    denomination = ""
    dollar_match = re.search(r"\$\s?(100|50|20|10|5|2|1)\b", upper)
    if dollar_match:
        denomination = f"${dollar_match.group(1)}"
    elif re.search(r"(?:18|19|20)\d{2}[PDSCOW]?S1(?![A-Z0-9])|(?<![A-Z0-9])S1(?![A-Z0-9])", upper):
        denomination = "$1"
    else:
        for pat, label in _WORD_DENOM_MAP:
            if pat.search(text):
                denomination = label
                break
    if not denomination:
        shorthand_c_match = re.search(
            r"(?:^|[\s\-/]|CLAD|SILVER|GOLD|PROOF|(?:1[7-9]\d{2}|20[0-3]\d)[PDSCOW]?)(50|25|10|5|1)\s*C(?![A-Z0-9])",
            upper,
        )
        if shorthand_c_match:
            c_map = {
                "50": "50 Cents",
                "25": "25 Cents",
                "10": "10 Cents",
                "5": "5 Cents",
                "1": "1 Cent",
            }
            denomination = c_map.get(shorthand_c_match.group(1), "")

    # 7. Metal, purity, weight
    # Circulating / plated novelty must not inherit bullion defaults.
    plated = bool(
        re.search(
            r"\b(?:\d{1,2}\s*K(?:T|ARAT)?\s+)?GOLD[-\s]?PLATED\b|\bPLATED\b|\bGOLD\s+PLATE\b",
            upper,
        )
    )
    from apps.catalog.weight_and_metal import (
        parse_stamped_metal,
        parse_stamped_purity,
        parse_stamped_weight,
    )

    metal_type = parse_stamped_metal(text) or "NONE" if not plated else "NONE"
    purity_dec = parse_stamped_purity(text) if not plated else None
    purity = float(purity_dec) if purity_dec is not None else 0.0

    weight_value = 0.0
    weight_unit = "OZ_T"
    parsed_wt = parse_stamped_weight(text, metal_hint=metal_type)
    if parsed_wt is not None:
        weight_value = float(parsed_wt.weight_value)
        weight_unit = parsed_wt.weight_unit

    # 8. Country & series hints
    country = ""
    if any(kw in upper for kw in ("AUSTRALIA", "AUSTRALLA", "PERTH MINT")):
        country = "Australia"
    elif any(kw in upper for kw in ("MEXICO", "MEXICOPESO", "MEXICAN")):
        country = "Mexico"
    elif "CANADA" in upper or "CANADIAN" in upper or "MAPLE LEAF" in upper:
        country = "Canada"
    elif any(kw in upper for kw in ("UNITED KINGDOM", "GREAT BRITAIN", "BRITANNIA", "THE ROYAL MINT")):
        country = "United Kingdom"
    elif any(kw in upper for kw in ("SOUTH AFRICA", "KRUGERRAND")):
        country = "South Africa"
    elif any(kw in upper for kw in ("AUSTRIA", "AUSTRIAN", "PHILHARMONIC")):
        country = "Austria"
    elif any(
        kw in upper
        for kw in (
            "UNITED STATES",
            "E PLURIBUS UNUM",
            "FEDERAL RESERVE",
            "LIBERTY",
            "IN GOD WE TRUST",
            "US MINT",
            "USMINT",
            "INGOD",
            "IN GOD",
            "WE TRUST",
            "WETRUST",
        )
    ):
        country = "United States"

    series = ""
    for kw, label in (
        ("MORGAN", "Morgan Dollar"),
        ("PEACE", "Peace Dollar"),
        ("WALKING LIBERTY", "Walking Liberty Half Dollar"),
        ("FRANKLIN", "Franklin Half Dollar"),
        ("KENNEDY", "Kennedy Half Dollar"),
        ("STANDING LIBERTY", "Standing Liberty Quarter"),
        ("WASHINGTON", "Washington Quarter"),
        ("MERCURY", "Mercury Dime"),
        ("ROOSEVELT", "Roosevelt Dime"),
        ("BUFFALO", "Buffalo Nickel"),
        ("JEFFERSON", "Jefferson Nickel"),
        ("INDIAN HEAD", "Indian Head Cent"),
        ("FLYING EAGLE", "Flying Eagle Cent"),
        ("BARBER", "Barber"),
        ("SEATED LIBERTY", "Seated Liberty"),
        ("TRADE DOLLAR", "Trade Dollar"),
        ("SAINT-GAUDENS", "Saint-Gaudens Double Eagle"),
        ("EISENHOWER", "Eisenhower Dollar"),
        ("SACAGAWEA", "Sacagawea Dollar"),
        ("SILVER CERTIFICATE", "Silver Certificate"),
        ("FEDERAL RESERVE", "Federal Reserve Note"),
        ("AMERICAN EAGLE", "American Eagle"),
        ("AMERICAN SILVER EAGLE", "American Silver Eagle"),
        ("AMERICAN GOLD EAGLE", "American Gold Eagle"),
        ("GEIGER", "Geiger Edelmetalle"),
        ("KRUGERRAND", "Krugerrand"),
        ("BRITANNIA", "Britannia"),
        ("MAPLE LEAF", "Maple Leaf"),
        ("LIBERTAD", "Libertad"),
        ("KOOKABURRA", "Kookaburra"),
        ("KOALA", "Koala"),
        ("PANDA", "Panda"),
        ("SOVEREIGN", "Sovereign"),
        ("LINCOLN", "Lincoln Cent"),
        ("SHIELD CENT", "Lincoln Shield Cent"),
    ):
        if kw in upper:
            series = label
            break

    title_force = ""
    # Circulating US cent bias: ONE CENT / PENNY + year → circulating copper cent, not bullion
    if denomination == "1 Cent" and year:
        if not series or series == "Lincoln Cent":
            year_int = int(re.sub(r"[^0-9]", "", year)[:4] or "0")
            if "SHIELD" in upper or year_int >= 2010:
                series = "Lincoln Shield Cent"
            elif "WHEAT" in upper or (1909 <= year_int <= 1958):
                series = "Lincoln Wheat Cent"
            else:
                series = series or "Lincoln Cent"
        if metal_type in ("NONE", "SILVER", "GOLD") and "CERTIFICATE" not in upper and not plated:
            # Circulating cents are copper / copper-plated zinc, never fine silver/gold
            # Wartime steel + novelty gold-plated pieces stay metal NONE (not bullion).
            if re.search(r"\bSTEEL\b", upper):
                metal_type = "NONE"
                purity = 0.0
            elif not re.search(r"\b(?:FINE|MEDAL|BULLION|\.999|999\+|TROY|OZ)\b", upper):
                metal_type = "COPPER"
        category_force_coin = True
    elif denomination == "10 Cents" or re.search(r"\bONE\s+DIME\b", upper):
        # Circulating US dime bias — especially 2026 Emerging Liberty Semiquincentennial
        bullionish = bool(re.search(r"\b(?:FINE\s+(?:GOLD|SILVER)|BULLION|\.9999?\b|TROY\s*OZ|1/\d+\s*OZ)\b", upper))
        emerging = bool(
            re.search(r"\bEMERGING\s+LIBERTY\b|\bLIBERTY\s+OVER\s+TYRANNY\b|\b1776\s*[~\-–—]\s*2026\b", upper)
            or (re.search(r"\b1776\b", upper) and re.search(r"\b2026\b", upper))
        )
        if emerging or (not bullionish and re.search(r"\bUNITED\s+STATES\b", upper)):
            denomination = "10 Cents"
            if emerging or year == "2026" or re.search(r"\b2026\b", upper):
                series = "Emerging Liberty"
                year = "2026"
                title_force = "2026 Emerging Liberty Dime"
            elif not series:
                series = "Roosevelt Dime"
            if metal_type in ("NONE", "SILVER", "GOLD", "COPPER") and not bullionish:
                metal_type = "NONE"
            weight_value = 2.268
            weight_unit = "G"
            purity = 0.0
            category_force_coin = True
        else:
            category_force_coin = False
    else:
        category_force_coin = False

    # 8b. Trading card hints
    card_game = ""
    for kw, canonical_game in (
        ("POKÉMON", "Pokémon"),
        ("POKEMON", "Pokémon"),
        ("MAGIC: THE GATHERING", "Magic: The Gathering"),
        ("MAGIC THE GATHERING", "Magic: The Gathering"),
        ("YU-GI-OH", "Yu-Gi-Oh!"),
        ("YUGIOH", "Yu-Gi-Oh!"),
        ("LORCANA", "Disney Lorcana"),
        ("ONE PIECE", "One Piece"),
        ("TOPPS", "Sports — Baseball"),
        ("PANINI", "Sports — Basketball"),
        ("BOWMAN", "Sports — Baseball"),
        ("UPPER DECK", "Sports — Hockey"),
        ("DONRUSS", "Sports — Football"),
        ("FLEER", "Sports — Basketball"),
        ("SCORE", "Sports — Football"),
        ("LEAF", "Sports"),
    ):
        if kw in upper:
            if kw == "LEAF" and "MAPLE LEAF" in upper:
                continue
            card_game = canonical_game
            break

    card_stat_match = bool(
        re.search(
            r"\b(?:\d{2,3}\s*HP|STAGE\s*[12]|BASIC\s*POK[EÉ]MON|TRAINER|ENERGY|1ST\s*EDITION|ROOKIE\s*CARD|\bRC\b|\bATK\b|\bDEF\b)\b",
            upper,
        )
        or any(
            m in upper
            for m in (
                "NINTENDO",
                "CREATURES",
                "GAMEFREAK",
                "WIZARDS OF THE COAST",
                "WIZARDS",
                "KONAMI",
                "BANDAI",
            )
        )
    )
    if not card_game and card_stat_match:
        if any(pk in upper for pk in ("HP", "POKEMON", "POKÉMON", "NINTENDO", "GAMEFREAK")):
            card_game = "Pokémon"
        elif any(mtg in upper for mtg in ("WIZARDS", "MAGIC")):
            card_game = "Magic: The Gathering"
        elif "KONAMI" in upper:
            card_game = "Yu-Gi-Oh!"
        elif any(sp in upper for sp in ("ROOKIE", "RC", "PANINI", "TOPPS", "BOWMAN", "UPPER DECK", "DONRUSS", "FLEER")):
            card_game = "Sports"
        else:
            card_game = "Trading Card"

    card_number = ""
    set_code = ""
    card_edition = ""
    rarity = ""
    card_ctx = bool(card_game or card_stat_match or grading_service in {"PSA", "BGS", "CGC", "SGC", "TAG"})
    if card_ctx:
        card_num_match = (
            re.search(r"\b([A-Z]{2,5}\d{2,4}(?:/[A-Z]{0,4}\d{2,4})?)\b", upper)
            or re.search(r"\b(\d{1,3}/\d{1,3})\b", upper)
            or re.search(r"(?:NO\.?|#)\s*(\d{1,4})\b", upper)
        )
        if card_num_match:
            card_number = card_num_match.group(1)
        set_m = re.search(r"\b(SVI|OBF|PAL|PAF|TEF|TWM|SFA|SCR|SSP|PRE|SWSH|OP\d{2}|LOB|MRD|MRL|PSV)\b", upper)
        if set_m:
            set_code = set_m.group(1)
        for ed_kw, ed_label in (
            ("1ST EDITION", "1st Edition"),
            ("SHADOWLESS", "Shadowless"),
            ("REFRACTOR", "Refractor"),
            ("PRIZM", "Prizm"),
            ("ROOKIE", "Rookie"),
        ):
            if ed_kw in upper:
                card_edition = ed_label
                break
        for r_kw, r_label in (
            ("SECRET RARE", "Secret Rare"),
            ("ILLUSTRATION RARE", "Illustration Rare"),
            ("ULTRA RARE", "Ultra Rare"),
            ("ALT ART", "Alt Art"),
            ("MYTHIC", "Mythic"),
        ):
            if r_kw in upper:
                rarity = r_label
                break
    coinish_denom = bool(
        re.search(
            r"\b(?:CENT|PENNY|NICKEL|DIME|QUARTER|DOLLAR|HALF\s*DOLLAR|5\s*C(?:ENTS?)?|10\s*C|25\s*C|50\s*C)\b",
            upper,
        )
        or denomination
        in {"1 Cent", "5 Cents", "10 Cents", "25 Cents", "50 Cents", "1 Dollar", "$1", "$5", "$10", "$20", "$50", "$100"}
    )
    # SGC/PSA also slab coins — only treat as trading-card when card cues beat coin cues.
    is_card = bool(card_game) or card_stat_match or (
        grading_service in {"PSA", "BGS", "CGC", "SGC", "TAG"} and not coinish_denom
    )
    in_flip_2x2 = bool(re.search(r"\b(?:2\s*[xX]\s*2|COIN\s+FLIP|FLIPPER|IN\s+FLIP|SAFLIP)\b", upper))
    shorthand = parse_2x2_collector_shorthand(text) if (in_flip_2x2 or re.search(r"\b(?:VAM|FS-\d+|PVC|MYLAR)\b", upper)) else {}
    holder_type = ""
    holder_material = ""
    pvc_risk = False
    if re.search(r"\b(?:PVC|VINYL\s+FLIP)\b", upper):
        holder_type = "PLASTIC_2X2_PVC"
        holder_material = "PVC"
        pvc_risk = True
    elif re.search(r"\b(?:SAFLIP|MYLAR\s+FLIP|ARCHIVAL\s+FLIP)\b", upper):
        holder_type = "PLASTIC_2X2_MYLAR"
        holder_material = "MYLAR"
    elif in_flip_2x2:
        holder_type = "CARDBOARD_2X2"
        holder_material = "CARDBOARD_MYLAR"

    # 9. Category
    if grading_service != "NONE" and not (is_card and not coinish_denom):
        # Graded coin/slab unless clearly a trading card.
        category = "CARD" if is_card else "SLAB"
    elif is_card:
        category = "CARD"
    elif category_force_coin or (in_flip_2x2 and (coinish_denom or category_force_coin)):
        # Cardboard 2x2 is packaging — vault category stays COIN.
        category = "COIN"
    elif is_paper:
        category = "PAPER"
    elif any(kw in upper for kw in ("BAR", "INGOT", "GEIGER", "FINE SILVER", "FINE GOLD")) and weight_value > 0:
        category = "BAR"
    elif "GEIGER" in upper:
        category = "BAR"
    elif in_flip_2x2:
        category = "COIN"
    elif "ROUND" in upper:
        category = "ROUND"
    else:
        category = "COIN"

    if is_card and not re.search(r"\b(?:\.9999?|TROY|OZT|FINE\s+GOLD|FINE\s+SILVER|MINTED\s+METAL)\b", upper):
        metal_type = "NONE"
        weight_value = 0.0
        purity = 0.0

    # 10. Construct title
    title_parts: list[str] = []
    if year:
        title_parts.append(year)
    if country == "United States" and is_paper:
        title_parts.append("US")
    if denomination:
        title_parts.append(denomination)
    if series:
        title_parts.append(series)
    elif weight_value > 0 and metal_type != "NONE":
        title_parts.append(f"{weight_value:g} {weight_unit.lower().replace('_t', ' oz')} {metal_type.title()}")
    elif metal_type != "NONE":
        title_parts.append(metal_type.title())
    if grading_service != "NONE":
        svc_label = grading_service.replace("_", " ")
        title_parts.append(f"({svc_label} {grade})".strip())

    title = title_force or " ".join(p for p in title_parts if p).strip()
    looks_like_slab = bool(
        grading_service != "NONE"
        or grade
        or re.search(r"\b\d{7,10}-\d{3}\b|\b\d{14,22}\b", upper)
        or any(tok in upper for tok in ("NUMISMATIC GUARANTY", "CAC", "NGC", "PCGS", "ANACS", "ICG", "PMG"))
        or bool(re.search(r"\bSEGS\b", upper))
    )
    coa_info = _extract_coa_and_mintage(upper, is_card_context=is_card)
    if coa_info["coa_serial"] and not serial_number:
        serial_number = coa_info["coa_serial"]
        if is_card and card_number == serial_number:
            card_number = ""

    mod_info = _extract_grade_and_surface_modifiers(upper, grading_service, grade)
    if mod_info["is_details_grade"] and not grade:
        det_m = re.search(r"\b((?:UNC|AU|XF|EF|VF|VG|F|G|AG|PR)\s+DETAILS)\b", upper)
        if det_m:
            grade = det_m.group(1).title()

    from .stickers import detect_slab_stickers

    slab_stickers, cac_sticker = detect_slab_stickers(
        text, grading_service=grading_service, category=category
    )

    has_usable_hints = bool(
        title
        or cert_number
        or serial_number
        or year
        or denomination
        or grading_service != "NONE"
        or metal_type != "NONE"
        or is_card
        or coa_info["mintage"]
        or slab_stickers
    )

    return {
        "category": category,
        "title": title,
        "country": country,
        "year": year,
        "mint_mark": mint_mark,
        "mint_or_refiner": "Geiger Edelmetalle" if "GEIGER" in upper else "",
        "denomination": denomination,
        "series": series,
        "metal_type": metal_type,
        "weight_value": weight_value,
        "weight_unit": weight_unit,
        "purity": purity,
        "grading_service": grading_service,
        "cert_number": cert_number,
        "grade": grade,
        "slab_designation": slab_designation,
        "strike_designation": mod_info["strike_designation"],
        "color_designation": mod_info["color_designation"],
        "is_details_grade": mod_info["is_details_grade"],
        "details_reason": mod_info["details_reason"],
        "surface_problems": mod_info["surface_problems"],
        "cac_sticker": cac_sticker,
        "slab_stickers": slab_stickers,
        "estimated_grade": shorthand.get("estimated_grade", ""),
        "variety": mod_info["variety"] or shorthand.get("variety", ""),
        "error_type": mod_info["error_type"],
        "mintage": coa_info["mintage"],
        "friedberg_number": friedberg_number,
        "pick_number": pick_number,
        "holder_type": holder_type,
        "holder_material": holder_material,
        "pvc_risk": pvc_risk,
        "serial_number": serial_number,
        "card_game": card_game,
        "card_number": card_number,
        "set_code": set_code,
        "card_edition": card_edition,
        "rarity": rarity,
        "estimated_value_usd": 0,
        "ai_confidence": 0.45 if has_usable_hints else 0.0,
        "notes": f"Extracted via local OCR: {text[:240]}" if text else "",
        "looks_like_slab": looks_like_slab,
        "has_usable_hints": has_usable_hints,
    }


def parse_2x2_collector_shorthand(text: str) -> dict[str, str]:
    """
    Parse collector-written shorthand on cardboard 2x2s or plastic flip paper inserts
    (grade, VAM/FS variety, price tag) without overriding coin denomination/purity.
    """
    raw = str(text or "").strip()
    if not raw:
        return {}
    out: dict[str, str] = {}
    grade_m = re.search(
        r"\b((?:PO|FR|AG|G|VG|F|VF|EF|XF|AU|MS|PF|PR)[-\s]?(?:1|2|3|4|6|8|10|12|15|20|25|30|35|40|45|50|53|55|58|6[0-9]|70))\b",
        raw,
        re.I,
    )
    if grade_m:
        out["estimated_grade"] = re.sub(r"\s+", "-", grade_m.group(1).upper())

    var_m = re.search(r"\b(VAM[-\s]?\d+[A-Z]?|FS[-\s]?\d+|DDO|DDR|RPM)\b", raw, re.I)
    if var_m:
        out["variety"] = re.sub(r"\s+", "-", var_m.group(1).upper())

    price_m = re.search(r"\$\s*(\d+(?:\.\d{2})?)", raw)
    if price_m:
        out["tag_price_usd"] = price_m.group(1)
    return out

