"""Monthly platform Gemini vision allowance (server key, no BYOK).

Reserve one unit with ``select_for_update`` only immediately before a real
platform Gemini HTTP call. Refund inside a locked transaction on provider
failure / 429 / timeout / parse error. A process crash between reserve and
refund can leak at most one unit for that owner/month.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from django.db import transaction
from django.utils import timezone

from apps.accounts.models import PlanTier, User, Workspace, get_user_entitlement_status
from apps.accounts.platform_settings import get_platform_bool, get_platform_setting

logger = logging.getLogger(__name__)

# Launch contract: Free, Plus, Unlimited, Dealer Pro.
PLATFORM_VISION_LIMITS: dict[str, int] = {
    PlanTier.FREE: 10,
    PlanTier.PLUS: 100,
    PlanTier.UNLIMITED: 500,
    PlanTier.DEALER_PRO: 2000,
}

_VISION_BYOK_PROVIDERS = (
    "GEMINI",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GROQ_API_KEY",
    "OPENROUTER_API_KEY",
    "OLLAMA_URL",
)


class PlatformVisionQuotaExceeded(Exception):
    """HTTP 402 when the owner's monthly platform vision allowance is exhausted."""

    def __init__(
        self,
        *,
        detail: str,
        current_usage: int,
        limit: int,
        reset_at: datetime,
        current_tier: str,
    ) -> None:
        super().__init__(detail)
        self.detail = detail
        self.current_usage = current_usage
        self.limit = limit
        self.reset_at = reset_at
        self.current_tier = current_tier


def platform_gemini_api_key() -> str:
    return get_platform_setting("PLATFORM_GEMINI_API_KEY", "").strip()


def platform_gemini_model() -> str:
    configured = get_platform_setting("PLATFORM_GEMINI_MODEL", "").strip()
    if configured:
        return configured
    from apps.vision.services import GEMINI_VISION_MODELS

    return GEMINI_VISION_MODELS[0]


def platform_gemini_configured() -> bool:
    return bool(platform_gemini_api_key())


def current_utc_period(now: datetime | None = None) -> str:
    stamp = now or timezone.now()
    if timezone.is_naive(stamp):
        stamp = timezone.make_aware(stamp, UTC)
    stamp = stamp.astimezone(UTC)
    return f"{stamp.year:04d}-{stamp.month:02d}"


def period_reset_at(period: str) -> datetime:
    year_s, month_s = period.split("-", 1)
    year, month = int(year_s), int(month_s)
    if month == 12:
        nxt = datetime(year + 1, 1, 1, tzinfo=UTC)
    else:
        nxt = datetime(year, month + 1, 1, tzinfo=UTC)
    return nxt


def limit_for_tier(tier: str) -> int:
    return int(PLATFORM_VISION_LIMITS.get(tier, PLATFORM_VISION_LIMITS[PlanTier.FREE]))


def workspace_has_vision_byok(workspace: Workspace) -> bool:
    from apps.accounts.models import ProviderCredential
    from apps.vision.services import _get_secret

    for provider in _VISION_BYOK_PROVIDERS:
        try:
            enum_val = ProviderCredential.Provider[provider]
        except KeyError:
            continue
        if _get_secret(workspace, enum_val):
            return True
    return False


def platform_vision_status_for_owner(owner: User) -> dict[str, Any]:
    """Fields for billing status. Limit/used/reset only when the platform key is set."""
    ent = get_user_entitlement_status(owner)
    enforce = bool(ent["enforce_tiers"])
    key_set = platform_gemini_configured()
    if not key_set:
        return {
            "platform_vision_configured": False,
            "platform_vision_enforced": False,
            "platform_vision_limit": None,
            "platform_vision_used": None,
            "platform_vision_remaining": None,
            "platform_vision_reset_at": None,
        }
    period = current_utc_period()
    limit = limit_for_tier(ent["tier"]) if enforce else None
    from apps.accounts.models import PlatformVisionUsage

    row = PlatformVisionUsage.objects.filter(user=owner, period=period).first()
    used = int(row.used) if row else 0
    remaining = None if limit is None else max(0, limit - used)
    return {
        "platform_vision_configured": True,
        "platform_vision_enforced": enforce,
        "platform_vision_limit": limit,
        "platform_vision_used": used if enforce else used,
        "platform_vision_remaining": remaining,
        "platform_vision_reset_at": period_reset_at(period),
    }


def reserve_platform_vision_unit(owner: User) -> bool:
    """Reserve one monthly unit for ``owner``. Return False when metering is off.

    Raises ``PlatformVisionQuotaExceeded`` when the limit would be exceeded.
    """
    if not get_platform_bool("BILLING_ENFORCE_TIERS", True):
        return False
    if not platform_gemini_configured():
        return False

    ent = get_user_entitlement_status(owner)
    limit = limit_for_tier(ent["tier"])
    period = current_utc_period()
    reset_at = period_reset_at(period)

    from apps.accounts.models import PlatformVisionUsage

    with transaction.atomic():
        row, _ = PlatformVisionUsage.objects.select_for_update().get_or_create(
            user=owner,
            period=period,
            defaults={"used": 0},
        )
        if row.used >= limit:
            raise PlatformVisionQuotaExceeded(
                detail=(
                    f"Your {ent['plan']['name']} plan includes {limit} platform "
                    "vision scans this month. Add a BYOK vision key or upgrade, "
                    "or wait until the allowance resets."
                ),
                current_usage=row.used,
                limit=limit,
                reset_at=reset_at,
                current_tier=ent["tier"],
            )
        row.used += 1
        row.save(update_fields=["used", "updated_at"])
        new_used = row.used
    _maybe_send_low_allowance_email(owner, used=new_used, limit=limit, period=period, reset_at=reset_at)
    return True


def _maybe_send_low_allowance_email(
    owner: User,
    *,
    used: int,
    limit: int,
    period: str,
    reset_at: datetime,
) -> None:
    """Send at most one low-allowance warning email per user per UTC month."""
    if limit <= 0 or not getattr(owner, "email", ""):
        return
    remaining = max(0, limit - used)
    low_threshold = max(2, min(10, limit // 10))
    if remaining > low_threshold:
        return
    from django.conf import settings
    from django.core.cache import cache
    from django.core.mail import send_mail

    cache_key = f"platform_vision_low_warn:{owner.id}:{period}"
    try:
        if not cache.add(cache_key, 1, timeout=35 * 86400):
            return
    except Exception:
        return
    reset_str = reset_at.strftime("%Y-%m-%d")
    subject = "Stacker Stash: Platform AI scan allowance running low"
    body = (
        f"You have {remaining} of {limit} platform AI scans remaining for {period} "
        f"(resets {reset_str} UTC).\n\n"
        "You can view your current usage in Settings -> Plan & Billing, "
        "add a BYOK vision key, or upgrade your plan."
    )
    try:
        send_mail(
            subject,
            body,
            getattr(settings, "DEFAULT_FROM_EMAIL", "noreply@stackerstash.com"),
            [owner.email],
            fail_silently=True,
        )
    except Exception as exc:
        logger.debug("Skipped low-allowance warning email: %s", exc)


def refund_platform_vision_unit(owner: User) -> None:
    """Undo one reserved unit for the current UTC month (locked)."""
    if not get_platform_bool("BILLING_ENFORCE_TIERS", True):
        return
    period = current_utc_period()
    from apps.accounts.models import PlatformVisionUsage

    with transaction.atomic():
        row = (
            PlatformVisionUsage.objects.select_for_update()
            .filter(user=owner, period=period)
            .first()
        )
        if row is None or row.used <= 0:
            return
        row.used -= 1
        row.save(update_fields=["used", "updated_at"])
