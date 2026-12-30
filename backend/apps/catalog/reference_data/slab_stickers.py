"""Reference loader and normalization helpers for secondary slab verification stickers."""

from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
from typing import Any

_SLAB_STICKERS_PATH = Path(__file__).resolve().with_name("slab_stickers.json")


@lru_cache(maxsize=1)
def load_slab_sticker_catalog() -> dict[str, dict[str, Any]]:
    """Load secondary slab sticker reference entries keyed by canonical service code."""
    with _SLAB_STICKERS_PATH.open("r", encoding="utf-8") as fh:
        raw = json.load(fh)
    out: dict[str, dict[str, Any]] = {}
    for entry in raw.get("stickers") or []:
        svc = str(entry.get("service") or "").strip().upper()
        if svc:
            out[svc] = dict(entry)
    return out


def get_slab_sticker_info(service: str) -> dict[str, Any] | None:
    """Return reference metadata for a secondary slab sticker service."""
    return load_slab_sticker_catalog().get(str(service or "").strip().upper())


def normalize_slab_stickers(
    raw_stickers: Any,
    *,
    cac_sticker: str | None = None,
) -> tuple[list[dict[str, Any]], str]:
    """
    Normalize a list of secondary slab stickers and synchronize ``cac_sticker``.

    Returns ``(normalized_stickers, synchronized_cac_sticker)``.
    """
    catalog = load_slab_sticker_catalog()
    normalized: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    if isinstance(raw_stickers, list):
        for entry in raw_stickers:
            if not isinstance(entry, dict):
                continue
            svc = str(entry.get("service") or "").strip().upper()
            if not svc:
                continue
            meta = catalog.get(svc)
            tiers = [str(t).upper() for t in (meta.get("tiers") or [])] if meta else []
            tier = str(entry.get("tier") or (tiers[0] if tiers else "STANDARD")).strip().upper()
            if tiers and tier not in tiers:
                tier = tiers[0]
            source = str(entry.get("source") or "OCR").strip().upper()
            try:
                conf = float(entry.get("confidence") if entry.get("confidence") is not None else 0.85)
            except (TypeError, ValueError):
                conf = 0.85
            conf = max(0.0, min(1.0, round(conf, 3)))
            key = (svc, tier)
            if key in seen:
                continue
            seen.add(key)
            item: dict[str, Any] = {
                "service": svc,
                "tier": tier,
                "source": source,
                "confidence": conf,
            }
            if meta:
                item["name"] = meta["name"]
                item["market_impact"] = meta["market_impact"]
                comp_q = (meta.get("comp_qualifiers") or {}).get(tier)
                if comp_q:
                    item["comp_qualifier"] = comp_q
            normalized.append(item)

    cac_val = str(cac_sticker or "NONE").strip().upper()
    if cac_val not in {"NONE", "GREEN", "GOLD"}:
        cac_val = "NONE"

    cac_entries = [s for s in normalized if s["service"] == "CAC"]
    if cac_entries and cac_val == "NONE":
        tier = cac_entries[0]["tier"]
        if tier in {"GREEN", "GOLD"}:
            cac_val = tier
    elif cac_val in {"GREEN", "GOLD"} and not cac_entries:
        meta = catalog.get("CAC") or {}
        normalized.insert(
            0,
            {
                "service": "CAC",
                "tier": cac_val,
                "source": "USER",
                "confidence": 1.0,
                "name": meta.get("name", "Certified Acceptance Corporation (CAC)"),
                "market_impact": meta.get("market_impact", "HIGH"),
                "comp_qualifier": (meta.get("comp_qualifiers") or {}).get(cac_val, "CAC"),
            },
        )

    return normalized, cac_val
