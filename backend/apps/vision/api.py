import io
import re
from typing import Literal

from django.http import HttpResponse
from ninja import File, Form, Router, Schema, UploadedFile
from ninja.errors import HttpError
from PIL import Image

from apps.accounts.auth import WorkspaceAuth, enforce_rate_limit, require_editor
from apps.catalog.api import _PAPER_GRADING_SERVICES, find_duplicate_item
from apps.catalog.image_io import safe_open_image, strip_image_metadata
from apps.catalog.models import CollectionItem
from apps.catalog.serial_rules import (
    GEIGER_MISSING_SERIAL_WARNING,
    is_geiger_silver_bar,
)

from .barcode_parser import parse_slab_barcode
from .services import _infer_image_mime, identify_images

vision_router = Router(tags=["Vision"], auth=WorkspaceAuth())
MAX_VISION_FILES = 4
MAX_VISION_FILE_BYTES = 10 * 1024 * 1024
MAX_OCR_TEXT_HINT_CHARS = 4000
_BARCODE_HINT_RE = re.compile(r"^[A-Za-z0-9._/-]{1,32}$")
_OCR_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9_-]+")


class ParseCodeIn(Schema):
    raw_code: str = ""
    context_hint: str = ""


def _recommended_shape_hint(candidate: dict) -> str:
    """Resolve canonical backend upload shape_hint from an identified candidate."""
    category = str(candidate.get("category") or "COIN").strip().upper()
    grading_service = str(candidate.get("grading_service") or "NONE").strip().upper()
    grade = str(candidate.get("grade") or "").strip()
    cert_number = str(candidate.get("cert_number") or "").strip()
    tax_l = str(candidate.get("taxonomy_path") or "").strip().lower()
    title_l = str(candidate.get("title") or "").strip().lower()

    if "goldback" in tax_l or "silverback" in tax_l:
        return "note"
    if "/frack" in f"/{tax_l}" or tax_l.endswith("frack"):
        return "rect"
    if "flip-2x2" in tax_l or category == CollectionItem.Category.FLIPPER:
        return "coin"
    if category == CollectionItem.Category.BAR or tax_l.startswith("bars"):
        return "bar"
    if category == CollectionItem.Category.CARD or grading_service in CollectionItem.CARD_GRADING_SERVICES:
        return "rect"
    has_grade_or_cert = bool(grade or cert_number)
    if category == CollectionItem.Category.SLAB or (
        grading_service not in ("", CollectionItem.GradingService.NONE)
        and grading_service not in _PAPER_GRADING_SERVICES
        and grading_service not in CollectionItem.CARD_GRADING_SERVICES
        and (
            category not in (CollectionItem.Category.COIN, CollectionItem.Category.ROUND)
            or has_grade_or_cert
        )
    ):
        return "slab"
    if category == CollectionItem.Category.PAPER or grading_service in _PAPER_GRADING_SERVICES:
        return "note"
    if (
        tax_l.startswith("paper")
        or "paper currency" in tax_l
        or "banknote" in tax_l
        or "goldback" in title_l
        or "silverback" in title_l
    ):
        return "note"
    if any(k in title_l for k in ("certificate of authenticity", "assay", "proof set")):
        return "rect"
    return "coin"


def attach_api_first_identify_metadata(result: dict, workspace) -> dict:
    """Enrich /vision/identify response with additive API-first metadata decisions."""
    candidate = result.get("candidate")
    if not isinstance(candidate, dict):
        candidate = {}
    shape_hint = _recommended_shape_hint(candidate)
    serial = str(candidate.get("serial_number") or candidate.get("assay_serial") or "").strip()
    required_fields: list[str] = []
    warnings: list[str] = []
    auth_block = candidate.get("authenticity")
    if isinstance(auth_block, dict):
        for w in auth_block.get("warnings") or []:
            if isinstance(w, str) and w and w not in warnings:
                warnings.append(w)

    if (
        is_geiger_silver_bar(
            title=candidate.get("title"),
            mint_or_refiner=candidate.get("mint_or_refiner"),
            series=candidate.get("series"),
            taxonomy_path=candidate.get("taxonomy_path") or result.get("taxonomy_path"),
            metal_type=candidate.get("metal_type"),
            category=candidate.get("category"),
        )
        and not serial
    ):
        required_fields.append("serial_number")
        if GEIGER_MISSING_SERIAL_WARNING not in warnings:
            warnings.append(GEIGER_MISSING_SERIAL_WARNING)

    duplicate_match = find_duplicate_item(
        workspace,
        cert_number=str(candidate.get("cert_number") or ""),
        serial_number=str(candidate.get("serial_number") or ""),
        assay_serial=str(candidate.get("assay_serial") or ""),
        category=str(candidate.get("category") or ""),
        title=str(candidate.get("title") or ""),
    )

    result["recommended_shape_hint"] = shape_hint
    result["required_fields"] = required_fields
    result["validation_warnings"] = warnings
    result["duplicate_match"] = duplicate_match
    return result


@vision_router.post("/parse-code")
def parse_code(request, payload: ParseCodeIn):
    """Canonical backend slab barcode / QR code parser across all supported grading services."""
    require_editor(request)
    enforce_rate_limit(request, "vision_parse_code", identifier=str(request.user.id), limit=60, window_seconds=60)
    return {"parsed": parse_slab_barcode(payload.raw_code, payload.context_hint)}


@vision_router.post("/convert-image")
def convert_image(request, file: UploadedFile = File(...)):
    require_editor(request)
    enforce_rate_limit(request, "vision_convert", identifier=str(request.user.id), limit=30, window_seconds=60)
    file.seek(0)
    raw_bytes = file.read(MAX_VISION_FILE_BYTES + 1)
    if not raw_bytes or len(raw_bytes) > MAX_VISION_FILE_BYTES:
        raise HttpError(400, "Image file must be non-empty and at most 10 MB.")

    try:
        img, _ = safe_open_image(raw_bytes, draft_max_dimension=2048)
        if max(img.size) > 2048:
            img.thumbnail((2048, 2048), Image.Resampling.LANCZOS)
        if img.mode in {"RGBA", "LA", "P"}:
            rgba = img.convert("RGBA")
            bg = Image.new("RGB", rgba.size, (255, 255, 255))
            bg.paste(rgba, mask=rgba.split()[-1])
            img = bg
        elif img.mode != "RGB":
            img = img.convert("RGB")

        clean = strip_image_metadata(img)
        out = io.BytesIO()
        clean.save(out, format="JPEG", quality=90, optimize=True)
        jpeg_bytes = out.getvalue()
    except Exception as exc:
        raise HttpError(400, "Invalid or unsupported image file.") from exc

    response = HttpResponse(jpeg_bytes, content_type="image/jpeg")
    raw_base = re.sub(r"\.[^.]+$", "", getattr(file, "name", "") or "converted")
    base_name = _SAFE_FILENAME_RE.sub("_", raw_base).strip("_-")[:64] or "converted"
    response["Content-Disposition"] = f'inline; filename="{base_name}.jpg"'
    return response


@vision_router.post("/identify")
def identify_item_from_photos(
    request,
    files: list[UploadedFile] = File(...),
    barcode_hint: str | None = Form(None),
    ocr_text_hint: str | None = Form(None),
    intake_mode: Literal["camera", "upload"] = Form("camera"),
    identify_mode: Literal["full", "fast_local"] = Form("full"),
    force_vision_ai: bool = Form(False),
    allow_ai_escalation: bool = Form(True),
):
    require_editor(request)
    enforce_rate_limit(request, "vision_identify", identifier=str(request.user.id), limit=15, window_seconds=60)
    cleaned_barcode = barcode_hint.strip() or None if isinstance(barcode_hint, str) else None
    if cleaned_barcode is not None and not _BARCODE_HINT_RE.match(cleaned_barcode):
        raise HttpError(400, "Invalid barcode_hint format.")
    cleaned_ocr_hint = (
        _OCR_CONTROL_RE.sub("", ocr_text_hint).strip()[:MAX_OCR_TEXT_HINT_CHARS] or None
        if isinstance(ocr_text_hint, str)
        else None
    )
    if not files:
        raise HttpError(400, "At least one image file is required.")
    if len(files) > MAX_VISION_FILES:
        raise HttpError(400, f"At most {MAX_VISION_FILES} image files are allowed per request.")
    image_tuples: list[tuple[bytes, str]] = []
    for f in files:
        f.seek(0)
        raw_bytes = f.read(MAX_VISION_FILE_BYTES + 1)
        if not raw_bytes or len(raw_bytes) > MAX_VISION_FILE_BYTES:
            raise HttpError(400, "Each uploaded image must be non-empty and at most 10 MB.")
        content_type = _infer_image_mime(raw_bytes, getattr(f, "content_type", None))
        image_tuples.append((raw_bytes, content_type))
    from config.metrics import record_vision_outcome

    try:
        result = identify_images(
            image_tuples,
            request.workspace,
            barcode_hint=cleaned_barcode,
            intake_mode=intake_mode,
            identify_mode=identify_mode,
            force_vision_ai=force_vision_ai,
            allow_ai_escalation=allow_ai_escalation,
            client_ocr_text=cleaned_ocr_hint,
        )
    except Exception:
        record_vision_outcome("error")
        raise
    result = attach_api_first_identify_metadata(result, request.workspace)
    from .staged_media import stage_identify_images

    result["staged_media_ids"] = stage_identify_images(str(request.workspace.id), image_tuples)
    provider_used = str(result.get("provider_used") or "").upper()
    outcome = "identified" if provider_used and provider_used != "MANUAL" else "fallback"
    record_vision_outcome(outcome)
    return result


@vision_router.get("/telemetry/backlog")
def get_fallback_telemetry_backlog(request, days: int = 7):
    """Operator-only ranked fallback backlog report (excludes PII, images, serials, certs)."""
    if not (getattr(request.user, "is_staff", False) or getattr(request.user, "is_superuser", False)):
        raise HttpError(403, "Operator access required.")
    from .telemetry import build_fallback_backlog_report

    return build_fallback_backlog_report(days=days)


@vision_router.get("/visual-index/status")
def get_visual_index_status(request):
    """Operator-only health status for the active visual reference index release."""
    if not (getattr(request.user, "is_staff", False) or getattr(request.user, "is_superuser", False)):
        raise HttpError(403, "Operator access required.")
    from .visual_library import build_visual_index_status

    return build_visual_index_status()
