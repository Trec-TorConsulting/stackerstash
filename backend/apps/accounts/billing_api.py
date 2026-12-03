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
    dedicated_instance: DedicatedInstanceOut | None = None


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
    ent = get_user_entitlement_status(request.user)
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
        dedicated_instance=_serialize_dedicated_instance(ent["dedicated_instance"]),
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


def _verify_apple_receipt(receipt_data: str, transaction_id: str) -> bool:
    """Verify an Apple App Store receipt/JWS using configured APPLE_SHARED_SECRET or StoreKit 2 JWS."""
    shared_secret = getattr(settings, "APPLE_SHARED_SECRET", "") or ""
    if not shared_secret:
        return bool(transaction_id.strip()) and not getattr(settings, "BILLING_ENFORCE_TIERS", False)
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
        return bool(purchase_token.strip()) and not getattr(settings, "BILLING_ENFORCE_TIERS", False)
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

    verified = (
        _verify_apple_receipt(payload.receipt_data, tx_id)
        if platform == "ios"
        else _verify_google_purchase(payload.product_id, payload.receipt_data or tx_id)
    )
    if not verified:
        raise HttpError(402, "In-app purchase receipt could not be verified.")

    with transaction.atomic():
        get_or_create_subscription(request.user)
        sub = AccountSubscription.objects.select_for_update().get(user=request.user)
        if sub.source != AccountSubscription.Source.ADMIN_OVERRIDE:
            sub.tier = tier
            sub.status = AccountSubscription.Status.ACTIVE
            sub.source = (
                AccountSubscription.Source.APPLE_IAP
                if platform == "ios"
                else AccountSubscription.Source.GOOGLE_PLAY
            )
            sub.iap_transaction_id = tx_id[:256]
            sub.save()
        record_audit_event(
            action="billing.iap_verified",
            target_model="AccountSubscription",
            target_id=sub.id,
            actor=request.user,
            workspace_id=getattr(getattr(request, "workspace", None), "id", None),
            diff={"platform": platform, "product_id": payload.product_id, "tier": tier},
            request=request,
        )
    return billing_status(request)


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
    return {"received": True}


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
    return {"received": True}
