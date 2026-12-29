from __future__ import annotations

import uuid
from decimal import Decimal

from django.db import models


class StaticNumismaticSpec(models.Model):
    """Authoritative reference specifications for coins, bullion, and varieties."""

    class ItemKind(models.TextChoices):
        COIN = "COIN", "Coin"
        BULLION = "BULLION", "Bullion"
        VINTAGE_BAR = "VINTAGE_BAR", "Vintage Bar / Ingot"
        VARIETY = "VARIETY", "Variety / Error"
        ANCIENT = "ANCIENT", "Ancient Coin"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    ref_key = models.CharField(max_length=120, unique=True, db_index=True)
    item_kind = models.CharField(
        max_length=24, choices=ItemKind.choices, default=ItemKind.COIN, db_index=True
    )
    title = models.CharField(max_length=200)
    country = models.CharField(max_length=100, blank=True, default="")
    series = models.CharField(max_length=120, blank=True, default="")
    denomination = models.CharField(max_length=64, blank=True, default="")
    year_start = models.IntegerField(null=True, blank=True)
    year_end = models.IntegerField(null=True, blank=True)
    mint_or_refiner = models.CharField(max_length=120, blank=True, default="")
    valid_mint_marks = models.JSONField(default=list, blank=True)
    metal_type = models.CharField(max_length=16, blank=True, default="")
    purity = models.DecimalField(max_digits=7, decimal_places=6, null=True, blank=True, default=None)
    weight_value = models.DecimalField(max_digits=14, decimal_places=6, null=True, blank=True, default=None)
    weight_unit = models.CharField(max_length=12, default="OZ_T")
    fine_troy_oz = models.DecimalField(max_digits=14, decimal_places=6, null=True, blank=True, default=None)
    gross_weight_grams = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    diameter_mm = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    thickness_mm = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    edge_type = models.CharField(max_length=64, blank=True, default="")
    composition = models.CharField(max_length=120, blank=True, default="")
    mintage = models.PositiveBigIntegerField(null=True, blank=True)
    is_key_date = models.BooleanField(default=False)
    key_date_tier = models.CharField(max_length=20, blank=True, default="COMMON")
    survival_estimate_total = models.PositiveBigIntegerField(null=True, blank=True)
    survival_estimate_ms65 = models.PositiveBigIntegerField(null=True, blank=True)
    is_high_counterfeit_risk = models.BooleanField(default=False)
    catalog_numbers = models.JSONField(default=dict, blank=True)
    keywords = models.JSONField(default=list, blank=True)
    secondary_keywords = models.JSONField(default=list, blank=True)
    extra_specs = models.JSONField(default=dict, blank=True)
    sync_tier = models.CharField(max_length=12, default="STATIC")
    source_name = models.CharField(max_length=64, blank=True, default="STATIC_SEED")
    last_synced_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["series", "title"]
        indexes = [
            models.Index(fields=["item_kind", "country", "series"]),
            models.Index(fields=["country", "denomination"]),
        ]

    def __str__(self) -> str:
        return f"{self.title} [{self.ref_key}]"


class StaticBanknoteSpec(models.Model):
    """Authoritative reference specifications for banknotes, charters, and star notes."""

    class RecordKind(models.TextChoices):
        BANKNOTE = "BANKNOTE", "Banknote"
        STAR_RUN = "STAR_RUN", "Star Note Run"
        CHARTER = "CHARTER", "National Bank Charter"
        GOLDBACK = "GOLDBACK", "Goldback"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    ref_key = models.CharField(max_length=120, unique=True, db_index=True)
    record_kind = models.CharField(
        max_length=24, choices=RecordKind.choices, default=RecordKind.BANKNOTE, db_index=True
    )
    country = models.CharField(max_length=100, blank=True, default="United States")
    title = models.CharField(max_length=200)
    series = models.CharField(max_length=64, blank=True, default="")
    denomination = models.CharField(max_length=64, blank=True, default="")
    friedberg_number = models.CharField(max_length=32, blank=True, default="", db_index=True)
    pick_number = models.CharField(max_length=32, blank=True, default="", db_index=True)
    charter_number = models.IntegerField(null=True, blank=True, db_index=True)
    frb_district = models.CharField(max_length=16, blank=True, default="")
    seal_color = models.CharField(max_length=32, blank=True, default="")
    size_class = models.CharField(max_length=16, blank=True, default="")
    width_mm = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    height_mm = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    signatures = models.JSONField(default=list, blank=True)
    serial_range_start = models.PositiveBigIntegerField(null=True, blank=True)
    serial_range_end = models.PositiveBigIntegerField(null=True, blank=True)
    print_run_size = models.PositiveBigIntegerField(null=True, blank=True)
    is_scarce_run = models.BooleanField(default=False)
    keywords = models.JSONField(default=list, blank=True)
    extra_specs = models.JSONField(default=dict, blank=True)
    sync_tier = models.CharField(max_length=12, default="STATIC")
    source_name = models.CharField(max_length=64, blank=True, default="STATIC_SEED")
    last_synced_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["denomination", "title"]
        indexes = [
            models.Index(fields=["record_kind", "country", "denomination"]),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.record_kind})"


class StaticCardSpec(models.Model):
    """Authoritative reference specifications for multi-franchise trading cards."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    ref_key = models.CharField(max_length=120, unique=True, db_index=True)
    card_game = models.CharField(max_length=64, db_index=True)
    set_name = models.CharField(max_length=160, db_index=True)
    set_code = models.CharField(max_length=32, blank=True, default="", db_index=True)
    card_number = models.CharField(max_length=32, db_index=True)
    card_name = models.CharField(max_length=200)
    release_year = models.IntegerField(null=True, blank=True)
    rarity = models.CharField(max_length=64, blank=True, default="")
    card_finish = models.CharField(max_length=64, blank=True, default="")
    card_edition = models.CharField(max_length=64, blank=True, default="")
    language = models.CharField(max_length=32, default="English")
    artist = models.CharField(max_length=120, blank=True, default="")
    width_mm = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("63.50"))
    height_mm = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("88.90"))
    thickness_pt = models.PositiveSmallIntegerField(default=35)
    external_ids = models.JSONField(default=dict, blank=True)
    keywords = models.JSONField(default=list, blank=True)
    extra_specs = models.JSONField(default=dict, blank=True)
    sync_tier = models.CharField(max_length=12, default="STATIC")
    source_name = models.CharField(max_length=64, blank=True, default="STATIC_SEED")
    last_synced_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["card_game", "set_name", "card_number"]
        indexes = [
            models.Index(fields=["card_game", "set_code", "card_number"]),
            models.Index(fields=["card_game", "set_name"]),
        ]

    def __str__(self) -> str:
        return f"{self.card_name} [{self.set_name} #{self.card_number}]"


class StaticGradingReference(models.Model):
    """Fee tiers, declared-value ceilings, and population baselines for grading services."""

    class RecordKind(models.TextChoices):
        FEE_SCHEDULE = "FEE_SCHEDULE", "Fee Schedule"
        POPULATION = "POPULATION", "Population"

    class AssetClass(models.TextChoices):
        COIN = "COIN", "Coin"
        PAPER = "PAPER", "Paper Currency"
        CARD = "CARD", "Trading Card"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    ref_key = models.CharField(max_length=120, unique=True, db_index=True)
    record_kind = models.CharField(
        max_length=20, choices=RecordKind.choices, default=RecordKind.FEE_SCHEDULE, db_index=True
    )
    grading_service = models.CharField(max_length=20, db_index=True)
    asset_class = models.CharField(
        max_length=20, choices=AssetClass.choices, default=AssetClass.COIN
    )
    tier_name = models.CharField(max_length=64, blank=True, default="")
    fee_usd = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    max_declared_value_usd = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    shipping_buffer_usd = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("15.00"))
    turnaround_days = models.PositiveSmallIntegerField(null=True, blank=True)
    catalog_ref_key = models.CharField(max_length=120, blank=True, default="", db_index=True)
    grade = models.CharField(max_length=32, blank=True, default="")
    total_population = models.PositiveIntegerField(null=True, blank=True)
    population_higher = models.PositiveIntegerField(null=True, blank=True)
    extra_specs = models.JSONField(default=dict, blank=True)
    sync_tier = models.CharField(max_length=12, default="STATIC")
    source_name = models.CharField(max_length=64, blank=True, default="STATIC_SEED")
    last_synced_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["grading_service", "fee_usd"]
        indexes = [
            models.Index(fields=["record_kind", "grading_service", "asset_class"]),
            models.Index(fields=["catalog_ref_key", "grading_service", "grade"]),
        ]

    def __str__(self) -> str:
        return f"{self.grading_service} {self.tier_name or self.grade} [{self.record_kind}]"


class StaticMarketBaseline(models.Model):
    """Historical spot curves, hourly GSR rollups, and fiat FX rates."""

    class MetricKind(models.TextChoices):
        FX_RATE = "FX_RATE", "FX Rate"
        HISTORICAL_SPOT = "HISTORICAL_SPOT", "Historical Spot"
        HOURLY_BENCHMARK = "HOURLY_BENCHMARK", "Hourly Benchmark"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    ref_key = models.CharField(max_length=120, unique=True, db_index=True)
    metric_kind = models.CharField(max_length=24, choices=MetricKind.choices, db_index=True)
    symbol = models.CharField(max_length=16, db_index=True)
    as_of_date = models.DateField(null=True, blank=True, db_index=True)
    as_of_timestamp = models.DateTimeField(null=True, blank=True)
    value = models.DecimalField(max_digits=14, decimal_places=6)
    extra_metrics = models.JSONField(default=dict, blank=True)
    source_name = models.CharField(max_length=64, blank=True, default="STATIC_SEED")
    last_synced_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-as_of_date", "-as_of_timestamp"]
        indexes = [
            models.Index(fields=["metric_kind", "symbol", "-as_of_date"]),
        ]

    def __str__(self) -> str:
        return f"{self.metric_kind} {self.symbol}: {self.value}"


class ReferenceSyncLog(models.Model):
    """Audit log of tiered static reference synchronization runs."""

    class SyncTier(models.TextChoices):
        SEED = "SEED", "Seed Fixture"
        WEEKLY = "WEEKLY", "Weekly Sync"
        DAILY = "DAILY", "Daily Sync"
        HOURLY = "HOURLY", "Hourly Benchmark"
        PRICING = "PRICING", "Local Pricing Sync"

    class Status(models.TextChoices):
        RUNNING = "RUNNING", "Running"
        SUCCESS = "SUCCESS", "Success"
        PARTIAL = "PARTIAL", "Partial / Degraded"
        FAILED = "FAILED", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sync_tier = models.CharField(max_length=16, choices=SyncTier.choices, db_index=True)
    source_name = models.CharField(max_length=64)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.RUNNING)
    records_upserted = models.PositiveIntegerField(default=0)
    records_skipped = models.PositiveIntegerField(default=0)
    error_message = models.TextField(blank=True, default="")
    started_at = models.DateTimeField(auto_now_add=True, db_index=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-started_at"]
        indexes = [
            models.Index(fields=["sync_tier", "-started_at"]),
        ]

    def __str__(self) -> str:
        return f"Sync [{self.sync_tier}] {self.source_name}: {self.status} (+{self.records_upserted})"


class CorpusRepairRun(models.Model):
    """Audit record for a retracted-corpus item repair run (supports rollback)."""

    class Status(models.TextChoices):
        APPLIED = "APPLIED", "Applied"
        ROLLED_BACK = "ROLLED_BACK", "Rolled Back"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    dry_run = models.BooleanField(default=False)
    bundle_version = models.CharField(max_length=64, blank=True, default="")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.APPLIED)
    summary_json = models.JSONField(default=dict, blank=True)
    started_at = models.DateTimeField(auto_now_add=True, db_index=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    rolled_back_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-started_at"]

    def __str__(self) -> str:
        return f"CorpusRepairRun {self.id} ({self.status})"


class CorpusRepairEntry(models.Model):
    """Per-field prior and repaired value recorded during a CorpusRepairRun."""

    class Action(models.TextChoices):
        CLEARED = "CLEARED", "Cleared"
        REPLACED = "REPLACED", "Replaced"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    run = models.ForeignKey(CorpusRepairRun, on_delete=models.CASCADE, related_name="entries")
    workspace = models.ForeignKey(
        "accounts.Workspace", on_delete=models.CASCADE, related_name="corpus_repair_entries"
    )
    item = models.ForeignKey(
        "catalog.CollectionItem", on_delete=models.CASCADE, related_name="corpus_repair_entries"
    )
    field_name = models.CharField(max_length=64)
    old_value_json = models.JSONField(null=True, blank=True)
    old_provenance = models.CharField(max_length=32, blank=True, default="")
    new_value_json = models.JSONField(null=True, blank=True)
    new_provenance = models.CharField(max_length=32, blank=True, default="")
    action = models.CharField(max_length=16, choices=Action.choices)
    rolled_back = models.BooleanField(default=False)

    class Meta:
        ordering = ["run", "field_name"]

    def __str__(self) -> str:
        return f"{self.item_id}.{self.field_name} ({self.action})"


# ---------------------------------------------------------------------------
# Canonical Layered Issue Model & Provenance Tables (kb-foundation-1)
# ---------------------------------------------------------------------------


class CorpusSource(models.Model):
    """Registered corpus source with license and permitted-use metadata."""

    source_id = models.CharField(max_length=40, primary_key=True)
    publisher = models.CharField(max_length=160)
    title = models.CharField(max_length=240)
    locator = models.CharField(max_length=320, blank=True, default="")
    license = models.CharField(max_length=48, db_index=True)
    retrieval_date = models.DateField(null=True, blank=True)
    allow_storage = models.BooleanField(default=True)
    allow_redistribution = models.BooleanField(default=True)
    allow_offline = models.BooleanField(default=True)
    share_alike = models.BooleanField(default=False)
    attribution_text = models.TextField(blank=True, default="")
    registered_reviewer = models.CharField(max_length=80, blank=True, default="")

    class Meta:
        ordering = ["publisher", "title"]

    def __str__(self) -> str:
        return f"{self.publisher}: {self.title} [{self.source_id}]"


class CorpusIssuer(models.Model):
    """Canonical issuing authority (sovereign, historical empire, currency authority, TCG)."""

    issuer_id = models.CharField(max_length=40, primary_key=True)
    name = models.CharField(max_length=200, db_index=True)
    iso_code = models.CharField(max_length=8, blank=True, default="")
    entity_kind = models.CharField(max_length=32, blank=True, default="SOVEREIGN")
    year_start = models.IntegerField(null=True, blank=True)
    year_end = models.IntegerField(null=True, blank=True)
    parent_issuer_id = models.CharField(max_length=40, blank=True, default="")
    source = models.ForeignKey(CorpusSource, on_delete=models.PROTECT, related_name="issuers")
    citation_locator = models.CharField(max_length=320, blank=True, default="")
    review_status = models.CharField(max_length=16, default="REVIEWED", db_index=True)
    reviewer = models.CharField(max_length=80, blank=True, default="")
    review_date = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} [{self.issuer_id}]"


class CorpusMint(models.Model):
    """Canonical mint facility with historical operating date range."""

    mint_id = models.CharField(max_length=40, primary_key=True)
    issuer = models.ForeignKey(CorpusIssuer, on_delete=models.PROTECT, related_name="mints")
    name = models.CharField(max_length=160)
    mint_mark = models.CharField(max_length=16, blank=True, default="", db_index=True)
    city = models.CharField(max_length=120, blank=True, default="")
    year_start = models.IntegerField(null=True, blank=True)
    year_end = models.IntegerField(null=True, blank=True)
    source = models.ForeignKey(CorpusSource, on_delete=models.PROTECT, related_name="mints")
    citation_locator = models.CharField(max_length=320, blank=True, default="")
    review_status = models.CharField(max_length=16, default="REVIEWED", db_index=True)
    reviewer = models.CharField(max_length=80, blank=True, default="")
    review_date = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.mint_mark}) [{self.mint_id}]"


class CorpusType(models.Model):
    """Canonical design family / denomination type."""

    type_id = models.CharField(max_length=40, primary_key=True)
    issuer = models.ForeignKey(CorpusIssuer, on_delete=models.PROTECT, related_name="types")
    asset_class = models.CharField(max_length=24, db_index=True)
    name = models.CharField(max_length=240, db_index=True)
    denomination = models.CharField(max_length=80, blank=True, default="")
    year_start = models.IntegerField(null=True, blank=True)
    year_end = models.IntegerField(null=True, blank=True)
    era = models.CharField(max_length=120, blank=True, default="")
    is_aggregate = models.BooleanField(default=False)
    source = models.ForeignKey(CorpusSource, on_delete=models.PROTECT, related_name="types")
    citation_locator = models.CharField(max_length=320, blank=True, default="")
    review_status = models.CharField(max_length=16, default="REVIEWED", db_index=True)
    reviewer = models.CharField(max_length=80, blank=True, default="")
    review_date = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["asset_class", "name"]

    def __str__(self) -> str:
        return f"{self.name} [{self.type_id}]"


class CorpusSpec(models.Model):
    """Physical specification for a dated period of a CorpusType (nullable unknowns)."""

    spec_id = models.CharField(max_length=40, primary_key=True)
    corpus_type = models.ForeignKey(CorpusType, on_delete=models.PROTECT, related_name="specs")
    year_start = models.IntegerField(null=True, blank=True)
    year_end = models.IntegerField(null=True, blank=True)
    metal_type = models.CharField(max_length=24, blank=True, default="")
    fineness = models.DecimalField(max_digits=7, decimal_places=6, null=True, blank=True)
    composition = models.CharField(max_length=200, blank=True, default="")
    weight_g = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    weight_tolerance_g = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    diameter_mm = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    thickness_mm = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    width_mm = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    height_mm = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    edge_type = models.CharField(max_length=80, blank=True, default="")
    size_class = models.CharField(max_length=24, blank=True, default="")
    source = models.ForeignKey(CorpusSource, on_delete=models.PROTECT, related_name="specs")
    citation_locator = models.CharField(max_length=320, blank=True, default="")
    review_status = models.CharField(max_length=16, default="REVIEWED", db_index=True)
    reviewer = models.CharField(max_length=80, blank=True, default="")
    review_date = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["corpus_type", "year_start"]

    def __str__(self) -> str:
        return f"Spec {self.spec_id} ({self.metal_type or 'unknown'})"


class CorpusIssue(models.Model):
    """Canonical issue across coins, bullion, banknotes, and trading cards."""

    issue_id = models.CharField(max_length=40, primary_key=True)
    corpus_type = models.ForeignKey(CorpusType, on_delete=models.PROTECT, related_name="issues")
    spec = models.ForeignKey(CorpusSpec, on_delete=models.SET_NULL, null=True, blank=True, related_name="issues")
    issuer = models.ForeignKey(CorpusIssuer, on_delete=models.PROTECT, related_name="issues")
    mint = models.ForeignKey(CorpusMint, on_delete=models.SET_NULL, null=True, blank=True, related_name="issues")
    asset_class = models.CharField(max_length=24, db_index=True)
    title = models.CharField(max_length=280, db_index=True)
    year = models.IntegerField(null=True, blank=True, db_index=True)
    year_start = models.IntegerField(null=True, blank=True)
    year_end = models.IntegerField(null=True, blank=True)
    inscribed_date = models.CharField(max_length=40, blank=True, default="")
    strike_period = models.CharField(max_length=40, blank=True, default="")
    is_bce = models.BooleanField(default=False)
    is_undated = models.BooleanField(default=False)
    mint_mark = models.CharField(max_length=16, blank=True, default="")
    design = models.CharField(max_length=160, blank=True, default="")
    finish = models.CharField(max_length=32, blank=True, default="")
    variant_key = models.CharField(max_length=120, blank=True, default="")
    language = models.CharField(max_length=16, blank=True, default="")
    denomination = models.CharField(max_length=80, blank=True, default="")
    mintage = models.PositiveBigIntegerField(null=True, blank=True)
    is_aggregate = models.BooleanField(default=False)
    catalog_numbers = models.JSONField(default=dict, blank=True)
    source = models.ForeignKey(CorpusSource, on_delete=models.PROTECT, related_name="issues")
    citation_locator = models.CharField(max_length=320, blank=True, default="")
    review_status = models.CharField(max_length=16, default="REVIEWED", db_index=True)
    reviewer = models.CharField(max_length=80, blank=True, default="")
    review_date = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["asset_class", "title"]
        indexes = [
            models.Index(fields=["asset_class", "year"]),
            models.Index(fields=["corpus_type", "year", "mint_mark"]),
        ]

    def __str__(self) -> str:
        return f"{self.title} [{self.issue_id}]"


class CorpusEstimate(models.Model):
    """Estimated values (such as survival) stored strictly apart from factual fields."""

    estimate_id = models.CharField(max_length=40, primary_key=True)
    issue = models.ForeignKey(CorpusIssue, on_delete=models.CASCADE, related_name="estimates")
    estimate_kind = models.CharField(max_length=32, db_index=True)
    value = models.PositiveBigIntegerField()
    estimator = models.CharField(max_length=160)
    estimate_date = models.DateField(null=True, blank=True)
    basis = models.TextField(blank=True, default="")
    source = models.ForeignKey(CorpusSource, on_delete=models.PROTECT, related_name="estimates")
    citation_locator = models.CharField(max_length=320, blank=True, default="")
    review_status = models.CharField(max_length=16, default="REVIEWED", db_index=True)
    reviewer = models.CharField(max_length=80, blank=True, default="")
    review_date = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["issue", "estimate_kind"]

    def __str__(self) -> str:
        return f"{self.issue_id} {self.estimate_kind}={self.value}"


class CorpusAlias(models.Model):
    """Maps legacy ref_keys and retired identifiers to canonical entity IDs."""

    alias_key = models.CharField(max_length=160, primary_key=True)
    canonical_id = models.CharField(max_length=40, db_index=True)
    entity_kind = models.CharField(max_length=24, db_index=True)
    reason = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        ordering = ["alias_key"]

    def __str__(self) -> str:
        return f"{self.alias_key} -> {self.canonical_id}"


class CorpusFieldSource(models.Model):
    """Per-field provenance override for any canonical record."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    record_id = models.CharField(max_length=40, db_index=True)
    field_name = models.CharField(max_length=64)
    source = models.ForeignKey(CorpusSource, on_delete=models.PROTECT, related_name="field_overrides")
    citation_locator = models.CharField(max_length=320, blank=True, default="")
    review_status = models.CharField(max_length=16, default="REVIEWED")
    reviewer = models.CharField(max_length=80, blank=True, default="")
    review_date = models.DateField(null=True, blank=True)

    class Meta:
        unique_together = ("record_id", "field_name")
        ordering = ["record_id", "field_name"]

    def __str__(self) -> str:
        return f"{self.record_id}.{self.field_name} -> {self.source_id}"
