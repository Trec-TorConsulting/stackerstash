from __future__ import annotations

import logging

from celery import shared_task

from apps.releases.services import sync_releases

logger = logging.getLogger(__name__)


@shared_task(
    name="apps.releases.tasks.sync_upcoming_releases_task",
    acks_late=True,
    reject_on_worker_lost=True,
    soft_time_limit=180,
    time_limit=240,
)
def sync_upcoming_releases_task(triggered_by: str = "schedule") -> dict[str, int | str]:
    """Nightly Celery task to sync upcoming and new coin/bullion/currency releases."""
    run = sync_releases(triggered_by=triggered_by)
    logger.info(
        "sync_upcoming_releases_task completed: total=%d ok=%d failed=%d created=%d updated=%d",
        run.sources_total,
        run.sources_succeeded,
        run.sources_failed,
        run.items_created,
        run.items_updated,
    )
    return {
        "run_id": str(run.id),
        "sources_total": run.sources_total,
        "sources_succeeded": run.sources_succeeded,
        "sources_failed": run.sources_failed,
        "items_created": run.items_created,
        "items_updated": run.items_updated,
    }
