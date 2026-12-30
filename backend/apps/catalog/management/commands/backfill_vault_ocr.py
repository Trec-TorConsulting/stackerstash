from __future__ import annotations

import gc
import uuid
from typing import Any

from django.core.management.base import BaseCommand

from apps.catalog.models import CollectionItem
from apps.catalog.reference_data.slab_stickers import normalize_slab_stickers
from apps.vision.ocr import (
    extract_barcode_payloads,
    extract_text_from_images,
    parse_ocr_numismatic_hints,
)
from apps.vision.stickers import detect_slab_stickers

_STR_FIELDS = (
    "mint_mark",
    "variety",
    "error_type",
    "friedberg_number",
    "pick_number",
    "serial_number",
)
_ENUM_FIELDS = (
    "strike_designation",
    "color_designation",
    "details_reason",
)


def backfill_item_from_ocr(item: CollectionItem, *, dry_run: bool = False) -> dict[str, Any]:
    """
    Run local multi-pass OCR and slab sticker detection on an item's stored photos.
    Fills only empty/NONE fields and never overwrites USER-locked provenance.
    """
    if item.is_locked:
        return {"status": "skipped_locked", "changes": {}}

    photos = list(item.photos.order_by("-is_primary", "created_at", "id")[:4])
    images: list[tuple[bytes, str]] = []
    for photo in photos:
        if not photo.image:
            continue
        try:
            with photo.image.open("rb") as fh:
                raw = fh.read()
            if raw:
                images.append((raw, "image/jpeg"))
        except Exception:
            continue

    if not images:
        return {"status": "skipped_no_photos", "changes": {}}

    ocr_text = extract_text_from_images(images)
    barcode_meta = extract_barcode_payloads(images, context_hint=ocr_text) or {}
    barcode_hint = str(barcode_meta.get("cert_number") or "").strip() or None
    hints = parse_ocr_numismatic_hints(ocr_text, barcode_hint=barcode_hint)

    eff_svc = item.grading_service if item.grading_service != CollectionItem.GradingService.NONE else str(hints.get("grading_service") or "")
    eff_cat = item.category or str(hints.get("category") or "")
    if eff_cat == "SLAB" or eff_svc not in {"", "NONE"}:
        stickers, cac = detect_slab_stickers(
            ocr_text,
            images=images,
            grading_service=eff_svc,
            category=eff_cat,
        )
    else:
        stickers, cac = [], "NONE"

    prov = dict(item.specs_provenance or {}) if isinstance(item.specs_provenance, dict) else {}
    changes: dict[str, Any] = {}
    update_fields: list[str] = []

    for field in _STR_FIELDS:
        if prov.get(field) == "USER":
            continue
        cur = str(getattr(item, field, "") or "").strip()
        cand = str(hints.get(field) or "").strip()
        if not cur and cand:
            setattr(item, field, cand)
            prov[field] = "OCR"
            changes[field] = cand
            update_fields.append(field)

    for field in _ENUM_FIELDS:
        if prov.get(field) == "USER":
            continue
        cur = str(getattr(item, field, "") or "NONE").strip().upper()
        cand = str(hints.get(field) or "NONE").strip().upper()
        if cur in {"", "NONE"} and cand not in {"", "NONE"}:
            setattr(item, field, cand)
            prov[field] = "OCR"
            changes[field] = cand
            update_fields.append(field)

    if prov.get("is_details_grade") != "USER" and not item.is_details_grade and hints.get("is_details_grade"):
        item.is_details_grade = True
        prov["is_details_grade"] = "OCR"
        changes["is_details_grade"] = True
        update_fields.append("is_details_grade")

    if prov.get("surface_problems") != "USER" and not item.surface_problems and hints.get("surface_problems"):
        item.surface_problems = list(hints["surface_problems"])
        prov["surface_problems"] = "OCR"
        changes["surface_problems"] = item.surface_problems
        update_fields.append("surface_problems")

    if prov.get("mintage") != "USER" and item.mintage is None and hints.get("mintage"):
        item.mintage = int(hints["mintage"])
        prov["mintage"] = "OCR"
        changes["mintage"] = item.mintage
        update_fields.append("mintage")

    if prov.get("cac_sticker") != "USER" and prov.get("slab_stickers") != "USER":
        existing_stickers = list(getattr(item, "slab_stickers", None) or [])
        existing_cac = str(item.cac_sticker or "NONE").upper()
        if stickers or cac != "NONE":
            merged_stickers, sync_cac = normalize_slab_stickers(
                existing_stickers + stickers,
                cac_sticker=existing_cac if existing_cac != "NONE" else cac,
            )
            if merged_stickers != existing_stickers:
                item.slab_stickers = merged_stickers
                prov["slab_stickers"] = "OCR"
                changes["slab_stickers"] = merged_stickers
                update_fields.append("slab_stickers")
            if existing_cac in {"", "NONE"} and sync_cac != "NONE":
                item.cac_sticker = sync_cac
                prov["cac_sticker"] = "OCR"
                changes["cac_sticker"] = sync_cac
                update_fields.append("cac_sticker")

    if not changes:
        return {"status": "unchanged", "changes": {}}

    if not dry_run:
        item.specs_provenance = prov
        update_fields.append("specs_provenance")
        item.save(update_fields=list(dict.fromkeys(update_fields)))

    return {"status": "updated", "changes": changes}


class Command(BaseCommand):
    help = "Re-run local multi-pass OCR and slab sticker detection on existing vault item photos."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report planned OCR/sticker updates without modifying the database.",
        )
        parser.add_argument(
            "--workspace",
            type=str,
            default=None,
            help="Filter by workspace slug or UUID.",
        )
        parser.add_argument(
            "--item-id",
            type=str,
            default=None,
            help="Filter by CollectionItem UUID.",
        )
        parser.add_argument(
            "--offset",
            type=int,
            default=0,
            help="Zero-based offset into the item queryset for batched runs.",
        )
        parser.add_argument(
            "--limit",
            type=int,
            default=None,
            help="Maximum number of items to inspect.",
        )

    def handle(self, *args, **options) -> None:
        dry_run: bool = bool(options["dry_run"])
        workspace_filter: str | None = options["workspace"]
        item_id: str | None = options["item_id"]
        offset: int = max(0, int(options.get("offset") or 0))
        limit: int | None = options["limit"]

        qs = CollectionItem.objects.prefetch_related("photos").order_by("created_at", "id")
        if workspace_filter:
            try:
                ws_uuid = uuid.UUID(workspace_filter)
                qs = qs.filter(workspace_id=ws_uuid)
            except ValueError:
                qs = qs.filter(workspace__slug=workspace_filter)
        if item_id:
            qs = qs.filter(id=item_id)
        if limit is not None and limit > 0:
            qs = qs[offset : offset + limit]
        elif offset > 0:
            qs = qs[offset:]

        counts = {
            "inspected": 0,
            "updated": 0,
            "unchanged": 0,
            "skipped_locked": 0,
            "skipped_no_photos": 0,
            "errors": 0,
        }

        for item in qs:
            counts["inspected"] += 1
            try:
                res = backfill_item_from_ocr(item, dry_run=dry_run)
                status = res["status"]
                counts[status] = counts.get(status, 0) + 1
                if res["changes"]:
                    mode = "DRY-RUN" if dry_run else "UPDATED"
                    self.stdout.write(
                        f"[{mode}] {item.id} ({item.title}): {res['changes']}"
                    )
            except Exception as exc:
                counts["errors"] += 1
                self.stderr.write(f"[ERROR] {item.id} ({item.title}): {exc}")
            finally:
                if counts["inspected"] % 10 == 0:
                    gc.collect()

        self.stdout.write(
            f"Done ({'dry-run' if dry_run else 'live'}): "
            f"inspected={counts['inspected']} updated={counts['updated']} "
            f"unchanged={counts['unchanged']} skipped_locked={counts['skipped_locked']} "
            f"skipped_no_photos={counts['skipped_no_photos']} errors={counts['errors']}"
        )
