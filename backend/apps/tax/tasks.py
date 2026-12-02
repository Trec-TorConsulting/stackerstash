from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from celery import shared_task
from django.db import OperationalError

from .services import capture_all_annual_snapshots

logger = logging.getLogger(__name__)


@shared_task(
    name="apps.tax.tasks.capture_annual_tax_snapshots_task",
    acks_late=True,
    reject_on_worker_lost=True,
    autoretry_for=(OperationalError,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=3,
)
def capture_annual_tax_snapshots_task(year: int | None = None) -> dict[str, Any]:
    """Celery Beat (Jan 1 00:00 UTC): archive every vault's holdings for the new tax year."""
    target_year = year or datetime.now(UTC).year
    result = capture_all_annual_snapshots(target_year)
    logger.info("capture_annual_tax_snapshots_task: %s", result)
    return result
