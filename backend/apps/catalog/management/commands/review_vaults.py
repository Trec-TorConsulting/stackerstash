"""Manual / dry-run vault review and deterministic CV image cleanup command."""

from __future__ import annotations

from django.core.management.base import BaseCommand

from apps.accounts.models import Workspace
from apps.catalog.models import VaultReviewRun
from apps.catalog.vault_uplift import (
    _select_active_workspaces,
    run_daily_vault_review_and_cleanup,
    uplift_workspace,
)


class Command(BaseCommand):
    help = "Run deterministic KB/static/pricing vault review and optional CV image cleanup."

    def add_arguments(self, parser):
        parser.add_argument("--workspace-id", type=str, default="", help="Limit to one workspace UUID")
        parser.add_argument("--cleanup-images", action="store_true", default=False)
        parser.add_argument("--max-photos", type=int, default=50)
        parser.add_argument("--dry-run", action="store_true", default=False)

    def handle(self, *args, **options):
        ws_id = (options.get("workspace_id") or "").strip()
        cleanup = bool(options.get("cleanup_images"))
        max_photos = max(0, int(options.get("max_photos") or 50))
        dry_run = bool(options.get("dry_run"))

        if ws_id:
            ws = Workspace.objects.filter(id=ws_id).first()
            if ws is None:
                self.stdout.write(self.style.WARNING(f"Workspace not found: {ws_id}"))
                return
            res = uplift_workspace(
                ws,
                trigger=VaultReviewRun.Trigger.MANUAL,
                run_image_cleanup=cleanup,
                dry_run=dry_run,
                max_photos=max_photos,
            )
            self.stdout.write(self.style.SUCCESS(f"Review complete: {res}"))
            return

        if cleanup:
            res = run_daily_vault_review_and_cleanup(max_photos_per_run=max_photos, dry_run=dry_run)
            self.stdout.write(self.style.SUCCESS(f"Full review complete: {res}"))
            return

        results = [
            uplift_workspace(
                ws,
                trigger=VaultReviewRun.Trigger.MANUAL,
                run_image_cleanup=False,
                dry_run=dry_run,
            )
            for ws in _select_active_workspaces()
        ]
        self.stdout.write(self.style.SUCCESS(f"Reviewed {len(results)} workspaces"))
