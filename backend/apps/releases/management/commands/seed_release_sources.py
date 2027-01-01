from django.core.management.base import BaseCommand

from apps.releases.seeding import seed_release_sources


class Command(BaseCommand):
    help = "Idempotently seed default sovereign mint, private producer, and RSS release sources."

    def handle(self, *args, **options):
        created, updated = seed_release_sources()
        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded release sources: {created} created, {updated} updated."
            )
        )
