"""Tier gating for portfolio history and the allocation planner (Free: 1M/3M only; PLUS+: everything)."""

from __future__ import annotations

from apps.accounts.models import PlanLimitExceeded, PlanTier, User, get_user_entitlement_status

from .analytics import FREE_HISTORY_RANGES


def _is_free_enforced(ent: dict) -> bool:
    return bool(ent["enforce_tiers"]) and ent["tier"] == PlanTier.FREE


def assert_can_view_history_range(user: User, range_key: str) -> None:
    """Raise `PlanLimitExceeded` (HTTP 402) when a Free user asks for `1Y`/`ALL` history."""
    if range_key in FREE_HISTORY_RANGES:
        return
    ent = get_user_entitlement_status(user)
    if _is_free_enforced(ent):
        raise PlanLimitExceeded(
            detail=f"The {range_key} portfolio history requires a Plus or Unlimited plan. Upgrade to unlock.",
            limit_type="valuation_history",
            current_usage=0,
            limit=0,
            current_tier=ent["tier"],
        )


def assert_can_use_allocation_planner(user: User) -> None:
    """Raise `PlanLimitExceeded` (HTTP 402) when a Free user opens the rebalance planner."""
    ent = get_user_entitlement_status(user)
    if _is_free_enforced(ent):
        raise PlanLimitExceeded(
            detail="The target allocation and GSR swap planner requires a Plus or Unlimited plan.",
            limit_type="allocation_planner",
            current_usage=0,
            limit=0,
            current_tier=ent["tier"],
        )
