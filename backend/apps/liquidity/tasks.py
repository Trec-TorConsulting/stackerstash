from __future__ import annotations

from celery import shared_task

from .services import evaluate_deal_alerts


@shared_task(name="apps.liquidity.tasks.evaluate_deal_alerts_task")
def evaluate_deal_alerts_task() -> int:
    return len(evaluate_deal_alerts())
