"""Alert delivery channels: Web Push (VAPID), Email (Resend), and SSRF-safe Webhooks."""

from __future__ import annotations

import json
import logging
from decimal import Decimal
from typing import Any
from urllib.parse import parse_qs, urlparse

from django.conf import settings

from apps.accounts.email import send_email, send_price_alert_email
from config.safe_http import SSRFBlockedError, create_safe_httpx_client, validate_and_resolve_host

from .models import AlertDeliveryLog, AlertRule, DevicePushToken, PushSubscription

logger = logging.getLogger(__name__)

METRIC_LABELS = {
    "SPOT_XAU": "Gold spot",
    "SPOT_XAG": "Silver spot",
    "SPOT_XPT": "Platinum spot",
    "SPOT_XPD": "Palladium spot",
    "SPOT_XCU": "Copper spot",
    "GSR": "Gold/Silver ratio",
    "PORTFOLIO_VALUE": "Portfolio value",
}
OPERATOR_LABELS = {
    "GT": "is above",
    "LT": "is below",
    "CROSSES_ABOVE": "crossed above",
    "CROSSES_BELOW": "crossed below",
}


class WebhookTargetError(ValueError):
    """Raised when a webhook URL fails scheme or SSRF validation."""


def validate_webhook_url(raw_url: str) -> str:
    """Validate a webhook URL (HTTPS in production, DNS-resolved global IPs only)."""
    url = (raw_url or "").strip()
    parsed = urlparse(url)
    allowed_schemes = {"https", "http"} if getattr(settings, "DEBUG", False) else {"https"}
    if parsed.scheme not in allowed_schemes:
        raise WebhookTargetError("Webhook URL must use HTTPS.")
    if not parsed.hostname:
        raise WebhookTargetError("Webhook URL must include a hostname.")
    if parsed.username or parsed.password:
        raise WebhookTargetError("Webhook URL must not embed credentials.")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        validate_and_resolve_host(parsed.hostname, port)
    except SSRFBlockedError as exc:
        raise WebhookTargetError(f"Webhook target rejected: {exc}") from exc
    return url


def build_alert_message(rule: AlertRule, value: Decimal) -> dict[str, str]:
    label = METRIC_LABELS.get(rule.metric, rule.metric)
    verb = OPERATOR_LABELS.get(rule.operator, rule.operator)
    unit = "" if rule.metric == "GSR" else f" {rule.currency}"
    title = f"Stacker Stash alert: {label} {verb} {rule.threshold.normalize():f}{unit}"
    body = f"{label} is now {value.quantize(Decimal('0.01'))}{unit} (threshold {rule.operator} {rule.threshold.normalize():f})."
    return {"title": title, "body": body}


def _log(rule: AlertRule, channel: str, status: str, detail: str, value: Decimal) -> AlertDeliveryLog:
    return AlertDeliveryLog.objects.create(
        rule=rule, channel=channel, status=status, detail=detail[:500], observed_value=value
    )


def dispatch_push(rule: AlertRule, value: Decimal, message: dict[str, str]) -> AlertDeliveryLog:
    private_key = str(getattr(settings, "VAPID_PRIVATE_KEY", "") or "").strip()
    if not private_key:
        return _log(rule, "PUSH", "SKIPPED", "VAPID_PRIVATE_KEY not configured.", value)
    subs = list(PushSubscription.objects.filter(user_id=rule.user_id))
    if not subs:
        return _log(rule, "PUSH", "SKIPPED", "No push subscriptions registered.", value)

    from pywebpush import WebPushException, webpush

    payload = json.dumps(
        {"title": message["title"], "body": message["body"], "url": "/alerts", "rule_id": str(rule.id)}
    )
    claims = {"sub": str(getattr(settings, "VAPID_CLAIM_EMAIL", "") or "mailto:noreply@stackerstash.com")}
    sent = 0
    failures: list[str] = []
    for sub in subs:
        try:
            validate_and_resolve_host(urlparse(sub.endpoint).hostname or "", 443)
            webpush(
                subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
                data=payload,
                vapid_private_key=private_key,
                vapid_claims=dict(claims),
                timeout=10,
            )
            sent += 1
        except SSRFBlockedError as exc:
            failures.append(f"blocked endpoint: {exc}")
            sub.delete()
        except WebPushException as exc:
            status_code = getattr(getattr(exc, "response", None), "status_code", None)
            if status_code in (404, 410):
                sub.delete()
            failures.append(f"push error {status_code or ''}: {exc}"[:200])
        except Exception as exc:
            logger.warning("Web push dispatch failed: %s", exc)
            failures.append(str(exc)[:200])
    if sent:
        detail = f"Delivered to {sent} subscription(s)."
        if failures:
            detail += f" {len(failures)} failed."
        return _log(rule, "PUSH", "SENT", detail, value)
    return _log(rule, "PUSH", "FAILED", "; ".join(failures) or "No deliveries succeeded.", value)


def dispatch_email(rule: AlertRule, value: Decimal, message: dict[str, str]) -> AlertDeliveryLog:
    to = (getattr(rule.user, "email", "") or "").strip()
    if not to:
        return _log(rule, "EMAIL", "SKIPPED", "User has no email address.", value)
    label = METRIC_LABELS.get(rule.metric, rule.metric)
    verb = OPERATOR_LABELS.get(rule.operator, rule.operator)
    unit = "" if rule.metric == "GSR" else f" {rule.currency}"
    ok = send_price_alert_email(
        to=to,
        title=message["title"],
        body=message["body"],
        metric_label=label,
        operator_label=verb,
        observed_value=f"{value.quantize(Decimal('0.01'))}",
        threshold_value=f"{rule.threshold.normalize():f}",
        unit=unit,
        _sender=send_email,
    )
    if ok:
        return _log(rule, "EMAIL", "SENT", "Email accepted for delivery.", value)
    return _log(rule, "EMAIL", "FAILED", "Email provider rejected or is not configured.", value)


def _webhook_payload(rule: AlertRule, value: Decimal, message: dict[str, str], url: str) -> dict[str, Any]:
    fmt = rule.webhook_format
    if fmt == AlertRule.WebhookFormat.DISCORD:
        return {"content": f"**{message['title']}**\n{message['body']}"}
    if fmt == AlertRule.WebhookFormat.TELEGRAM:
        data: dict[str, Any] = {"text": f"{message['title']}\n{message['body']}"}
        chat_id = (parse_qs(urlparse(url).query).get("chat_id") or [""])[0]
        if chat_id:
            data["chat_id"] = chat_id
        return data
    return {
        "event": "alert.triggered",
        "rule_id": str(rule.id),
        "metric": rule.metric,
        "operator": rule.operator,
        "threshold": str(rule.threshold),
        "currency": rule.currency,
        "value": str(value),
        "title": message["title"],
        "message": message["body"],
    }


def dispatch_webhook(rule: AlertRule, value: Decimal, message: dict[str, str]) -> AlertDeliveryLog:
    try:
        url = validate_webhook_url(rule.webhook_url)
    except WebhookTargetError as exc:
        return _log(rule, "WEBHOOK", "FAILED", str(exc), value)
    payload = _webhook_payload(rule, value, message, url)
    try:
        # create_safe_httpx_client pins the TCP connection to a DNS-validated global IP.
        with create_safe_httpx_client(timeout=10.0, allowed_ports={80, 443}) as client:
            resp = client.post(url, json=payload)
        if resp.status_code >= 400:
            return _log(rule, "WEBHOOK", "FAILED", f"HTTP {resp.status_code}", value)
        return _log(rule, "WEBHOOK", "SENT", f"HTTP {resp.status_code}", value)
    except Exception as exc:
        logger.warning("Alert webhook dispatch failed for rule %s: %s", rule.id, exc)
        return _log(rule, "WEBHOOK", "FAILED", f"Delivery error: {exc}", value)


EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"


def send_expo_push_for_user(
    user_id,
    title: str,
    body: str,
    data: dict[str, Any] | None = None,
) -> int:
    """Fan out a native push notification to all enabled Expo push tokens for `user_id`."""
    import httpx

    tokens = list(DevicePushToken.objects.filter(user_id=user_id, enabled=True))
    if not tokens:
        return 0
    messages = [
        {
            "to": t.token,
            "sound": "default",
            "title": title,
            "body": body,
            "data": data or {},
        }
        for t in tokens
    ]
    try:
        resp = httpx.post(
            EXPO_PUSH_URL,
            json=messages,
            headers={"Accept": "application/json", "Content-Type": "application/json"},
            timeout=10.0,
        )
        if resp.status_code >= 400:
            logger.warning("Expo push HTTP %s for user %s", resp.status_code, user_id)
            return 0
        payload = resp.json()
        tickets = payload.get("data", []) if isinstance(payload, dict) else []
        sent = 0
        for tok, ticket in zip(tokens, tickets, strict=False):
            if isinstance(ticket, dict) and ticket.get("status") == "ok":
                sent += 1
            elif (
                isinstance(ticket, dict)
                and isinstance(ticket.get("details"), dict)
                and ticket["details"].get("error") == "DeviceNotRegistered"
            ):
                tok.delete()
        return sent if tickets else len(tokens)
    except Exception as exc:
        logger.warning("Expo push delivery failed for user %s: %s", user_id, exc)
        return 0


DISPATCHERS = {
    "PUSH": dispatch_push,
    "EMAIL": dispatch_email,
    "WEBHOOK": dispatch_webhook,
}
