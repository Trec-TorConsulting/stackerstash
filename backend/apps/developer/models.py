from __future__ import annotations

import hashlib
import json
import secrets
import uuid
from typing import Any

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.accounts.crypto import decrypt_secret, encrypt_secret
from apps.accounts.models import Workspace

API_KEY_PREFIX = "ss_live_"
READ_SCOPES = frozenset({"items:read", "valuations:read"})
WRITE_SCOPES = frozenset({"items:write", "pos:write"})
ALL_SCOPES = READ_SCOPES | WRITE_SCOPES

WEBHOOK_EVENTS = (
    "item.created",
    "item.updated",
    "item.sold",
    "appraisal.completed",
    "spot.alert",
)


def hash_api_key_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def generate_api_key_material() -> tuple[str, str, str]:
    """Return (full_key, key_prefix, key_hash). Full key is shown once at creation."""
    prefix = secrets.token_hex(4)  # 8 hex chars
    secret = secrets.token_urlsafe(32)
    full = f"{API_KEY_PREFIX}{prefix}_{secret}"
    return full, prefix, hash_api_key_secret(secret)


class ApiKey(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="api_keys")
    name = models.CharField(max_length=80)
    key_prefix = models.CharField(max_length=16, db_index=True)
    key_hash = models.CharField(max_length=64, unique=True)
    scopes = models.JSONField(default=list)
    rate_limit_rpm = models.PositiveIntegerField(default=60)
    last_used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["workspace", "key_prefix"])]

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None

    def has_scope(self, scope: str) -> bool:
        return scope in (self.scopes or [])

    def touch_used(self) -> None:
        ApiKey.objects.filter(pk=self.pk).update(last_used_at=timezone.now())


class WebhookEndpoint(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="webhook_endpoints")
    url = models.URLField(max_length=500)
    events = models.JSONField(default=list)
    encrypted_secret = models.TextField()
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def get_secret(self) -> str:
        return decrypt_secret(self.encrypted_secret)

    def set_secret(self, secret: str) -> None:
        self.encrypted_secret = encrypt_secret(secret)


class WebhookDeliveryLog(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        SUCCEEDED = "SUCCEEDED", "Succeeded"
        FAILED = "FAILED", "Failed"
        RETRYING = "RETRYING", "Retrying"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    endpoint = models.ForeignKey(WebhookEndpoint, on_delete=models.CASCADE, related_name="deliveries")
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="webhook_deliveries")
    event = models.CharField(max_length=40)
    delivery_id = models.CharField(max_length=40, unique=True, default=uuid.uuid4)
    payload = models.JSONField(default=dict)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    status_code = models.PositiveIntegerField(null=True, blank=True)
    response_body = models.CharField(max_length=500, blank=True, default="")
    attempt_count = models.PositiveIntegerField(default=0)
    next_retry_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=300, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["workspace", "-created_at"])]


class AccountingConnection(models.Model):
    class Provider(models.TextChoices):
        QBO = "QBO", "QuickBooks Online"
        XERO = "XERO", "Xero"

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        NEEDS_REAUTH = "NEEDS_REAUTH", "Needs re-authorization"
        REVOKED = "REVOKED", "Revoked"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="accounting_connections")
    provider = models.CharField(max_length=8, choices=Provider.choices)
    encrypted_tokens = models.TextField(blank=True, default="")
    realm_id = models.CharField(max_length=64, blank=True, default="")
    account_mapping = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=14, choices=Status.choices, default=Status.ACTIVE)
    last_synced_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=300, blank=True, default="")
    connected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["provider"]
        constraints = [
            models.UniqueConstraint(fields=["workspace", "provider"], name="uniq_ws_accounting_provider")
        ]

    def get_tokens(self) -> dict[str, Any]:
        if not self.encrypted_tokens:
            return {}
        try:
            data = json.loads(decrypt_secret(self.encrypted_tokens))
        except Exception:  # noqa: BLE001
            return {}
        return data if isinstance(data, dict) else {}

    def set_tokens(self, tokens: dict[str, Any]) -> None:
        self.encrypted_tokens = encrypt_secret(json.dumps(tokens))


class AccountingSyncEntry(models.Model):
    """Idempotency ledger for QBO/Xero journal posts."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="accounting_sync_entries")
    connection = models.ForeignKey(AccountingConnection, on_delete=models.CASCADE, related_name="entries")
    external_tx_id = models.CharField(max_length=120)
    sync_hash = models.CharField(max_length=64)
    payload = models.JSONField(default=dict)
    provider_ref = models.CharField(max_length=120, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["connection", "external_tx_id"], name="uniq_accounting_external_tx"
            )
        ]


class AccountingSyncJob(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        COMPLETED = "COMPLETED", "Completed"
        FAILED = "FAILED", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="accounting_sync_jobs")
    connection = models.ForeignKey(AccountingConnection, on_delete=models.CASCADE, related_name="jobs")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    entries_synced = models.PositiveIntegerField(default=0)
    result = models.JSONField(default=dict, blank=True)
    error = models.CharField(max_length=300, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)


class CdnExchangeCredential(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="cdn_credentials")
    encrypted_credentials = models.TextField()
    last_sync_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=300, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["workspace"], name="uniq_ws_cdn_credential")
        ]

    def get_credentials(self) -> dict[str, Any]:
        try:
            data = json.loads(decrypt_secret(self.encrypted_credentials))
        except Exception:  # noqa: BLE001
            return {}
        return data if isinstance(data, dict) else {}

    def set_credentials(self, creds: dict[str, Any]) -> None:
        self.encrypted_credentials = encrypt_secret(json.dumps(creds))
