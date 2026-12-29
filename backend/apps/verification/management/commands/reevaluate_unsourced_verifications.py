"""Re-evaluate verification logs that relied on unsourced acoustic ping or reed targets."""

from __future__ import annotations

import copy
from decimal import Decimal
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.catalog.corpus_views import get_current_corpus_bundle_version
from apps.catalog.models import CollectionItem
from apps.catalog.reference_models import CorpusRepairEntry, CorpusRepairRun
from apps.verification.evaluator import evaluate_physical_verification, resolve_expected_specs
from apps.verification.models import PhysicalVerificationLog

_PING_FIELDS = {"f1_hz", "f2_hz", "f3_hz", "resonance_hz"}
_UNSOURCED_FIELDS = _PING_FIELDS | {"reed_count"}
REEVAL_REASON = "Re-evaluated without unsourced acoustic ping / reed count targets (kb-fix-3)"
RUN_KIND = "verification_reevaluation"


def _log_used_unsourced_check(log: PhysicalVerificationLog, expected: dict[str, Any]) -> bool:
    """Return True if a stored log was evaluated using an unsourced ping or reed check."""
    details = log.evaluated_tolerance_details or {}
    checks = details.get("checks") or []
    acoustic_avail = bool(expected.get("acoustic_scoring_available"))
    reed_avail = bool(expected.get("reed_scoring_available"))

    for chk in checks:
        field = str(chk.get("field") or "")
        was_scored = bool(chk.get("scored", chk.get("status") not in {"UNSCORED", "INFORMATIONAL"}))
        if field in _PING_FIELDS and was_scored and not acoustic_avail:
            return True
        if field == "reed_count" and was_scored and not reed_avail:
            return True

    if log.method == PhysicalVerificationLog.Method.ACOUSTIC_PING and not acoustic_avail:
        current_outcome = str(log.outcome or details.get("overall_status") or "")
        if current_outcome != PhysicalVerificationLog.Outcome.INCONCLUSIVE:
            return True

    return False


def _payload_from_log(log: PhysicalVerificationLog) -> dict[str, Any]:
    return {
        "method": log.method,
        "passed": log.passed,
        "measured_weight_g": log.measured_weight_g,
        "measured_diameter_mm": log.measured_diameter_mm,
        "measured_thickness_mm": log.measured_thickness_mm,
        "measured_sg": log.measured_sg,
        "dry_weight_g": None,
        "wet_weight_g": None,
        "sg_method": log.sg_method,
        "magnetic_response": log.magnetic_response,
        "resonance_hz": log.resonance_hz,
        "f1_hz": log.f1_hz,
        "f2_hz": log.f2_hz,
        "f3_hz": log.f3_hz,
        "reed_count_measured": log.reed_count_measured,
    }


def _recompute_item_status(item: CollectionItem) -> str:
    logs = PhysicalVerificationLog.objects.filter(item=item).order_by("-created_at")
    for log in logs:
        if log.outcome and log.outcome != PhysicalVerificationLog.Outcome.INCONCLUSIVE:
            return log.outcome
    return CollectionItem.PhysicalAuthStatus.UNVERIFIED


class Command(BaseCommand):
    help = "Re-evaluate stored verification logs that relied on unsourced ping or reed targets."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--dry-run", action="store_true", help="Report planned changes without writing.")
        parser.add_argument("--rollback", action="store_true", help="Rollback the latest (or --run-id) run.")
        parser.add_argument("--run-id", type=str, default="", help="Specific CorpusRepairRun UUID to rollback.")
        parser.add_argument("--workspace", type=str, default="", help="Optional Workspace UUID filter.")

    def handle(self, *args: Any, **options: Any) -> None:
        if options.get("rollback"):
            self._handle_rollback(options.get("run_id") or "")
            return
        self._handle_apply(
            dry_run=bool(options.get("dry_run")),
            workspace_id=(options.get("workspace") or "").strip(),
        )

    def _handle_apply(self, *, dry_run: bool, workspace_id: str) -> None:
        qs = PhysicalVerificationLog.objects.select_related("item", "workspace").order_by("created_at")
        if workspace_id:
            qs = qs.filter(workspace_id=workspace_id)

        affected_logs: list[tuple[PhysicalVerificationLog, dict[str, Any], dict[str, Any]]] = []
        expected_cache: dict[Any, dict[str, Any]] = {}
        item_map: dict[Any, CollectionItem] = {}

        for log in qs:
            item = log.item
            if item.id not in expected_cache:
                expected_cache[item.id] = resolve_expected_specs(item)
            expected = expected_cache[item.id]
            if not _log_used_unsourced_check(log, expected):
                continue
            evaluation = evaluate_physical_verification(item, _payload_from_log(log))
            affected_logs.append((log, evaluation, expected))
            item_map[item.id] = item

        items_with_unsourced_target = CollectionItem.objects.filter(ping_frequency_hz_target__isnull=False)
        if workspace_id:
            items_with_unsourced_target = items_with_unsourced_target.filter(workspace_id=workspace_id)
        for item in items_with_unsourced_target:
            if item.id not in expected_cache:
                expected_cache[item.id] = resolve_expected_specs(item)
            if not expected_cache[item.id].get("acoustic_scoring_available"):
                item_map[item.id] = item

        summary: dict[str, Any] = {
            "kind": RUN_KIND,
            "dry_run": dry_run,
            "logs_evaluated": len(affected_logs),
            "items_affected": len(item_map),
            "log_snapshots": [],
        }

        if dry_run:
            self.stdout.write(
                f"[DRY RUN] Would re-evaluate {len(affected_logs)} verification log(s) "
                f"across {len(item_map)} item(s)."
            )
            return

        now_iso = timezone.now().isoformat()
        with transaction.atomic():
            run = CorpusRepairRun.objects.create(
                dry_run=False,
                bundle_version=get_current_corpus_bundle_version(),
                status=CorpusRepairRun.Status.APPLIED,
                summary_json=summary,
            )

            log_snapshots: list[dict[str, Any]] = []
            for log, evaluation, _expected in affected_logs:
                prev_details = copy.deepcopy(log.evaluated_tolerance_details or {})
                log_snapshots.append(
                    {
                        "log_id": str(log.id),
                        "passed": log.passed,
                        "outcome": log.outcome,
                        "evaluated_tolerance_details": prev_details,
                    }
                )
                new_details = {
                    "overall_status": evaluation["overall_status"],
                    "checks": evaluation["checks"],
                    "expected_specs": evaluation["expected_specs"],
                    "original_evaluation": prev_details.get("original_evaluation", prev_details),
                    "reevaluation": {
                        "reason": REEVAL_REASON,
                        "reevaluated_at": now_iso,
                        "run_id": str(run.id),
                    },
                }
                log.outcome = evaluation["overall_status"]
                log.passed = bool(evaluation["passed"])
                log.evaluated_tolerance_details = new_details
                log.save(update_fields=["outcome", "passed", "evaluated_tolerance_details"])

            item_updates = 0
            for item in item_map.values():
                expected = expected_cache[item.id]
                new_status = _recompute_item_status(item)
                changed_fields: list[str] = []

                if item.physical_auth_status != new_status:
                    CorpusRepairEntry.objects.create(
                        run=run,
                        workspace=item.workspace,
                        item=item,
                        field_name="physical_auth_status",
                        old_value_json=item.physical_auth_status,
                        new_value_json=new_status,
                        action=CorpusRepairEntry.Action.REPLACED,
                    )
                    item.physical_auth_status = new_status
                    changed_fields.append("physical_auth_status")

                if (
                    item.ping_frequency_hz_target is not None
                    and not expected.get("acoustic_scoring_available")
                ):
                    CorpusRepairEntry.objects.create(
                        run=run,
                        workspace=item.workspace,
                        item=item,
                        field_name="ping_frequency_hz_target",
                        old_value_json=str(item.ping_frequency_hz_target),
                        new_value_json=None,
                        action=CorpusRepairEntry.Action.CLEARED,
                    )
                    item.ping_frequency_hz_target = None
                    changed_fields.append("ping_frequency_hz_target")

                if changed_fields:
                    item.save(update_fields=changed_fields)
                    item_updates += 1

            summary["log_snapshots"] = log_snapshots
            summary["items_updated"] = item_updates
            run.summary_json = summary
            run.completed_at = timezone.now()
            run.save(update_fields=["summary_json", "completed_at"])

        self.stdout.write(
            f"Re-evaluated {len(affected_logs)} verification log(s); updated {item_updates} item(s). Run ID: {run.id}"
        )

    def _handle_rollback(self, run_id: str) -> None:
        qs = CorpusRepairRun.objects.filter(
            status=CorpusRepairRun.Status.APPLIED,
            summary_json__kind=RUN_KIND,
        )
        if run_id:
            run = qs.filter(id=run_id).first()
            if run is None:
                raise CommandError(f"Re-evaluation run {run_id} not found or already rolled back.")
        else:
            run = qs.order_by("-started_at").first()
            if run is None:
                raise CommandError("No applied verification re-evaluation run found to rollback.")

        snapshots = (run.summary_json or {}).get("log_snapshots") or []
        with transaction.atomic():
            restored_logs = 0
            for snap in snapshots:
                log = PhysicalVerificationLog.objects.filter(id=snap["log_id"]).first()
                if log is None:
                    continue
                log.passed = bool(snap["passed"])
                log.outcome = str(snap["outcome"])
                log.evaluated_tolerance_details = snap.get("evaluated_tolerance_details") or {}
                log.save(update_fields=["passed", "outcome", "evaluated_tolerance_details"])
                restored_logs += 1

            restored_entries = 0
            for entry in run.entries.select_related("item").filter(rolled_back=False):
                item = entry.item
                val = entry.old_value_json
                if entry.field_name == "ping_frequency_hz_target":
                    item.ping_frequency_hz_target = Decimal(str(val)) if val is not None else None
                    item.save(update_fields=["ping_frequency_hz_target"])
                elif entry.field_name == "physical_auth_status":
                    item.physical_auth_status = str(val or CollectionItem.PhysicalAuthStatus.UNVERIFIED)
                    item.save(update_fields=["physical_auth_status"])
                entry.rolled_back = True
                entry.save(update_fields=["rolled_back"])
                restored_entries += 1

            run.status = CorpusRepairRun.Status.ROLLED_BACK
            run.rolled_back_at = timezone.now()
            run.save(update_fields=["status", "rolled_back_at"])

        self.stdout.write(
            f"Rolled back run {run.id}: restored {restored_logs} log(s) and {restored_entries} item field(s)."
        )
