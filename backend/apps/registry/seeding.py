"""Idempotent seeding of the official flagship registry templates."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.db import transaction

from .models import RegistrySlot, RegistryTemplate
from .seed_data import TEMPLATES


@transaction.atomic
def seed_registry_templates() -> dict[str, Any]:
    """Create or update official templates and mirror into CollectionPack; safe to run repeatedly."""
    from apps.catalog.collection_models import CollectionPack, CollectionPackSlot

    stats = {"templates_created": 0, "templates_updated": 0, "slots_created": 0, "slots_updated": 0, "slots_removed": 0}
    for spec in TEMPLATES:
        template, created = RegistryTemplate.objects.update_or_create(
            slug=spec["slug"],
            defaults={
                "name": spec["name"],
                "category": spec["category"],
                "subcategory": spec.get("subcategory", ""),
                "description": spec["description"],
                "is_official": True,
            },
        )
        stats["templates_created" if created else "templates_updated"] += 1
        existing = {s.position: s for s in template.slots.all()}
        seen: set[int] = set()
        to_create: list[RegistrySlot] = []
        to_update: list[RegistrySlot] = []
        for position, (label, criteria, weight, is_key) in enumerate(spec["slots"], start=1):
            seen.add(position)
            slot = existing.get(position)
            weight_dec = Decimal(str(weight))
            slot_tier = str(criteria.get("slot_tier") or ("KEY_DATE" if is_key else "COMMON")).upper()
            eff_is_key = is_key or slot_tier in {"KEY_DATE", "SEMI_KEY"}
            if slot is None:
                to_create.append(
                    RegistrySlot(
                        template=template,
                        position=position,
                        label=label[:200],
                        match_criteria_json=criteria,
                        weight=weight_dec,
                        is_key_date=eff_is_key,
                        slot_tier=slot_tier,
                    )
                )
                continue
            if (
                slot.label != label[:200]
                or slot.match_criteria_json != criteria
                or slot.weight != weight_dec
                or slot.is_key_date != eff_is_key
                or slot.slot_tier != slot_tier
            ):
                slot.label = label[:200]
                slot.match_criteria_json = criteria
                slot.weight = weight_dec
                slot.is_key_date = eff_is_key
                slot.slot_tier = slot_tier
                to_update.append(slot)
        if to_create:
            RegistrySlot.objects.bulk_create(to_create)
            stats["slots_created"] += len(to_create)
        if to_update:
            RegistrySlot.objects.bulk_update(
                to_update, ["label", "match_criteria_json", "weight", "is_key_date", "slot_tier"]
            )
            stats["slots_updated"] += len(to_update)
        stale = [pos for pos in existing if pos not in seen]
        if stale:
            template.slots.filter(position__in=stale).delete()
            stats["slots_removed"] += len(stale)

        # Mirror canonical template into CollectionPack / CollectionPackSlot so both engines share one source.
        pack_cat = (
            CollectionPack.Category.PAPER
            if spec["category"] == "PAPER"
            else CollectionPack.Category.CARD
            if spec["category"] == "CARD"
            else CollectionPack.Category.COIN
        )
        pack, _ = CollectionPack.objects.update_or_create(
            set_key=spec["slug"],
            defaults={
                "name": spec["name"],
                "category": pack_cat,
                "coverage_tier": CollectionPack.CoverageTier.CORE,
                "provenance": CollectionPack.Provenance.SEEDED,
                "match_criteria_json": {"registry_slug": spec["slug"]},
                "supports_condition_cues": pack_cat == CollectionPack.Category.COIN,
            },
        )
        pack.slots.all().delete()
        CollectionPackSlot.objects.bulk_create([
            CollectionPackSlot(
                pack=pack,
                position=position,
                slot_key=f"pos-{position}",
                label=label[:200],
                slot_tier=str(criteria.get("slot_tier") or ("KEY_DATE" if is_key else "COMMON")).upper(),
                match_criteria_json=criteria,
            )
            for position, (label, criteria, _weight, is_key) in enumerate(spec["slots"], start=1)
        ])
    return stats
