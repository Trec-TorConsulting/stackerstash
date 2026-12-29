"""Backfill canonical_issue_id / canonical_type_id on CollectionItems via CorpusAlias.

Updates ONLY canonical link columns via update_fields so locked items keep every other
field untouched.

Usage:
    python manage.py backfill_canonical_item_links --dry-run
    python manage.py backfill_canonical_item_links [--workspace <uuid>]
"""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand

from apps.catalog.models import CollectionItem
from apps.catalog.reference_models import CorpusAlias, CorpusIssue, CorpusType


class Command(BaseCommand):
    help = "Backfill canonical_issue_id and canonical_type_id on CollectionItem rows."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--dry-run", action="store_true", help="Report planned updates without writing.")
        parser.add_argument("--workspace", type=str, default="", help="Optional Workspace UUID filter.")

    def handle(self, *args: Any, **options: Any) -> None:
        dry_run = bool(options.get("dry_run"))
        workspace_id = str(options.get("workspace") or "").strip()

        qs = CollectionItem.objects.all().order_by("created_at")
        if workspace_id:
            qs = qs.filter(workspace_id=workspace_id)

        aliases = {a.alias_key: a for a in CorpusAlias.objects.all()}
        issue_to_type = dict(CorpusIssue.objects.values_list("issue_id", "corpus_type_id"))
        type_ids = set(CorpusType.objects.values_list("type_id", flat=True))

        summary: dict[str, Any] = {
            "dry_run": dry_run,
            "checked": 0,
            "linked_issue": 0,
            "linked_type_only": 0,
            "unchanged": 0,
        }

        for item in qs:
            summary["checked"] += 1
            ref_key = (item.static_ref_key or "").strip()
            if not ref_key:
                summary["unchanged"] += 1
                continue
            alias = aliases.get(ref_key)
            if alias is None:
                summary["unchanged"] += 1
                continue

            new_issue_id = ""
            new_type_id = ""
            if alias.canonical_id in issue_to_type:
                new_issue_id = alias.canonical_id
                new_type_id = issue_to_type[alias.canonical_id]
            elif alias.canonical_id in type_ids:
                new_issue_id = ""
                new_type_id = alias.canonical_id
            else:
                summary["unchanged"] += 1
                continue

            if item.canonical_issue_id == new_issue_id and item.canonical_type_id == new_type_id:
                summary["unchanged"] += 1
                continue

            if new_issue_id:
                summary["linked_issue"] += 1
            else:
                summary["linked_type_only"] += 1

            if not dry_run:
                item.canonical_issue_id = new_issue_id
                item.canonical_type_id = new_type_id
                item.save(update_fields=["canonical_issue_id", "canonical_type_id"])

        self.stdout.write(json.dumps(summary))
