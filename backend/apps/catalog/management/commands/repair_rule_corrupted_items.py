"""Repair unlocked items altered by overly broad identity/composition rules.

Usage:
    python manage.py repair_rule_corrupted_items --dry-run
    python manage.py repair_rule_corrupted_items
    python manage.py repair_rule_corrupted_items --workspace <uuid>
    python manage.py repair_rule_corrupted_items --rollback <run_id>
"""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.catalog.corpus_views import get_current_corpus_bundle_version
from apps.catalog.hydration import _resolve_single_mint_name
from apps.catalog.locks import is_field_locked, is_item_locked
from apps.catalog.models import CollectionItem, StaticNumismaticSpec, compute_fine_troy_oz
from apps.catalog.reference_data.constants import detect_transition_year_metal
from apps.catalog.reference_models import CorpusRepairEntry, CorpusRepairRun
from apps.catalog.us_circulating import is_precious_collector_issue
from apps.catalog.weight_and_metal import parse_stamped_metal

_AUTO_RULE_PROVENANCE = {"SPEC_GUARDRAIL", "US_CIRCULATING", "FRACTIONAL_CATALOG", "STAMPED_LOCK", "CORPUS"}
_DECIMAL_FIELDS = {"weight_value", "purity", "gross_weight_grams", "fine_troy_oz"}


def _serialize_val(val: Any) -> Any:
    if isinstance(val, Decimal):
        return str(val)
    return val


def _deserialize_val(field_name: str, raw: Any) -> Any:
    if raw is None:
        return None
    if field_name in _DECIMAL_FIELDS:
        return Decimal(str(raw))
    return raw


def _collect_item_repairs(item: CollectionItem, ref_map: dict[str, StaticNumismaticSpec]) -> tuple[list[tuple[str, Any, str, Any, str, str]], str | None]:
    """Compute field repairs for a single unlocked item.

    Returns (changes, unresolved_reason). Each change tuple is:
    (field_name, old_val, old_prov, new_val, new_prov, action).
    """
    prov = dict(item.specs_provenance or {})
    if not any(str(v or "") in _AUTO_RULE_PROVENANCE for v in prov.values()):
        return [], None

    changes: list[tuple[str, Any, str, Any, str, str]] = []
    unresolved_reason: str | None = None

    def _propose(field_name: str, new_val: Any, new_prov: str, action: str) -> None:
        old_prov = str(prov.get(field_name) or "")
        if old_prov == "USER" or is_field_locked(item, field_name):
            return
        if old_prov not in _AUTO_RULE_PROVENANCE:
            return
        old_val = getattr(item, field_name)
        if old_val == new_val:
            return
        changes.append((field_name, old_val, old_prov, new_val, new_prov, action))

    # 1. Recompute metal/purity/weight from transition rule or static reference match
    metal_prov = str(prov.get("metal_type") or "")
    ref_spec = ref_map.get(str(item.static_ref_key or "").strip()) if getattr(item, "static_ref_key", "") else None
    trans = (
        detect_transition_year_metal(
            item.country or "",
            item.denomination or "",
            item.year or "",
            item.mint_mark or "",
        )
        if item.category in (CollectionItem.Category.COIN, CollectionItem.Category.SLAB)
        else None
    )
    collector_issue = is_precious_collector_issue(
        item.title or "",
        item.series or "",
        item.denomination or "",
        item.notes or "",
        item.grade or "",
    )

    if metal_prov in {"SPEC_GUARDRAIL", "US_CIRCULATING"}:
        if ref_spec is not None and ref_spec.metal_type and ref_spec.metal_type != item.metal_type:
            _propose("metal_type", ref_spec.metal_type, "CORPUS", CorpusRepairEntry.Action.REPLACED)
            if ref_spec.purity is not None:
                _propose("purity", Decimal(str(ref_spec.purity)), "CORPUS", CorpusRepairEntry.Action.REPLACED)
            if ref_spec.gross_weight_grams is not None:
                gw = Decimal(str(ref_spec.gross_weight_grams))
                _propose("gross_weight_grams", gw, "CORPUS", CorpusRepairEntry.Action.REPLACED)
                _propose("weight_value", gw.quantize(Decimal("0.000001")), "CORPUS", CorpusRepairEntry.Action.REPLACED)
                _propose("weight_unit", "G", "CORPUS", CorpusRepairEntry.Action.REPLACED)
        elif trans is not None and trans.get("is_precious_metal") and item.metal_type == "NONE":
            _propose("metal_type", trans["metal_type"], "CORPUS", CorpusRepairEntry.Action.REPLACED)
            _propose("purity", Decimal(str(trans["purity"])), "CORPUS", CorpusRepairEntry.Action.REPLACED)
        elif collector_issue and item.metal_type == "NONE":
            unresolved_reason = "precious_collector_metal_cleared_without_reference"

    # 2. Undo bogus fractional_metal.py default GOLD when no metal cue exists
    if metal_prov == "FRACTIONAL_CATALOG" and item.metal_type == "GOLD":
        blob = " ".join(p for p in (item.title, item.series, item.denomination, item.notes) if p)
        if parse_stamped_metal(blob) is None:
            _propose("metal_type", "NONE", "", CorpusRepairEntry.Action.CLEARED)

    # 3. Undo non-US single-letter mint_or_refiner mistakenly labeled "U.S. Mint"
    mint_prov = str(prov.get("mint_or_refiner") or "")
    if mint_prov == "CORPUS" and item.mint_or_refiner == "U.S. Mint" and item.mint_mark:
        resolved = _resolve_single_mint_name(item.mint_mark, item.country or "", item.title or "")
        if resolved is None:
            _propose("mint_or_refiner", "", "", CorpusRepairEntry.Action.CLEARED)
        elif resolved != "U.S. Mint":
            _propose("mint_or_refiner", resolved, "CORPUS", CorpusRepairEntry.Action.REPLACED)

    return changes, unresolved_reason


class Command(BaseCommand):
    help = "Repair unlocked items altered by overly broad identity, metal, or mint rules."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--dry-run", action="store_true", help="Report planned repairs without writing to DB.")
        parser.add_argument("--rollback", type=str, default="", help="Rollback a prior CorpusRepairRun by UUID.")
        parser.add_argument("--run-id", type=str, default="", help="Alias for --rollback run UUID.")
        parser.add_argument("--workspace", type=str, default="", help="Limit repair to a single workspace UUID.")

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
        rollback_id = str(options.get("rollback") or options.get("run_id") or "").strip()
        if rollback_id:
            self._handle_rollback(rollback_id)
            return

        dry_run = bool(options.get("dry_run"))
        workspace_id = str(options.get("workspace") or "").strip()

        qs = CollectionItem.objects.all().order_by("created_at")
        if workspace_id:
            qs = qs.filter(workspace_id=workspace_id)
        items = list(qs)

        ref_keys = {str(it.static_ref_key).strip() for it in items if getattr(it, "static_ref_key", "")}
        ref_map = {
            spec.ref_key: spec
            for spec in StaticNumismaticSpec.objects.filter(ref_key__in=ref_keys)
        } if ref_keys else {}

        summary: dict[str, Any] = {
            "dry_run": dry_run,
            "run_id": "",
            "repaired_items": 0,
            "repaired_fields": 0,
            "locked_items": 0,
            "by_field": {},
            "unresolved_items": [],
        }
        planned: list[tuple[CollectionItem, list[tuple[str, Any, str, Any, str, str]]]] = []

        for item in items:
            if is_item_locked(item):
                summary["locked_items"] += 1
                continue
            item_changes, unresolved_reason = _collect_item_repairs(item, ref_map)
            if unresolved_reason:
                summary["unresolved_items"].append(
                    {"item_id": str(item.id), "title": item.title, "reason": unresolved_reason}
                )
            if item_changes:
                summary["repaired_items"] += 1
                for fname, *_rest in item_changes:
                    summary["repaired_fields"] += 1
                    summary["by_field"][fname] = summary["by_field"].get(fname, 0) + 1
                planned.append((item, item_changes))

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
                entries: list[CorpusRepairEntry] = []
                for item, item_changes in planned:
                    prov = dict(item.specs_provenance or {})
                    update_fields = {"specs_provenance"}
                    metal_or_weight_touched = False
                    for fname, old_val, old_prov, new_val, new_prov, action in item_changes:
                        entries.append(
                            CorpusRepairEntry(
                                run=run,
                                workspace_id=item.workspace_id,
                                item=item,
                                field_name=fname,
                                old_value_json=_serialize_val(old_val),
                                old_provenance=old_prov,
                                new_value_json=_serialize_val(new_val),
                                new_provenance=new_prov,
                                action=action,
                            )
                        )
                        setattr(item, fname, new_val)
                        if new_prov:
                            prov[fname] = new_prov
                        else:
                            prov.pop(fname, None)
                        update_fields.add(fname)
                        if fname in {"metal_type", "purity", "weight_value", "weight_unit"}:
                            metal_or_weight_touched = True
                    item.specs_provenance = prov
                    if metal_or_weight_touched:
                        new_fine = compute_fine_troy_oz(
                            item.weight_value,
                            item.weight_unit,
                            item.purity,
                            item.metal_type,
                        )
                        if new_fine != item.fine_troy_oz:
                            entries.append(
                                CorpusRepairEntry(
                                    run=run,
                                    workspace_id=item.workspace_id,
                                    item=item,
                                    field_name="fine_troy_oz",
                                    old_value_json=_serialize_val(item.fine_troy_oz),
                                    old_provenance=str(prov.get("fine_troy_oz") or ""),
                                    new_value_json=_serialize_val(new_fine),
                                    new_provenance=str(prov.get("fine_troy_oz") or ""),
                                    action=CorpusRepairEntry.Action.REPLACED,
                                )
                            )
                            item.fine_troy_oz = new_fine
                            update_fields.add("fine_troy_oz")
                    item.save(update_fields=sorted(update_fields))
                CorpusRepairEntry.objects.bulk_create(entries)
                run.summary_json = summary
                run.save(update_fields=["summary_json"])

        self.stdout.write(json.dumps(summary))
