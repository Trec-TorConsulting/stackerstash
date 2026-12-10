from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models

from apps.accounts.models import Workspace


class AlertRule(models.Model):
    """User-defined spot / GSR / portfolio threshold alert evaluated after each spot refresh."""

    class Metric(models.TextChoices):
        SPOT_XAU = "SPOT_XAU", "Gold spot"
        SPOT_XAG = "SPOT_XAG", "Silver spot"
        SPOT_XPT = "SPOT_XPT", "Platinum spot"
        SPOT_XPD = "SPOT_XPD", "Palladium spot"
        SPOT_XCU = "SPOT_XCU", "Copper spot"
        GSR = "GSR", "Gold/Silver ratio"
        PORTFOLIO_VALUE = "PORTFOLIO_VALUE", "Portfolio value"

    class Operator(models.TextChoices):
        GT = "GT", "Greater than"
        LT = "LT", "Less than"
        CROSSES_ABOVE = "CROSSES_ABOVE", "Crosses above"
        CROSSES_BELOW = "CROSSES_BELOW", "Crosses below"

    class Channel(models.TextChoices):
        PUSH = "PUSH", "Web Push"
        EMAIL = "EMAIL", "Email"
        WEBHOOK = "WEBHOOK", "Webhook"

    class WebhookFormat(models.TextChoices):
        GENERIC = "GENERIC", "Generic JSON"
        DISCORD = "DISCORD", "Discord"
        TELEGRAM = "TELEGRAM", "Telegram"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="alert_rules")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="alert_rules")
    name = models.CharField(max_length=120, blank=True, default="")
    metric = models.CharField(max_length=24, choices=Metric.choices)
    operator = models.CharField(max_length=16, choices=Operator.choices)
    threshold = models.DecimalField(max_digits=18, decimal_places=4)
    currency = models.CharField(max_length=3, default="USD")
    channels = models.JSONField(default=list)
    webhook_url = models.CharField(max_length=500, blank=True, default="")
    webhook_format = models.CharField(
        max_length=12, choices=WebhookFormat.choices, default=WebhookFormat.GENERIC
    )
    cooldown_minutes = models.PositiveIntegerField(default=360)
    is_active = models.BooleanField(default=True, db_index=True)
    last_triggered_at = models.DateTimeField(null=True, blank=True)
    last_value = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["is_active", "metric"])]

    def __str__(self) -> str:
        return f"{self.metric} {self.operator} {self.threshold} ({self.currency})"


class PushSubscription(models.Model):
    """Browser Web Push subscription (VAPID) owned by a user."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="push_subscriptions"
    )
    endpoint = models.CharField(max_length=1000, unique=True)
    p256dh = models.CharField(max_length=255)
    auth = models.CharField(max_length=255)
    user_agent = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"PushSubscription({self.user_id})"


class DevicePushToken(models.Model):
    """Native Expo push notification token owned by a signed-in user."""

    class Platform(models.TextChoices):
        IOS = "ios", "iOS"
        ANDROID = "android", "Android"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="device_push_tokens"
    )
    token = models.CharField(max_length=255, unique=True)
    platform = models.CharField(max_length=16, choices=Platform.choices, default=Platform.IOS)
    enabled = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"DevicePushToken({self.platform}, {self.user_id})"


class AlertDeliveryLog(models.Model):
    """Audit record of each alert delivery attempt."""

    class Status(models.TextChoices):
        SENT = "SENT", "Sent"
        FAILED = "FAILED", "Failed"
        SKIPPED = "SKIPPED", "Skipped"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    rule = models.ForeignKey(AlertRule, on_delete=models.CASCADE, related_name="deliveries")
    channel = models.CharField(max_length=12, choices=AlertRule.Channel.choices)
    status = models.CharField(max_length=8, choices=Status.choices)
    detail = models.CharField(max_length=500, blank=True, default="")
    observed_value = models.DecimalField(max_digits=18, decimal_places=4, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
