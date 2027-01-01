import uuid

from django.db import models


class ReleaseSource(models.Model):
    """Configured mint, private producer, or numismatic feed source for release ingestion."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    slug = models.SlugField(max_length=80, unique=True)
    name = models.CharField(max_length=160)
    producer_slug = models.SlugField(max_length=80, db_index=True)
    producer_name = models.CharField(max_length=160)
    adapter_key = models.CharField(max_length=64)
    feed_url = models.URLField(max_length=500)
    website_url = models.URLField(max_length=500, blank=True, default="")
    is_enabled = models.BooleanField(default=True, db_index=True)
    default_category = models.CharField(max_length=32, default="bullion")
    metadata = models.JSONField(default=dict, blank=True)
    last_synced_at = models.DateTimeField(null=True, blank=True)
    last_status = models.CharField(max_length=24, blank=True, default="")
    last_error = models.TextField(blank=True, default="")
    consecutive_failures = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.adapter_key})"


class UpcomingRelease(models.Model):
    """Normalized upcoming, announced, or recently launched coin/bullion/currency release."""

    class Status(models.TextChoices):
        UPCOMING = "upcoming", "Upcoming"
        RELEASED = "released", "Recently Released"
        ANNOUNCED = "announced", "Announced"

    class Category(models.TextChoices):
        GOLD = "gold", "Gold"
        SILVER = "silver", "Silver"
        PLATINUM = "platinum", "Platinum"
        PALLADIUM = "palladium", "Palladium"
        COPPER = "copper", "Copper"
        CURRENCY = "currency", "Paper Currency / Goldbacks"
        COIN = "coin", "Numismatic Coin"
        BULLION = "bullion", "Bullion"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source = models.ForeignKey(
        ReleaseSource,
        on_delete=models.CASCADE,
        related_name="releases",
    )
    external_id = models.CharField(max_length=255)
    dedup_key = models.CharField(max_length=255, blank=True, default="", db_index=True)
    producer_slug = models.SlugField(max_length=80, db_index=True)
    producer_name = models.CharField(max_length=160)
    title = models.CharField(max_length=300)
    summary = models.TextField(blank=True, default="")
    category = models.CharField(
        max_length=32,
        choices=Category.choices,
        default=Category.BULLION,
        db_index=True,
    )
    metal = models.CharField(max_length=32, blank=True, default="", db_index=True)
    tags = models.JSONField(default=list, blank=True)
    release_date = models.DateField(null=True, blank=True, db_index=True)
    release_date_label = models.CharField(max_length=80, blank=True, default="")
    status = models.CharField(
        max_length=24,
        choices=Status.choices,
        default=Status.ANNOUNCED,
        db_index=True,
    )
    mintage_limit = models.CharField(max_length=80, blank=True, default="")
    issue_price = models.CharField(max_length=80, blank=True, default="")
    source_url = models.URLField(max_length=600)
    image_url = models.URLField(max_length=600, blank=True, default="")
    published_at = models.DateTimeField(null=True, blank=True)
    discovered_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["release_date", "-discovered_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["source", "external_id"],
                name="uniq_release_source_external_id",
            ),
        ]
        indexes = [
            models.Index(fields=["status", "release_date"]),
            models.Index(fields=["producer_slug", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.producer_name}: {self.title}"


class ReleaseSyncRun(models.Model):
    """Audit log for each multi-source release ingestion run."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    triggered_by = models.CharField(max_length=32, default="schedule")
    sources_total = models.PositiveIntegerField(default=0)
    sources_succeeded = models.PositiveIntegerField(default=0)
    sources_failed = models.PositiveIntegerField(default=0)
    items_created = models.PositiveIntegerField(default=0)
    items_updated = models.PositiveIntegerField(default=0)
    source_results = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["-started_at"]

    def __str__(self) -> str:
        return f"ReleaseSyncRun({self.triggered_by}, {self.started_at:%Y-%m-%d %H:%M})"
