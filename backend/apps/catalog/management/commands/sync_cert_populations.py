"""Idempotent, rate-limited multi-service slab cert-population sync command and helper."""

from __future__ import annotations

import time
from typing import Any

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.catalog.hydration import confirm_slab_item_certification
from apps.catalog.models import CollectionItem

SUPPORTED_POP_SERVICES = ("PCGS", "NGC", "CACG", "ANACS")


def sync_slab_cert_populations(
    *,
    workspace_id: str = "",
    limit: int = 50,
    sleep_ms: int = 250,
    dry_run: bool = False,
    force: bool = False,
    services: tuple[str, ...] = SUPPORTED_POP_SERVICES,
) -> dict[str, Any]:
    """Sync populations non-destructively across PCGS, NGC, CACG, and ANACS slabs."""
    ws_id = (workspace_id or "").strip()
    limit = max(1, int(limit or 50))
    sleep_ms = max(0, int(sleep_ms or 0))
    allowed_services = [s.upper() for s in services if s.upper() in SUPPORTED_POP_SERVICES] or list(SUPPORTED_POP_SERVICES)

    qs = (
        CollectionItem.objects.select_related("workspace")
        .exclude(cert_number="")
        .filter(grading_service__in=allowed_services)
        .order_by("cert_verified_at", "created_at")
    )
    if ws_id:
        qs = qs.filter(workspace_id=ws_id)
    if not force:
        qs = qs.filter(cert_population__isnull=True)

    eligible = list(qs[:limit])
    if dry_run:
        return {
            "dry_run": True,
            "scanned": len(eligible),
            "updated": 0,
            "errors": 0,
            "services": allowed_services,
            "deltas": [],
        }

    updated = 0
    errors = 0
    deltas: list[dict[str, Any]] = []
    for idx, item in enumerate(eligible):
        prev_pop = item.cert_population
        prev_higher = item.cert_population_higher
        try:
            res = confirm_slab_item_certification(item, item.workspace, force=force, save=True)
            item.refresh_from_db(fields=["cert_population", "cert_population_higher", "cert_verified_at"])
            if res.get("updated_fields"):
                updated += 1
            if item.cert_population != prev_pop or item.cert_population_higher != prev_higher:
                deltas.append(
                    {
                        "item_id": str(item.id),
                        "service": item.grading_service,
                        "cert_number": item.cert_number,
                        "pop_before": prev_pop,
                        "pop_after": item.cert_population,
                        "pop_higher_before": prev_higher,
                        "pop_higher_after": item.cert_population_higher,
                        "synced_at": timezone.now().isoformat(),
                    }
                )
        except Exception:
            errors += 1
        if sleep_ms > 0 and idx + 1 < len(eligible):
            time.sleep(sleep_ms / 1000.0)

    return {
        "dry_run": False,
        "scanned": len(eligible),
        "updated": updated,
        "errors": errors,
        "services": allowed_services,
        "deltas": deltas,
    }


class Command(BaseCommand):
    help = "Confirm unverified/stale graded slabs and backfill cert_population across PCGS, NGC, CACG, and ANACS."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--workspace-id", type=str, default="", help="Limit to one workspace UUID")
        parser.add_argument("--limit", type=int, default=50, help="Maximum slabs to process per run")
        parser.add_argument("--sleep-ms", type=int, default=250, help="Throttle delay between live calls (ms)")
        parser.add_argument("--dry-run", action="store_true", default=False, help="Report eligible slabs without mutating")
        parser.add_argument("--force", action="store_true", default=False, help="Re-check even recently verified slabs")

    def handle(self, *args: Any, **options: Any) -> None:
        res = sync_slab_cert_populations(
            workspace_id=str(options.get("workspace_id") or ""),
            limit=int(options.get("limit") or 50),
            sleep_ms=int(options.get("sleep_ms") or 0),
            dry_run=bool(options.get("dry_run")),
            force=bool(options.get("force")),
        )
        if res["dry_run"]:
            self.stdout.write(
                self.style.SUCCESS(
                    f"[dry-run] Eligible slabs: {res['scanned']} (services={','.join(res['services'])})"
                )
            )
            return
        self.stdout.write(
            self.style.SUCCESS(
                f"Cert population sync complete: scanned={res['scanned']}, updated={res['updated']}, "
                f"deltas={len(res['deltas'])}, errors={res['errors']}"
            )
        )
