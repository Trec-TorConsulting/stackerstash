from __future__ import annotations

import logging
import os

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db.models import Q

from apps.catalog.image_processing import generate_image_thumbnail
from apps.catalog.models import ItemPhoto

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Generate missing WebP thumbnails for legacy ItemPhoto records."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--limit",
            type=int,
            default=0,
            help="Maximum number of ItemPhoto records to process (0 = unlimited).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report how many ItemPhoto records need thumbnails without writing changes.",
        )

    def handle(self, *args, **options) -> None:
        limit = int(options.get("limit") or 0)
        dry_run = bool(options.get("dry_run"))

        qs = (
            ItemPhoto.objects.filter(Q(thumbnail="") | Q(thumbnail__isnull=True))
            .exclude(Q(image="") | Q(image__isnull=True))
            .order_by("created_at")
        )
        if limit > 0:
            qs = qs[:limit]

        photos = list(qs)
        if dry_run:
            self.stdout.write(f"Dry run: {len(photos)} ItemPhoto record(s) missing thumbnails.")
            return

        processed = 0
        failed = 0
        for photo in photos:
            try:
                with photo.image.open("rb") as fh:
                    raw_bytes = fh.read()
                thumb_bytes, _, _, thumb_ext = generate_image_thumbnail(raw_bytes)
                base_name = os.path.splitext(os.path.basename(photo.image.name))[0] or str(photo.id)
                photo.thumbnail.save(
                    f"{base_name}_thumb.{thumb_ext}",
                    ContentFile(thumb_bytes),
                    save=False,
                )
                photo.save(update_fields=["thumbnail"])
                processed += 1
            except Exception as exc:
                failed += 1
                logger.warning("Thumbnail backfill failed for ItemPhoto %s: %s", photo.id, exc)

        self.stdout.write(
            f"Backfill complete: {processed} thumbnail(s) generated, {failed} failed."
        )
