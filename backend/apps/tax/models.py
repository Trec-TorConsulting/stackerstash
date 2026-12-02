from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models

from apps.accounts.models import Workspace
from apps.catalog.models import CollectionItem


class AcquisitionLot(models.Model):
    """A dated purchase lot of an item; `quantity_remaining` shrinks as dispositions are recorded."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="acquisition_lots")
    item = models.ForeignKey(CollectionItem, on_delete=models.CASCADE, related_name="acquisition_lots")
    quantity_acquired = models.PositiveIntegerField()
    quantity_remaining = models.PositiveIntegerField()
    unit_cost = models.DecimalField(max_digits=16, decimal_places=6, default=0)
    fees = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    acquired_date = models.DateField(null=True, blank=True)
    receipt_reference = models.CharField(max_length=500, blank=True, default="")
    serial_note = models.CharField(max_length=500, blank=True, default="")
    basis_unknown = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["acquired_date", "created_at", "id"]
        indexes = [
            models.Index(fields=["workspace", "item"]),
            models.Index(fields=["item", "quantity_remaining"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity_remaining__lte=models.F("quantity_acquired")),
                name="tax_lot_remaining_lte_acquired",
            )
        ]

    def __str__(self) -> str:
        return f"Lot {self.quantity_remaining}/{self.quantity_acquired} @ {self.unit_cost}"


class TaxDisposition(models.Model):
    """A (possibly partial-quantity) sale recorded against an item's acquisition lots."""

    class Method(models.TextChoices):
        FIFO = "FIFO", "First-In First-Out"
        LIFO = "LIFO", "Last-In First-Out"
        SPECIFIC_ID = "SPECIFIC_ID", "Specific Identification"

    class Term(models.TextChoices):
        SHORT = "SHORT", "Short-Term"
        LONG = "LONG", "Long-Term"
        UNKNOWN = "UNKNOWN_TERM", "Unknown Term (Verify Date)"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="tax_dispositions")
    item = models.ForeignKey(
        CollectionItem, on_delete=models.SET_NULL, null=True, blank=True, related_name="tax_dispositions"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    description = models.CharField(max_length=300)
    method = models.CharField(max_length=16, choices=Method.choices)
    quantity = models.PositiveIntegerField()
    gross_proceeds = models.DecimalField(max_digits=14, decimal_places=2)
    selling_fees = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    disposed_date = models.DateField(db_index=True)
    notes = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-disposed_date", "-created_at"]
        indexes = [models.Index(fields=["workspace", "disposed_date"])]

    def __str__(self) -> str:
        return f"{self.description} x{self.quantity} on {self.disposed_date}"


class LotAllocation(models.Model):
    """Portion of a disposition matched to one lot; values are denormalized to survive lot deletion."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    disposition = models.ForeignKey(TaxDisposition, on_delete=models.CASCADE, related_name="allocations")
    lot = models.ForeignKey(
        AcquisitionLot, on_delete=models.SET_NULL, null=True, blank=True, related_name="allocations"
    )
    quantity = models.PositiveIntegerField()
    acquired_date = models.DateField(null=True, blank=True)
    proceeds = models.DecimalField(max_digits=14, decimal_places=2)
    cost_basis = models.DecimalField(max_digits=14, decimal_places=2)
    selling_fees = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    gain_loss = models.DecimalField(max_digits=14, decimal_places=2)
    holding_days = models.IntegerField(null=True, blank=True)
    term = models.CharField(max_length=16, choices=TaxDisposition.Term.choices)
    is_collectible_28 = models.BooleanField(default=True)
    basis_unknown = models.BooleanField(default=False)

    class Meta:
        ordering = ["acquired_date", "id"]


class AnnualTaxSnapshot(models.Model):
    """January 1st (00:00 UTC) portfolio snapshot for year-end CPA records."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="annual_tax_snapshots")
    year = models.PositiveIntegerField()
    snapshot_at = models.DateTimeField()
    item_count = models.PositiveIntegerField(default=0)
    total_quantity = models.PositiveIntegerField(default=0)
    total_cost_basis = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    total_market_value = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    total_melt_value = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    payload = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-year"]
        constraints = [
            models.UniqueConstraint(fields=["workspace", "year"], name="uniq_annual_tax_snapshot_per_year")
        ]

    def __str__(self) -> str:
        return f"{self.workspace_id} {self.year}"
