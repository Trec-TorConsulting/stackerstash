from __future__ import annotations

import logging
from typing import Any

import httpx
from celery import shared_task
from django.db import OperationalError

from .reference_sync import (
    run_daily_reference_sync,
    run_hourly_market_sync,
    run_weekly_static_sync,
)

logger = logging.getLogger(__name__)

_CELERY_TASK_KW: dict[str, Any] = {
    "acks_late": True,
    "reject_on_worker_lost": True,
    "soft_time_limit": 120,
    "time_limit": 150,
    "autoretry_for": (httpx.TransportError, OperationalError),
    "retry_backoff": True,
    "retry_jitter": True,
    "max_retries": 3,
}


@shared_task(name="apps.catalog.tasks.sync_weekly_static_catalog_task", **_CELERY_TASK_KW)
def sync_weekly_static_catalog_task(offline: bool = False) -> dict[str, Any]:
    """Celery task: weekly refresh of static catalog specifications and open TCG checklists."""
    logger.info("Starting sync_weekly_static_catalog_task (offline=%s)", offline)
    res = run_weekly_static_sync(offline=offline)
    try:
        from apps.catalog.collection_completeness import seed_core_collection_packs

        seeded = seed_core_collection_packs()
        res = {**(res or {}), "collection_packs_seeded": seeded}
    except Exception as exc:
        logger.debug("Collection pack seed skipped: %s", exc)
    logger.info("Completed sync_weekly_static_catalog_task: %s", res)
    return res


@shared_task(name="apps.catalog.tasks.sync_daily_reference_baselines_task", **_CELERY_TASK_KW)
def sync_daily_reference_baselines_task(offline: bool = False) -> dict[str, Any]:
    """Celery task: daily refresh of fiat FX rates, EOD spot curves, and population rollups."""
    logger.info("Starting sync_daily_reference_baselines_task (offline=%s)", offline)
    res = run_daily_reference_sync(offline=offline)
    logger.info("Completed sync_daily_reference_baselines_task: %s", res)
    return res


@shared_task(name="apps.catalog.tasks.sync_hourly_market_baselines_task", **_CELERY_TASK_KW)
def sync_hourly_market_baselines_task() -> dict[str, Any]:
    """Celery task: hourly benchmark rollup and hot Redis lookup cache warming."""
    logger.info("Starting sync_hourly_market_baselines_task")
    res = run_hourly_market_sync()
    logger.info("Completed sync_hourly_market_baselines_task: %s", res)
    return res


@shared_task(name="apps.catalog.tasks.nightly_vault_uplift_task", **_CELERY_TASK_KW)
def nightly_vault_uplift_task() -> dict[str, Any]:
    """Closed-market weekly rotator: non-AI uplift for ~1/7 of vaults."""
    from apps.catalog.vault_uplift import run_nightly_uplift_batch

    logger.info("Starting nightly_vault_uplift_task")
    res = run_nightly_uplift_batch()
    logger.info("Completed nightly_vault_uplift_task: %s", res)
    return res


@shared_task(name="apps.catalog.tasks.check_kb_updates_and_propagate_task", **_CELERY_TASK_KW)
def check_kb_updates_and_propagate_task() -> dict[str, Any]:
    """Hourly non-AI KB/static/pricing delta detection and deterministic vault propagation."""
    from django.core.cache import cache

    from apps.catalog.vault_uplift import run_hourly_kb_delta_check

    if not cache.add("lock:catalog:hourly_kb_propagate", True, timeout=600):
        return {"skipped": "locked"}
    try:
        return run_hourly_kb_delta_check()
    finally:
        cache.delete("lock:catalog:hourly_kb_propagate")


@shared_task(
    name="apps.catalog.tasks.daily_vault_review_and_cleanup_task",
    acks_late=True,
    reject_on_worker_lost=True,
    soft_time_limit=600,
    time_limit=720,
    autoretry_for=(httpx.TransportError, OperationalError),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=2,
)
def daily_vault_review_and_cleanup_task() -> dict[str, Any]:
    """Daily post-04:15 UTC deterministic vault review, CV image cleanup, and backup pruning."""
    from django.core.cache import cache

    from apps.catalog.vault_uplift import run_daily_vault_review_and_cleanup

    if not cache.add("lock:catalog:daily_vault_review", True, timeout=1800):
        return {"skipped": "locked"}
    try:
        return run_daily_vault_review_and_cleanup()
    finally:
        cache.delete("lock:catalog:daily_vault_review")


@shared_task(name="apps.catalog.tasks.hourly_spot_melt_if_open_task", **_CELERY_TASK_KW)
def hourly_spot_melt_if_open_task() -> dict[str, Any]:
    """Hourly spot + melt refresh while metals market is open."""
    from apps.catalog.vault_uplift import run_hourly_spot_melt_if_open

    logger.info("Starting hourly_spot_melt_if_open_task")
    res = run_hourly_spot_melt_if_open()
    logger.info("Completed hourly_spot_melt_if_open_task: %s", res)
    return res


@shared_task(name="apps.catalog.tasks.sync_cert_populations_task", **_CELERY_TASK_KW)
def sync_cert_populations_task(limit: int = 25, dry_run: bool = False) -> dict[str, Any]:
    """Daily rate-limited multi-service slab cert-population sync (PCGS/NGC/CACG/ANACS)."""
    from django.core.cache import cache

    from apps.catalog.management.commands.sync_cert_populations import sync_slab_cert_populations

    if not cache.add("lock:catalog:sync_cert_populations", True, timeout=900):
        return {"skipped": "locked"}
    try:
        return sync_slab_cert_populations(limit=limit, dry_run=dry_run)
    finally:
        cache.delete("lock:catalog:sync_cert_populations")


@shared_task(name="apps.catalog.tasks.appraise_csv_batch_task", **_CELERY_TASK_KW)
def appraise_csv_batch_task(item_ids: list[str], workspace_id: str) -> int:
    """Celery task: appraise items created during CSV import without spawning daemon threads."""
    from apps.accounts.models import Workspace
    from apps.catalog.models import CollectionItem
    from apps.valuation.services import start_appraisal_job

    ws = Workspace.objects.filter(id=workspace_id).first()
    if ws is None:
        return 0
    processed = 0
    for iid in item_ids:
        try:
            it = CollectionItem.objects.prefetch_related("photos").get(id=iid, workspace=ws)
            start_appraisal_job(it, ws)
            processed += 1
        except Exception as exc:
            logger.debug("CSV batch appraisal failed for item %s: %s", iid, exc)
    return processed
