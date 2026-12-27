"""Static collection packs and deployment-wide privacy-safe learning cache."""

from __future__ import annotations

import uuid

from django.db import models


class CollectionPack(models.Model):
    """Facts-only set/checklist definition (CORE static or promoted learning)."""

    class Category(models.TextChoices):
        COIN = "COIN", "Coins"
        BULLION = "BULLION", "Bullion"
        PAPER = "PAPER", "Paper / Goldback"
        CARD = "CARD", "Trading Cards"
        FRACK = "FRACK", "Frack / Fractional"
        SLAB = "SLAB", "Graded Slab Identity"

    class CoverageTier(models.TextChoices):
        CORE = "CORE", "Core"
        EXTENDED = "EXTENDED", "Extended"
        CATALOG_LIMITED = "CATALOG_LIMITED", "Catalog limited"

    class Provenance(models.TextChoices):
        SEEDED = "SEEDED", "Seeded"
        PROMOTED = "PROMOTED", "Promoted learning"
        OPERATOR = "OPERATOR", "Operator"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    set_key = models.SlugField(max_length=120, unique=True)
    name = models.CharField(max_length=200)
    category = models.CharField(max_length=16, choices=Category.choices, default=Category.COIN)
    coverage_tier = models.CharField(
        max_length=24, choices=CoverageTier.choices, default=CoverageTier.CORE
    )
    provenance = models.CharField(
        max_length=16, choices=Provenance.choices, default=Provenance.SEEDED
    )
    match_criteria_json = models.JSONField(default=dict, blank=True)
    supports_condition_cues = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.set_key}: {self.name}"


class CollectionPackSlot(models.Model):
    """One checklist slot inside a CollectionPack."""

    class SlotTier(models.TextChoices):
        KEY_DATE = "KEY_DATE", "Key Date"
        SEMI_KEY = "SEMI_KEY", "Semi-Key"
        COMMON = "COMMON", "Common"
        VARIETY = "VARIETY", "Variety"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    pack = models.ForeignKey(CollectionPack, on_delete=models.CASCADE, related_name="slots")
    position = models.PositiveIntegerField()
    slot_key = models.SlugField(max_length=120)
    label = models.CharField(max_length=200)
    slot_tier = models.CharField(
        max_length=16, choices=SlotTier.choices, default=SlotTier.COMMON
    )
    match_criteria_json = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["pack", "position"]
        constraints = [
            models.UniqueConstraint(fields=["pack", "position"], name="uniq_collection_pack_slot_pos"),
            models.UniqueConstraint(fields=["pack", "slot_key"], name="uniq_collection_pack_slot_key"),
        ]

    def __str__(self) -> str:
        return f"{self.pack.set_key}#{self.position} {self.label}"


class CollectionLearning(models.Model):
    """Deployment-wide privacy-safe set or item→set learning row (no vault/user/PII)."""

    class Kind(models.TextChoices):
        SET = "SET", "Set checklist"
        ITEM_TO_SET = "ITEM_TO_SET", "Item fingerprint → set"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = models.CharField(max_length=16, choices=Kind.choices)
    cache_key = models.CharField(max_length=240, unique=True, db_index=True)
    set_key = models.SlugField(max_length=120, blank=True, default="", db_index=True)
    payload_json = models.JSONField(default=dict, blank=True)
    confidence = models.FloatField(default=0.0)
    hit_count = models.PositiveIntegerField(default=0)
    distinct_vault_hits = models.PositiveIntegerField(default=0)
    source_name = models.CharField(max_length=80, blank=True, default="BYOK_AI")
    promoted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return f"{self.kind}:{self.cache_key}"
