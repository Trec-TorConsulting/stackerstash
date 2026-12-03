from __future__ import annotations

import logging
from typing import Any

import httpx
from celery import shared_task
from django.db import OperationalError

from .service import sync_spot_pegged_prices

logger = logging.getLogger(__name__)


@shared_task(
    name="apps.syndication.tasks.sync_spot_pegged_prices_task",
    acks_late=True,
    reject_on_worker_lost=True,
    soft_time_limit=240,
    time_limit=280,
    autoretry_for=(OperationalError, httpx.TransportError),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=3,
)
def sync_spot_pegged_prices_task() -> dict[str, Any]:
    """Celery Beat (every 5 min): reprice spot-pegged Shopify variants beyond their delta threshold."""
    result = sync_spot_pegged_prices()
    logger.info("sync_spot_pegged_prices_task: %s", result)
    return result
