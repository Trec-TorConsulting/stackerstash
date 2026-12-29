"""Decide whether an appraisal still needs a multimodal AI call.

Melt and a same-vault peer median do not close the market gap. An uncovered
raw grade and empty narrative fields do. Empty catalog spec fields never open
an AI gap because catalog facts come exclusively from the corpus or
authoritative catalog providers.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from apps.catalog.models import CollectionItem

_RAW_GRADE_CATEGORIES = {"COIN", "PAPER", "FLIPPER", "ROUND", "CARD"}
_QUOTE_VALUE_KEYS = (
    "market_value",
    "value",
    "median",
    "mid",
    "low_usd",
    "high_usd",
    "price",
    "fmv",
)
_GRADE_RESPONSE_KEYS = (
    "estimated_grade",
    "estimated_grade_range",
    "estimated_grade_rationale",
    "raw_condition",
    "grading_upside_usd",
    "estimated_grade_market_usd",
)


def note_platform_vision_use(*, skipped: bool) -> bool:
    """Single appraisal call site for platform vision metering.

    ``skipped=True`` (coverage gate or appraisal_cache hit) returns False and
    must not consume a unit. ``skipped=False`` means the caller proceeds to AI;
    the unit is reserved only inside the platform Gemini HTTP path when no
    vision BYOK credential resolves.
    """
    return not skipped


def strip_grade_fields(raw: dict[str, Any] | None) -> dict[str, Any]:
    """Drop grade fields so a text-only follow-up cannot replace a covered grade."""
    cleaned = dict(raw or {})
    for key in _GRADE_RESPONSE_KEYS:
        cleaned.pop(key, None)
    return cleaned


def _positive_amount(raw: Any) -> bool:
    if raw in (None, "", 0, "0", "0.00", Decimal("0"), Decimal("0.00")):
        return False
    try:
        return Decimal(str(raw)) > 0
    except Exception:
        return False


def quote_has_market_value(quote: dict[str, Any] | None) -> bool:
    if not isinstance(quote, dict):
        return False
    return any(_positive_amount(quote.get(key)) for key in _QUOTE_VALUE_KEYS)


def _grade_is_open(item: CollectionItem, *, photo_grade_hit: bool) -> bool:
    if photo_grade_hit:
        return False
    if item.grading_service != CollectionItem.GradingService.NONE and str(item.grade or "").strip():
        return False
    provenance = item.specs_provenance if isinstance(item.specs_provenance, dict) else {}
    if provenance.get("estimated_grade") == "USER" and str(item.estimated_grade or "").strip():
        return False
    return (
        item.grading_service == CollectionItem.GradingService.NONE
        and item.category in _RAW_GRADE_CATEGORIES
    )


def _narrative_is_open(item: CollectionItem) -> bool:
    drivers = item.valuation_drivers if isinstance(item.valuation_drivers, list) else []
    if str(item.collectibility_tier or "").strip() and str(item.hold_outlook or "").strip() and drivers:
        return False
    try:
        from apps.valuation.narrative import narrative_is_covered
    except ImportError:
        return True
    return not narrative_is_covered(item)


def coverage_gaps(
    item: CollectionItem,
    *,
    non_melt_quotes: list[dict[str, Any] | None] | None = None,
    like_item_anchor: dict[str, Any] | None = None,
    photo_grade_hit: bool = False,
) -> set[str]:
    """Return the still-open detail names: market, specs, grade, narrative.

    ``like_item_anchor`` is accepted so callers can pass the vault peer median
    and tests can show it does not close the market gap.
    """
    del like_item_anchor  # Peer medians are not an independent market quote.
    gaps: set[str] = set()
    quotes = non_melt_quotes or []
    if not any(quote_has_market_value(quote) for quote in quotes):
        gaps.add("market")
    if _grade_is_open(item, photo_grade_hit=photo_grade_hit):
        gaps.add("grade")
    if _narrative_is_open(item):
        gaps.add("narrative")
    return gaps
