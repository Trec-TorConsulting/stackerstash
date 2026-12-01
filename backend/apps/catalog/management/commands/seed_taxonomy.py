from django.core.management.base import BaseCommand

from apps.catalog.taxonomy import seed_taxonomy
from apps.catalog.models import TaxonomyNode


class Command(BaseCommand):
    help = "Idempotently seed the hierarchical collectible taxonomy tree."

    def add_arguments(self, parser):
        parser.add_argument(
            "--force",
            action="store_true",
            help="Re-walk seed tree even when mains already exist.",
        )

    def handle(self, *args, **options):
        n = seed_taxonomy(force=bool(options.get("force")))
        total = TaxonomyNode.objects.count()
        mains = TaxonomyNode.objects.filter(kind=TaxonomyNode.Kind.MAIN).count()
        self.stdout.write(
            self.style.SUCCESS(f"Seed walked {n} nodes; total={total} mains={mains}")
        )
