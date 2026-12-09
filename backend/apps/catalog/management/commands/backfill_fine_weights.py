from django.core.management.base import BaseCommand

from apps.catalog.models import backfill_fine_troy_ounces


class Command(BaseCommand):
    help = "Recompute fine troy ounces from stored weight or gross grams. Does not guess from titles."

    def handle(self, *args, **options):
        updated = backfill_fine_troy_ounces()
        self.stdout.write(self.style.SUCCESS(f"Updated fine weight on {updated} items."))
