"""Deterministic collectibility tier, drivers, hold outlook, and catalog title."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from apps.catalog.models import CollectionItem

_BULLION_BAND = Decimal("1.15")
_NUMISMATIC_MULTIPLE = Decimal("2")


def narrative_is_covered(item: CollectionItem) -> bool:
    drivers = item.valuation_drivers if isinstance(item.valuation_drivers, list) else []
    return bool(
        str(item.collectibility_tier or "").strip()
        and str(item.hold_outlook or "").strip()
        and drivers
    )


def rule_collectibility_tier(
    item: CollectionItem,
    market: Decimal | None,
    melt: Decimal,
) -> str:
    if item.is_key_date:
        return CollectionItem.CollectibilityTier.KEY_DATE_COLLECTIBLE
    paper_card = item.category == CollectionItem.Category.CARD and not (
        item.fine_troy_oz and item.fine_troy_oz > 0
    )
    if paper_card:
        return CollectionItem.CollectibilityTier.NUMISMATIC
    metal_card = item.category == CollectionItem.Category.CARD and item.fine_troy_oz and item.fine_troy_oz > 0
    bullion_shape = item.category in {CollectionItem.Category.BAR, CollectionItem.Category.ROUND} or metal_card
    if bullion_shape and melt > 0 and market is not None and market <= (melt * _BULLION_BAND):
        return CollectionItem.CollectibilityTier.BULLION
    if melt <= 0 or (market is not None and melt > 0 and market > melt * _NUMISMATIC_MULTIPLE):
        return CollectionItem.CollectibilityTier.NUMISMATIC
    if melt > 0 and market is not None and market > melt * _BULLION_BAND:
        return CollectionItem.CollectibilityTier.SEMI_NUMISMATIC
    if melt > 0:
        return CollectionItem.CollectibilityTier.BULLION
    return CollectionItem.CollectibilityTier.NUMISMATIC


def rule_drivers(
    *,
    melt: Decimal,
    market_quotes: list[tuple[str, Any]],
    key_date: bool = False,
    grade: str = "",
) -> list[str]:
    drivers: list[str] = []
    if melt and melt > 0:
        drivers.append(f"Live metal melt floor: ${melt:.2f}.")
    for label, quote in market_quotes:
        amount = _amount(quote)
        if amount is not None:
            drivers.append(f"{label}: ${amount}.")
    if key_date:
        drivers.append("Corpus key date.")
    if grade:
        drivers.append(f"Certified grade {grade}.")
    return drivers[:6]


def rule_hold_outlook(tier: str, grading_upside: Decimal | None) -> str:
    if tier == CollectionItem.CollectibilityTier.BULLION:
        text = "Value tracks precious-metal spot prices closely; high bullion liquidity."
    elif tier == CollectionItem.CollectibilityTier.KEY_DATE_COLLECTIBLE:
        text = "Key date. Hold for long-term numismatic demand."
    else:
        text = "Carries collector premium above melt; hold for numismatic demand."
    if isinstance(grading_upside, (int, float, Decimal)) and not isinstance(grading_upside, bool):
        return f"{text} Grading ROI is ${grading_upside:.2f}."
    return f"{text} Grading upside is unknown."


def build_rule_title(item: CollectionItem) -> str:
    year = str(item.year or "").strip()
    mint = str(item.mint_mark or "").strip()
    parts: list[str] = []
    if year and mint:
        parts.append(f"{year}-{mint}")
    elif year:
        parts.append(year)
    label = str(item.series or item.denomination or "").strip()
    if label:
        parts.append(label)
    grade = str(item.grade or "").strip()
    if grade:
        parts.append(grade)
    return " ".join(parts)[:200]


def prime_rule_narrative(
    item: CollectionItem,
    *,
    melt: Decimal,
    market: Decimal | None,
    market_quotes: list[tuple[str, Any]],
) -> None:
    """Fill empty narrative fields so the AI gate can see them as covered."""
    if narrative_is_covered(item):
        return
    tier = rule_collectibility_tier(item, market, melt)
    drivers = rule_drivers(
        melt=melt,
        market_quotes=market_quotes,
        key_date=bool(item.is_key_date),
        grade=str(item.grade or ""),
    )
    if not drivers:
        drivers = ["No separate market quote yet."]
    item.collectibility_tier = tier
    item.valuation_drivers = drivers
    item.hold_outlook = rule_hold_outlook(tier, item.grading_upside_usd)


def finalize_narrative(
    item: CollectionItem,
    *,
    melt: Decimal,
    market: Decimal | None,
    market_quotes: list[tuple[str, Any]],
    ai_raw: dict[str, Any] | None,
    base_drivers: list[str] | None = None,
) -> tuple[str, list[str], str]:
    tier = rule_collectibility_tier(item, market, melt)
    rules = rule_drivers(
        melt=melt,
        market_quotes=market_quotes,
        key_date=bool(item.is_key_date),
        grade=str(item.grade or ""),
    )
    drivers = [str(driver).strip() for driver in (base_drivers or []) if str(driver).strip()]
    for driver in rules:
        if driver not in drivers and len(drivers) < 6:
            drivers.append(driver)
    if not drivers:
        drivers = ["No separate market quote yet."]
    if ai_raw and str(ai_raw.get("hold_outlook") or "").strip():
        outlook = str(ai_raw.get("hold_outlook")).strip()
    else:
        outlook = rule_hold_outlook(tier, item.grading_upside_usd)
    return tier, drivers[:6], outlook


def _amount(quote: Any) -> Decimal | None:
    if not isinstance(quote, dict):
        return None
    for key in ("market_value", "value", "median", "mid_usd", "low_usd"):
        raw = quote.get(key)
        if raw in (None, ""):
            continue
        try:
            amount = Decimal(str(raw))
        except Exception:
            continue
        if amount > 0:
            return amount.quantize(Decimal("0.01"))
    return None
