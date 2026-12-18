from __future__ import annotations

import uuid
from decimal import Decimal

from django.db import models

from apps.accounts.models import Workspace
from apps.catalog.models import CollectionItem


class SpotPriceSnapshot(models.Model):
    """Cached spot metal quote normalized to USD per troy ounce."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    metal_type = models.CharField(
        max_length=16, choices=CollectionItem.MetalType.choices, db_index=True
    )
    price_usd_per_troy_oz = models.DecimalField(max_digits=12, decimal_places=4)
    source = models.CharField(max_length=64, default="gold-api.com")
    fetched_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-fetched_at"]

    def __str__(self) -> str:
        return f"{self.metal_type}: ${self.price_usd_per_troy_oz}/ozt"


class FxRateSnapshot(models.Model):
    """Cached FX rate: 1 unit of `base` (USD) expressed in `quote` currency."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    base = models.CharField(max_length=3, default="USD")
    quote = models.CharField(max_length=3, db_index=True)
    rate = models.DecimalField(max_digits=18, decimal_places=8)
    source = models.CharField(max_length=64, default="frankfurter.app")
    fetched_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-fetched_at"]
        indexes = [models.Index(fields=["base", "quote", "-fetched_at"])]

    def __str__(self) -> str:
        return f"{self.base}/{self.quote}: {self.rate}"


class VaultValuationSnapshot(models.Model):
    """Materialized daily roll-up of a vault (workspace) valuation, unique per UTC snapshot date."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace, on_delete=models.CASCADE, related_name="valuation_snapshots"
    )
    snapshot_date = models.DateField(db_index=True)
    total_market_value = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_melt_value = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    total_cost_basis = models.DecimalField(max_digits=14, decimal_places=2, default=Decimal("0.00"))
    numismatic_premium_value = models.DecimalField(
        max_digits=14, decimal_places=2, default=Decimal("0.00")
    )
    gsr = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    metal_oz_json = models.JSONField(default=dict, blank=True)
    metal_cost_json = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["snapshot_date"]
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "snapshot_date"],
                name="uniq_vault_valuation_snapshot_per_day",
            )
        ]

    def __str__(self) -> str:
        return f"{self.workspace_id} @ {self.snapshot_date}: ${self.total_market_value}"


class VaultAllocationTarget(models.Model):
    """Per-vault target allocation percentages across metals and numismatics (sum to 100)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.OneToOneField(
        Workspace, on_delete=models.CASCADE, related_name="allocation_target"
    )
    targets = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Allocation target for {self.workspace_id}"


class ValuationHistory(models.Model):
    """Audit trail of item valuations over time."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    item = models.ForeignKey(
        CollectionItem, on_delete=models.CASCADE, related_name="valuation_history"
    )
    melt_value_unit = models.DecimalField(max_digits=12, decimal_places=2)
    market_value_unit = models.DecimalField(max_digits=12, decimal_places=2)
    source = models.CharField(max_length=32)
    is_estimate = models.BooleanField(default=False)
    raw_payload = models.JSONField(default=dict, blank=True)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-recorded_at"]


class AppraisalJob(models.Model):
    """Background/progressive appraisal execution state for an item."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        RUNNING = "RUNNING", "Running"
        COMPLETED = "COMPLETED", "Completed"
        FAILED = "FAILED", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace, on_delete=models.CASCADE, related_name="appraisal_jobs"
    )
    item = models.ForeignKey(
        CollectionItem, on_delete=models.CASCADE, related_name="appraisal_jobs"
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING, db_index=True)
    steps = models.JSONField(default=dict, blank=True)
    error_message = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["item", "status"]),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["item"],
                condition=models.Q(status__in=["PENDING", "RUNNING"]),
                name="uniq_active_appraisal_per_item",
            )
        ]


class AppraisalAiCache(models.Model):
    """Workspace-scoped AI appraisal payload, reused while spot stays within 1%."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace, on_delete=models.CASCADE, related_name="appraisal_ai_caches"
    )
    cache_key = models.CharField(max_length=64)
    valuation_mode = models.CharField(max_length=16, default="RETAIL")
    payload = models.JSONField(default=dict, blank=True)
    spot_map = models.JSONField(default=dict, blank=True)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "cache_key", "valuation_mode"],
                name="uniq_appraisal_ai_cache_ws_key_mode",
            )
        ]


class PhotoGradeCache(models.Model):
    """Exact normalized-photo grade observation. No perceptual near-matches."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace, on_delete=models.CASCADE, related_name="photo_grade_caches"
    )
    sha256 = models.CharField(max_length=64)
    estimated_grade = models.CharField(max_length=32, blank=True, default="")
    estimated_grade_range = models.CharField(max_length=32, blank=True, default="")
    estimated_grade_rationale = models.TextField(blank=True, default="")
    raw_condition = models.CharField(max_length=8, blank=True, default="")
    grading_upside_usd = models.CharField(max_length=32, blank=True, default="")
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "sha256"],
                name="uniq_photo_grade_cache_ws_sha",
            )
        ]


class LocalPriceEntry(models.Model):
    """Deployment-wide normalized market pricing entry from daily open/API syncs and curated curves."""

    class AssetClass(models.TextChoices):
        COIN = "COIN", "Coin"
        BULLION = "BULLION", "Bullion"
        GOLDBACK = "GOLDBACK", "Goldback"
        PAPER = "PAPER", "Paper Currency"
        CARD = "CARD", "Trading Card"
        OTHER = "OTHER", "Other Collectible"

    class GradingTier(models.TextChoices):
        RAW = "RAW", "Raw / Ungraded"
        TIER_1 = "TIER_1", "Tier 1 (PCGS/NGC/PMG/PSA/CACG/BGS/SGC/CGC)"
        TIER_2 = "TIER_2", "Tier 2 (ANACS/ICG/TAG)"
        TIER_3 = "TIER_3", "Tier 3 (Third-Party/Generic)"

    class PricingBasis(models.TextChoices):
        FIXED_USD = "FIXED_USD", "Fixed USD"
        SPOT_MULTIPLIER = "SPOT_MULTIPLIER", "Spot Multiplier"
        SPOT_PLUS_PREMIUM = "SPOT_PLUS_PREMIUM", "Spot Plus Premium"
        FACE_VALUE = "FACE_VALUE", "Face Value"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    asset_class = models.CharField(max_length=16, choices=AssetClass.choices, db_index=True)
    canonical_key = models.CharField(max_length=180, db_index=True)
    grading_tier = models.CharField(max_length=12, choices=GradingTier.choices, default=GradingTier.RAW)
    grade_bucket = models.CharField(max_length=24, default="ANY")
    finish_or_designation = models.CharField(max_length=48, blank=True, default="")
    source_name = models.CharField(max_length=48, db_index=True)
    source_priority = models.PositiveSmallIntegerField(default=50)
    pricing_basis = models.CharField(
        max_length=24, choices=PricingBasis.choices, default=PricingBasis.FIXED_USD
    )
    metal_type = models.CharField(max_length=16, default="NONE")
    fine_troy_oz = models.DecimalField(max_digits=14, decimal_places=6, default=Decimal("0.000000"))
    low_usd = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    mid_usd = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    high_usd = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    spot_multiplier = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    premium_pct = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)
    premium_usd = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    face_value_usd = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    sample_count = models.PositiveIntegerField(default=1)
    as_of_date = models.DateField(db_index=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    raw_meta = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["source_priority", "-as_of_date"]
        indexes = [
            models.Index(fields=["asset_class", "canonical_key", "is_active"], name="lpe_cls_key_act_idx"),
            models.Index(fields=["source_name", "as_of_date"], name="lpe_src_date_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["canonical_key", "grading_tier", "grade_bucket", "finish_or_designation", "source_name"],
                name="uniq_local_price_entry_key",
            )
        ]

    def __str__(self) -> str:
        return f"{self.canonical_key} [{self.grading_tier}/{self.grade_bucket}] ({self.source_name}): ${self.mid_usd}"


class LocalPriceHistory(models.Model):
    """Daily historical snapshot of normalized local pricing registry entries."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    canonical_key = models.CharField(max_length=180, db_index=True)
    grading_tier = models.CharField(max_length=12, default="RAW")
    grade_bucket = models.CharField(max_length=24, default="ANY")
    finish_or_designation = models.CharField(max_length=48, blank=True, default="")
    source_name = models.CharField(max_length=48)
    as_of_date = models.DateField(db_index=True)
    pricing_basis = models.CharField(max_length=24, default="FIXED_USD")
    low_usd = models.DecimalField(max_digits=12, decimal_places=2)
    mid_usd = models.DecimalField(max_digits=12, decimal_places=2)
    high_usd = models.DecimalField(max_digits=12, decimal_places=2)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-as_of_date", "-recorded_at"]
        constraints = [
            models.UniqueConstraint(
                fields=[
                    "canonical_key",
                    "grading_tier",
                    "grade_bucket",
                    "finish_or_designation",
                    "source_name",
                    "as_of_date",
                ],
                name="uniq_local_price_history_day",
            )
        ]

    def __str__(self) -> str:
        return f"{self.canonical_key} @ {self.as_of_date} ({self.source_name}): ${self.mid_usd}"

