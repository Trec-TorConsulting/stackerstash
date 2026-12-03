from django.core.management.base import BaseCommand

from apps.registry.seeding import seed_registry_templates


class Command(BaseCommand):
    help = "Idempotently seed official registry/album templates (Dansco 7070, Morgan, Lincoln, ASE, Type Notes, Pokémon)."

    def handle(self, *args, **options):
        stats = seed_registry_templates()
        self.stdout.write(
            self.style.SUCCESS(
                "Templates created={templates_created} updated={templates_updated} "
                "Slots created={slots_created} updated={slots_updated} removed={slots_removed}".format(**stats)
            )
        )
