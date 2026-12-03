from __future__ import annotations

import secrets
import uuid

from django.db import models

from apps.accounts.models import Workspace
from apps.catalog.models import Container


class EmergencyBeneficiary(models.Model):
    """Designated heir who can request dead-man's-switch vault access."""

    class WaitingPeriod(models.IntegerChoices):
        DAYS_7 = 7, "7 days"
        DAYS_14 = 14, "14 days"
        DAYS_30 = 30, "30 days"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace, on_delete=models.CASCADE, related_name="emergency_beneficiaries"
    )
    name = models.CharField(max_length=160)
    email = models.EmailField()
    waiting_period_days = models.PositiveSmallIntegerField(
        choices=WaitingPeriod.choices, default=WaitingPeriod.DAYS_14
    )
    is_active = models.BooleanField(default=True)
    invite_token = models.CharField(max_length=64, unique=True, default="", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "email"],
                name="uniq_emergency_beneficiary_email_per_ws",
            )
        ]

    def save(self, *args, **kwargs):
        if not self.invite_token:
            self.invite_token = secrets.token_urlsafe(24)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.name} <{self.email}>"


class EmergencyAccessRequest(models.Model):
    """Beneficiary-initiated access request with waiting period state machine."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        MIDPOINT_REMINDED = "MIDPOINT_REMINDED", "Midpoint reminded"
        GRANTED = "GRANTED", "Granted (VIEWER)"
        REJECTED = "REJECTED", "Rejected by owner"
        CANCELLED = "CANCELLED", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    beneficiary = models.ForeignKey(
        EmergencyBeneficiary, on_delete=models.CASCADE, related_name="access_requests"
    )
    workspace = models.ForeignKey(
        Workspace, on_delete=models.CASCADE, related_name="emergency_access_requests"
    )
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.PENDING)
    requested_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    midpoint_notified_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    owner_notified_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-requested_at"]

    def __str__(self) -> str:
        return f"{self.beneficiary_id} {self.status}"


class ContainerTag(models.Model):
    """Physical NFC / QR tag bound to a container for deep-link lookup."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace, on_delete=models.CASCADE, related_name="container_tags"
    )
    container = models.ForeignKey(
        Container, on_delete=models.CASCADE, related_name="tags"
    )
    label = models.CharField(max_length=120, blank=True, default="")
    nfc_payload = models.CharField(max_length=255, blank=True, default="")
    offline_snapshot = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def deep_link(self) -> str:
        return f"stackerstash://container/{self.id}"

    def __str__(self) -> str:
        return f"Tag {self.id} → {self.container_id}"


class VaultEncryptionConfig(models.Model):
    """Client-side E2EE config (server stores wrapped keys / ciphertext metadata only)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.OneToOneField(
        Workspace, on_delete=models.CASCADE, related_name="vault_encryption"
    )
    enabled = models.BooleanField(default=False)
    salt_b64 = models.CharField(max_length=128, blank=True, default="")
    wrapped_dek_b64 = models.TextField(blank=True, default="")
    decoy_wrapped_dek_b64 = models.TextField(blank=True, default="")
    webauthn_credential_ids = models.JSONField(default=list, blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"E2EE {'on' if self.enabled else 'off'} for {self.workspace_id}"
