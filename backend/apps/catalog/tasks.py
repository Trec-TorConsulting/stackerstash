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
