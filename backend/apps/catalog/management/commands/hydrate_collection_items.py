"""Backfill empty factual fields on collection items from local reference (and optional BYOK)."""

from __future__ import annotations

from django.core.management.base import BaseCommand

from apps.accounts.models import Workspace
from apps.catalog.hydration import (
    build_query_for_item,
    confirm_slab_item_certification,
    enrich_item_from_new_corpus_fields,
    hydrate_from_static_match,
)
from apps.catalog.models import CollectionItem
from apps.catalog.reference_catalog import match_static_reference
from apps.catalog.reference_data.banknote_guru import analyze_us_serial


class Command(BaseCommand):
    help = "Re-hydrate empty non-USER factual fields on workspace inventory from local static reference."

    def add_arguments(self, parser):
        parser.add_argument("--workspace-id", type=str, default="", help="Limit to one workspace UUID")
        parser.add_argument("--limit", type=int, default=500, help="Max items to process")
        parser.add_argument("--dry-run", action="store_true", default=False)
        parser.add_argument("--offset", type=int, default=0)

    def handle(self, *args, **options):
        dry_run = bool(options["dry_run"])
        limit = max(1, int(options["limit"]))
        offset = max(0, int(options["offset"]))
        ws_id = (options.get("workspace_id") or "").strip()

        qs = CollectionItem.objects.all().order_by("created_at")
        if ws_id:
            qs = qs.filter(workspace_id=ws_id)
        items = list(qs[offset : offset + limit])

        items_updated = 0
        fields_updated = 0
        for item in items:
            query = build_query_for_item(item)
            match = match_static_reference(
                query,
                {
                    "year": item.year,
                    "catalog_number": item.friedberg_number or item.pick_number,
                    "serial_number": item.serial_number,
                },
            )
            result = hydrate_from_static_match(item, match, save=False)
            corpus_res = enrich_item_from_new_corpus_fields(item, save=False)
            if corpus_res.get("updated_fields"):
                result["updated_fields"] = sorted(
                    set(result.get("updated_fields") or [])
                    | set(corpus_res.get("updated_fields") or [])
                )
            if item.cert_number and item.grading_service != CollectionItem.GradingService.NONE:
                try:
                    cert_res = confirm_slab_item_certification(item, item.workspace, save=False)
                    if cert_res.get("updated_fields"):
                        result["updated_fields"] = sorted(
                            set(result.get("updated_fields") or [])
                            | set(cert_res.get("updated_fields") or [])
                        )
                except Exception as exc:
                    self.stdout.write(f"[warn] cert confirmation skipped for {item.id}: {exc}")
            if item.category == CollectionItem.Category.PAPER and item.serial_number:
                analysis = analyze_us_serial(item.serial_number)
                if analysis and analysis.get("patterns"):
                    from apps.catalog.hydration import hydrate_item_from_sources

                    paper_res = hydrate_item_from_sources(
                        item,
                        [("STATIC", {"fancy_serial_tags": analysis.get("patterns"), "serial_analysis": analysis})],
                        save=False,
                    )
                    result["updated_fields"] = sorted(
                        set(result.get("updated_fields") or []) | set(paper_res.get("updated_fields") or [])
                    )
            updated = result.get("updated_fields") or []
            if updated:
                items_updated += 1
                fields_updated += len(updated)
                if not dry_run:
                    item.save()
                self.stdout.write(f"{'[dry-run] ' if dry_run else ''}{item.id}: {updated}")

        summary = {
            "dry_run": dry_run,
            "scanned": len(items),
            "items_updated": items_updated,
            "fields_updated": fields_updated,
            "workspaces": Workspace.objects.count() if not ws_id else 1,
        }
        self.stdout.write(self.style.SUCCESS(f"Hydration complete: {summary}"))
