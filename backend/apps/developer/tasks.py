from __future__ import annotations

from celery import shared_task
from django.utils import timezone

from .models import WebhookDeliveryLog
from .webhooks import deliver_once


@shared_task(name="apps.developer.tasks.deliver_webhook_task")
def deliver_webhook_task(delivery_log_id: str) -> str:
    log = WebhookDeliveryLog.objects.select_related("endpoint").filter(id=delivery_log_id).first()
    if log is None:
        return "missing"
    deliver_once(log)
    return log.status


@shared_task(name="apps.developer.tasks.retry_pending_webhooks_task")
def retry_pending_webhooks_task() -> int:
    now = timezone.now()
    qs = WebhookDeliveryLog.objects.filter(
        status=WebhookDeliveryLog.Status.RETRYING,
        next_retry_at__lte=now,
    ).select_related("endpoint")[:100]
    count = 0
    for log in qs:
        deliver_once(log)
        count += 1
    return count
