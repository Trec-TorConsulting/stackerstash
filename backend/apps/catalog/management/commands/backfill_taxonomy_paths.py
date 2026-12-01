from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.catalog.models import CollectionItem
from apps.catalog.taxonomy import apply_assignment, backfill_item_from_sort, seed_taxonomy


class Command(BaseCommand):
    help = "Backfill CollectionItem.taxonomy_path from sort_category/subcategory (dual-write)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--limit",
            type=int,
            default=0,
            help="Max items to process (0 = all).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report mappings without saving.",
        )

    def handle(self, *args, **options):
        seed_taxonomy()
        qs = CollectionItem.objects.filter(taxonomy_path="").order_by("created_at")
        limit = int(options.get("limit") or 0)
        if limit > 0:
            qs = qs[:limit]
        dry = bool(options.get("dry_run"))
        updated = 0
        skipped = 0
        for item in qs.iterator(chunk_size=200):
            assignment = backfill_item_from_sort(item)
            if assignment is None:
                skipped += 1
                continue
            if dry:
                self.stdout.write(f"{item.id} -> {assignment.path}")
            else:
                apply_assignment(item, assignment, override=False)
                item.sort_updated_at = item.sort_updated_at or timezone.now()
                item.save(
                    update_fields=[
                        "taxonomy_node",
                        "taxonomy_path",
                        "sort_category",
                        "sort_subcategory",
                        "sort_updated_at",
                        "updated_at",
                    ]
                )
            updated += 1
        self.stdout.write(
            self.style.SUCCESS(f"backfill updated={updated} skipped={skipped} dry_run={dry}")
        )
