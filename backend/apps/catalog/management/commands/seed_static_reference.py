from __future__ import annotations

from django.core.management.base import BaseCommand

from apps.catalog.reference_sync import (
    get_reference_coverage_status,
    list_reference_pack_files,
    run_daily_reference_sync,
    run_hourly_market_sync,
    run_weekly_static_sync,
    seed_static_reference_catalog,
)


class Command(BaseCommand):
    """Seed/sync static reference tables (Collector Guru).

    Dev (SQLite)::

        python manage.py seed_static_reference --tier=seed --dry-run
        python manage.py seed_static_reference --tier=seed
        python manage.py seed_static_reference --tier=weekly --offline

    Prod (Postgres / K3S)::

        python manage.py seed_static_reference --tier=seed
        python manage.py seed_static_reference --tier=weekly --offline
    """

    help = "Seed and synchronize static reference tables (Collector Guru) across tiered cadences."

    def add_arguments(self, parser):
        parser.add_argument(
            "--tier",
            type=str,
            choices=["seed", "weekly", "daily", "hourly"],
            default="seed",
            help="Sync cadence to execute (seed, weekly, daily, hourly).",
        )
        parser.add_argument(
            "--offline",
            action="store_true",
            default=False,
            help="Execute sync strictly against local files without outbound HTTP calls.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            default=False,
            help="List fixture/pack files without upserting (seed tier only).",
        )
        parser.add_argument(
            "--coverage",
            action="store_true",
            default=False,
            help="Print reference coverage status and exit.",
        )

    def handle(self, *args, **options):
        if options["coverage"]:
            status = get_reference_coverage_status()
            self.stdout.write(self.style.SUCCESS(f"Coverage: {status}"))
            return

        tier = options["tier"].lower()
        offline = options["offline"]
        dry_run = options["dry_run"]

        self.stdout.write(f"Executing static reference sync: tier={tier}, offline={offline}, dry_run={dry_run}")

        if tier == "seed":
            if dry_run:
                packs = list_reference_pack_files()
                self.stdout.write(self.style.WARNING(f"Dry-run pack list ({len(packs)} entries):"))
                for pack in packs:
                    self.stdout.write(f"  - {pack.get('file')} [{pack.get('domain')}/{pack.get('tier')}]")
                counts = seed_static_reference_catalog(dry_run=True)
                self.stdout.write(self.style.SUCCESS(f"Dry-run complete: {counts}"))
                return
            counts = seed_static_reference_catalog()
            coverage = get_reference_coverage_status()
            self.stdout.write(self.style.SUCCESS(f"Successfully seeded fixtures: {counts}"))
            self.stdout.write(self.style.SUCCESS(f"Coverage complete={coverage.get('complete')}: {coverage.get('domains')}"))
        elif tier == "weekly":
            res = run_weekly_static_sync(offline=offline)
            self.stdout.write(self.style.SUCCESS(f"Weekly sync complete: {res}"))
        elif tier == "daily":
            res = run_daily_reference_sync(offline=offline)
            self.stdout.write(self.style.SUCCESS(f"Daily baselines sync complete: {res}"))
        else:  # "hourly" - argparse `choices` guarantees no other value reaches here
            res = run_hourly_market_sync()
            self.stdout.write(self.style.SUCCESS(f"Hourly benchmark complete: {res}"))