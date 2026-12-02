"""Pure valuation helpers: FX conversion, liquidation (buyback spread) math, constitutional silver.

All canonical prices are stored in USD; conversion/spread logic is applied at read time.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

SUPPORTED_CURRENCIES: tuple[str, ...] = (
    "USD",
    "CAD",
    "EUR",
    "GBP",
    "AUD",
    "CHF",
    "JPY",
    "SGD",
    "MXN",
    "NZD",
    "HKD",
    "NOK",
    "SEK",
    "INR",
    "ZAR",
)

VALUATION_MODE_RETAIL = "RETAIL"
VALUATION_MODE_LIQUIDATION = "LIQUIDATION"
VALUATION_MODES: tuple[str, ...] = (VALUATION_MODE_RETAIL, VALUATION_MODE_LIQUIDATION)

# Workspace-level default buyback spreads, expressed in percent (-3.0 == -3%).
# Metal keys apply to bullion (melt-driven); NUMISMATIC applies to market-valued (non-bullion) items.
DEFAULT_BUYBACK_SPREADS: dict[str, str] = {
    "GOLD": "-1.5",
    "SILVER": "-3.0",
    "PLATINUM": "-3.0",
    "PALLADIUM": "-3.0",
    "COPPER": "-10.0",
    "NUMISMATIC": "-15.0",
}

# Constitutional / junk silver fine troy ounces per $1.00 face value.
US_90_CIRC = Decimal("0.715")
US_90_UNC = Decimal("0.7234")
US_40_KENNEDY = Decimal("0.295")
US_35_WAR_NICKEL = Decimal("0.05626")
CA_80_SILVER = Decimal("0.60")

CONSTITUTIONAL_SILVER_FACTORS: dict[str, Decimal] = {
    "US_90_CIRC": US_90_CIRC,
    "US_90_UNC": US_90_UNC,
    "US_40_KENNEDY": US_40_KENNEDY,
    "US_35_WAR_NICKEL": US_35_WAR_NICKEL,
    "CA_80_SILVER": CA_80_SILVER,
}

CONSTITUTIONAL_SILVER_PRESETS: list[dict[str, Any]] = [
    {
        "key": "US_90_CIRC",
        "label": "US 90% Circulated",
        "silver_oz_per_dollar_face": str(US_90_CIRC),
        "purity": "0.900000",
        "country": "United States",
        "title": "90% Silver Constitutional Coins (Circulated)",
    },
    {
        "key": "US_90_UNC",
        "label": "US 90% Uncirculated",
        "silver_oz_per_dollar_face": str(US_90_UNC),
        "purity": "0.900000",
        "country": "United States",
        "title": "90% Silver Constitutional Coins (Uncirculated)",
    },
    {
        "key": "US_40_KENNEDY",
        "label": "US 40% Kennedy Half Dollars",
        "silver_oz_per_dollar_face": str(US_40_KENNEDY),
        "purity": "0.400000",
        "country": "United States",
        "title": "40% Silver Kennedy Half Dollars",
    },
    {
        "key": "US_35_WAR_NICKEL",
        "label": "US 35% War Nickels",
        "silver_oz_per_dollar_face": str(US_35_WAR_NICKEL),
        "purity": "0.350000",
        "country": "United States",
        "title": "35% Silver War Nickels",
    },
    {
        "key": "CA_80_SILVER",
        "label": "Canadian 80% Silver",
        "silver_oz_per_dollar_face": str(CA_80_SILVER),
        "purity": "0.800000",
        "country": "Canada",
        "title": "80% Silver Canadian Coins",
    },
]

_CENT = Decimal("0.01")


def normalize_currency(raw: str | None) -> str:
    cur = (raw or "USD").strip().upper()
    return cur if cur in SUPPORTED_CURRENCIES else "USD"


def is_supported_currency(raw: str | None) -> bool:
    return (raw or "").strip().upper() in SUPPORTED_CURRENCIES


def quantize_money(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


def convert_usd(amount: Decimal | None, rate: Decimal) -> Decimal | None:
    """Convert a USD amount into the quote currency using USD->quote `rate`."""
    if amount is None:
        return None
    return quantize_money(Decimal(amount) * rate)


def apply_spread(value: Decimal, spread_pct: Decimal | str | int | float) -> Decimal:
    """Return `max(value * (1 + spread_pct/100), 0)` quantized to cents."""
    pct = Decimal(str(spread_pct))
    adjusted = Decimal(value) * (Decimal("1") + pct / Decimal("100"))
    return quantize_money(max(adjusted, Decimal("0")))


def workspace_spread_for(spreads: dict[str, Any] | None, key: str) -> Decimal:
    merged = dict(DEFAULT_BUYBACK_SPREADS)
    if spreads:
        merged.update({str(k).upper(): v for k, v in spreads.items() if v is not None})
    raw = merged.get(key, DEFAULT_BUYBACK_SPREADS.get(key, "0"))
    try:
        return Decimal(str(raw))
    except Exception:
        return Decimal(DEFAULT_BUYBACK_SPREADS.get(key, "0"))


def is_bullion_item(item: Any) -> bool:
    """Melt-driven item: has a metal type and is bullion-tier or valued at spot melt."""
    if item.metal_type in ("", "NONE"):
        return False
    return item.collectibility_tier in ("", "BULLION") or item.valuation_source == "SPOT_MELT"


def effective_spread_pct(item: Any, workspace_spreads: dict[str, Any] | None) -> Decimal:
    """Per-item override wins; otherwise workspace default for the metal/numismatic bucket."""
    override = getattr(item, "buyback_spread_pct", None)
    if override is not None:
        return Decimal(override)
    if is_bullion_item(item):
        return workspace_spread_for(workspace_spreads, item.metal_type)
    return workspace_spread_for(workspace_spreads, "NUMISMATIC")


def liquidation_value_unit(item: Any, workspace_spreads: dict[str, Any] | None = None) -> Decimal:
    """Per-unit immediate wholesale bid in USD.

    Bullion: melt * (1 + spread). Non-bullion: market * (1 + spread).
    """
    spread = effective_spread_pct(item, workspace_spreads)
    base = item.melt_value_unit if is_bullion_item(item) else item.market_value_unit
    return apply_spread(Decimal(base), spread)


def valuation_unit_usd(item: Any, mode: str, workspace_spreads: dict[str, Any] | None = None) -> Decimal:
    if mode == VALUATION_MODE_LIQUIDATION:
        return liquidation_value_unit(item, workspace_spreads)
    return Decimal(item.market_value_unit)


def constitutional_fine_oz(face_value: Decimal | str | float, preset_key: str) -> Decimal:
    """Fine troy ounces for `face_value` dollars of the given constitutional preset."""
    factor = CONSTITUTIONAL_SILVER_FACTORS.get(preset_key)
    if factor is None:
        raise KeyError(preset_key)
    return (Decimal(str(face_value)) * factor).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def constitutional_x_face(silver_spot_usd: Decimal | str | float, preset_key: str) -> Decimal:
    """Melt multiple of face value ("X x Face") at the given silver spot."""
    factor = CONSTITUTIONAL_SILVER_FACTORS[preset_key]
    return (Decimal(str(silver_spot_usd)) * factor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
