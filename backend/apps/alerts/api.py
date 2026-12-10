from datetime import datetime
from decimal import Decimal
from urllib.parse import urlparse
from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404
from ninja import Router, Schema, Status
from ninja.errors import HttpError

from apps.accounts.auth import WorkspaceAuth
from apps.accounts.models import User
from apps.valuation.valuation_math import SUPPORTED_CURRENCIES
from config.safe_http import SSRFBlockedError, validate_and_resolve_host

from .dispatchers import WebhookTargetError, validate_webhook_url
from .entitlements import assert_can_activate_rule
from .models import AlertDeliveryLog, AlertRule, DevicePushToken, PushSubscription

alerts_router = Router(tags=["Alerts"], auth=WorkspaceAuth())

MAX_COOLDOWN_MINUTES = 60 * 24 * 30


class AlertRuleIn(Schema):
    name: str = ""
    metric: str
    operator: str
    threshold: Decimal
    currency: str = "USD"
    channels: list[str] = ["PUSH", "EMAIL"]
    webhook_url: str = ""
    webhook_format: str = AlertRule.WebhookFormat.GENERIC
    cooldown_minutes: int = 360
    is_active: bool = True


class AlertRulePatch(Schema):
    name: str | None = None
    metric: str | None = None
    operator: str | None = None
    threshold: Decimal | None = None
    currency: str | None = None
    channels: list[str] | None = None
    webhook_url: str | None = None
    webhook_format: str | None = None
    cooldown_minutes: int | None = None
    is_active: bool | None = None


class AlertRuleOut(Schema):
    id: UUID
    workspace_id: UUID
    name: str
    metric: str
    operator: str
    threshold: Decimal
    currency: str
    channels: list[str]
    webhook_url: str
    webhook_format: str
    cooldown_minutes: int
    is_active: bool
    last_triggered_at: datetime | None
    created_at: datetime


class AlertDeliveryOut(Schema):
    id: UUID
    channel: str
    status: str
    detail: str
    observed_value: Decimal | None
    created_at: datetime


class PushSubscribeIn(Schema):
    endpoint: str
    p256dh: str
    auth: str
    user_agent: str = ""


class PushUnsubscribeIn(Schema):
    endpoint: str


class PushSubscriptionOut(Schema):
    id: UUID
    endpoint: str
    created_at: datetime


def _rule_out(rule: AlertRule) -> AlertRuleOut:
    return AlertRuleOut(
        id=rule.id,
        workspace_id=rule.workspace_id,
        name=rule.name,
        metric=rule.metric,
        operator=rule.operator,
        threshold=rule.threshold,
        currency=rule.currency,
        channels=list(rule.channels or []),
        webhook_url=rule.webhook_url,
        webhook_format=rule.webhook_format,
        cooldown_minutes=rule.cooldown_minutes,
        is_active=rule.is_active,
        last_triggered_at=rule.last_triggered_at,
        created_at=rule.created_at,
    )


def _validate_fields(data: dict) -> None:
    if "metric" in data and data["metric"] not in AlertRule.Metric.values:
        raise HttpError(400, f"Invalid metric: {data['metric']}")
    if "operator" in data and data["operator"] not in AlertRule.Operator.values:
        raise HttpError(400, f"Invalid operator: {data['operator']}")
    if "webhook_format" in data and data["webhook_format"] not in AlertRule.WebhookFormat.values:
        raise HttpError(400, f"Invalid webhook_format: {data['webhook_format']}")
    if "currency" in data:
        data["currency"] = (data["currency"] or "USD").strip().upper()
        if data["currency"] not in SUPPORTED_CURRENCIES:
            raise HttpError(400, f"Unsupported currency: {data['currency']}")
    if "threshold" in data and (data["threshold"] is None or data["threshold"] < 0):
        raise HttpError(400, "threshold must be >= 0")
    if "cooldown_minutes" in data and not (0 <= (data["cooldown_minutes"] or 0) <= MAX_COOLDOWN_MINUTES):
        raise HttpError(400, "cooldown_minutes out of range")
    if "channels" in data:
        channels = data["channels"] or []
        if not channels:
            raise HttpError(400, "At least one delivery channel is required.")
        bad = [c for c in channels if c not in AlertRule.Channel.values]
        if bad:
            raise HttpError(400, f"Invalid channel: {bad[0]}")
        data["channels"] = list(dict.fromkeys(channels))


def _validate_webhook(channels: list[str], webhook_url: str) -> str:
    if AlertRule.Channel.WEBHOOK not in channels:
        return ""
    if not (webhook_url or "").strip():
        raise HttpError(400, "webhook_url is required when the WEBHOOK channel is enabled.")
    try:
        return validate_webhook_url(webhook_url)
    except WebhookTargetError as exc:
        raise HttpError(400, str(exc)) from exc


@alerts_router.get("/rules", response=list[AlertRuleOut])
def list_alert_rules(request):
    rules = AlertRule.objects.filter(workspace=request.workspace, user=request.user)
    return [_rule_out(r) for r in rules]


@alerts_router.post("/rules", response={201: AlertRuleOut})
@transaction.atomic
def create_alert_rule(request, payload: AlertRuleIn):
    data = payload.dict()
    _validate_fields(data)
    data["webhook_url"] = _validate_webhook(data["channels"], data["webhook_url"])
    locked = User.objects.select_for_update().get(pk=request.user.pk)
    if data["is_active"]:
        assert_can_activate_rule(locked, channels=data["channels"])
    rule = AlertRule.objects.create(
        workspace=request.workspace,
        user=request.user,
        name=data["name"].strip()[:120],
        metric=data["metric"],
        operator=data["operator"],
        threshold=data["threshold"],
        currency=data["currency"],
        channels=data["channels"],
        webhook_url=data["webhook_url"],
        webhook_format=data["webhook_format"],
        cooldown_minutes=data["cooldown_minutes"],
        is_active=data["is_active"],
    )
    return Status(201, _rule_out(rule))


def _get_own_rule(request, rule_id: UUID) -> AlertRule:
    return get_object_or_404(
        AlertRule, id=rule_id, workspace=request.workspace, user=request.user
    )


@alerts_router.patch("/rules/{rule_id}", response=AlertRuleOut)
@transaction.atomic
def update_alert_rule(request, rule_id: UUID, payload: AlertRulePatch):
    rule = _get_own_rule(request, rule_id)
    data = payload.dict(exclude_unset=True)
    _validate_fields(data)
    channels = data.get("channels", list(rule.channels or []))
    webhook_url = data.get("webhook_url", rule.webhook_url)
    if "channels" in data or "webhook_url" in data:
        data["webhook_url"] = _validate_webhook(channels, webhook_url)
    will_be_active = data.get("is_active", rule.is_active)
    if will_be_active and (
        not rule.is_active or "channels" in data
    ):
        locked = User.objects.select_for_update().get(pk=request.user.pk)
        assert_can_activate_rule(locked, channels=channels, exclude_rule_id=rule.id)
    for field, value in data.items():
        if field == "name":
            value = (value or "").strip()[:120]
        setattr(rule, field, value)
    if any(k in data for k in ("metric", "operator", "threshold", "currency")):
        rule.last_value = None
    rule.save()
    return _rule_out(rule)


@alerts_router.delete("/rules/{rule_id}", response={204: None})
def delete_alert_rule(request, rule_id: UUID):
    _get_own_rule(request, rule_id).delete()
    return Status(204, None)


@alerts_router.get("/rules/{rule_id}/deliveries", response=list[AlertDeliveryOut])
def list_rule_deliveries(request, rule_id: UUID):
    rule = _get_own_rule(request, rule_id)
    return [
        AlertDeliveryOut(
            id=d.id,
            channel=d.channel,
            status=d.status,
            detail=d.detail,
            observed_value=d.observed_value,
            created_at=d.created_at,
        )
        for d in AlertDeliveryLog.objects.filter(rule=rule)[:25]
    ]


@alerts_router.get("/push-public-key")
def get_push_public_key(request):
    key = str(getattr(settings, "VAPID_PUBLIC_KEY", "") or "").strip()
    return {"public_key": key, "enabled": bool(key and getattr(settings, "VAPID_PRIVATE_KEY", ""))}


def _validate_push_endpoint(endpoint: str) -> str:
    cleaned = (endpoint or "").strip()
    parsed = urlparse(cleaned)
    if parsed.scheme != "https" or not parsed.hostname or len(cleaned) > 1000:
        raise HttpError(400, "Push endpoint must be an HTTPS URL.")
    try:
        validate_and_resolve_host(parsed.hostname, parsed.port or 443)
    except SSRFBlockedError as exc:
        raise HttpError(400, f"Push endpoint rejected: {exc}") from exc
    return cleaned


@alerts_router.post("/push-subscribe", response={201: PushSubscriptionOut})
def push_subscribe(request, payload: PushSubscribeIn):
    endpoint = _validate_push_endpoint(payload.endpoint)
    if not payload.p256dh.strip() or not payload.auth.strip():
        raise HttpError(400, "p256dh and auth keys are required.")
    sub, _ = PushSubscription.objects.update_or_create(
        endpoint=endpoint,
        defaults={
            "user": request.user,
            "p256dh": payload.p256dh.strip()[:255],
            "auth": payload.auth.strip()[:255],
            "user_agent": payload.user_agent[:255],
        },
    )
    return Status(201, PushSubscriptionOut(id=sub.id, endpoint=sub.endpoint, created_at=sub.created_at))


@alerts_router.delete("/push-subscribe", response={204: None})
def push_unsubscribe(request, payload: PushUnsubscribeIn):
    PushSubscription.objects.filter(user=request.user, endpoint=payload.endpoint.strip()).delete()
    return Status(204, None)


class DevicePushTokenIn(Schema):
    token: str
    platform: str = "ios"
    enabled: bool = True


class DevicePushTokenDeleteIn(Schema):
    token: str


@alerts_router.post("/push-devices", response={201: dict})
def register_push_device(request, payload: DevicePushTokenIn):
    tok = (payload.token or "").strip()
    if not tok or len(tok) > 255:
        raise HttpError(400, "A valid push token is required.")
    plat = (payload.platform or "ios").strip().lower()
    if plat not in {DevicePushToken.Platform.IOS, DevicePushToken.Platform.ANDROID}:
        plat = DevicePushToken.Platform.IOS
    obj, _ = DevicePushToken.objects.update_or_create(
        token=tok,
        defaults={"user": request.user, "platform": plat, "enabled": payload.enabled},
    )
    return Status(201, {"id": str(obj.id), "detail": "Device push token registered."})


@alerts_router.delete("/push-devices")
def unregister_push_device(request, payload: DevicePushTokenDeleteIn):
    DevicePushToken.objects.filter(user=request.user, token=payload.token.strip()).delete()
    return {"detail": "Device push token removed."}

