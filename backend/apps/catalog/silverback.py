"""Published Silverback silver weights.

Goldback Inc. states that each Silverback contains 1/1,000 troy ounce of silver
(https://www.goldback.com/a-new-silverback-is-coming/). Dealer specifications for
the issued denomination 1 notes (Hades, Hera, Silver Dragons) list 0.001 troy
ounce of .999 fine silver. No other denomination is in that published set.
Unknown denominations stay missing. Do not reuse the Goldback denomination/1000 rule.
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

# Only denominations with a published silver weight. "1" is 1/1000 troy ounce.
SILVERBACK_DENOMINATION_WEIGHTS: dict[str, Decimal] = {
    "1": Decimal("0.001000"),
}

SILVERBACK_PURITY = Decimal("0.999000")

_ONE_DENOM_RE = re.compile(
    r"\b1\s+silverbacks?\b|\b1\s+(?:hades|hera|silver\s+dragons?)\b",
    re.I,
)
_KNOWN_DESIGN_RE = re.compile(r"\b(?:hades|hera|silver\s+dragons?)\b", re.I)
_UNPUBLISHED_DENOM_RE = re.compile(
    r"\b(?:1/4|1/2|100|50|25|10|5|2)\s*(?:silverbacks?|sb)?\b",
    re.I,
)


def is_silverback_text(*parts: str | None) -> bool:
    combined = " ".join(p for p in parts if p).lower()
    return "silverback" in combined


def parse_silverback_denomination(*parts: str | None) -> str | None:
    """Return a published denomination, or None when the note's size is unknown."""
    text = " ".join(p for p in parts if p)
    if not is_silverback_text(text):
        return None
    if _UNPUBLISHED_DENOM_RE.search(text):
        return None
    if _ONE_DENOM_RE.search(text) or _KNOWN_DESIGN_RE.search(text):
        return "1"
    exact = text.strip().lower()
    if exact in {"1", "1 silverback"}:
        return "1"
    return None


def published_silverback_weight_ozt(denom: str | None) -> Decimal | None:
    if not denom:
        return None
    return SILVERBACK_DENOMINATION_WEIGHTS.get(denom)


def normalize_silverback_candidate(candidate: dict[str, Any]) -> dict[str, Any]:
    """Fill category, silver, and purity. Set weight only for a published denomination."""
    parts = (
        str(candidate.get("title") or ""),
        str(candidate.get("series") or ""),
        str(candidate.get("denomination") or ""),
        str(candidate.get("notes") or ""),
    )
    if not is_silverback_text(*parts):
        return candidate

    denom = parse_silverback_denomination(*parts)
    weight = published_silverback_weight_ozt(denom)
    candidate["category"] = "PAPER"
    candidate["metal_type"] = "SILVER"
    candidate["weight_unit"] = "OZ_T"
    candidate["purity"] = float(SILVERBACK_PURITY)
    if not str(candidate.get("mint_or_refiner") or "").strip():
        candidate["mint_or_refiner"] = "Goldback Inc."
    if denom and weight is not None:
        try:
            existing = Decimal(str(candidate.get("weight_value") or 0))
        except Exception:
            existing = Decimal("0")
        if existing <= 0:
            candidate["weight_value"] = float(weight)
            candidate["denomination"] = f"{denom} Silverback"
    return candidate


def apply_published_silverback_weight(item: Any) -> bool:
    """Write the published silver weight onto an item when its denomination is known."""
    parts = (
        getattr(item, "title", "") or "",
        getattr(item, "series", "") or "",
        getattr(item, "denomination", "") or "",
        getattr(item, "notes", "") or "",
    )
    if not is_silverback_text(*parts):
        return False
    weight = published_silverback_weight_ozt(parse_silverback_denomination(*parts))
    if weight is None:
        if str(getattr(item, "metal_type", "") or "") in {"", "NONE"}:
            item.metal_type = "SILVER"
            item.purity = SILVERBACK_PURITY
        return False
    current = getattr(item, "weight_value", None) or Decimal("0")
    if current > 0:
        return False
    item.category = "PAPER"
    item.metal_type = "SILVER"
    item.weight_unit = "OZ_T"
    item.purity = SILVERBACK_PURITY
    item.weight_value = weight
    if not str(getattr(item, "denomination", "") or "").strip():
        item.denomination = "1 Silverback"
    return True
