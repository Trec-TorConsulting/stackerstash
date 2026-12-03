from __future__ import annotations

import json
import uuid
from typing import Any

from django.conf import settings
from django.db import models

from apps.accounts.crypto import decrypt_secret, encrypt_secret
from apps.accounts.models import Workspace
from apps.catalog.models import CollectionItem


class ChannelConnection(models.Model):
    """OAuth connection (eBay Seller API / Shopify Admin API) for a vault; tokens are Fernet-encrypted."""

    class Channel(models.TextChoices):
        EBAY = "EBAY", "eBay Seller"
        SHOPIFY = "SHOPIFY", "Shopify"

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        NEEDS_REAUTH = "NEEDS_REAUTH", "Needs re-authorization"
        REVOKED = "REVOKED", "Revoked"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="channel_connections")
    channel = models.CharField(max_length=12, choices=Channel.choices)
    encrypted_tokens = models.TextField(blank=True, default="")
    shop_domain = models.CharField(max_length=255, blank=True, default="")
    status = models.CharField(max_length=14, choices=Status.choices, default=Status.ACTIVE)
    # Non-secret channel settings (eBay business policy ids / merchant location key, etc.).
    config = models.JSONField(default=dict, blank=True)
    access_expires_at = models.DateTimeField(null=True, blank=True)
    connected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    last_error = models.CharField(max_length=300, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["channel", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "channel", "shop_domain"], name="uniq_ws_channel_shop_connection"
            )
        ]

    def __str__(self) -> str:
        return f"{self.channel} connection ({self.workspace_id})"

    def get_tokens(self) -> dict[str, Any]:
        if not self.encrypted_tokens:
            return {}
        try:
            data = json.loads(decrypt_secret(self.encrypted_tokens))
        except Exception:  # noqa: BLE001 - corrupt/rotated ciphertext is treated as "no tokens"
            return {}
        return data if isinstance(data, dict) else {}

    def set_tokens(self, tokens: dict[str, Any]) -> None:
        self.encrypted_tokens = encrypt_secret(json.dumps(tokens))


class ChannelListingLink(models.Model):
    """Maps a vault item to its live listing/product on a connected channel."""

    class PricingMode(models.TextChoices):
        FIXED = "FIXED", "Fixed price"
        SPOT_PLUS_PREMIUM = "SPOT_PLUS_PREMIUM", "Spot + premium"

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        ERROR = "ERROR", "Sync error"
        PAUSED = "PAUSED", "Paused"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="channel_listing_links")
    item = models.ForeignKey(CollectionItem, on_delete=models.CASCADE, related_name="channel_links")
    connection = models.ForeignKey(ChannelConnection, on_delete=models.CASCADE, related_name="links")
    channel = models.CharField(max_length=12, choices=ChannelConnection.Channel.choices)
    external_id = models.CharField(max_length=120, blank=True, default="")
    external_variant_id = models.CharField(max_length=120, blank=True, default="")
    external_offer_id = models.CharField(max_length=120, blank=True, default="")
    asking_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    last_synced_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    pricing_mode = models.CharField(max_length=20, choices=PricingMode.choices, default=PricingMode.FIXED)
    premium_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    min_price_delta_pct = models.DecimalField(max_digits=6, decimal_places=2, default="0.50")
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.ACTIVE)
    last_error = models.CharField(max_length=300, blank=True, default="")
    last_synced_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["item", "connection"], name="uniq_item_connection_link")
        ]
        indexes = [models.Index(fields=["workspace", "channel"])]

    def __str__(self) -> str:
        return f"{self.channel} link {self.external_id or '(pending)'}"


class ListingExportJob(models.Model):
    """Audit/record of one export or sync run for a vault."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        COMPLETED = "COMPLETED", "Completed"
        PARTIAL = "PARTIAL", "Completed with errors"
        FAILED = "FAILED", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="listing_export_jobs")
    channel = models.CharField(max_length=24)
    item_ids = models.JSONField(default=list, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    # Media-relative path of the CSV/ZIP/Markdown/PNG artifact; the signed `artifact_url` is derived on read.
    artifact_path = models.CharField(max_length=255, blank=True, default="")
    row_count = models.PositiveIntegerField(default=0)
    result = models.JSONField(default=dict, blank=True)
    error = models.CharField(max_length=300, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["workspace", "-created_at"], name="syn_job_ws_created_idx")]

    @property
    def artifact_url(self) -> str:
        """Time-limited (7-day) signed absolute-path media URL for the stored artifact."""
        from config.media_signing import build_signed_media_url

        if not self.artifact_path:
            return ""
        return build_signed_media_url(self.artifact_path, ttl_seconds=ARTIFACT_URL_TTL_SECONDS)

    def __str__(self) -> str:
        return f"{self.channel} export {self.id} [{self.status}]"


ARTIFACT_URL_TTL_SECONDS = 7 * 24 * 3600
