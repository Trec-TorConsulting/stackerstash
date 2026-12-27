"""Deterministic non-AI CV image review, cleanup, 30-day backup, and expiry pruning."""

from __future__ import annotations

import logging
import uuid
from datetime import timedelta
from typing import Any

from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone

from apps.catalog.image_io import safe_open_image
from apps.catalog.image_processing import (
    analyze_image_quality_and_forensics,
    deskew_tilted_rectangle,
    detect_subject_crop_box,
    ensure_content_upright,
    generate_image_thumbnail,
    process_item_image,
)
from apps.catalog.locks import is_photo_locked
from apps.catalog.models import CollectionItem, ItemPhoto

logger = logging.getLogger(__name__)

IMAGE_CLEANUP_PIPELINE_VERSION = 2
MAX_PHOTOS_PER_RUN = 50
BACKUP_RETENTION_DAYS = 30


def _photo_shape_hint(photo: ItemPhoto) -> str | None:
    item = getattr(photo, "item", None)
    label = str(getattr(photo, "label", "") or "").upper()
    if label in {"SLAB_FRONT", "SLAB_BACK", "SLAB_LABEL"}:
        return "slab"
    if item is None:
        return None
    if item.category == CollectionItem.Category.SLAB:
        return "slab"
    if item.category == CollectionItem.Category.BAR:
        return "bar"
    if item.category == CollectionItem.Category.ROUND:
        return "coin"
    if item.category == CollectionItem.Category.PAPER:
        return "note"
    if item.category == CollectionItem.Category.CARD:
        return "card"
    if item.category == CollectionItem.Category.COIN:
        return "coin"
    return None


def _has_quality_warnings(warnings: list[str]) -> bool:
    joined = " ".join(warnings).lower()
    return any(tok in joined for tok in ("glare", "blur", "dark", "exposure", "clipped", "low resolution"))


def evaluate_and_clean_photo(
    photo: ItemPhoto,
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Evaluate an ItemPhoto for framing/tilt/orientation gain and clean with 30-day backup."""
    now = timezone.now()
    if is_photo_locked(photo):
        if not dry_run and photo.cleanup_status != ItemPhoto.CleanupStatus.SKIPPED_LOCKED:
            photo.cleanup_status = ItemPhoto.CleanupStatus.SKIPPED_LOCKED
            photo.save(update_fields=["cleanup_status"])
        return {"status": ItemPhoto.CleanupStatus.SKIPPED_LOCKED, "cleaned": False, "warnings": []}

    try:
        with photo.image.open("rb") as fh:
            raw_bytes = fh.read()
        img, _ = safe_open_image(raw_bytes, draft_max_dimension=4096)
    except Exception as exc:
        logger.debug("Skipping unreadable photo %s during cleanup: %s", photo.id, exc)
        return {"status": ItemPhoto.CleanupStatus.FLAGGED, "cleaned": False, "warnings": ["Unreadable image file."]}

    orig_w, orig_h = img.size
    shape_hint = _photo_shape_hint(photo)
    forensics = analyze_image_quality_and_forensics(raw_bytes, mode="upload")
    warnings = [str(w) for w in (forensics.get("warnings") or []) if str(w).strip()]
    has_q_warn = _has_quality_warnings(warnings)

    applied_deg = 0.0
    try:
        _, applied_deg = deskew_tilted_rectangle(img, shape_hint=shape_hint)
    except Exception:
        applied_deg = 0.0

    crop_box = None
    try:
        crop_box = detect_subject_crop_box(img, shape_hint=shape_hint, padding_ratio=0.06)
    except Exception:
        crop_box = None

    crop_gain = False
    if crop_box is not None and orig_w > 0 and orig_h > 0:
        x1, y1, x2, y2 = crop_box
        crop_area = max(0, x2 - x1) * max(0, y2 - y1)
        orig_area = orig_w * orig_h
        if orig_area > 0 and (crop_area / float(orig_area)) <= 0.92:
            crop_gain = True

    upright_changed = False
    try:
        import numpy as np

        upright = ensure_content_upright(img, shape_hint=shape_hint)
        if upright.size != img.size:
            upright_changed = True
        else:
            a = np.asarray(img.convert("L").resize((64, 64)), dtype=np.int16)
            b = np.asarray(upright.convert("L").resize((64, 64)), dtype=np.int16)
            upright_changed = float(np.abs(a - b).mean()) > 4.0
    except Exception:
        upright_changed = False

    needs_cleanup = abs(applied_deg) >= 1.5 or crop_gain or upright_changed
    if not needs_cleanup:
        status = ItemPhoto.CleanupStatus.FLAGGED if has_q_warn else ItemPhoto.CleanupStatus.SKIPPED_ALREADY_CLEAN
        if not dry_run:
            update_fields = ["cleanup_pipeline_version", "cleaned_at", "cleanup_status"]
            if not photo.thumbnail:
                try:
                    t_bytes, _, _, t_ext = generate_image_thumbnail(raw_bytes, max_dimension=480)
                    photo.thumbnail.save(f"{uuid.uuid4()}.{t_ext}", ContentFile(t_bytes), save=False)
                    update_fields.append("thumbnail")
                except Exception as exc:
                    logger.debug("Thumbnail generation skipped for %s: %s", photo.id, exc)
            if warnings:
                merged_notes = list(dict.fromkeys([*(photo.verification_notes or []), *warnings]))
                photo.verification_notes = merged_notes
                update_fields.append("verification_notes")
            photo.cleanup_pipeline_version = IMAGE_CLEANUP_PIPELINE_VERSION
            photo.cleaned_at = now
            photo.cleanup_status = status
            photo.save(update_fields=update_fields)
        return {"status": status, "cleaned": False, "warnings": warnings}

    processed_bytes, new_w, new_h, new_ext = process_item_image(
        raw_bytes,
        remove_background=False,
        enhance=True,
        shape_hint=shape_hint,
        auto_crop=True,
    )
    thumb_bytes, _, _, thumb_ext = generate_image_thumbnail(processed_bytes, max_dimension=480)
    status = ItemPhoto.CleanupStatus.FLAGGED if has_q_warn else ItemPhoto.CleanupStatus.CLEANED

    if not dry_run:
        old_image_name = photo.image.name if photo.image else ""
        old_thumb_name = photo.thumbnail.name if photo.thumbnail else ""
        storage = photo.image.storage if photo.image else None
        old_ext = old_image_name.rsplit(".", 1)[-1].lower() if "." in old_image_name else "jpg"

        photo.original_image.save(
            f"{uuid.uuid4()}.{old_ext}",
            ContentFile(raw_bytes),
            save=False,
        )
        photo.original_expires_at = now + timedelta(days=BACKUP_RETENTION_DAYS)
        photo.image.save(f"{uuid.uuid4()}.{new_ext}", ContentFile(processed_bytes), save=False)
        photo.thumbnail.save(f"{uuid.uuid4()}.{thumb_ext}", ContentFile(thumb_bytes), save=False)
        photo.width = new_w
        photo.height = new_h
        photo.cleanup_pipeline_version = IMAGE_CLEANUP_PIPELINE_VERSION
        photo.cleaned_at = now
        photo.cleanup_status = status
        if warnings:
            photo.verification_notes = list(dict.fromkeys([*(photo.verification_notes or []), *warnings]))
        photo.save()

        try:
            from apps.catalog.image_variants import apply_variants

            apply_variants(photo, processed_bytes)
        except Exception as exc:
            logger.debug("Variant generation skipped for %s: %s", photo.id, exc)

        superseded = [n for n in (old_image_name, old_thumb_name) if n]
        if storage and superseded:
            transaction.on_commit(lambda: [storage.delete(n) for n in superseded])

    return {"status": status, "cleaned": True, "warnings": warnings}


def prune_expired_photo_backups(*, dry_run: bool = False) -> int:
    """Delete expired 30-day original_image backups without touching active images."""
    now = timezone.now()
    expired = list(
        ItemPhoto.objects.filter(
            original_expires_at__isnull=False,
            original_expires_at__lte=now,
        )
        .exclude(original_image="")
        .exclude(original_image__isnull=True)
    )
    pruned = 0
    for photo in expired:
        if dry_run:
            pruned += 1
            continue
        backup_name = photo.original_image.name if photo.original_image else ""
        storage = photo.original_image.storage if photo.original_image else None
        photo.original_image = None
        photo.original_expires_at = None
        photo.save(update_fields=["original_image", "original_expires_at"])
        if storage and backup_name:
            transaction.on_commit(lambda s=storage, n=backup_name: s.delete(n))
        pruned += 1
    return pruned
