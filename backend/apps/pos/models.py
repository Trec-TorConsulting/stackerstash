from __future__ import annotations

import secrets
import uuid
from decimal import Decimal

from django.conf import settings
from django.db import models

from apps.accounts.models import Workspace
from apps.catalog.models import CollectionItem

from .cipher import DEFAULT_COST_CIPHER


class DealerPosSettings(models.Model):
    """Per-vault POS configuration: cost cipher, shop state, local tax, card surcharge, receipt footer."""

    workspace = models.OneToOneField(Workspace, on_delete=models.CASCADE, related_name="pos_settings")
    cost_cipher = models.CharField(max_length=10, default=DEFAULT_COST_CIPHER)
    default_state_code = models.CharField(max_length=2, blank=True, default="")
    local_tax_rate = models.DecimalField(max_digits=6, decimal_places=4, default=Decimal("0"))
    card_surcharge_pct = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0"))
    receipt_footer = models.CharField(max_length=300, blank=True, default="")
    shop_name = models.CharField(max_length=120, blank=True, default="")
    # Workspace-level overrides of StateBullionTaxRule fields keyed by state code.
    tax_rule_overrides = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"POS settings {self.workspace_id}"


class StateBullionTaxRule(models.Model):
    """Seeded, Global-Admin-editable US state bullion / numismatic / currency sales-tax rule."""

    state_code = models.CharField(max_length=2, primary_key=True)
    state_name = models.CharField(max_length=40)
    is_fully_exempt = models.BooleanField(default=False)
    min_threshold_usd = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    applies_to_bullion = models.BooleanField(default=True)
    applies_to_numismatics = models.BooleanField(default=True)
    applies_to_currency = models.BooleanField(default=True)
    notes = models.CharField(max_length=300, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["state_code"]

    def __str__(self) -> str:
        return f"{self.state_code} bullion tax rule"


class StaffPinProfile(models.Model):
    """Counter-staff identity with a hashed 4-6 digit PIN (never stored in plaintext)."""

    class Role(models.TextChoices):
        STAFF = "STAFF", "Staff"
        MANAGER = "MANAGER", "Manager"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="staff_pins")
    display_name = models.CharField(max_length=80)
    pin_hash = models.CharField(max_length=255)
    role = models.CharField(max_length=8, choices=Role.choices, default=Role.STAFF)
    is_active = models.BooleanField(default=True)
    failed_attempts = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["display_name"]
        indexes = [models.Index(fields=["workspace", "is_active"])]

    def __str__(self) -> str:
        return f"{self.display_name} ({self.role})"


class ImmutableAuditError(Exception):
    """Raised on any attempt to modify or delete a `StaffAuditLog` row."""


class _ImmutableQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ImmutableAuditError("StaffAuditLog entries are immutable.")

    def delete(self):
        raise ImmutableAuditError("StaffAuditLog entries are immutable.")

    def bulk_update(self, objs, fields, batch_size=None):
        raise ImmutableAuditError("StaffAuditLog entries are immutable.")


class StaffAuditLog(models.Model):
    """Append-only trail of staff-attributed sales, price overrides, buy-desk and inventory actions."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="staff_audit_logs")
    staff = models.ForeignKey(
        StaffPinProfile, null=True, blank=True, on_delete=models.PROTECT, related_name="audit_entries"
    )
    staff_name = models.CharField(max_length=80, blank=True, default="")
    action = models.CharField(max_length=80)
    target_id = models.CharField(max_length=64, blank=True, default="")
    diff_json = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = _ImmutableQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["workspace", "-created_at"])]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ImmutableAuditError("StaffAuditLog entries are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ImmutableAuditError("StaffAuditLog entries are immutable.")

    def __str__(self) -> str:
        return f"{self.action} by {self.staff_name or 'unknown'}"


class PosTransaction(models.Model):
    """A completed counter / coin-show sale, idempotently keyed by the device-generated `client_tx_id`."""

    class Status(models.TextChoices):
        COMPLETED = "COMPLETED", "Completed"
        NEEDS_REVIEW = "NEEDS_REVIEW", "Needs Manager Review"
        RESOLVED = "RESOLVED", "Conflict Resolved"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client_tx_id = models.UUIDField()
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="pos_transactions")
    staff = models.ForeignKey(
        StaffPinProfile, null=True, blank=True, on_delete=models.SET_NULL, related_name="pos_transactions"
    )
    customer = models.ForeignKey(
        "dealer_desk.CustomerProfile", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    status = models.CharField(max_length=14, choices=Status.choices, default=Status.COMPLETED)
    state_code = models.CharField(max_length=2, blank=True, default="")
    subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    surcharge_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    trade_in_credit = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    tenders_json = models.JSONField(default=list, blank=True)
    tax_breakdown = models.JSONField(default=dict, blank=True)
    flags = models.JSONField(default=list, blank=True)
    offline = models.BooleanField(default=False)
    occurred_at = models.DateTimeField(null=True, blank=True)
    synced_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-synced_at"]
        constraints = [
            models.UniqueConstraint(fields=["workspace", "client_tx_id"], name="uniq_pos_ws_client_tx"),
        ]
        indexes = [models.Index(fields=["workspace", "status"])]

    def __str__(self) -> str:
        return f"POS {self.client_tx_id} ${self.total}"


class PosTransactionLine(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    transaction = models.ForeignKey(PosTransaction, on_delete=models.CASCADE, related_name="lines")
    item = models.ForeignKey(
        CollectionItem, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    sku = models.CharField(max_length=32, blank=True, default="")
    description = models.CharField(max_length=300)
    tax_class = models.CharField(max_length=12, default="NUMISMATIC")
    quantity = models.PositiveIntegerField(default=1)
    list_price = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    line_total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    conflict = models.CharField(max_length=32, blank=True, default="")

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return f"{self.description} x{self.quantity}"


def _new_token() -> str:
    return secrets.token_urlsafe(24)


class TvBoardConfig(models.Model):
    """Customer-facing live spot board, exposed publicly only through an unguessable token."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="tv_boards")
    public_token = models.CharField(max_length=64, unique=True, default=_new_token)
    title = models.CharField(max_length=120, default="Live Spot Prices")
    spread_rules_json = models.JSONField(default=list, blank=True)
    theme = models.CharField(max_length=12, default="dark")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"TV board {self.title}"
