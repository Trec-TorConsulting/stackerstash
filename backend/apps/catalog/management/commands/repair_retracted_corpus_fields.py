"""Repair user item fields copied from retracted static corpus records.

Usage:
    python manage.py repair_retracted_corpus_fields --dry-run
    python manage.py repair_retracted_corpus_fields
    python manage.py repair_retracted_corpus_fields --rollback <run_id>
"""

from __future__ import annotations

import csv
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.catalog.corpus_views import get_current_corpus_bundle_version
from apps.catalog.locks import is_field_locked, is_item_locked
from apps.catalog.models import CollectionItem
from apps.catalog.reference_models import CorpusRepairEntry, CorpusRepairRun

_CORPUS_PROVENANCE = {"CORPUS", "STATIC", "STATIC_PACK", "CORPUS_SYNC"}

_REPAIR_FIELD_MAP: dict[str, tuple[str, Any]] = {
    "original_mintage": ("mintage", None),
    "mintage": ("mintage", None),
    "survival_estimate_total": ("survival_estimate_total", None),
    "survival_estimate_ms": ("survival_estimate_ms65", None),
    "key_date_tier": ("key_date_tier", ""),
    "variety_title": ("variety", ""),
    "variety": ("variety", ""),
    "error_classification": ("error_type", ""),
    "error_type": ("error_type", ""),
    "composition": ("composition", ""),
    "gross_weight_g": ("gross_weight_grams", None),
    "diameter_mm": ("diameter_mm", None),
    "friedberg_number": ("friedberg_number", ""),
    "card_number": ("card_number", ""),
}


def _norm_key(val: Any) -> str:
    return "".join(ch for ch in str(val or "").lower() if ch.isalnum())


def _item_natural_keys(item: CollectionItem) -> set[str]:
    keys: set[str] = set()
    if item.series and item.year:
        mm = (item.mint_mark or "").strip().upper()
        keys.add(f"coin:{_norm_key(item.series)}:{item.year}:{mm}")
        keys.add(f"coin:{_norm_key(item.series)}:{item.year}:")
    if item.set_name and item.card_number:
        keys.add(f"card:{_norm_key(item.set_name)}:{_norm_key(item.card_number)}")
    return keys


def _serialize_val(val: Any) -> Any:
    if isinstance(val, Decimal):
        return str(val)
    return val


def _deserialize_val(field_name: str, raw: Any) -> Any:
    if raw is None:
        return None
    if field_name in {"gross_weight_grams", "diameter_mm"}:
        return Decimal(str(raw))
    if field_name in {"mintage", "survival_estimate_total", "survival_estimate_ms65"}:
        return int(raw)
    return raw


def _load_retracted_index(ledger_dir: Path) -> tuple[dict[tuple[str, str], set[str]], dict[tuple[str, str], str]]:
    """Load {(natural_key, item_field): {retracted_values}} and verified replacements."""
    retracted: dict[tuple[str, str], set[str]] = {}
    replacements: dict[tuple[str, str], str] = {}
    for p in sorted(ledger_dir.glob("*.jsonl")) if ledger_dir.exists() else []:
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            nk = row.get("natural_key") or {}
            vals = row.get("values") or {}
            nkey = ""
            if "series_name" in nk and nk.get("year"):
                mm = str(nk.get("mint_mark") or "").strip().upper()
                nkey = f"coin:{_norm_key(nk['series_name'])}:{nk['year']}:{mm}"
            elif "set_code" in nk and nk.get("card_number"):
                nkey = f"card:{_norm_key(nk['set_code'])}:{_norm_key(nk['card_number'])}"
            if not nkey:
                continue
            for src_col, (item_field, _empty) in _REPAIR_FIELD_MAP.items():
                raw = vals.get(src_col)
                if raw not in (None, ""):
                    retracted.setdefault((nkey, item_field), set()).add(str(raw).strip())

    ke_path = ledger_dir.parent / "known_errors.csv"
    if ke_path.exists():
        with ke_path.open(encoding="utf-8", newline="") as f:
            for err in csv.DictReader(f):
                rk = str(err.get("record_key") or "").strip()
                src_col = str(err.get("field") or "").strip()
                corr = str(err.get("correct_value") or "").strip()
                if src_col in _REPAIR_FIELD_MAP and corr and corr.upper() != "ABSENT":
                    item_field = _REPAIR_FIELD_MAP[src_col][0]
                    replacements[(rk, item_field)] = corr
                    wrong = str(err.get("wrong_value") or "").strip()
                    if wrong:
                        retracted.setdefault((f"ref:{rk}", item_field), set()).add(wrong)
    return retracted, replacements


class Command(BaseCommand):
    help = "Clear or replace unlocked item fields copied from retracted corpus records."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--dry-run", action="store_true", help="Report changes without writing to the DB.")
        parser.add_argument("--rollback", type=str, default="", help="Rollback a prior CorpusRepairRun by UUID.")
        parser.add_argument("--workspace", type=str, default="", help="Limit repair to a single workspace UUID.")
        parser.add_argument(
            "--ledger-dir",
            type=str,
            default=str(Path(settings.BASE_DIR).parent / "data" / "corpus" / "retractions"),
            help="Path to the data/corpus/retractions/ ledger directory.",
        )

    def _handle_rollback(self, run_id: str) -> None:
        run = CorpusRepairRun.objects.filter(id=run_id).first()
        if run is None:
            raise CommandError(f"CorpusRepairRun not found: {run_id}")
        if run.status == CorpusRepairRun.Status.ROLLED_BACK:
            raise CommandError(f"CorpusRepairRun already rolled back: {run_id}")
        restored = 0
        skipped = 0
        with transaction.atomic():
            for entry in run.entries.select_related("item").filter(rolled_back=False):
                item = entry.item
                cur_val = _serialize_val(getattr(item, entry.field_name, None))
                if cur_val != entry.new_value_json:
                    skipped += 1
                    continue
                setattr(item, entry.field_name, _deserialize_val(entry.field_name, entry.old_value_json))
                prov = dict(item.specs_provenance or {})
                if entry.old_provenance:
                    prov[entry.field_name] = entry.old_provenance
                else:
                    prov.pop(entry.field_name, None)
                item.specs_provenance = prov
                item.save(update_fields=[entry.field_name, "specs_provenance"])
                entry.rolled_back = True
                entry.save(update_fields=["rolled_back"])
                restored += 1
            run.status = CorpusRepairRun.Status.ROLLED_BACK
            run.rolled_back_at = timezone.now()
            run.save(update_fields=["status", "rolled_back_at"])
        self.stdout.write(json.dumps({"run_id": str(run.id), "status": "ROLLED_BACK", "restored": restored, "skipped": skipped}))

    def handle(self, *args, **options) -> None:
        rollback_id = str(options.get("rollback") or "").strip()
        if rollback_id:
            self._handle_rollback(rollback_id)
            return

        dry_run = bool(options.get("dry_run"))
        workspace_id = str(options.get("workspace") or "").strip()
        ledger_dir = Path(str(options["ledger_dir"]))
        if not ledger_dir.exists():
            raise CommandError(f"Retraction ledger directory not found: {ledger_dir}")

        retracted, replacements = _load_retracted_index(ledger_dir)
        qs = CollectionItem.objects.all().order_by("created_at")
        if workspace_id:
            qs = qs.filter(workspace_id=workspace_id)

        summary: dict[str, Any] = {
            "dry_run": dry_run,
            "run_id": "",
            "cleared": 0,
            "replaced": 0,
            "user_preserved": 0,
            "locked_items": 0,
            "unprovenanced_manual_review": 0,
            "by_workspace": {},
            "by_field": {},
        }
        planned: list[tuple[CollectionItem, str, Any, str, Any, str, str]] = []
        item_fields = sorted({v[0] for v in _REPAIR_FIELD_MAP.values()})
        empty_for_field = {v[0]: v[1] for v in _REPAIR_FIELD_MAP.values()}

        for item in qs.iterator(chunk_size=200):
            if is_item_locked(item):
                summary["locked_items"] += 1
                continue
            prov = dict(item.specs_provenance or {})
            nkeys = _item_natural_keys(item)
            ref_key = str(getattr(item, "static_ref_key", "") or "").strip()
            if ref_key:
                nkeys.add(f"ref:{ref_key}")
            for field_name in item_fields:
                cur_raw = getattr(item, field_name)
                if cur_raw in (None, ""):
                    continue
                cur_str = str(cur_raw).strip()
                matched_retracted = any(cur_str in retracted.get((nk, field_name), set()) for nk in nkeys)
                if not matched_retracted:
                    continue
                field_prov = str(prov.get(field_name) or "")
                if field_prov == "USER" or is_field_locked(item, field_name):
                    summary["user_preserved"] += 1
                    continue
                if field_prov not in _CORPUS_PROVENANCE:
                    summary["unprovenanced_manual_review"] += 1
                    continue
                rep = replacements.get((ref_key, field_name)) if ref_key else None
                if rep is not None:
                    new_val = _deserialize_val(field_name, rep)
                    new_prov = "CORPUS"
                    action = CorpusRepairEntry.Action.REPLACED
                    summary["replaced"] += 1
                else:
                    new_val = empty_for_field[field_name]
                    new_prov = ""
                    action = CorpusRepairEntry.Action.CLEARED
                    summary["cleared"] += 1
                ws_key = str(item.workspace_id)
                summary["by_workspace"][ws_key] = summary["by_workspace"].get(ws_key, 0) + 1
                summary["by_field"][field_name] = summary["by_field"].get(field_name, 0) + 1
                planned.append((item, field_name, cur_raw, field_prov, new_val, new_prov, action))

        if not dry_run and planned:
            with transaction.atomic():
                run = CorpusRepairRun.objects.create(
                    dry_run=False,
                    bundle_version=get_current_corpus_bundle_version(),
                    status=CorpusRepairRun.Status.APPLIED,
                    summary_json=summary,
                    completed_at=timezone.now(),
                )
                summary["run_id"] = str(run.id)
                touched_items: dict[Any, tuple[CollectionItem, set[str]]] = {}
                entries: list[CorpusRepairEntry] = []
                for item, field_name, old_val, old_prov, new_val, new_prov, action in planned:
                    entries.append(
                        CorpusRepairEntry(
                            run=run,
                            workspace_id=item.workspace_id,
                            item=item,
                            field_name=field_name,
                            old_value_json=_serialize_val(old_val),
                            old_provenance=old_prov,
                            new_value_json=_serialize_val(new_val),
                            new_provenance=new_prov,
                            action=action,
                        )
                    )
                    setattr(item, field_name, new_val)
                    prov = dict(item.specs_provenance or {})
                    if new_prov:
                        prov[field_name] = new_prov
                    else:
                        prov.pop(field_name, None)
                    item.specs_provenance = prov
                    _obj, fields = touched_items.setdefault(item.id, (item, {"specs_provenance"}))
                    fields.add(field_name)
                for item, fields in touched_items.values():
                    item.save(update_fields=sorted(fields))
                CorpusRepairEntry.objects.bulk_create(entries)
                run.summary_json = summary
                run.save(update_fields=["summary_json"])

        self.stdout.write(json.dumps(summary))
