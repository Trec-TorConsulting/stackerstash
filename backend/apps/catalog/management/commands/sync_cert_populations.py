"""Idempotent, rate-limited batch slab cert-population sync management command."""

from __future__ import annotations

import time
from typing import Any

from django.core.management.base import BaseCommand

from apps.catalog.hydration import confirm_slab_item_certification
from apps.catalog.models import CollectionItem


class Command(BaseCommand):
    help = "Confirm unverified/stale graded slabs and backfill cert_population with rollup to StaticNumismaticSpec."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--workspace-id", type=str, default="", help="Limit to one workspace UUID")
        parser.add_argument("--limit", type=int, default=50, help="Maximum slabs to process per run")
        parser.add_argument("--sleep-ms", type=int, default=250, help="Throttle delay between live calls (ms)")
        parser.add_argument("--dry-run", action="store_true", default=False, help="Report eligible slabs without mutating")
        parser.add_argument("--force", action="store_true", default=False, help="Re-check even recently verified slabs")

    def handle(self, *args: Any, **options: Any) -> None:
        ws_id = (options.get("workspace_id") or "").strip()
        limit = max(1, int(options.get("limit") or 50))
        sleep_ms = max(0, int(options.get("sleep_ms") or 0))
        dry_run = bool(options.get("dry_run"))
        force = bool(options.get("force"))

        qs = (
            CollectionItem.objects.select_related("workspace")
            .exclude(cert_number="")
            .exclude(grading_service="")
            .exclude(grading_service=CollectionItem.GradingService.NONE)
            .order_by("cert_verified_at", "created_at")
        )
        if ws_id:
            qs = qs.filter(workspace_id=ws_id)
        if not force:
            qs = qs.filter(cert_population__isnull=True)

        eligible = list(qs[:limit])
        if dry_run:
            self.stdout.write(
                self.style.SUCCESS(
                    f"[dry-run] Eligible slabs: {len(eligible)} (workspace={ws_id or 'ALL'}, force={force})"
                )
            )
            return

        updated = 0
        errors = 0
        for idx, item in enumerate(eligible):
            try:
                res = confirm_slab_item_certification(item, item.workspace, force=force, save=True)
                if res.get("updated_fields"):
                    updated += 1
            except Exception as exc:
                errors += 1
                self.stderr.write(f"[warn] cert sync failed for {item.id} ({item.grading_service} {item.cert_number}): {exc}")
            if sleep_ms > 0 and idx + 1 < len(eligible):
                time.sleep(sleep_ms / 1000.0)

        self.stdout.write(
            self.style.SUCCESS(
                f"Cert population sync complete: scanned={len(eligible)}, updated={updated}, errors={errors}"
            )
        )
