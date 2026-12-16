"""Collection completeness engine over static packs + global learnings."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from apps.catalog.collection_learning import (
    lookup_learning,
    set_cache_key,
    write_set_learning,
)
from apps.catalog.collection_models import CollectionLearning, CollectionPack, CollectionPackSlot
from apps.catalog.models import CollectionItem


def _norm(s: str | None) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", _norm(s)).strip("-")


def _item_matches_slot(item: CollectionItem, criteria: dict[str, Any]) -> bool:
    if not criteria:
        return False
    year = criteria.get("year")
    if year is not None and str(item.year or "") != str(year):
        return False
    mint = criteria.get("mint_mark")
    if mint is not None and _norm(item.mint_mark) != _norm(str(mint)):
        return False
    series = criteria.get("series")
    if series and _norm(series) not in _norm(item.series) and _norm(series) not in _norm(item.title):
        return False
    denomination = criteria.get("denomination")
    if denomination and _norm(denomination) not in _norm(getattr(item, "denomination", None) or item.title):
        return False
    card_number = criteria.get("card_number")
    if card_number is not None and str(card_number) not in _norm(item.title) and str(card_number) not in _norm(item.series):
        return False
    set_code = criteria.get("set_code")
    if set_code and _norm(set_code) not in _norm(item.series) and _norm(set_code) not in _norm(item.title):
        return False
    label_match = criteria.get("label_match") or criteria.get("label")
    if label_match and _norm(str(label_match)) not in _norm(item.title) and year is None and mint is None:
        return False
    return True


def _infer_set_keys_for_item(item: CollectionItem) -> list[str]:
    keys: list[str] = []
    series = (item.series or "").strip()
    if series:
        keys.append(_slug(series))
    # Slabs map via underlying identity title/series
    if item.category == CollectionItem.Category.SLAB and series:
        keys.append(_slug(series))
    title = _norm(item.title)
    for pack in CollectionPack.objects.all().only("set_key", "match_criteria_json", "name"):
        crit = pack.match_criteria_json or {}
        series_c = crit.get("series")
        if series_c and _norm(series_c) in title:
            keys.append(pack.set_key)
        elif _norm(pack.name) in title:
            keys.append(pack.set_key)
    # Learning item→set
    from apps.catalog.collection_learning import item_fingerprint, item_cache_key

    fp = item_fingerprint(
        {
            "category": item.category,
            "series": item.series,
            "year": item.year,
            "mint_mark": item.mint_mark,
            "denomination": item.denomination,
        }
    )
    learn = CollectionLearning.objects.filter(cache_key=item_cache_key(fp)).first()
    if learn and learn.set_key:
        keys.append(learn.set_key)
    # dedupe
    seen: set[str] = set()
    out: list[str] = []
    for k in keys:
        if k and k not in seen:
            seen.add(k)
            out.append(k)
    return out


def _slots_for_set(set_key: str) -> tuple[list[dict[str, Any]], str, str]:
    """Return (slots, source, coverage_tier)."""
    pack = CollectionPack.objects.filter(set_key=set_key).prefetch_related("slots").first()
    if pack:
        slots = [
            {
                "slot_key": s.slot_key,
                "label": s.label,
                "match_criteria": s.match_criteria_json or {},
            }
            for s in pack.slots.all()
        ]
        return slots, "static", pack.coverage_tier
    learn = lookup_learning(set_key=set_key)
    if learn and isinstance(learn.payload_json, dict):
        slots = learn.payload_json.get("slots") or []
        return list(slots), "learning", "CORE"
    return [], "unknown", "CATALOG_LIMITED"


def _majority_condition(items: list[CollectionItem]) -> str | None:
    grades = [(_norm(i.grade) or _norm(getattr(i, "condition", None))) for i in items]
    grades = [g for g in grades if g]
    if not grades:
        return None
    common, count = Counter(grades).most_common(1)[0]
    if count * 2 > len(items) and common:
        return common
    return None


def build_collection_completeness(
    workspace,
    *,
    allow_byok_learning: bool = False,
    retry_unknown: bool = False,
) -> dict[str, Any]:
    items = list(
        CollectionItem.objects.filter(workspace=workspace)
        .exclude(status=CollectionItem.Status.SOLD)
        .exclude(ownership_type=CollectionItem.OwnershipType.CONSIGNED_IN)
    )
    started: dict[str, list[CollectionItem]] = {}
    for item in items:
        for key in _infer_set_keys_for_item(item):
            started.setdefault(key, []).append(item)

    collections: list[dict[str, Any]] = []
    unknown_sets: list[str] = []

    for set_key, owned_items in started.items():
        slots, source, coverage = _slots_for_set(set_key)
        if not slots:
            unknown_sets.append(set_key)
            collections.append(
                {
                    "set_key": set_key,
                    "name": set_key.replace("-", " ").title(),
                    "owned": len(owned_items),
                    "total": 0,
                    "progress": 0.0,
                    "missing": [],
                    "status": "unknown_gaps",
                    "source": source,
                    "coverage_tier": coverage,
                    "condition_cue": None,
                }
            )
            continue

        pack = CollectionPack.objects.filter(set_key=set_key).first()
        condition_cue = None
        if pack and pack.supports_condition_cues:
            condition_cue = _majority_condition(owned_items)

        owned_keys: set[str] = set()
        missing: list[dict[str, str]] = []
        for slot in slots:
            criteria = slot.get("match_criteria") or slot.get("match_criteria_json") or {}
            label = str(slot.get("label") or slot.get("slot_key") or "")
            slot_key = str(slot.get("slot_key") or label)
            matched = any(_item_matches_slot(it, criteria) for it in owned_items)
            if not matched and criteria.get("label"):
                matched = any(_norm(criteria["label"]) in _norm(it.title) for it in owned_items)
            if matched:
                owned_keys.add(slot_key)
            else:
                missing.append({"slot_key": slot_key, "label": label})

        total = len(slots)
        owned_n = len(owned_keys)
        progress = round(owned_n / total, 4) if total else 0.0
        status = "complete" if owned_n >= total else "partial"
        if coverage == CollectionPack.CoverageTier.CATALOG_LIMITED:
            status = "catalog_limited" if status != "complete" else status

        collections.append(
            {
                "set_key": set_key,
                "name": (pack.name if pack else set_key.replace("-", " ").title()),
                "owned": owned_n,
                "total": total,
                "progress": progress,
                "missing": missing,
                "status": status,
                "source": source,
                "coverage_tier": coverage,
                "condition_cue": condition_cue,
            }
        )

    # BYOK learning for unknown sets (once); warm cache for next caller
    if allow_byok_learning and unknown_sets:
        for set_key in list(unknown_sets):
            if not retry_unknown and CollectionLearning.objects.filter(cache_key=set_cache_key(set_key)).exists():
                continue
            # Placeholder structured learning without multimodal call in unit path:
            # real BYOK AI hook is optional; tests inject via write_set_learning.
            # Here we only attempt if a callable provider is configured.
            learned = _try_byok_set_learning(workspace, set_key, started.get(set_key) or [])
            if learned:
                # refresh that collection entry
                collections = [c for c in collections if c["set_key"] != set_key]
                slots, source, coverage = _slots_for_set(set_key)
                owned_items = started.get(set_key) or []
                owned_keys = set()
                missing = []
                for slot in slots:
                    criteria = slot.get("match_criteria") or {}
                    label = str(slot.get("label") or "")
                    slot_key = str(slot.get("slot_key") or label)
                    if any(_item_matches_slot(it, criteria) for it in owned_items):
                        owned_keys.add(slot_key)
                    else:
                        missing.append({"slot_key": slot_key, "label": label})
                total = len(slots)
                owned_n = len(owned_keys)
                collections.append(
                    {
                        "set_key": set_key,
                        "name": set_key.replace("-", " ").title(),
                        "owned": owned_n,
                        "total": total,
                        "progress": round(owned_n / total, 4) if total else 0.0,
                        "missing": missing,
                        "status": "partial" if owned_n < total else "complete",
                        "source": source,
                        "coverage_tier": coverage,
                        "condition_cue": None,
                    }
                )

    collections.sort(key=lambda c: (-c["progress"], c["name"]))
    return {
        "collections": collections,
        "started_count": len(collections),
        "unknown_set_keys": unknown_sets,
    }


def _try_byok_set_learning(workspace, set_key: str, owned_items: list[CollectionItem]) -> bool:
    """Invoke BYOK AI once for unknown set; returns True if cache written.

    Uses apps.vision learning hook when available; otherwise no-op (unknown stays).
    """
    try:
        from apps.catalog.collection_byok import learn_set_checklist_with_byok
    except ImportError:
        return False
    try:
        slots = learn_set_checklist_with_byok(workspace, set_key, owned_items)
    except Exception:
        return False
    if not slots:
        return False
    write_set_learning(set_key, slots, confidence=0.9, category="COIN")
    return True


def seed_core_collection_packs() -> int:
    """Idempotent CORE seeds for primary identify categories."""
    seeds: list[dict[str, Any]] = [
        {
            "set_key": "lincoln-wheat-cents",
            "name": "Lincoln Wheat Cents (sample CORE)",
            "category": CollectionPack.Category.COIN,
            "supports_condition_cues": True,
            "match_criteria_json": {"series": "Lincoln Wheat"},
            "slots": [
                {"slot_key": "1909-p", "label": "1909", "year": "1909", "mint_mark": ""},
                {"slot_key": "1909-s", "label": "1909-S", "year": "1909", "mint_mark": "S"},
                {"slot_key": "1909-vdb", "label": "1909 VDB", "year": "1909", "mint_mark": "", "series": "Lincoln Wheat"},
                {"slot_key": "1910-p", "label": "1910", "year": "1910", "mint_mark": ""},
                {"slot_key": "1910-s", "label": "1910-S", "year": "1910", "mint_mark": "S"},
            ],
        },
        {
            "set_key": "morgan-dollars-sample",
            "name": "Morgan Dollars (sample CORE)",
            "category": CollectionPack.Category.COIN,
            "supports_condition_cues": True,
            "match_criteria_json": {"series": "Morgan"},
            "slots": [
                {"slot_key": "1878-p", "label": "1878", "year": "1878", "mint_mark": ""},
                {"slot_key": "1878-s", "label": "1878-S", "year": "1878", "mint_mark": "S"},
                {"slot_key": "1879-p", "label": "1879", "year": "1879", "mint_mark": ""},
                {"slot_key": "1881-s", "label": "1881-S", "year": "1881", "mint_mark": "S"},
                {"slot_key": "1921-p", "label": "1921", "year": "1921", "mint_mark": ""},
            ],
        },
        {
            "set_key": "american-silver-eagle",
            "name": "American Silver Eagles (sample)",
            "category": CollectionPack.Category.BULLION,
            "match_criteria_json": {"series": "American Silver Eagle"},
            "slots": [
                {"slot_key": "1986", "label": "1986 ASE", "year": "1986", "series": "American Silver Eagle"},
                {"slot_key": "2024", "label": "2024 ASE", "year": "2024", "series": "American Silver Eagle"},
            ],
        },
        {
            "set_key": "goldbacks-sample",
            "name": "Goldbacks (sample)",
            "category": CollectionPack.Category.PAPER,
            "match_criteria_json": {"series": "Goldback"},
            "slots": [
                {"slot_key": "1", "label": "1 Goldback", "denomination": "1", "series": "Goldback"},
                {"slot_key": "5", "label": "5 Goldback", "denomination": "5", "series": "Goldback"},
                {"slot_key": "10", "label": "10 Goldback", "denomination": "10", "series": "Goldback"},
            ],
        },
        {
            "set_key": "pokemon-base-sample",
            "name": "Pokémon Base Set (sample)",
            "category": CollectionPack.Category.CARD,
            "match_criteria_json": {"set_code": "base1", "series": "Base"},
            "slots": [
                {"slot_key": "4", "label": "Charizard #4", "card_number": "4", "set_code": "base1"},
                {"slot_key": "25", "label": "Pikachu #25", "card_number": "25", "set_code": "base1"},
            ],
        },
        {
            "set_key": "frack-goldbacks-sample",
            "name": "Frack / Aurum sample",
            "category": CollectionPack.Category.FRACK,
            "match_criteria_json": {"series": "Frack"},
            "slots": [
                {"slot_key": "1-1000", "label": "1/1000 oz Frack", "label_match": "1/1000"},
                {"slot_key": "1-100", "label": "1/100 oz Frack", "label_match": "1/100"},
            ],
        },
    ]
    created = 0
    for seed in seeds:
        pack, was_created = CollectionPack.objects.update_or_create(
            set_key=seed["set_key"],
            defaults={
                "name": seed["name"],
                "category": seed["category"],
                "coverage_tier": CollectionPack.CoverageTier.CORE,
                "provenance": CollectionPack.Provenance.SEEDED,
                "match_criteria_json": seed.get("match_criteria_json") or {},
                "supports_condition_cues": seed.get("supports_condition_cues", False),
            },
        )
        if was_created:
            created += 1
        pack.slots.all().delete()
        for i, slot in enumerate(seed["slots"]):
            criteria = {k: v for k, v in slot.items() if k not in ("slot_key", "label")}
            CollectionPackSlot.objects.create(
                pack=pack,
                position=i + 1,
                slot_key=slot["slot_key"],
                label=slot["label"],
                match_criteria_json=criteria,
            )
    return created
