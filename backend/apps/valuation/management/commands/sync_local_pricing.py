from __future__ import annotations

import json

from django.core.management.base import BaseCommand

from apps.valuation.pricing_sync import run_daily_local_pricing_sync


class Command(BaseCommand):
    help = "Sync local pricing registry entries from curated packs and daily internet feeds."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--source",
            action="append",
            default=[],
            help="Specific source adapter(s) to run (curated_packs, staktrakr, tcgcsv, scryfall, numista, grounded_consensus).",
        )
        parser.add_argument(
            "--offline",
            action="store_true",
            help="Only load offline-safe curated pricing packs.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Validate and count records without writing LocalPriceEntry rows.",
        )

    def handle(self, *args, **options) -> None:
        raw_sources = options.get("source") or []
        sources: list[str] = []
        for s in raw_sources:
            sources.extend(part.strip() for part in str(s).split(",") if part.strip())

        res = run_daily_local_pricing_sync(
            sources=sources or None,
            offline=bool(options.get("offline")),
            dry_run=bool(options.get("dry_run")),
        )
        self.stdout.write(json.dumps(res, indent=2, default=str))
