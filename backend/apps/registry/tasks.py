from __future__ import annotations

import logging
from typing import Any

import httpx
from celery import shared_task
from django.core.cache import cache
from django.db import OperationalError

logger = logging.getLogger(__name__)

_REGISTRY_TASK_KW: dict[str, Any] = {
    "acks_late": True,
    "reject_on_worker_lost": True,
    "soft_time_limit": 300,
    "time_limit": 330,
    "autoretry_for": (httpx.TransportError, OperationalError),
    "retry_backoff": True,
    "retry_jitter": True,
    "max_retries": 3,
}


@shared_task(name="apps.registry.tasks.check_want_list_targets_task", **_REGISTRY_TASK_KW)
def check_want_list_targets_task() -> dict[str, Any]:
    """Celery task (every 6h): alert when eBay Browse listings meet Want-List target prices."""
    from .wantlist import check_want_list_targets

    if not cache.add("lock:registry:check_want_list_targets", True, timeout=600):
        return {"skipped": "locked"}
    try:
        res = check_want_list_targets()
        logger.info("check_want_list_targets_task finished: %s", res)
        return dict(res)
    finally:
        cache.delete("lock:registry:check_want_list_targets")
