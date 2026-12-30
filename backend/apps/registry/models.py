from __future__ import annotations

import uuid
from typing import Any

from django.conf import settings
from django.db import models

from apps.accounts.models import Workspace
from apps.catalog.models import CollectionItem


class RegistryTemplate(models.Model):
    """Canonical (seeded) album / registry set definition, e.g. `Dansco 7070 US Type Set`."""

    class Category(models.TextChoices):
        COIN = "COIN", "Coins"
        PAPER = "PAPER", "Paper Currency"
        CARD = "CARD", "Trading Cards"

    class Subcategory(models.TextChoices):
        US_TYPE = "US_TYPE", "U.S. Type Sets"
        US_CENTS = "US_CENTS", "U.S. Cents & Copper"
        US_NICKELS = "US_NICKELS", "U.S. Nickels"
        US_DIMES = "US_DIMES", "U.S. Dimes"
        US_QUARTERS = "US_QUARTERS", "U.S. Quarters"
        US_HALVES = "US_HALVES", "U.S. Half Dollars"
        US_DOLLARS = "US_DOLLARS", "U.S. Dollars"
        BULLION = "BULLION", "Sovereign Bullion"
        CURRENCY = "CURRENCY", "Paper Currency & Goldbacks"
        WORLD = "WORLD", "World Coins"
        CARDS = "CARDS", "Trading Cards"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    slug = models.SlugField(max_length=80, unique=True)
    name = models.CharField(max_length=160)
    category = models.CharField(max_length=16, choices=Category.choices, default=Category.COIN)
    subcategory = models.CharField(max_length=32, choices=Subcategory.choices, blank=True, default="")
    description = models.CharField(max_length=500, blank=True, default="")
    is_official = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class RegistrySlot(models.Model):
    """One checklist position of a `RegistryTemplate` plus its item-matching criteria."""

    class SlotTier(models.TextChoices):
        KEY_DATE = "KEY_DATE", "Key Date"
        SEMI_KEY = "SEMI_KEY", "Semi-Key"
        COMMON = "COMMON", "Common"
        VARIETY = "VARIETY", "Variety"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    template = models.ForeignKey(RegistryTemplate, on_delete=models.CASCADE, related_name="slots")
    position = models.PositiveIntegerField()
    label = models.CharField(max_length=200)
    match_criteria_json = models.JSONField(default=dict, blank=True)
    weight = models.DecimalField(max_digits=6, decimal_places=2, default=1)
    is_key_date = models.BooleanField(default=False)
    slot_tier = models.CharField(
        max_length=16, choices=SlotTier.choices, default=SlotTier.COMMON
    )

    class Meta:
        ordering = ["template", "position"]
        constraints = [
            models.UniqueConstraint(fields=["template", "position"], name="uniq_registry_slot_position"),
        ]

    def __str__(self) -> str:
        return f"{self.template.slug}#{self.position} {self.label}"


class UserAlbumSet(models.Model):
    """A user's album built from a template, or from a custom slot list (`template` is null)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="album_sets")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="album_sets")
    template = models.ForeignKey(
        RegistryTemplate, null=True, blank=True, on_delete=models.SET_NULL, related_name="album_sets"
    )
    name = models.CharField(max_length=160)
    custom_slots_json = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.name

    def slot_definitions(self) -> list[dict[str, Any]]:
        """Uniform slot dicts for template-backed and custom albums."""
        if self.template_id:
            return [
                {
                    "position": s.position,
                    "label": s.label,
                    "match_criteria": dict(s.match_criteria_json or {}),
                    "weight": float(s.weight),
                    "is_key_date": s.is_key_date,
                    "slot_tier": s.slot_tier,
                    "slot_id": s.id,
                }
                for s in self.template.slots.all()
            ]
        out: list[dict[str, Any]] = []
        for idx, raw in enumerate(self.custom_slots_json or [], start=1):
            out.append(
                {
                    "position": int(raw.get("position") or idx),
                    "label": str(raw.get("label") or f"Slot {idx}"),
                    "match_criteria": dict(raw.get("match_criteria") or {}),
                    "weight": float(raw.get("weight") or 1),
                    "is_key_date": bool(raw.get("is_key_date", False)),
                    "slot_id": None,
                }
            )
        return out


class AlbumSlotAssignment(models.Model):
    """Maps a vault item to an album slot without moving it out of its physical container."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    album_set = models.ForeignKey(UserAlbumSet, on_delete=models.CASCADE, related_name="assignments")
    slot = models.ForeignKey(
        RegistrySlot, null=True, blank=True, on_delete=models.SET_NULL, related_name="assignments"
    )
    position = models.PositiveIntegerField()
    item = models.ForeignKey(
        CollectionItem, null=True, blank=True, on_delete=models.SET_NULL, related_name="album_assignments"
    )
    manual_override = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["album_set", "position"]
        constraints = [
            models.UniqueConstraint(fields=["album_set", "position"], name="uniq_album_slot_position"),
        ]


class WantListItem(models.Model):
    """A wanted coin/note/card with optional target price + grade and marketplace alerting."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="want_list_items")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="want_list_items")
    title_query = models.CharField(max_length=200)
    max_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    min_grade = models.CharField(max_length=32, blank=True, default="")
    grading_service = models.CharField(
        max_length=16,
        choices=CollectionItem.GradingService.choices,
        blank=True,
        default="",
    )
    auto_alert = models.BooleanField(default=False, db_index=True)
    source_album = models.ForeignKey(
        UserAlbumSet, null=True, blank=True, on_delete=models.SET_NULL, related_name="want_list_items"
    )
    source_position = models.PositiveIntegerField(null=True, blank=True)
    notes = models.CharField(max_length=500, blank=True, default="")
    is_fulfilled = models.BooleanField(default=False)
    last_checked_at = models.DateTimeField(null=True, blank=True)
    last_alert_at = models.DateTimeField(null=True, blank=True)
    last_match_title = models.CharField(max_length=300, blank=True, default="")
    last_match_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    last_match_url = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["workspace", "is_fulfilled"])]

    def __str__(self) -> str:
        return self.title_query
