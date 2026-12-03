"""Tier gating for Form 8949 / Schedule D exports (Unlimited, Dealer Pro and Dedicated tiers)."""

from __future__ import annotations

from apps.accounts.models import PlanLimitExceeded, PlanTier, User, get_user_entitlement_status

EXPORT_TIERS = frozenset({PlanTier.UNLIMITED, PlanTier.DEALER_PRO, PlanTier.DEDICATED})


def form_8949_export_allowed(user: User) -> bool:
    ent = get_user_entitlement_status(user)
    return (not ent["enforce_tiers"]) or ent["tier"] in EXPORT_TIERS


def assert_can_export_form_8949(user: User) -> None:
    """Raise `PlanLimitExceeded` (HTTP 402) when the user's tier does not include tax exports."""
    ent = get_user_entitlement_status(user)
    if (not ent["enforce_tiers"]) or ent["tier"] in EXPORT_TIERS:
        return
    raise PlanLimitExceeded(
        detail="Form 8949 / Schedule D exports require an Unlimited or Dedicated plan.",
        limit_type="tax_export",
        current_usage=0,
        limit=0,
        current_tier=ent["tier"],
    )
