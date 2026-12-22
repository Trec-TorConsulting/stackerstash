"""Privacy-safe global collection learning cache + promote path."""

from __future__ import annotations

import hashlib
import logging
import re
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.catalog.collection_models import CollectionLearning, CollectionPack, CollectionPackSlot

logger = logging.getLogger(__name__)

DIRTY_KEYS = frozenset(
    {
        "workspace",
        "workspace_id",
        "user",
        "user_id",
        "item",
        "item_id",
        "photo",
        "photo_id",
        "photos",
        "price",
        "purchase_price",
        "market_value",
        "holdings",
        "quantity",
        "cost_basis",
        "email",
        "owner",
    }
)

PROMOTE_MIN_CONFIDENCE = 0.85
PROMOTE_MIN_VAULT_HITS = 3


def _scrub(payload: dict[str, Any]) -> dict[str, Any]:
    cleaned: dict[str, Any] = {}
    for key, value in (payload or {}).items():
        lk = str(key).lower()
        if lk in DIRTY_KEYS or any(d in lk for d in ("workspace", "user_id", "photo", "price", "holding")):
            continue
        if isinstance(value, dict):
            nested = _scrub(value)
            if nested:
                cleaned[key] = nested
        else:
            cleaned[key] = value
    return cleaned


def assert_clean_payload(payload: dict[str, Any]) -> dict[str, Any]:
    cleaned = _scrub(payload)
    dirty = set((payload or {}).keys()) - set(cleaned.keys())
    # Also reject if nested dirty keys were present
    raw = str(payload or {}).lower()
    for bad in ("workspace_id", "user_id", "purchase_price", "photo_url"):
        if bad in raw and bad not in str(cleaned).lower():
            dirty.add(bad)
    if dirty:
        raise ValueError(f"Learning payload contains forbidden fields: {sorted(dirty)}")
    return cleaned


def item_fingerprint(identity: dict[str, Any]) -> str:
    """Stable fingerprint from factual identity fields only."""
    parts = [
        str(identity.get("category") or "").upper(),
        str(identity.get("series") or identity.get("set_name") or "").strip().lower(),
        str(identity.get("year") or "").strip(),
        str(identity.get("mint_mark") or "").strip().upper(),
        str(identity.get("denomination") or "").strip().lower(),
        str(identity.get("card_number") or "").strip().lower(),
        str(identity.get("set_code") or "").strip().lower(),
    ]
    blob = "|".join(parts)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:40]


def set_cache_key(set_key: str) -> str:
    return f"set:{set_key.strip().lower()}"


def item_cache_key(fingerprint: str) -> str:
    return f"item:{fingerprint}"


def lookup_learning(*, set_key: str | None = None, fingerprint: str | None = None) -> CollectionLearning | None:
    """Dual-key lookup: prefer validating set hit, else item→set."""
    candidates: list[CollectionLearning] = []
    if set_key:
        row = CollectionLearning.objects.filter(cache_key=set_cache_key(set_key)).first()
        if row and _valid_set_payload(row.payload_json):
            candidates.append(row)
    if fingerprint:
        row = CollectionLearning.objects.filter(cache_key=item_cache_key(fingerprint)).first()
        if row and row.set_key:
            candidates.append(row)
    if not candidates:
        return None
    # Fastest validating hit: highest confidence then hit_count
    candidates.sort(key=lambda r: (r.confidence, r.hit_count), reverse=True)
    return record_hit(candidates[0])


def record_hit(row: CollectionLearning, *, new_vault: bool = False) -> CollectionLearning:
    row.hit_count = (row.hit_count or 0) + 1
    if new_vault:
        row.distinct_vault_hits = (row.distinct_vault_hits or 0) + 1
    row.save(update_fields=["hit_count", "distinct_vault_hits", "updated_at"])
    maybe_promote(row)
    return row


@transaction.atomic
def write_set_learning(
    set_key: str,
    slots: list[dict[str, Any]],
    *,
    confidence: float,
    source_name: str = "BYOK_AI",
    category: str = "COIN",
) -> CollectionLearning:
    payload = assert_clean_payload(
        {
            "set_key": set_key,
            "category": category,
            "slots": [
                {
                    "slot_key": s.get("slot_key") or s.get("key") or f"slot-{i}",
                    "label": s.get("label") or s.get("slot_key") or f"Slot {i}",
                    "match_criteria": _scrub(s.get("match_criteria") or s.get("match_criteria_json") or {}),
                }
                for i, s in enumerate(slots)
            ],
        }
    )
    if confidence < 0:
        raise ValueError("confidence must be non-negative")
    key = set_cache_key(set_key)
    row, _ = CollectionLearning.objects.update_or_create(
        cache_key=key,
        defaults={
            "kind": CollectionLearning.Kind.SET,
            "set_key": set_key,
            "payload_json": payload,
            "confidence": float(confidence),
            "source_name": source_name[:80],
        },
    )
    try:
        from apps.catalog.vault_uplift import bump_kb_revision

        bump_kb_revision()
    except Exception as exc:
        logger.debug("KB revision bump skipped: %s", exc)
    return row


@transaction.atomic
def write_item_to_set_learning(
    fingerprint: str,
    set_key: str,
    *,
    confidence: float,
    source_name: str = "BYOK_AI",
) -> CollectionLearning:
    payload = assert_clean_payload({"set_key": set_key, "fingerprint": fingerprint})
    key = item_cache_key(fingerprint)
    row, _ = CollectionLearning.objects.update_or_create(
        cache_key=key,
        defaults={
            "kind": CollectionLearning.Kind.ITEM_TO_SET,
            "set_key": set_key,
            "payload_json": payload,
            "confidence": float(confidence),
            "source_name": source_name[:80],
        },
    )
    try:
        from apps.catalog.vault_uplift import bump_kb_revision

        bump_kb_revision()
    except Exception as exc:
        logger.debug("KB revision bump skipped: %s", exc)
    return row


def _valid_set_payload(payload: dict[str, Any] | None) -> bool:
    if not isinstance(payload, dict):
        return False
    slots = payload.get("slots")
    return isinstance(slots, list) and len(slots) > 0


def maybe_promote(row: CollectionLearning) -> CollectionPack | None:
    if row.kind != CollectionLearning.Kind.SET:
        return None
    if row.promoted_at:
        return CollectionPack.objects.filter(set_key=row.set_key).first()
    if row.confidence < PROMOTE_MIN_CONFIDENCE:
        return None
    if (row.distinct_vault_hits or 0) < PROMOTE_MIN_VAULT_HITS:
        return None
    if not _valid_set_payload(row.payload_json):
        return None
    payload = row.payload_json
    pack, _ = CollectionPack.objects.update_or_create(
        set_key=row.set_key,
        defaults={
            "name": payload.get("name") or row.set_key.replace("-", " ").title(),
            "category": payload.get("category") or CollectionPack.Category.COIN,
            "coverage_tier": CollectionPack.CoverageTier.CORE,
            "provenance": CollectionPack.Provenance.PROMOTED,
            "match_criteria_json": payload.get("match_criteria") or {},
        },
    )
    pack.slots.all().delete()
    for i, slot in enumerate(payload.get("slots") or []):
        CollectionPackSlot.objects.create(
            pack=pack,
            position=i + 1,
            slot_key=re.sub(r"[^a-z0-9-]+", "-", str(slot.get("slot_key") or f"slot-{i}")).strip("-")[:120],
            label=str(slot.get("label") or f"Slot {i + 1}")[:200],
            match_criteria_json=slot.get("match_criteria") or {},
        )
    row.promoted_at = timezone.now()
    row.save(update_fields=["promoted_at", "updated_at"])
    return pack


def lookup_identity_from_learnings(identity: dict[str, Any]) -> dict[str, Any] | None:
    """Return factual identity enrichment from item→set or set cache without AI."""
    if not isinstance(identity, dict):
        return None
    series = str(identity.get("series") or "").strip()
    set_name = str(identity.get("set_name") or "").strip()
    set_code = str(identity.get("set_code") or "").strip()
    has_set_anchor = bool(series or set_name or set_code)
    has_secondary_fact = any(
        str(identity.get(k) or "").strip() for k in ("year", "denomination", "card_number")
    )
    if not (has_set_anchor and has_secondary_fact):
        return None

    fp = item_fingerprint(identity)
    row = CollectionLearning.objects.filter(cache_key=item_cache_key(fp)).first()
    if row and row.set_key and (row.confidence or 0.0) >= PROMOTE_MIN_CONFIDENCE:
        record_hit(row)
        pack = CollectionPack.objects.filter(set_key=row.set_key).first()
        return {
            "provider": "COLLECTION_LEARNING",
            "set_key": row.set_key,
            "set_name": pack.name if pack else row.set_key,
            "confidence": row.confidence,
        }
    if series:
        set_key = re.sub(r"[^a-z0-9]+", "-", series.lower()).strip("-")
        if not set_key:
            return None
        set_row = CollectionLearning.objects.filter(cache_key=set_cache_key(set_key)).first()
        if (
            set_row
            and _valid_set_payload(set_row.payload_json)
            and (set_row.confidence or 0.0) >= PROMOTE_MIN_CONFIDENCE
        ):
            record_hit(set_row)
            return {
                "provider": "COLLECTION_LEARNING",
                "set_key": set_key,
                "confidence": set_row.confidence,
            }
    return None
