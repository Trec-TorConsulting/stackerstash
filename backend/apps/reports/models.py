from __future__ import annotations

import uuid
from decimal import Decimal

from django.db import models

from apps.accounts.models import Workspace


class InsurancePolicyProfile(models.Model):
    """Per-workspace insurance carrier preset and coverage limits."""

    class CarrierPreset(models.TextChoices):
        COLLECT_INSURE = "COLLECT_INSURE", "Collectibles Insurance Services"
        HUGH_WOOD_ANA = "HUGH_WOOD_ANA", "Hugh Wood / ANA Plan"
        CHUBB = "CHUBB", "Chubb Valuable Articles"
        HOMEOWNERS_RIDER = "HOMEOWNERS_RIDER", "Homeowners Rider"

    CARRIER_DEFAULTS = {
        CarrierPreset.COLLECT_INSURE: Decimal("5000.00"),
        CarrierPreset.HUGH_WOOD_ANA: Decimal("5000.00"),
        CarrierPreset.CHUBB: Decimal("10000.00"),
        CarrierPreset.HOMEOWNERS_RIDER: Decimal("2500.00"),
    }

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.OneToOneField(
        Workspace, on_delete=models.CASCADE, related_name="insurance_policy"
    )
    carrier_preset = models.CharField(
        max_length=32,
        choices=CarrierPreset.choices,
        default=CarrierPreset.COLLECT_INSURE,
    )
    policy_limit = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("100000.00"))
    itemization_threshold = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("5000.00")
    )
    policy_number = models.CharField(max_length=120, blank=True, default="")
    carrier_name = models.CharField(max_length=160, blank=True, default="")
    notes = models.TextField(blank=True, default="")
    acquisition_alert_days = models.PositiveSmallIntegerField(default=30)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def apply_carrier_defaults(self) -> None:
        threshold = self.CARRIER_DEFAULTS.get(self.carrier_preset)
        if threshold is not None:
            self.itemization_threshold = threshold

    def __str__(self) -> str:
        return f"{self.workspace_id} ({self.carrier_preset})"


class EstateContactSheet(models.Model):
    """Trusted contacts and instructions for spouse / executor liquidation guide."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.OneToOneField(
        Workspace, on_delete=models.CASCADE, related_name="estate_contacts"
    )
    spouse_name = models.CharField(max_length=160, blank=True, default="")
    spouse_phone = models.CharField(max_length=40, blank=True, default="")
    spouse_email = models.EmailField(blank=True, default="")
    executor_name = models.CharField(max_length=160, blank=True, default="")
    executor_phone = models.CharField(max_length=40, blank=True, default="")
    executor_email = models.EmailField(blank=True, default="")
    attorney_name = models.CharField(max_length=160, blank=True, default="")
    attorney_phone = models.CharField(max_length=40, blank=True, default="")
    attorney_email = models.EmailField(blank=True, default="")
    cpa_name = models.CharField(max_length=160, blank=True, default="")
    cpa_phone = models.CharField(max_length=40, blank=True, default="")
    cpa_email = models.EmailField(blank=True, default="")
    trusted_lcs_name = models.CharField(max_length=160, blank=True, default="")
    trusted_lcs_phone = models.CharField(max_length=40, blank=True, default="")
    trusted_lcs_notes = models.TextField(blank=True, default="")
    bullion_floor_pct_of_spot = models.DecimalField(
        max_digits=5, decimal_places=2, default=Decimal("95.00")
    )
    additional_instructions = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Estate contacts for {self.workspace_id}"
