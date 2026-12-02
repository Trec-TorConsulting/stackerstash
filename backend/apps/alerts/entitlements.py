"""Tier gating for alert rules (Free = 2 active push/email rules; PLUS+ unlimited + webhooks)."""

from __future__ import annotations

from apps.accounts.models import PlanLimitExceeded, PlanTier, User, get_user_entitlement_status

from .models import AlertRule

FREE_ACTIVE_ALERT_LIMIT = 2


def _is_free_enforced(ent: dict) -> bool:
    return bool(ent["enforce_tiers"]) and ent["tier"] == PlanTier.FREE


def webhooks_allowed(user: User) -> bool:
    return not _is_free_enforced(get_user_entitlement_status(user))


def active_rule_count(user: User, *, exclude_rule_id=None) -> int:
    qs = AlertRule.objects.filter(user=user, is_active=True)
    if exclude_rule_id is not None:
        qs = qs.exclude(id=exclude_rule_id)
    return qs.count()


def assert_can_activate_rule(user: User, *, channels: list[str], exclude_rule_id=None) -> None:
    """Raise `PlanLimitExceeded` (HTTP 402) if the rule would violate the user's tier."""
    ent = get_user_entitlement_status(user)
    if not _is_free_enforced(ent):
        return
    if AlertRule.Channel.WEBHOOK in channels:
        raise PlanLimitExceeded(
            detail="Webhook alerts require a Plus or Unlimited plan. Upgrade to enable webhooks.",
            limit_type="alert_webhooks",
            current_usage=0,
            limit=0,
            current_tier=ent["tier"],
        )
    used = active_rule_count(user, exclude_rule_id=exclude_rule_id)
    if used + 1 > FREE_ACTIVE_ALERT_LIMIT:
        raise PlanLimitExceeded(
            detail=(
                f"Your Free plan includes up to {FREE_ACTIVE_ALERT_LIMIT} active alert rules. "
                "Upgrade to Plus for unlimited alerts and webhooks."
            ),
            limit_type="alert_rules",
            current_usage=used,
            limit=FREE_ACTIVE_ALERT_LIMIT,
            current_tier=ent["tier"],
        )
