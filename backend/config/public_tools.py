from __future__ import annotations

import secrets
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email as django_validate_email
from django.http import HttpResponse
from django.utils import timezone
from ninja import Router, Schema
from ninja.errors import HttpError

from apps.accounts.auth import enforce_rate_limit
from apps.accounts.email import send_email
from apps.accounts.models import NewsletterSubscriber
from apps.accounts.totp import hash_token
from apps.valuation.models import SpotPriceSnapshot
from apps.valuation.valuation_math import CONSTITUTIONAL_SILVER_FACTORS, constitutional_fine_oz

public_tools_router = Router(tags=["Public Collector Tools"])

PUBLIC_METALS = ("GOLD", "SILVER", "PLATINUM", "PALLADIUM", "COPPER")
GENERIC_SUBSCRIBE_MSG = "Check your email if this address can subscribe."


def _latest_public_spots() -> tuple[dict[str, str], str | None]:
    spots: dict[str, str] = {}
    latest_ts = None
    for metal in PUBLIC_METALS:
        snap = (
            SpotPriceSnapshot.objects.filter(metal_type=metal)
            .order_by("-fetched_at")
            .first()
        )
        if snap is not None:
            spots[metal] = f"{snap.price_usd_per_troy_oz:.4f}"
            if latest_ts is None or snap.fetched_at > latest_ts:
                latest_ts = snap.fetched_at
    return spots, latest_ts.isoformat() if latest_ts else None


@public_tools_router.get("/spots")
def get_public_spots(request, response: HttpResponse):
    enforce_rate_limit(request, "public_spots")
    spots, as_of = _latest_public_spots()
    response["Cache-Control"] = "public, max-age=60"
    return {
        "spots": spots,
        "as_of": as_of,
        "currency": "USD",
    }


@public_tools_router.get("/junk-silver")
def get_public_junk_silver(request, preset: str = "US_90_CIRC", face: str = "10"):
    enforce_rate_limit(request, "public_junk_silver")
    preset_key = (preset or "").strip().upper()
    if preset_key not in CONSTITUTIONAL_SILVER_FACTORS:
        raise HttpError(400, f"Unsupported constitutional preset: {preset_key}")
    try:
        face_dec = Decimal(str(face))
    except (InvalidOperation, ValueError) as exc:
        raise HttpError(400, "Face value must be a valid positive number.") from exc
    if face_dec <= 0 or face_dec > Decimal("1000000"):
        raise HttpError(400, "Face value must be greater than 0 and at most 1,000,000.")

    fine_oz = constitutional_fine_oz(face_dec, preset_key)
    spots, as_of = _latest_public_spots()
    silver_spot_str = spots.get("SILVER")
    melt_usd: str | None = None
    if silver_spot_str is not None:
        melt_usd = f"{(fine_oz * Decimal(silver_spot_str)):.2f}"
    return {
        "preset": preset_key,
        "face_value_usd": f"{face_dec:.2f}",
        "fine_oz": f"{fine_oz:.4f}",
        "silver_spot_usd": silver_spot_str,
        "melt_value_usd": melt_usd,
        "as_of": as_of,
        "is_estimate": True,
        "factors": {k: str(v) for k, v in CONSTITUTIONAL_SILVER_FACTORS.items()},
    }


class NewsletterSubscribeIn(Schema):
    email: str


@public_tools_router.post("/newsletter/subscribe")
def subscribe_newsletter(request, payload: NewsletterSubscribeIn):
    enforce_rate_limit(request, "public_newsletter")
    if not getattr(settings, "RESEND_API_KEY", ""):
        raise HttpError(503, "Newsletter signup is currently unavailable.")

    email = (payload.email or "").strip().lower()
    try:
        django_validate_email(email)
    except ValidationError as exc:
        raise HttpError(400, "Valid email is required.") from exc

    now = timezone.now()
    sub = NewsletterSubscriber.objects.filter(email=email).first()
    if sub is not None and sub.status == NewsletterSubscriber.Status.SUBSCRIBED:
        return {"detail": GENERIC_SUBSCRIBE_MSG}

    if (
        sub is not None
        and sub.last_confirm_sent_at is not None
        and (now - sub.last_confirm_sent_at) < timedelta(hours=1)
    ):
        return {"detail": GENERIC_SUBSCRIBE_MSG}

    raw_confirm = secrets.token_urlsafe(32)
    raw_unsub = secrets.token_urlsafe(32)
    base_url = getattr(settings, "APP_BASE_URL", "https://stackerstash.com").rstrip("/")
    confirm_url = f"{base_url}/newsletter/confirm?token={raw_confirm}"
    unsub_url = f"{base_url}/newsletter/unsubscribe?token={raw_unsub}"

    ok = send_email(
        to=email,
        subject="Confirm your Stacker Stash newsletter subscription",
        text=(
            "Please confirm your subscription to Stacker Stash updates by opening this link:\n\n"
            f"{confirm_url}\n\n"
            f"If you did not request this, you can ignore this email or unsubscribe here: {unsub_url}\n"
        ),
    )
    if not ok:
        raise HttpError(503, "Newsletter confirmation email could not be sent right now.")

    if sub is None:
        NewsletterSubscriber.objects.create(
            email=email,
            status=NewsletterSubscriber.Status.PENDING,
            confirm_token_hash=hash_token(raw_confirm),
            unsubscribe_token_hash=hash_token(raw_unsub),
            last_confirm_sent_at=now,
        )
    else:
        sub.status = NewsletterSubscriber.Status.PENDING
        sub.confirm_token_hash = hash_token(raw_confirm)
        sub.unsubscribe_token_hash = hash_token(raw_unsub)
        sub.last_confirm_sent_at = now
        sub.save(
            update_fields=[
                "status",
                "confirm_token_hash",
                "unsubscribe_token_hash",
                "last_confirm_sent_at",
                "updated_at",
            ]
        )

    return {"detail": GENERIC_SUBSCRIBE_MSG}


@public_tools_router.get("/newsletter/confirm")
def confirm_newsletter(request, token: str | None = None):
    enforce_rate_limit(request, "public_newsletter_confirm")
    cleaned = (token or "").strip()
    if not cleaned:
        raise HttpError(400, "Confirmation token is required.")
    sub = NewsletterSubscriber.objects.filter(confirm_token_hash=hash_token(cleaned)).first()
    if sub is None:
        raise HttpError(400, "Invalid or expired confirmation link.")
    if sub.status == NewsletterSubscriber.Status.SUBSCRIBED:
        return {"status": "subscribed", "already_confirmed": True, "detail": "Subscription is already confirmed."}
    sub.status = NewsletterSubscriber.Status.SUBSCRIBED
    sub.confirmed_at = timezone.now()
    sub.save(update_fields=["status", "confirmed_at", "updated_at"])
    return {"status": "subscribed", "already_confirmed": False, "detail": "Subscription confirmed."}


@public_tools_router.get("/newsletter/unsubscribe")
def unsubscribe_newsletter(request, token: str | None = None):
    enforce_rate_limit(request, "public_newsletter_unsub")
    cleaned = (token or "").strip()
    if not cleaned:
        raise HttpError(400, "Unsubscribe token is required.")
    sub = NewsletterSubscriber.objects.filter(unsubscribe_token_hash=hash_token(cleaned)).first()
    if sub is None:
        raise HttpError(400, "Invalid unsubscribe link.")
    sub.status = NewsletterSubscriber.Status.UNSUBSCRIBED
    sub.unsubscribed_at = timezone.now()
    sub.confirm_token_hash = ""  # nosec B105
    sub.save(update_fields=["status", "unsubscribed_at", "confirm_token_hash", "updated_at"])
    return {"status": "unsubscribed", "detail": "You have been unsubscribed."}
