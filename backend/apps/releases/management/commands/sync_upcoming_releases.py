from django.core.management.base import BaseCommand

from apps.releases.services import sync_releases


class Command(BaseCommand):
    help = "Fetch, parse, and upsert upcoming and new coin/bullion/currency releases."

    def add_arguments(self, parser):
        parser.add_argument(
            "--source",
            dest="source_slug",
            default=None,
            help="Optional ReleaseSource slug to sync a single source.",
        )

    def handle(self, *args, **options):
        run = sync_releases(
            triggered_by="command",
            source_slug=options.get("source_slug"),
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Release sync complete: {run.sources_succeeded}/{run.sources_total} sources succeeded, "
                f"{run.items_created} created, {run.items_updated} updated, {run.sources_failed} failed."
            )
        )
