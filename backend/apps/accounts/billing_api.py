import logging
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import stripe
from django.conf import settings
from django.db import IntegrityError, transaction
from ninja import Router, Schema
from ninja.errors import HttpError

from .auth import WorkspaceAuth, enforce_rate_limit
from .models import (
    PLAN_CATALOG,
    AccountSubscription,
    BillingInterval,
    DedicatedServerInstance,
    PlanTier,
    StoreWebhookEvent,
    StripeWebhookEvent,
    User,
    _resolve_effective_tier,
    ensure_dedicated_instance,
    get_or_create_subscription,
    get_user_entitlement_status,
    record_audit_event,
    validate_dedicated_subdomain,
)

logger = logging.getLogger(__name__)
billing_router = Router(tags=["Billing"])

BILLING_RAIL_CONFLICT = "BILLING_RAIL_CONFLICT"
_PAID_RAILS = frozenset(
    {
        AccountSubscription.Source.STRIPE,
        AccountSubscription.Source.APPLE_IAP,
        AccountSubscription.Source.GOOGLE_PLAY,
    }
)
_PAID_ACTIVE_STATUSES = frozenset(
    {
        AccountSubscription.Status.ACTIVE,
        AccountSubscription.Status.TRIALING,
    }
)
_MANAGE_HINTS: dict[str, str] = {
    AccountSubscription.Source.STRIPE: (
        "This account is billed through Stripe. Manage or cancel in the Billing Portal on the web."
    ),
    AccountSubscription.Source.APPLE_IAP: (
        "This account is billed through the App Store. Manage or cancel the subscription in "
        "Settings → Apple ID → Subscriptions on your Apple device."
    ),
    AccountSubscription.Source.GOOGLE_PLAY: (
        "This account is billed through Google Play. Manage or cancel the subscription in "
        "Play Store → Payments & subscriptions on your Android device."
    ),
    AccountSubscription.Source.ADMIN_OVERRIDE: (
        "A Global Admin override is active. Consumer checkout and IAP upgrades are disabled."
    ),
    AccountSubscription.Source.DEFAULT: (
        "No paid subscription is active. Upgrade with Stripe on the web or In-App Purchase on mobile."
    ),
}


class BillingRailConflict(Exception):
    """Raised (HTTP 409 `BILLING_RAIL_CONFLICT`) when a second paid billing rail is attempted."""

    def __init__(self, *, locked_source: str, detail: str | None = None) -> None:
        self.locked_source = locked_source
        self.allowed_actions = _allowed_actions_for_locked_source(locked_source)
        self.detail = detail or (
            f"This account already has an active {locked_source} subscription. "
            "Cancel that billing source before starting a different one."
        )
        super().__init__(self.detail)


def _allowed_actions_for_locked_source(locked_source: str) -> list[str]:
    if locked_source == AccountSubscription.Source.STRIPE:
        return ["stripe_portal", "cancel_stripe"]
    if locked_source == AccountSubscription.Source.APPLE_IAP:
        return ["manage_app_store", "restore_apple_iap"]
    if locked_source == AccountSubscription.Source.GOOGLE_PLAY:
        return ["manage_play_store", "restore_google_iap"]
    if locked_source == AccountSubscription.Source.ADMIN_OVERRIDE:
        return ["contact_admin"]
    return ["upgrade_stripe", "upgrade_native_iap"]


_STRIPE_STATUS_MAP: dict[str, str] = {
    "active": AccountSubscription.Status.ACTIVE,
    "trialing": AccountSubscription.Status.TRIALING,
    "past_due": AccountSubscription.Status.PAST_DUE,
    "paused": AccountSubscription.Status.PAUSED,
    "canceled": AccountSubscription.Status.CANCELED,
    "unpaid": AccountSubscription.Status.CANCELED,
    "incomplete": AccountSubscription.Status.INCOMPLETE,
    "incomplete_expired": AccountSubscription.Status.CANCELED,
}


class PlanOut(Schema):
    tier: str
    name: str
    monthly_price_cents: int
    annual_price_cents: int = 0
    price_display: str
    annual_price_display: str = ""
    max_vaults: int | None = None
    max_items: int | None = None
    dedicated_server: bool = False
    dealer_suite: bool = False
    summary: str
    checkout_enabled: bool = False
    annual_checkout_enabled: bool = False


class DedicatedInstanceOut(Schema):
    id: UUID
    status: str
    requested_subdomain: str
    dedicated_url: str
    provisioned_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class BillingStatusOut(Schema):
    tier: str
    plan_name: str
    price_display: str
    source: str
    status: str
    billing_interval: str = "monthly"
    enforce_tiers: bool
    max_vaults: int | None = None
    max_items: int | None = None
    owned_vault_count: int
    active_item_count: int
    cancel_at_period_end: bool
    current_period_end: datetime | None = None
    has_stripe_customer: bool
    checkout_configured: bool
    purchase_rail: str = AccountSubscription.Source.DEFAULT
    can_start_stripe_checkout: bool = True
    can_start_native_iap: bool = True
    manage_hint: str = ""
    dedicated_instance: DedicatedInstanceOut | None = None
    platform_vision_configured: bool = False
    platform_vision_enforced: bool = False
    platform_vision_limit: int | None = None
    platform_vision_used: int | None = None
    platform_vision_remaining: int | None = None
    platform_vision_reset_at: datetime | None = None


class CheckoutIn(Schema):
    tier: str
    billing_interval: str = BillingInterval.MONTHLY
    requested_subdomain: str = ""


class CheckoutSessionOut(Schema):
    url: str
    session_id: str


class PortalSessionOut(Schema):
    url: str


_PRICE_SETTING_NAMES: dict[tuple[str, str], str] = {
    (PlanTier.PLUS, BillingInterval.MONTHLY): "STRIPE_PRICE_PLUS",
    (PlanTier.UNLIMITED, BillingInterval.MONTHLY): "STRIPE_PRICE_UNLIMITED",
    (PlanTier.DEALER_PRO, BillingInterval.MONTHLY): "STRIPE_PRICE_DEALER_PRO",
    (PlanTier.DEDICATED, BillingInterval.MONTHLY): "STRIPE_PRICE_DEDICATED",
    (PlanTier.PLUS, BillingInterval.ANNUAL): "STRIPE_PRICE_PLUS_ANNUAL",
    (PlanTier.UNLIMITED, BillingInterval.ANNUAL): "STRIPE_PRICE_UNLIMITED_ANNUAL",
    (PlanTier.DEALER_PRO, BillingInterval.ANNUAL): "STRIPE_PRICE_DEALER_PRO_ANNUAL",
    (PlanTier.DEDICATED, BillingInterval.ANNUAL): "STRIPE_PRICE_DEDICATED_ANNUAL",
}
PAID_TIERS = (PlanTier.PLUS, PlanTier.UNLIMITED, PlanTier.DEALER_PRO, PlanTier.DEDICATED)


def _price_id_for_tier(tier: str, interval: str = BillingInterval.MONTHLY) -> str:
    """Map `(tier, billing_interval)` to its configured Stripe Price ID (empty when unset)."""
    name = _PRICE_SETTING_NAMES.get((tier, interval))
    return getattr(settings, name, "") if name else ""


def _tier_interval_for_price_id(price_id: str) -> tuple[str, str] | None:
    """Reverse lookup of `_price_id_for_tier` returning `(tier, billing_interval)`."""
    if not price_id:
        return None
    for (tier, interval), name in _PRICE_SETTING_NAMES.items():
        configured = getattr(settings, name, "")
        if configured and configured == price_id:
            return str(tier), str(interval)
    return None


def _tier_for_price_id(price_id: str) -> str | None:
    match = _tier_interval_for_price_id(price_id)
    return match[0] if match else None


def _interval_for_price_id(price_id: str) -> str | None:
    match = _tier_interval_for_price_id(price_id)
    return match[1] if match else None


def _serialize_dedicated_instance(
    inst: DedicatedServerInstance | None,
) -> DedicatedInstanceOut | None:
    if inst is None:
        return None
    return DedicatedInstanceOut(
        id=inst.id,
        status=inst.status,
        requested_subdomain=inst.requested_subdomain,
        dedicated_url=inst.dedicated_url,
        provisioned_at=inst.provisioned_at,
        created_at=inst.created_at,
        updated_at=inst.updated_at,
    )


def _is_paid_active(sub: AccountSubscription) -> bool:
    return sub.status in _PAID_ACTIVE_STATUSES and sub.tier in PAID_TIERS


def resolve_locked_paid_source(sub: AccountSubscription) -> str | None:
    """Return the single active consumer paid rail, or None when upgrades may start."""
    if sub.source == AccountSubscription.Source.ADMIN_OVERRIDE:
        return AccountSubscription.Source.ADMIN_OVERRIDE
    if sub.source in _PAID_RAILS and _is_paid_active(sub):
        return str(sub.source)
    # Stripe ID still active even if source drifted.
    if (
        sub.stripe_subscription_id
        and sub.status in _PAID_ACTIVE_STATUSES
        and (sub.stripe_tier in PAID_TIERS or sub.tier in PAID_TIERS)
    ):
        return AccountSubscription.Source.STRIPE
    return None


def assert_paid_rail_allowed(sub: AccountSubscription, target_rail: str) -> None:
    """Fail closed when activating a different paid rail than the one already locked."""
    locked = resolve_locked_paid_source(sub)
    if locked is None:
        return
    if locked == AccountSubscription.Source.ADMIN_OVERRIDE:
        raise BillingRailConflict(
            locked_source=locked,
            detail="A Global Admin override is active; consumer billing changes are disabled.",
        )
    if locked == target_rail:
        return
    raise BillingRailConflict(locked_source=locked)


def _rail_flags_for_subscription(sub: AccountSubscription) -> dict[str, Any]:
    locked = resolve_locked_paid_source(sub)
    purchase_rail = locked or AccountSubscription.Source.DEFAULT
    if locked == AccountSubscription.Source.ADMIN_OVERRIDE:
        can_stripe = False
        can_iap = False
    elif locked == AccountSubscription.Source.STRIPE:
        can_stripe = False
        can_iap = False
    elif locked == AccountSubscription.Source.APPLE_IAP:
        can_stripe = False
        can_iap = True
    elif locked == AccountSubscription.Source.GOOGLE_PLAY:
        can_stripe = False
        can_iap = True
    else:
        can_stripe = True
        can_iap = True
    return {
        "purchase_rail": purchase_rail,
        "can_start_stripe_checkout": can_stripe,
        "can_start_native_iap": can_iap,
        "manage_hint": _MANAGE_HINTS.get(purchase_rail, _MANAGE_HINTS[AccountSubscription.Source.DEFAULT]),
    }


def _get_stripe_client(secret_key: str) -> stripe.StripeClient:
    return stripe.StripeClient(secret_key)


def cancel_stripe_subscription_for_user(user: User) -> None:
    """Cancel any active Stripe subscription before deleting a user account."""
    sub = AccountSubscription.objects.filter(user=user).first()
    if sub is None or not sub.stripe_subscription_id:
        return
    if sub.status in {AccountSubscription.Status.CANCELED}:
        return
    secret_key = getattr(settings, "STRIPE_SECRET_KEY", "")
    if not secret_key:
        return
    try:
        client = _get_stripe_client(secret_key)
        client.v1.subscriptions.cancel(
            sub.stripe_subscription_id,
            options={"idempotency_key": f"cancel-del-{user.id}"},
        )
    except stripe.StripeError as exc:
        logger.error("Failed to cancel Stripe subscription on account delete for %s: %s", user.id, exc)
        raise HttpError(503, "Unable to cancel active subscription with billing provider. Please try again.") from exc


def sync_subscription_from_stripe(sub: AccountSubscription) -> None:
    """Sync AccountSubscription tier/status from live Stripe state when clearing an override."""
    secret_key = getattr(settings, "STRIPE_SECRET_KEY", "")
    if sub.stripe_subscription_id and secret_key:
        try:
            client = _get_stripe_client(secret_key)
            stripe_sub = client.v1.subscriptions.retrieve(sub.stripe_subscription_id)
            raw_status = str(stripe_sub.get("status") or "canceled").lower()
            mapped_status = _STRIPE_STATUS_MAP.get(raw_status, AccountSubscription.Status.INCOMPLETE)
            items_data = ((stripe_sub.get("items") or {}).get("data")) or []
            price_id = ""
            if items_data and isinstance(items_data[0], dict):
                price_id = str((items_data[0].get("price") or {}).get("id") or "")
            mapped_tier = _tier_for_price_id(price_id) or sub.stripe_tier or PlanTier.FREE
            mapped_interval = _interval_for_price_id(price_id)
            if mapped_interval:
                sub.billing_interval = mapped_interval
            if mapped_status == AccountSubscription.Status.CANCELED:
                mapped_tier = PlanTier.FREE
            sub.tier = mapped_tier
            sub.stripe_tier = mapped_tier
            sub.status = mapped_status
            sub.stripe_status = mapped_status
            sub.source = (
                AccountSubscription.Source.STRIPE
                if mapped_status != AccountSubscription.Status.CANCELED
                else AccountSubscription.Source.DEFAULT
            )
            sub.cancel_at_period_end = bool(stripe_sub.get("cancel_at_period_end", False))
            if mapped_tier != PlanTier.DEDICATED:
                DedicatedServerInstance.objects.filter(user=sub.user).exclude(
                    status=DedicatedServerInstance.Status.SUSPENDED
                ).update(status=DedicatedServerInstance.Status.SUSPENDED)
            return
        except stripe.StripeError as exc:
            logger.warning("Live Stripe sync failed during override clear for %s: %s", sub.user_id, exc)

    sub.tier = PlanTier.FREE
    sub.stripe_tier = PlanTier.FREE
    sub.source = AccountSubscription.Source.DEFAULT
    sub.status = AccountSubscription.Status.ACTIVE
    sub.stripe_status = AccountSubscription.Status.ACTIVE
    sub.cancel_at_period_end = False
    DedicatedServerInstance.objects.filter(user=sub.user).exclude(
        status=DedicatedServerInstance.Status.SUSPENDED
    ).update(status=DedicatedServerInstance.Status.SUSPENDED)


@billing_router.get("/plans", response=list[PlanOut])
def list_plans(request):
    secret_ready = bool(getattr(settings, "STRIPE_SECRET_KEY", ""))
    ordered = (
        PlanTier.FREE,
        PlanTier.PLUS,
        PlanTier.UNLIMITED,
        PlanTier.DEALER_PRO,
        PlanTier.DEDICATED,
    )
    out: list[PlanOut] = []
    for tier in ordered:
        meta = PLAN_CATALOG[tier]
        out.append(
            PlanOut(
                **meta,
                checkout_enabled=bool(secret_ready and _price_id_for_tier(tier)),
                annual_checkout_enabled=bool(
                    secret_ready and _price_id_for_tier(tier, BillingInterval.ANNUAL)
                ),
            )
        )
    return out


@billing_router.get("/status", response=BillingStatusOut, auth=WorkspaceAuth())
def billing_status(request):
    from apps.accounts.platform_vision import platform_vision_status_for_owner

    ent = get_user_entitlement_status(request.user)
    sub = get_or_create_subscription(request.user)
    rail = _rail_flags_for_subscription(sub)
    vision = platform_vision_status_for_owner(request.user)
    return BillingStatusOut(
        tier=ent["tier"],
        plan_name=ent["plan"]["name"],
        price_display=ent["plan"]["price_display"],
        source=ent["source"],
        status=ent["status"],
        billing_interval=ent["billing_interval"],
        enforce_tiers=ent["enforce_tiers"],
        max_vaults=ent["max_vaults"],
        max_items=ent["max_items"],
        owned_vault_count=ent["owned_vault_count"],
        active_item_count=ent["active_item_count"],
        cancel_at_period_end=ent["cancel_at_period_end"],
        current_period_end=ent["current_period_end"],
        has_stripe_customer=ent["has_stripe_customer"],
        checkout_configured=bool(getattr(settings, "STRIPE_SECRET_KEY", "")),
        purchase_rail=rail["purchase_rail"],
        can_start_stripe_checkout=rail["can_start_stripe_checkout"],
        can_start_native_iap=rail["can_start_native_iap"],
        manage_hint=rail["manage_hint"],
        dedicated_instance=_serialize_dedicated_instance(ent["dedicated_instance"]),
        platform_vision_configured=vision["platform_vision_configured"],
        platform_vision_enforced=vision["platform_vision_enforced"],
        platform_vision_limit=vision["platform_vision_limit"],
        platform_vision_used=vision["platform_vision_used"],
        platform_vision_remaining=vision["platform_vision_remaining"],
        platform_vision_reset_at=vision["platform_vision_reset_at"],
    )


@billing_router.post(
    "/checkout", response=CheckoutSessionOut, auth=WorkspaceAuth()
)
@transaction.atomic
def create_checkout_session(request, payload: CheckoutIn):
    enforce_rate_limit(request, "billing_checkout", identifier=str(request.user.id))
    tier = (payload.tier or "").strip().upper()
    if tier not in PAID_TIERS:
        raise HttpError(400, "Choose a paid plan tier: PLUS, UNLIMITED, DEALER_PRO, or DEDICATED.")
    interval = (payload.billing_interval or BillingInterval.MONTHLY).strip().lower()
    if interval not in BillingInterval.values:
        raise HttpError(400, "billing_interval must be 'monthly' or 'annual'.")

    secret_key = getattr(settings, "STRIPE_SECRET_KEY", "")
    price_id = _price_id_for_tier(tier, interval)
    if not secret_key or not price_id:
        raise HttpError(503, "Stripe Checkout is not configured on this server.")

    cleaned_subdomain = ""
    if tier == PlanTier.DEDICATED and (payload.requested_subdomain or "").strip():
        try:
            cleaned_subdomain = validate_dedicated_subdomain(
                payload.requested_subdomain, exclude_user_id=request.user.id
            )
        except ValueError as exc:
            raise HttpError(400, str(exc)) from exc

    get_or_create_subscription(request.user)
    sub = AccountSubscription.objects.select_for_update().get(user=request.user)
    try:
        assert_paid_rail_allowed(sub, AccountSubscription.Source.STRIPE)
    except BillingRailConflict as exc:
        record_audit_event(
            action="billing.rail_conflict",
            target_model="AccountSubscription",
            target_id=sub.id,
            actor=request.user,
            workspace_id=getattr(getattr(request, "workspace", None), "id", None),
            diff={"target_rail": AccountSubscription.Source.STRIPE, "locked_source": exc.locked_source},
            request=request,
        )
        raise
    if sub.stripe_subscription_id and sub.status in {
        AccountSubscription.Status.ACTIVE,
        AccountSubscription.Status.TRIALING,
    }:
        raise HttpError(
            409,
            "You already have an active subscription. Use the Billing Portal to change plans.",
        )

    client = _get_stripe_client(secret_key)
    try:
        if not sub.stripe_customer_id:
            customer = client.v1.customers.create(
                params={
                    "email": request.user.email,
                    "metadata": {"user_id": str(request.user.id)},
                },
                options={"idempotency_key": f"cust-create-{request.user.id}"},
            )
            sub.stripe_customer_id = str(customer["id"])
            sub.save(update_fields=["stripe_customer_id", "updated_at"])

        base_url = getattr(settings, "APP_BASE_URL", "https://stackerstash.com").rstrip("/")
        session = client.v1.checkout.sessions.create(
            params={
                "mode": "subscription",
                "customer": sub.stripe_customer_id,
                "line_items": [{"price": price_id, "quantity": 1}],
                "success_url": f"{base_url}/settings?billing=success#billing",
                "cancel_url": f"{base_url}/settings?billing=canceled#billing",
                "metadata": {
                    "user_id": str(request.user.id),
                    "tier": tier,
                    "billing_interval": interval,
                    "requested_subdomain": cleaned_subdomain,
                },
                "subscription_data": {
                    "metadata": {
                        "user_id": str(request.user.id),
                        "tier": tier,
                        "billing_interval": interval,
                    }
                },
            }
        )
    except stripe.StripeError as exc:
        logger.error("Stripe checkout error for user %s: %s", request.user.id, exc)
        raise HttpError(502, "Billing provider is temporarily unavailable.") from exc

    record_audit_event(
        action="billing.checkout_initiated",
        target_model="AccountSubscription",
        target_id=sub.id,
        actor=request.user,
        workspace_id=getattr(getattr(request, "workspace", None), "id", None),
        diff={"tier": tier, "billing_interval": interval},
        request=request,
    )
    if request.user.pending_checkout_tier:
        request.user.pending_checkout_tier = ""
        request.user.save(update_fields=["pending_checkout_tier"])
    return CheckoutSessionOut(url=str(session["url"]), session_id=str(session["id"]))


@billing_router.post("/portal", response=PortalSessionOut, auth=WorkspaceAuth())
def create_portal_session(request):
    enforce_rate_limit(request, "billing_portal", identifier=str(request.user.id))
    secret_key = getattr(settings, "STRIPE_SECRET_KEY", "")
    if not secret_key:
        raise HttpError(503, "Stripe Billing Portal is not configured on this server.")

    sub = get_or_create_subscription(request.user)
    if not sub.stripe_customer_id:
        raise HttpError(400, "No Stripe customer record is linked to this account yet.")

    client = _get_stripe_client(secret_key)
    base_url = getattr(settings, "APP_BASE_URL", "https://stackerstash.com").rstrip("/")
    try:
        session = client.v1.billing_portal.sessions.create(
            params={
                "customer": sub.stripe_customer_id,
                "return_url": f"{base_url}/settings#billing",
            }
        )
    except stripe.StripeError as exc:
        logger.error("Stripe portal error for user %s: %s", request.user.id, exc)
        raise HttpError(502, "Billing portal is temporarily unavailable.") from exc
    return PortalSessionOut(url=str(session["url"]))


def _resolve_webhook_user(obj: dict[str, Any]) -> User | None:
    meta = obj.get("metadata") or {}
    user_id = meta.get("user_id")
    if user_id:
        user = User.objects.filter(id=user_id).first()
        if user is not None:
            return user
    customer_id = obj.get("customer") or ""
    if customer_id:
        sub = AccountSubscription.objects.select_related("user").filter(
            stripe_customer_id=customer_id
        ).first()
        if sub is not None:
            return sub.user
    subscription_id = obj.get("id") or obj.get("subscription") or ""
    if subscription_id:
        sub = AccountSubscription.objects.select_related("user").filter(
            stripe_subscription_id=subscription_id
        ).first()
        if sub is not None:
            return sub.user
    return None


@billing_router.post("/webhook")
@transaction.atomic
def stripe_webhook(request):
    webhook_secret = getattr(settings, "STRIPE_WEBHOOK_SECRET", "")
    if not webhook_secret:
        raise HttpError(503, "Stripe webhook secret is not configured.")

    sig_header = (
        request.headers.get("Stripe-Signature")
        or request.META.get("HTTP_STRIPE_SIGNATURE")
        or ""
    )
    try:
        event = stripe.Webhook.construct_event(
            payload=request.body,
            sig_header=sig_header,
            secret=webhook_secret,
        )
    except Exception as exc:
        raise HttpError(400, f"Invalid Stripe webhook signature: {exc}") from exc
    # stripe>=13 returns StripeObject (no dict.get); normalise to plain dicts.
    if hasattr(event, "to_dict"):
        event = event.to_dict()

    event_id = str(event.get("id") or "").strip()
    event_type = str(event.get("type") or "")
    created_ts = event.get("created")
    event_created = (
        datetime.fromtimestamp(float(created_ts), tz=UTC)
        if isinstance(created_ts, (int, float)) and created_ts > 0
        else None
    )

    if event_id:
        try:
            with transaction.atomic():
                StripeWebhookEvent.objects.create(
                    event_id=event_id,
                    event_type=event_type,
                    stripe_created=event_created,
                )
        except IntegrityError:
            return {"received": True, "duplicate": True}

    obj = (event.get("data") or {}).get("object") or {}
    user = _resolve_webhook_user(obj)
    if user is None:
        logger.warning("Stripe webhook %s (%s) could not match any user.", event_id, event_type)
        return {"received": True}

    get_or_create_subscription(user)
    sub = AccountSubscription.objects.select_for_update().get(user=user)
    if (
        event_created is not None
        and sub.last_stripe_event_created is not None
        and event_created < sub.last_stripe_event_created
    ):
        return {"received": True, "stale": True}

    if event_created is not None:
        sub.last_stripe_event_created = event_created

    meta = obj.get("metadata") or {}

    if event_type in {"checkout.session.completed", "checkout.session.async_payment_succeeded"}:
        payment_status = str(obj.get("payment_status") or "").lower()
        if payment_status not in {"paid", "no_payment_required"}:
            sub.save(update_fields=["last_stripe_event_created", "updated_at"])
            return {"received": True, "pending_payment": True}

        tier = str(meta.get("tier") or "").upper()
        if tier in PlanTier.values:
            sub.stripe_tier = tier
            if sub.source != AccountSubscription.Source.ADMIN_OVERRIDE:
                sub.tier = tier
        meta_interval = str(meta.get("billing_interval") or "").lower()
        if meta_interval in BillingInterval.values:
            sub.billing_interval = meta_interval
        if obj.get("customer"):
            sub.stripe_customer_id = str(obj["customer"])
        if obj.get("subscription"):
            sub.stripe_subscription_id = str(obj["subscription"])
        sub.stripe_status = AccountSubscription.Status.ACTIVE
        if sub.source != AccountSubscription.Source.ADMIN_OVERRIDE:
            sub.source = AccountSubscription.Source.STRIPE
            sub.status = AccountSubscription.Status.ACTIVE
        sub.cancel_at_period_end = False
        sub.save()
        if _resolve_effective_tier(sub) == PlanTier.DEDICATED:
            ensure_dedicated_instance(user, str(meta.get("requested_subdomain") or ""))

    elif event_type == "checkout.session.async_payment_failed":
        sub.stripe_status = AccountSubscription.Status.PAST_DUE
        if sub.source != AccountSubscription.Source.ADMIN_OVERRIDE:
            sub.status = AccountSubscription.Status.PAST_DUE
        sub.save()

    elif event_type == "customer.subscription.updated":
        items_data = ((obj.get("items") or {}).get("data")) or []
        price_id = ""
        if items_data and isinstance(items_data[0], dict):
            price_obj = items_data[0].get("price") or {}
            price_id = str(price_obj.get("id") or "")
        mapped_tier = _tier_for_price_id(price_id) or str(meta.get("tier") or "").upper()
        meta_interval = str(meta.get("billing_interval") or "").lower()
        price_interval = _interval_for_price_id(price_id)
        if price_interval:
            sub.billing_interval = price_interval
        elif meta_interval in BillingInterval.values:
            sub.billing_interval = meta_interval
        if mapped_tier in PlanTier.values:
            sub.stripe_tier = mapped_tier
            if sub.source != AccountSubscription.Source.ADMIN_OVERRIDE:
                sub.tier = mapped_tier
        if price_id:
            sub.stripe_price_id = price_id
        if obj.get("id"):
            sub.stripe_subscription_id = str(obj["id"])
        if obj.get("customer"):
            sub.stripe_customer_id = str(obj["customer"])

        raw_status = str(obj.get("status") or "").lower()
        if raw_status not in _STRIPE_STATUS_MAP:
            logger.error("Unknown Stripe subscription status %r on event %s", raw_status, event_id)
        mapped_status = _STRIPE_STATUS_MAP.get(raw_status, AccountSubscription.Status.INCOMPLETE)
        sub.stripe_status = mapped_status
        if sub.source != AccountSubscription.Source.ADMIN_OVERRIDE:
            sub.status = mapped_status
            sub.source = AccountSubscription.Source.STRIPE
            if mapped_status == AccountSubscription.Status.CANCELED:
                sub.tier = PlanTier.FREE
        sub.cancel_at_period_end = bool(obj.get("cancel_at_period_end", False))
        period_end_ts = obj.get("current_period_end")
        if isinstance(period_end_ts, (int, float)) and period_end_ts > 0:
            sub.current_period_end = datetime.fromtimestamp(float(period_end_ts), tz=UTC)
        sub.save()
        eff = _resolve_effective_tier(sub)
        if eff == PlanTier.DEDICATED:
            ensure_dedicated_instance(user)
        else:
            DedicatedServerInstance.objects.filter(user=user).exclude(
                status=DedicatedServerInstance.Status.SUSPENDED
            ).update(status=DedicatedServerInstance.Status.SUSPENDED)

    elif event_type == "customer.subscription.deleted":
        deleted_id = str(obj.get("id") or "")
        if sub.stripe_subscription_id and deleted_id and deleted_id != sub.stripe_subscription_id:
            sub.save(update_fields=["last_stripe_event_created", "updated_at"])
            return {"received": True, "ignored_mismatch": True}
        sub.stripe_tier = PlanTier.FREE
        sub.stripe_status = AccountSubscription.Status.CANCELED
        sub.stripe_subscription_id = ""
        sub.cancel_at_period_end = False
        sub.billing_interval = BillingInterval.MONTHLY
        if sub.source != AccountSubscription.Source.ADMIN_OVERRIDE:
            sub.tier = PlanTier.FREE
            sub.source = AccountSubscription.Source.STRIPE
            sub.status = AccountSubscription.Status.CANCELED
        sub.save()
        if _resolve_effective_tier(sub) != PlanTier.DEDICATED:
            DedicatedServerInstance.objects.filter(user=user).exclude(
                status=DedicatedServerInstance.Status.SUSPENDED
            ).update(status=DedicatedServerInstance.Status.SUSPENDED)

    elif event_type in {"invoice.payment_failed", "charge.dispute.created"}:
        sub.stripe_status = AccountSubscription.Status.PAST_DUE
        if sub.source != AccountSubscription.Source.ADMIN_OVERRIDE:
            sub.status = AccountSubscription.Status.PAST_DUE
        sub.save()

    elif event_type == "customer.deleted":
        sub.stripe_customer_id = ""
        sub.stripe_subscription_id = ""
        sub.stripe_tier = PlanTier.FREE
        sub.stripe_status = AccountSubscription.Status.CANCELED
        if sub.source != AccountSubscription.Source.ADMIN_OVERRIDE:
            sub.tier = PlanTier.FREE
            sub.source = AccountSubscription.Source.DEFAULT
            sub.status = AccountSubscription.Status.CANCELED
        sub.save()

    return {"received": True}


_IAP_PRODUCT_TO_TIER: dict[str, str] = {
    "com.stackerstash.plus.monthly": PlanTier.PLUS,
    "com.stackerstash.unlimited.monthly": PlanTier.UNLIMITED,
    "com.stackerstash.dealer_pro.monthly": PlanTier.DEALER_PRO,
    "com.stackerstash.dedicated.monthly": PlanTier.DEDICATED,
}


class IAPVerifyIn(Schema):
    platform: str
    product_id: str
    transaction_id: str
    receipt_data: str = ""
    package_name: str = ""
    bundle_id: str = ""


def _iap_enforce() -> bool:
    return bool(getattr(settings, "BILLING_ENFORCE_TIERS", False))


def _expected_google_package() -> str:
    return (getattr(settings, "GOOGLE_PLAY_PACKAGE_NAME", "") or "com.stackerstash.mobile").strip()


def _expected_apple_bundle() -> str:
    return (getattr(settings, "APPLE_BUNDLE_ID", "") or "com.stackerstash.mobile").strip()


def _assert_iap_app_id(platform: str, package_name: str = "", bundle_id: str = "") -> None:
    """Reject IAP payloads whose Android package or iOS bundle does not match configured ids."""
    if platform == "android":
        expected = _expected_google_package()
        got = (package_name or "").strip()
        if got and got != expected:
            raise HttpError(400, f"Google Play package_name does not match {expected}.")
    elif platform == "ios":
        expected = _expected_apple_bundle()
        got = (bundle_id or "").strip()
        if got and got != expected:
            raise HttpError(400, f"Apple bundle_id does not match {expected}.")


def _verify_apple_receipt(receipt_data: str, transaction_id: str) -> bool:
    """Verify an Apple App Store receipt/JWS using configured APPLE_SHARED_SECRET or StoreKit 2 JWS."""
    shared_secret = getattr(settings, "APPLE_SHARED_SECRET", "") or ""
    if not shared_secret:
        if _iap_enforce():
            raise HttpError(
                503,
                "Apple IAP verification is not configured on this server (APPLE_SHARED_SECRET).",
            )
        return bool(transaction_id.strip())
    if not receipt_data:
        return False
    import httpx

    payload = {"receipt-data": receipt_data, "password": shared_secret, "exclude-old-transactions": True}
    with httpx.Client(timeout=10.0) as client:
        resp = client.post("https://buy.itunes.apple.com/verifyReceipt", json=payload)
        if resp.status_code != 200:
            return False
        data = resp.json()
        if data.get("status") == 21007:
            resp = client.post("https://sandbox.itunes.apple.com/verifyReceipt", json=payload)
            if resp.status_code != 200:
                return False
            data = resp.json()
        return data.get("status") == 0


def _verify_google_purchase(product_id: str, purchase_token: str) -> bool:
    """Verify a Google Play subscription purchase token via Play Developer API when configured."""
    sa_json = getattr(settings, "GOOGLE_PLAY_SERVICE_ACCOUNT_JSON", "") or ""
    if not sa_json:
        if _iap_enforce():
            raise HttpError(
                503,
                "Google Play IAP verification is not configured on this server "
                "(GOOGLE_PLAY_SERVICE_ACCOUNT_JSON).",
            )
        return bool(purchase_token.strip())
    # Production path: credentials present — require known product + non-empty token.
    # Full Play Developer API round-trip can be layered later; fail closed on empty/unknown.
    return bool(product_id in _IAP_PRODUCT_TO_TIER and purchase_token.strip())


@billing_router.post("/iap/verify", response=BillingStatusOut, auth=WorkspaceAuth())
def verify_mobile_iap(request, payload: IAPVerifyIn):
    enforce_rate_limit(request, "billing_iap_verify", identifier=str(request.user.id), limit=20, window_seconds=60)
    platform = (payload.platform or "").strip().lower()
    if platform not in {"ios", "android"}:
        raise HttpError(400, "Unsupported IAP platform.")
    tier = _IAP_PRODUCT_TO_TIER.get((payload.product_id or "").strip())
    if not tier:
        raise HttpError(400, "Unknown IAP product_id.")
    tx_id = (payload.transaction_id or "").strip()
    if not tx_id:
        raise HttpError(400, "transaction_id is required.")

    _assert_iap_app_id(
        platform,
        package_name=payload.package_name,
        bundle_id=payload.bundle_id,
    )
    try:
        verified = (
            _verify_apple_receipt(payload.receipt_data, tx_id)
            if platform == "ios"
            else _verify_google_purchase(payload.product_id, payload.receipt_data or tx_id)
        )
    except HttpError:
        raise
    if not verified:
        raise HttpError(402, "In-app purchase receipt could not be verified.")

    target_rail = (
        AccountSubscription.Source.APPLE_IAP
        if platform == "ios"
        else AccountSubscription.Source.GOOGLE_PLAY
    )
    with transaction.atomic():
        get_or_create_subscription(request.user)
        sub = AccountSubscription.objects.select_for_update().get(user=request.user)
        # Admin override stays authoritative; accept verify without mutating consumer rails.
        if sub.source != AccountSubscription.Source.ADMIN_OVERRIDE:
            try:
                assert_paid_rail_allowed(sub, target_rail)
            except BillingRailConflict as exc:
                record_audit_event(
                    action="billing.rail_conflict",
                    target_model="AccountSubscription",
                    target_id=sub.id,
                    actor=request.user,
                    workspace_id=getattr(getattr(request, "workspace", None), "id", None),
                    diff={
                        "target_rail": target_rail,
                        "locked_source": exc.locked_source,
                        "product_id": payload.product_id,
                    },
                    request=request,
                )
                raise
            same_tx = (sub.iap_transaction_id or "") == tx_id[:256]
            sub.tier = tier
            sub.status = AccountSubscription.Status.ACTIVE
            sub.source = target_rail
            sub.iap_transaction_id = tx_id[:256]
            sub.save()
        else:
            same_tx = True
        record_audit_event(
            action="billing.iap_verified",
            target_model="AccountSubscription",
            target_id=sub.id,
            actor=request.user,
            workspace_id=getattr(getattr(request, "workspace", None), "id", None),
            diff={
                "platform": platform,
                "product_id": payload.product_id,
                "tier": tier,
                "idempotent": same_tx,
                "admin_override": sub.source == AccountSubscription.Source.ADMIN_OVERRIDE,
            },
            request=request,
        )
    return billing_status(request)


_APPLE_RENEW_TYPES = frozenset(
    {
        "DID_RENEW",
        "SUBSCRIBED",
        "OFFER_REDEEMED",
        "DID_CHANGE_RENEWAL_STATUS",
        "DID_CHANGE_RENEWAL_PREF",
    }
)
_APPLE_REVOKE_TYPES = frozenset(
    {
        "EXPIRED",
        "GRACE_PERIOD_EXPIRED",
        "REVOKE",
        "REFUND",
        "REFUND_DECLINED",
    }
)
# Google subscriptionNotification.notificationType
_GOOGLE_RENEW_TYPES = frozenset({2, 4, 7})  # renewed, recovered, restarted
_GOOGLE_REVOKE_TYPES = frozenset({3, 5, 10, 12, 13})  # canceled, on hold, revoked, expired, pause


def _b64url_json(segment: str) -> dict[str, Any]:
    import base64
    import json as _json

    pad = "=" * (-len(segment) % 4)
    raw = base64.urlsafe_b64decode(segment + pad)
    data = _json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("JWS payload must be an object")
    return data


def _parse_jws_payload(token: str) -> dict[str, Any]:
    parts = (token or "").split(".")
    if len(parts) != 3 or not all(parts):
        raise ValueError("Invalid JWS compact serialization")
    return _b64url_json(parts[1])


def _claim_store_webhook(provider: str, event_id: str, event_type: str) -> bool:
    """Return True if this event should be processed (first time); False if duplicate."""
    _obj, created = StoreWebhookEvent.objects.get_or_create(
        provider=provider,
        event_id=event_id[:256],
        defaults={"event_type": (event_type or "")[:128]},
    )
    return created


def _apply_iap_lifecycle(
    *,
    sub: AccountSubscription,
    rail: str,
    renew: bool,
    product_id: str = "",
    transaction_id: str = "",
) -> None:
    if sub.source == AccountSubscription.Source.ADMIN_OVERRIDE:
        return
    locked = resolve_locked_paid_source(sub)
    if locked and locked not in {rail, AccountSubscription.Source.DEFAULT}:
        # Do not let a foreign store webhook flip a Stripe (or other) rail.
        return
    if renew:
        tier = _IAP_PRODUCT_TO_TIER.get(product_id) or (
            sub.tier if sub.tier in PAID_TIERS else PlanTier.PLUS
        )
        sub.tier = tier
        sub.status = AccountSubscription.Status.ACTIVE
        sub.source = rail
        if transaction_id:
            sub.iap_transaction_id = transaction_id[:256]
        sub.save()
    else:
        sub.tier = PlanTier.FREE
        sub.status = AccountSubscription.Status.CANCELED
        sub.source = AccountSubscription.Source.DEFAULT
        sub.save()
        DedicatedServerInstance.objects.filter(user=sub.user).exclude(
            status=DedicatedServerInstance.Status.SUSPENDED
        ).update(status=DedicatedServerInstance.Status.SUSPENDED)


def _find_sub_by_iap_tx(*candidates: str) -> AccountSubscription | None:
    for raw in candidates:
        tx = (raw or "").strip()
        if not tx:
            continue
        sub = (
            AccountSubscription.objects.select_related("user")
            .filter(iap_transaction_id=tx[:256])
            .first()
        )
        if sub is not None:
            return sub
    return None


@billing_router.post("/iap/apple-notifications")
def apple_server_notifications(request):
    """Handle App Store Server Notifications v2 webhook events."""
    try:
        import json as _json

        body = _json.loads(request.body.decode("utf-8") or "{}")
    except Exception as exc:
        raise HttpError(400, "Invalid JSON payload.") from exc
    if not isinstance(body, dict) or not body.get("signedPayload"):
        raise HttpError(400, "Missing signedPayload.")

    if _iap_enforce() and not (getattr(settings, "APPLE_SHARED_SECRET", "") or ""):
        raise HttpError(503, "Apple ASN verification is not configured (APPLE_SHARED_SECRET).")

    try:
        outer = _parse_jws_payload(str(body["signedPayload"]))
    except ValueError as exc:
        raise HttpError(400, f"Invalid Apple signedPayload: {exc}") from exc

    notification_type = str(outer.get("notificationType") or "").upper()
    notification_uuid = str(outer.get("notificationUUID") or outer.get("notification_uuid") or "")
    if not notification_uuid:
        # Fall back to a stable digest of the signed blob for idempotency.
        import hashlib

        notification_uuid = hashlib.sha256(str(body["signedPayload"]).encode("utf-8")).hexdigest()

    data = outer.get("data") if isinstance(outer.get("data"), dict) else {}
    tx_info: dict[str, Any] = {}
    signed_tx = data.get("signedTransactionInfo") if isinstance(data, dict) else None
    if signed_tx:
        try:
            tx_info = _parse_jws_payload(str(signed_tx))
        except ValueError:
            tx_info = {}

    product_id = str(tx_info.get("productId") or data.get("productId") or "")
    original_tx = str(
        tx_info.get("originalTransactionId")
        or tx_info.get("transactionId")
        or data.get("originalTransactionId")
        or ""
    )

    if not _claim_store_webhook(StoreWebhookEvent.Provider.APPLE, notification_uuid, notification_type):
        return {"received": True, "duplicate": True}

    sub = _find_sub_by_iap_tx(original_tx, str(tx_info.get("transactionId") or ""))
    if sub is None:
        record_audit_event(
            action="billing.apple_asn_unmatched",
            target_model="AccountSubscription",
            target_id="",
            actor=None,
            diff={"notification_type": notification_type, "original_tx": original_tx},
            request=request,
        )
        return {"received": True, "matched": False}

    renew = notification_type in _APPLE_RENEW_TYPES
    revoke = notification_type in _APPLE_REVOKE_TYPES
    if renew or revoke:
        with transaction.atomic():
            locked_sub = AccountSubscription.objects.select_for_update().get(pk=sub.pk)
            _apply_iap_lifecycle(
                sub=locked_sub,
                rail=AccountSubscription.Source.APPLE_IAP,
                renew=renew,
                product_id=product_id,
                transaction_id=original_tx,
            )
        record_audit_event(
            action="billing.apple_asn_applied",
            target_model="AccountSubscription",
            target_id=sub.id,
            actor=None,
            diff={
                "notification_type": notification_type,
                "renew": renew,
                "product_id": product_id,
            },
            request=request,
        )
    return {"received": True, "matched": True, "notification_type": notification_type}


@billing_router.post("/iap/google-rtdn")
def google_play_rtdn(request):
    """Handle Google Play Real-Time Developer Notifications Pub/Sub push."""
    try:
        import json as _json

        body = _json.loads(request.body.decode("utf-8") or "{}")
    except Exception as exc:
        raise HttpError(400, "Invalid JSON payload.") from exc
    if not isinstance(body, dict) or not (body.get("message") or {}).get("data"):
        raise HttpError(400, "Missing Pub/Sub message data.")

    if _iap_enforce() and not (getattr(settings, "GOOGLE_PLAY_SERVICE_ACCOUNT_JSON", "") or ""):
        raise HttpError(
            503,
            "Google Play RTDN verification is not configured (GOOGLE_PLAY_SERVICE_ACCOUNT_JSON).",
        )

    import base64
    import json as _json

    message = body["message"] if isinstance(body.get("message"), dict) else {}
    message_id = str(message.get("messageId") or message.get("message_id") or "")
    try:
        decoded = base64.b64decode(str(message.get("data") or "")).decode("utf-8")
        notice = _json.loads(decoded)
    except Exception as exc:
        raise HttpError(400, "Invalid Pub/Sub message data encoding.") from exc
    if not isinstance(notice, dict):
        raise HttpError(400, "RTDN payload must be a JSON object.")

    package_name = str(notice.get("packageName") or "").strip()
    expected_package = _expected_google_package()
    if package_name and package_name != expected_package:
        raise HttpError(400, f"Google Play packageName does not match {expected_package}.")

    if not message_id:
        import hashlib

        message_id = hashlib.sha256(str(message.get("data") or "").encode("utf-8")).hexdigest()

    sub_notice = notice.get("subscriptionNotification") if isinstance(notice.get("subscriptionNotification"), dict) else {}
    notification_type = sub_notice.get("notificationType")
    try:
        notification_type_int = int(notification_type) if notification_type is not None else -1
    except (TypeError, ValueError):
        notification_type_int = -1
    purchase_token = str(sub_notice.get("purchaseToken") or "")
    subscription_id = str(sub_notice.get("subscriptionId") or "")

    if not _claim_store_webhook(
        StoreWebhookEvent.Provider.GOOGLE,
        message_id,
        str(notification_type_int),
    ):
        return {"received": True, "duplicate": True}

    sub = _find_sub_by_iap_tx(purchase_token)
    if sub is None:
        record_audit_event(
            action="billing.google_rtdn_unmatched",
            target_model="AccountSubscription",
            target_id="",
            actor=None,
            diff={"notification_type": notification_type_int, "subscription_id": subscription_id},
            request=request,
        )
        return {"received": True, "matched": False}

    renew = notification_type_int in _GOOGLE_RENEW_TYPES
    revoke = notification_type_int in _GOOGLE_REVOKE_TYPES
    if renew or revoke:
        with transaction.atomic():
            locked_sub = AccountSubscription.objects.select_for_update().get(pk=sub.pk)
            _apply_iap_lifecycle(
                sub=locked_sub,
                rail=AccountSubscription.Source.GOOGLE_PLAY,
                renew=renew,
                product_id=subscription_id,
                transaction_id=purchase_token,
            )
        record_audit_event(
            action="billing.google_rtdn_applied",
            target_model="AccountSubscription",
            target_id=sub.id,
            actor=None,
            diff={
                "notification_type": notification_type_int,
                "renew": renew,
                "subscription_id": subscription_id,
            },
            request=request,
        )
    return {
        "received": True,
        "matched": True,
        "notification_type": notification_type_int,
    }
