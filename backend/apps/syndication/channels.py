"""Channel catalog (tier gates + fee schedule) and the tier-enforcement helpers for syndication."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from apps.accounts.models import (
    PLAN_CATALOG,
    PlanLimitExceeded,
    PlanTier,
    User,
    get_user_entitlement_status,
    require_tier,
    tier_includes,
)

CENT = Decimal("0.01")

# Channel codes
WHATNOT_CSV = "WHATNOT_CSV"
EBAY_CSV = "EBAY_CSV"
HIBID_ZIP = "HIBID_ZIP"
REDDIT_PMSFORSALE = "REDDIT_PMSFORSALE"
EBAY_API = "EBAY_API"
SHOPIFY = "SHOPIFY"


@dataclass(frozen=True)
class ChannelSpec:
    code: str
    label: str
    kind: str  # "FILE" (CSV / ZIP / Markdown) or "API" (OAuth push)
    min_tier: str
    fee_pct: Decimal
    fee_fixed: Decimal
    fee_note: str
    connection_channel: str | None = None  # ChannelConnection.Channel for API kinds


CHANNELS: dict[str, ChannelSpec] = {
    WHATNOT_CSV: ChannelSpec(
        WHATNOT_CSV, "Whatnot Bulk CSV", "FILE", PlanTier.UNLIMITED,
        Decimal("6.9"), Decimal("0"), "~6.9% Whatnot selling fee",
    ),
    EBAY_CSV: ChannelSpec(
        EBAY_CSV, "eBay Seller Hub CSV", "FILE", PlanTier.UNLIMITED,
        Decimal("13.25"), Decimal("0.30"), "~13.25% final value fee + $0.30 per order",
    ),
    REDDIT_PMSFORSALE: ChannelSpec(
        REDDIT_PMSFORSALE, "r/pmsforsale Post", "FILE", PlanTier.UNLIMITED,
        Decimal("0"), Decimal("0"), "No platform fee (payment-method fees vary)",
    ),
    HIBID_ZIP: ChannelSpec(
        HIBID_ZIP, "HiBid / LiveAuctioneers ZIP", "FILE", PlanTier.DEALER_PRO,
        Decimal("0"), Decimal("0"), "Auction-house commission varies; set your own estimate",
    ),
    EBAY_API: ChannelSpec(
        EBAY_API, "eBay API Sync", "API", PlanTier.DEALER_PRO,
        Decimal("13.25"), Decimal("0.30"), "~13.25% final value fee + $0.30 per order", "EBAY",
    ),
    SHOPIFY: ChannelSpec(
        SHOPIFY, "Shopify Sync", "API", PlanTier.DEALER_PRO,
        Decimal("2.9"), Decimal("0.30"), "~2.9% + $0.30 payment processing", "SHOPIFY",
    ),
}


class UnknownChannel(ValueError):
    """Raised for an unsupported channel code (HTTP 400)."""


def get_channel(code: str) -> ChannelSpec:
    spec = CHANNELS.get((code or "").upper())
    if spec is None:
        raise UnknownChannel(f"Unsupported channel '{code}'.")
    return spec


def assert_channel_access(user: User, channel: str) -> ChannelSpec:
    """Raise `PlanLimitExceeded` (HTTP 402) unless `user`'s plan includes `channel`.

    CSV / r/pmsforsale require UNLIMITED+; HiBid ZIP and live API sync require DEALER_PRO+.
    Respects `BILLING_ENFORCE_TIERS`.
    """
    spec = get_channel(channel)
    require_tier(user, spec.min_tier, feature=f"{spec.label} export")
    return spec


def channel_accessible(user: User, spec: ChannelSpec) -> bool:
    ent = get_user_entitlement_status(user)
    return (not ent["enforce_tiers"]) or tier_includes(ent["tier"], spec.min_tier)


def required_tier_label(spec: ChannelSpec) -> str:
    return str(PLAN_CATALOG.get(spec.min_tier, {}).get("name", spec.min_tier))


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def estimate_fee(spec: ChannelSpec, gross: Decimal, *, fee_pct_override: Decimal | None = None) -> Decimal:
    """Estimated marketplace fee on a line total (`pct * gross + fixed`), never negative."""
    pct = spec.fee_pct if fee_pct_override is None else max(Decimal("0"), fee_pct_override)
    if gross <= 0:
        return Decimal("0.00")
    return _money(gross * pct / Decimal("100") + spec.fee_fixed)


def preview_line(
    spec: ChannelSpec,
    *,
    unit_price: Decimal,
    quantity: int,
    cost_basis: Decimal | None,
    fee_pct_override: Decimal | None = None,
) -> dict[str, Any]:
    gross = _money(unit_price * quantity)
    fee = estimate_fee(spec, gross, fee_pct_override=fee_pct_override)
    net = _money(gross - fee)
    profit = _money(net - cost_basis) if cost_basis is not None else None
    return {"gross": gross, "fee": fee, "net_proceeds": net, "net_profit": profit}


__all__ = [
    "CHANNELS", "ChannelSpec", "PlanLimitExceeded", "UnknownChannel", "assert_channel_access",
    "channel_accessible", "estimate_fee", "get_channel", "preview_line", "required_tier_label",
]
