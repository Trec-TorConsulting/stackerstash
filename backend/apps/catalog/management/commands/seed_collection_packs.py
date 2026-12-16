from django.core.management.base import BaseCommand

from apps.catalog.collection_completeness import seed_core_collection_packs


class Command(BaseCommand):
    help = "Seed CORE collection completeness packs (idempotent)."

    def handle(self, *args, **options):
        created = seed_core_collection_packs()
        self.stdout.write(self.style.SUCCESS(f"Seeded/updated CORE packs ({created} newly created)."))
