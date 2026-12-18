"""Responsive WebP variants and blur placeholders for ItemPhoto.

Variant files live beside the original and share its (uuid-based) stem, so a path is an immutable
version identifier: any pixel change produces a new original name and therefore new variant names.
"""

from __future__ import annotations

import base64
import io
import logging
import os
from typing import Any

from django.core.files.base import ContentFile
from django.db import transaction
from PIL import Image, ImageOps

from .image_io import strip_image_metadata

logger = logging.getLogger(__name__)

VARIANT_WIDTHS: tuple[int, ...] = (320, 720, 1080)
# Byte budgets per tier (None = quality-capped only). 320px must stay under ~40KB.
VARIANT_BYTE_BUDGETS: dict[int, int | None] = {320: 40 * 1024, 720: 120 * 1024, 1080: None}
VARIANT_START_QUALITY: dict[int, int] = {320: 80, 720: 80, 1080: 80}
MIN_QUALITY = 40
PLACEHOLDER_MAX_BYTES = 2 * 1024


def _prepare(source: bytes) -> Image.Image:
    with Image.open(io.BytesIO(source)) as opened:
        img = ImageOps.exif_transpose(opened)
        img.load()
        return img.copy()


def _encode_webp(img: Image.Image, quality: int) -> bytes:
    out = io.BytesIO()
    mode = "RGBA" if img.mode in ("RGBA", "LA", "P") and "A" in img.getbands() or img.mode == "RGBA" else "RGB"
    clean = strip_image_metadata(img.convert(mode))
    clean.save(out, format="WEBP", quality=quality, method=5)
    return out.getvalue()


def _encode_within_budget(img: Image.Image, start_quality: int, budget: int | None) -> bytes:
    quality = start_quality
    data = _encode_webp(img, quality)
    while budget is not None and len(data) > budget and quality > MIN_QUALITY:
        quality -= 8
        data = _encode_webp(img, max(quality, MIN_QUALITY))
    return data


def generate_placeholder(img: Image.Image) -> str:
    """Return a tiny (<=2KB) WebP data URI for blur-up display."""
    for edge, quality in ((24, 40), (20, 30), (16, 25), (12, 20), (8, 15)):
        small = img.copy()
        small.thumbnail((edge, edge), Image.Resampling.LANCZOS)
        data = _encode_webp(small, quality)
        if len(data) <= PLACEHOLDER_MAX_BYTES:
            break
    return "data:image/webp;base64," + base64.b64encode(data).decode("ascii")


def generate_image_variants(source: bytes) -> tuple[dict[int, tuple[bytes, int, int]], str]:
    """Build WebP variants (never upscaled) and a blur placeholder from image bytes.

    Returns ({width_tier: (bytes, w, h)}, placeholder_data_uri). A tier is skipped when the
    source is not larger than the previous emitted tier, except the smallest tier is always emitted.
    """
    img = _prepare(source)
    longest = max(img.size)
    variants: dict[int, tuple[bytes, int, int]] = {}
    last_edge = 0
    for tier in VARIANT_WIDTHS:
        edge = min(tier, longest)
        if variants and edge <= last_edge:
            continue
        work = img.copy()
        if max(work.size) > edge:
            work.thumbnail((edge, edge), Image.Resampling.LANCZOS)
        data = _encode_within_budget(work, VARIANT_START_QUALITY[tier], VARIANT_BYTE_BUDGETS[tier])
        variants[tier] = (data, work.size[0], work.size[1])
        last_edge = edge
    return variants, generate_placeholder(img)


def _variant_name(image_name: str, tier: int) -> str:
    stem, _ = os.path.splitext(image_name)
    return f"{stem}-w{tier}.webp"


def variant_storage_names(photo) -> list[str]:
    """Storage names of every derived variant file recorded on the photo."""
    out: list[str] = []
    for meta in (getattr(photo, "variants", None) or {}).values():
        path = meta.get("path") if isinstance(meta, dict) else None
        if path:
            out.append(path)
    return out


def delete_variant_files(storage, names: list[str]) -> None:
    def _run() -> None:
        for name in names:
            try:
                storage.delete(name)
            except Exception:  # pragma: no cover - best effort cleanup
                logger.warning("Failed to delete variant file %s", name)

    if names:
        transaction.on_commit(_run)


def apply_variants(photo, source: bytes) -> bool:
    """Generate and persist variants for ``photo``; never raises (failure isolation).

    Replaces any previous variants (old files removed after commit). Returns True on success.
    """
    try:
        from config.metrics import record_image_event, record_variant_result
    except Exception:  # pragma: no cover
        record_variant_result = None
        record_image_event = None
    try:
        variants, placeholder = generate_image_variants(source)
        storage = photo.image.storage
        old_names = variant_storage_names(photo)
        recorded: dict[str, Any] = {}
        for tier, (data, w, h) in variants.items():
            saved = storage.save(_variant_name(photo.image.name, tier), ContentFile(data))
            recorded[str(tier)] = {"path": saved, "width": w, "height": h, "bytes": len(data)}
        photo.variants = recorded
        photo.placeholder = placeholder
        photo.save(update_fields=["variants", "placeholder"])
        delete_variant_files(storage, [n for n in old_names if n not in {m["path"] for m in recorded.values()}])
        if record_variant_result:
            record_variant_result(True)
        if record_image_event:
            for tier, meta in recorded.items():
                record_image_event(f"variant_bytes_w{tier}", int(meta["bytes"]))
        return True
    except Exception as exc:
        logger.warning("Variant generation failed for ItemPhoto %s: %s", getattr(photo, "id", "?"), exc)
        if record_variant_result:
            record_variant_result(False)
        return False
