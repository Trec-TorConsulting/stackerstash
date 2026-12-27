import io
import re
from typing import Literal

from django.http import HttpResponse
from ninja import File, Form, Router, UploadedFile
from ninja.errors import HttpError
from PIL import Image

from apps.accounts.auth import WorkspaceAuth, enforce_rate_limit, require_editor
from apps.catalog.image_io import safe_open_image, strip_image_metadata

from .services import _infer_image_mime, identify_images

vision_router = Router(tags=["Vision"], auth=WorkspaceAuth())
MAX_VISION_FILES = 4
MAX_VISION_FILE_BYTES = 10 * 1024 * 1024
_BARCODE_HINT_RE = re.compile(r"^[A-Za-z0-9._/-]{1,32}$")
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9_-]+")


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
        )
    except Exception:
        record_vision_outcome("error")
        raise
    outcome = "identified" if result.get("provider") else "fallback"
    record_vision_outcome(outcome)
    return result
