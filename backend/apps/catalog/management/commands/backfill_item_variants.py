from __future__ import annotations

import logging

from django.core.management.base import BaseCommand
from django.db.models import Q

from apps.catalog.image_variants import apply_variants
from apps.catalog.models import ItemPhoto

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = (
        "Generate missing responsive WebP variants (320/720/1080) and blur placeholders for "
        "existing ItemPhoto records. Idempotent and resumable: only photos without variants are processed."
    )

    def add_arguments(self, parser) -> None:
        parser.add_argument("--limit", type=int, default=0, help="Max photos to process (0 = all).")
        parser.add_argument("--batch-size", type=int, default=200, help="Rows fetched per batch.")
        parser.add_argument("--dry-run", action="store_true", help="Report pending photos without writing.")

    def handle(self, *args, **options) -> None:
        limit = int(options.get("limit") or 0)
        batch = max(1, int(options.get("batch_size") or 200))
        pending = (
            ItemPhoto.objects.filter(Q(variants={}) | Q(variants__isnull=True) | Q(placeholder=""))
            .exclude(Q(image="") | Q(image__isnull=True))
            .order_by("created_at", "id")
        )
        if options.get("dry_run"):
            total = pending.count()
            self.stdout.write(f"Dry run: {min(total, limit) if limit else total} ItemPhoto record(s) missing variants.")
            return

        processed = failed = 0
        last_pk = None
        while True:
            qs = pending
            if last_pk is not None:
                qs = qs.filter(Q(created_at__gt=last_pk[0]) | Q(created_at=last_pk[0], id__gt=last_pk[1]))
            rows = list(qs[:batch])
            if not rows:
                break
            for photo in rows:
                last_pk = (photo.created_at, photo.id)
                if limit and processed + failed >= limit:
                    break
                try:
                    with photo.image.open("rb") as fh:
                        raw = fh.read()
                except Exception as exc:
                    failed += 1
                    logger.warning("Variant backfill could not read ItemPhoto %s: %s", photo.id, exc)
                    continue
                if apply_variants(photo, raw):
                    processed += 1
                else:
                    failed += 1
            if limit and processed + failed >= limit:
                break
        self.stdout.write(f"Backfill complete: {processed} photo(s) processed, {failed} failed.")
