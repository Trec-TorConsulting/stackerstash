"""Tier gating: Free = 1 album + basic Want-List; PLUS+ = unlimited albums, "What If?", want-list alerts."""

from __future__ import annotations

from apps.accounts.models import PlanLimitExceeded, PlanTier, User, get_user_entitlement_status

from .models import UserAlbumSet

FREE_ALBUM_LIMIT = 1


def _is_free_enforced(ent: dict) -> bool:
    return bool(ent["enforce_tiers"]) and ent["tier"] == PlanTier.FREE


def want_alerts_allowed(user: User) -> bool:
    return not _is_free_enforced(get_user_entitlement_status(user))


def album_count(user: User) -> int:
    return UserAlbumSet.objects.filter(user=user).count()


def assert_can_create_album(user: User) -> None:
    """Raise `PlanLimitExceeded` (HTTP 402) when a Free user already owns their one starter album."""
    ent = get_user_entitlement_status(user)
    if not _is_free_enforced(ent):
        return
    used = album_count(user)
    if used + 1 > FREE_ALBUM_LIMIT:
        raise PlanLimitExceeded(
            detail=(
                f"Your Free plan includes {FREE_ALBUM_LIMIT} starter album. "
                "Upgrade to Plus for unlimited albums and the full registry engine."
            ),
            limit_type="registry_albums",
            current_usage=used,
            limit=FREE_ALBUM_LIMIT,
            current_tier=ent["tier"],
        )


def assert_can_use_what_if(user: User) -> None:
    ent = get_user_entitlement_status(user)
    if _is_free_enforced(ent):
        raise PlanLimitExceeded(
            detail='The "What If?" upgrade simulator requires a Plus or Unlimited plan.',
            limit_type="registry_what_if",
            current_usage=0,
            limit=0,
            current_tier=ent["tier"],
        )


def assert_can_enable_want_alerts(user: User) -> None:
    ent = get_user_entitlement_status(user)
    if _is_free_enforced(ent):
        raise PlanLimitExceeded(
            detail="Automated want-list price alerts require a Plus or Unlimited plan.",
            limit_type="wantlist_alerts",
            current_usage=0,
            limit=0,
            current_tier=ent["tier"],
        )
