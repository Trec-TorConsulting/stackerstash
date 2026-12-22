import logging
from datetime import timedelta
from typing import Any

import httpx
from celery import shared_task
from django.conf import settings
from django.core.cache import cache
from django.db import OperationalError
from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import ProviderCredential, resolve_workspace_credential
from apps.catalog.models import CollectionItem

from .models import AppraisalJob
from .services import (
    _run_appraisal_job_thread,
    appraise_item,
    get_latest_spot_map,
    refresh_item_melt_from_latest_spot,
    refresh_spot_prices,
)

logger = logging.getLogger(__name__)

_VALUATION_TASK_KW: dict[str, Any] = {
    "acks_late": True,
    "reject_on_worker_lost": True,
    "soft_time_limit": 120,
    "time_limit": 150,
    "autoretry_for": (httpx.TransportError, OperationalError),
    "retry_backoff": True,
    "retry_jitter": True,
    "max_retries": 3,
}


@shared_task(name="apps.valuation.tasks.refresh_spot_prices_task", **_VALUATION_TASK_KW)
def refresh_spot_prices_task() -> dict[str, str]:
    if not cache.add("lock:valuation:refresh_spot_prices", True, timeout=120):
        return {"skipped": "locked"}
    try:
        previous_spots = get_latest_spot_map()
        spots = refresh_spot_prices()
        _evaluate_alerts_safely(previous_spots, spots)
        return {k: str(v) for k, v in spots.items()}
    finally:
        cache.delete("lock:valuation:refresh_spot_prices")


def _evaluate_alerts_safely(previous_spots: dict, spots: dict) -> None:
    """Run alert rule evaluation after a spot refresh without ever failing the refresh task."""
    try:
        from apps.alerts.evaluator import evaluate_alert_rules

        stats = evaluate_alert_rules(previous_spots, spots)
        if stats["triggered"] or stats["suppressed"]:
            logger.info("Alert evaluation: %s", stats)
    except Exception:
        logger.exception("Alert evaluation failed after spot refresh")


@shared_task(name="apps.valuation.tasks.refresh_fx_rates_task", **_VALUATION_TASK_KW)
def refresh_fx_rates_task() -> dict[str, Any]:
    """Hourly FX refresh (Frankfurter); keeps last-known rates when the provider is unavailable."""
    from .fx import refresh_fx_rates

    if not cache.add("lock:valuation:refresh_fx_rates", True, timeout=120):
        return {"skipped": "locked"}
    try:
        return refresh_fx_rates()
    finally:
        cache.delete("lock:valuation:refresh_fx_rates")


@shared_task(name="apps.valuation.tasks.appraise_item_task", **_VALUATION_TASK_KW)
def appraise_item_task(job_id: str) -> str:
    lock_key = f"lock:valuation:appraisal:{job_id}"
    if not cache.add(lock_key, True, timeout=180):
        return "locked"
    try:
        _run_appraisal_job_thread(job_id)
        return "done"
    finally:
        cache.delete(lock_key)


@shared_task(name="apps.valuation.tasks.recover_orphaned_appraisal_jobs_task", **_VALUATION_TASK_KW)
def recover_orphaned_appraisal_jobs_task() -> int:
    cutoff = timezone.now() - timedelta(minutes=5)
    return AppraisalJob.objects.filter(
        status__in=[AppraisalJob.Status.PENDING, AppraisalJob.Status.RUNNING],
        updated_at__lt=cutoff,
    ).update(
        status=AppraisalJob.Status.FAILED,
        error_message="Expired orphaned appraisal job.",
        completed_at=timezone.now(),
    )


@shared_task(name="apps.valuation.tasks.process_deferred_ai_enrichment_task", **_VALUATION_TASK_KW)
def process_deferred_ai_enrichment_task(batch_size: int = 5) -> dict[str, int]:
    """Batch-process items queued after Gemini 429 quota limits once quota recovers."""
    if not cache.add("lock:valuation:deferred_ai", True, timeout=300):
        return {"checked": 0, "upgraded": 0, "deferred": 0}
    try:
        pending = list(
            CollectionItem.objects.select_related("workspace", "workspace__owner")
            .filter(ai_enrichment_pending=True, ai_enrichment_attempts__lt=10)
            .exclude(status=CollectionItem.Status.SOLD)
            .order_by("ai_enqueued_at", "created_at")[:batch_size]
        )
        upgraded = 0
        deferred = 0

        for item in pending:
            gemini_cred, _ = resolve_workspace_credential(
                item.workspace, ProviderCredential.Provider.GEMINI
            )
            if gemini_cred is None:
                continue

            try:
                updated = appraise_item(item, item.workspace)
                if not updated.ai_enrichment_pending:
                    upgraded += 1
                else:
                    updated.ai_enrichment_attempts += 1
                    updated.save(update_fields=["ai_enrichment_attempts", "updated_at"])
                    deferred += 1
                    break
            except Exception as exc:
                from apps.vision.services import _sanitize_error_message

                sanitized_err = _sanitize_error_message(str(exc))
                logger.warning("Deferred AI enrichment failed for item %s: %s", item.id, sanitized_err)
                item.ai_enrichment_attempts += 1
                item.ai_enrichment_last_error = sanitized_err[:500]
                item.save(update_fields=["ai_enrichment_attempts", "ai_enrichment_last_error", "updated_at"])
                deferred += 1

        return {"checked": len(pending), "upgraded": upgraded, "deferred": deferred}
    finally:
        cache.delete("lock:valuation:deferred_ai")


def reappraise_stale_items(
    stale_days: int | None = None,
    batch_size: int = 25,
) -> dict[str, int]:
    """Re-appraise stale active items while preserving USER-locked market values."""
    days = stale_days if stale_days is not None else int(getattr(settings, "VALUATION_STALE_DAYS", 7))
    cutoff = timezone.now() - timedelta(days=days)
    stale_qs = (
        CollectionItem.objects.select_related("workspace")
        .filter(Q(valued_at__isnull=True) | Q(valued_at__lt=cutoff))
        .exclude(status=CollectionItem.Status.SOLD)
        .order_by("valued_at", "created_at")[:batch_size]
    )
    items = list(stale_qs)
    reappraised = 0
    skipped_locked = 0
    failed = 0

    from apps.catalog.locks import is_field_locked, is_item_locked

    for item in items:
        if is_item_locked(item) or is_field_locked(item, "market_value_unit"):
            try:
                refresh_item_melt_from_latest_spot(item)
                skipped_locked += 1
            except Exception as exc:
                logger.warning("Melt refresh failed for locked item %s: %s", item.id, exc)
                failed += 1
            continue

        try:
            appraise_item(item, item.workspace)
            reappraised += 1
        except Exception as exc:
            logger.warning("Stale re-appraisal failed for item %s: %s", item.id, exc)
            item.valued_at = timezone.now()
            item.save(update_fields=["valued_at", "updated_at"])
            failed += 1

    return {
        "checked": len(items),
        "reappraised": reappraised,
        "skipped_locked": skipped_locked,
        "failed": failed,
    }


@shared_task(name="apps.valuation.tasks.reappraise_stale_items_task", **_VALUATION_TASK_KW)
def reappraise_stale_items_task(stale_days: int | None = None, batch_size: int = 25) -> dict[str, int]:
    if not cache.add("lock:valuation:reappraise_stale", True, timeout=300):
        return {"checked": 0, "reappraised": 0, "skipped_locked": 0, "failed": 0}
    try:
        return reappraise_stale_items(stale_days=stale_days, batch_size=batch_size)
    finally:
        cache.delete("lock:valuation:reappraise_stale")


@shared_task(name="apps.valuation.tasks.snapshot_vault_valuations_task", **_VALUATION_TASK_KW)
def snapshot_vault_valuations_task() -> dict[str, Any]:
    """Daily idempotent per-vault valuation snapshot (upserts one row per vault per UTC date)."""
    from .analytics import snapshot_all_vaults

    if not cache.add("lock:valuation:snapshot_vaults", True, timeout=600):
        return {"skipped": "locked"}
    try:
        return snapshot_all_vaults()
    finally:
        cache.delete("lock:valuation:snapshot_vaults")


@shared_task(
    name="apps.valuation.tasks.sync_daily_local_pricing_task",
    acks_late=True,
    reject_on_worker_lost=True,
    soft_time_limit=300,
    time_limit=360,
    autoretry_for=(httpx.TransportError, OperationalError),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=2,
)
def sync_daily_local_pricing_task(offline: bool = False) -> dict[str, Any]:
    """Daily automated sync of LocalPriceEntry from internet feeds and curated curves."""
    from .pricing_sync import run_daily_local_pricing_sync

    if not cache.add("lock:valuation:sync_daily_local_pricing", True, timeout=900):
        return {"skipped": "locked"}
    try:
        return run_daily_local_pricing_sync(offline=offline)
    finally:
        cache.delete("lock:valuation:sync_daily_local_pricing")
