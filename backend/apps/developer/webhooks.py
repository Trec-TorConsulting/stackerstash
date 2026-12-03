"""HMAC-signed webhook dispatch with SSRF-safe HTTP and exponential-backoff retries."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import uuid
from datetime import timedelta
from typing import Any
from urllib.parse import urlparse

from django.utils import timezone

from config.safe_http import SSRFBlockedError, create_safe_httpx_client, validate_and_resolve_host

from .models import WEBHOOK_EVENTS, WebhookDeliveryLog, WebhookEndpoint

RETRY_DELAYS_SECONDS = (60, 300, 900, 3600, 14400)  # 1m, 5m, 15m, 1h, 4h
MAX_ATTEMPTS = len(RETRY_DELAYS_SECONDS) + 1


def validate_webhook_url(url: str) -> str:
    parsed = urlparse((url or "").strip())
    if parsed.scheme != "https":
        raise ValueError("Webhook URL must use HTTPS.")
    if not parsed.hostname:
        raise ValueError("Webhook URL is missing a hostname.")
    port = parsed.port or 443
    validate_and_resolve_host(parsed.hostname, port, allowed_ports={443})
    return parsed.geturl()


def sign_payload(secret: str, raw_body: bytes, *, timestamp: int | None = None) -> tuple[str, int]:
    ts = int(timestamp if timestamp is not None else time.time())
    digest = hmac.new(
        secret.encode("utf-8"),
        f"{ts}.".encode("utf-8") + raw_body,
        hashlib.sha256,
    ).hexdigest()
    return f"t={ts},v1={digest}", ts


def verify_signature(secret: str, raw_body: bytes, header: str, *, max_age_seconds: int = 300) -> bool:
    parts = dict(p.split("=", 1) for p in header.split(",") if "=" in p)
    try:
        ts = int(parts.get("t", ""))
    except ValueError:
        return False
    if abs(int(time.time()) - ts) > max_age_seconds:
        return False
    expected, _ = sign_payload(secret, raw_body, timestamp=ts)
    return hmac.compare_digest(expected, f"t={ts},v1={parts.get('v1', '')}")


def enqueue_event(workspace_id, event: str, payload: dict[str, Any]) -> list[WebhookDeliveryLog]:
    if event not in WEBHOOK_EVENTS:
        raise ValueError(f"Unsupported webhook event '{event}'.")
    endpoints = WebhookEndpoint.objects.filter(
        workspace_id=workspace_id, is_active=True
    )
    logs: list[WebhookDeliveryLog] = []
    for ep in endpoints:
        if event not in (ep.events or []):
            continue
        log = WebhookDeliveryLog.objects.create(
            endpoint=ep,
            workspace_id=workspace_id,
            event=event,
            delivery_id=str(uuid.uuid4()),
            payload=payload,
            status=WebhookDeliveryLog.Status.PENDING,
        )
        logs.append(log)
        from .tasks import deliver_webhook_task

        deliver_webhook_task.delay(str(log.id))
    return logs


def deliver_once(log: WebhookDeliveryLog) -> WebhookDeliveryLog:
    endpoint = log.endpoint
    body = json.dumps(
        {
            "id": log.delivery_id,
            "event": log.event,
            "created_at": timezone.now().isoformat(),
            "data": log.payload,
        },
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    signature, _ = sign_payload(endpoint.get_secret(), body)
    log.attempt_count += 1
    try:
        validate_webhook_url(endpoint.url)
        with create_safe_httpx_client(timeout=15.0, allowed_ports={443}) as client:
            resp = client.post(
                endpoint.url,
                content=body,
                headers={
                    "Content-Type": "application/json",
                    "X-Stackers-Signature": signature,
                    "X-Stackers-Delivery": log.delivery_id,
                    "X-Stackers-Event": log.event,
                },
            )
        log.status_code = resp.status_code
        log.response_body = (resp.text or "")[:500]
        if 200 <= resp.status_code < 300:
            log.status = WebhookDeliveryLog.Status.SUCCEEDED
            log.next_retry_at = None
            log.last_error = ""
        else:
            _schedule_retry(log, f"HTTP {resp.status_code}")
    except (SSRFBlockedError, ValueError, OSError) as exc:
        log.status_code = None
        log.response_body = ""
        _schedule_retry(log, str(exc)[:300])
    log.save()
    return log


def _schedule_retry(log: WebhookDeliveryLog, error: str) -> None:
    log.last_error = error
    attempt_idx = max(0, log.attempt_count - 1)
    if attempt_idx >= len(RETRY_DELAYS_SECONDS):
        log.status = WebhookDeliveryLog.Status.FAILED
        log.next_retry_at = None
        return
    delay = RETRY_DELAYS_SECONDS[attempt_idx]
    log.status = WebhookDeliveryLog.Status.RETRYING
    log.next_retry_at = timezone.now() + timedelta(seconds=delay)
