from __future__ import annotations

import secrets
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID

from django.conf import settings
from django.db.models import Count, F, Q, Sum
from django.utils import timezone
from ninja import Router, Schema
from ninja.errors import HttpError

from apps.catalog.models import CollectionItem, Container
from apps.valuation.models import AppraisalJob, SpotPriceSnapshot
from apps.vision.models import IdentificationJob
from config.health import check_db_health, check_redis_health

from .auth import JWTUserAuth, enforce_rate_limit, resolve_user_workspace
from .email import send_password_reset_email
from .models import (
    AccountSubscription,
    PasswordResetToken,
    PlanTier,
    PlatformSetting,
    ProviderCredential,
    User,
    UserMFADevice,
    Workspace,
    WorkspaceMembership,
    get_or_create_subscription,
    get_owner_default_workspace,
    get_user_entitlement_status,
    record_audit_event,
)
from .platform_settings import (
    SETTING_SPECS_BY_KEY,
    build_admin_billing_settings_payload,
    validate_platform_setting_value,
)
from .totp import hash_token


class GlobalAdminAuth(JWTUserAuth):
    """Bearer JWT authentication restricted to Global Admins (staff or superuser) with MFA."""

    def authenticate(self, request, token: str):
        user = super().authenticate(request, token)
        if user is None:
            return None
        if not (user.is_staff or user.is_superuser):
            raise HttpError(403, "Global Admin access required.")
        if getattr(settings, "MFA_ENABLED", False):
            has_mfa = UserMFADevice.objects.filter(user=user, is_verified=True).exists()
            require_mfa = getattr(settings, "ADMIN_REQUIRE_MFA", False)
            amr = set(getattr(request, "token_amr", []) or [])
            if (has_mfa or require_mfa) and not ({"totp", "webauthn"} & amr):
                raise HttpError(403, "MFA verification required for Global Admin access.")
        return user


admin_router = Router(tags=["Global Admin"], auth=GlobalAdminAuth())


class AdminOverviewOut(Schema):
    total_users: int
    active_users: int
    admin_users: int
    recent_signups_7d: int
    total_workspaces: int
    total_items: int
    total_containers: int
    total_market_value: str
    total_melt_value: str
    last_spot_sync: datetime | None = None
    pending_appraisals: int = 0
    running_appraisals: int = 0
    failed_appraisals_24h: int = 0
    deferred_ai_items: int = 0
    recent_identifications_24h: int = 0
    db_healthy: bool = True
    redis_healthy: bool = False


class AdminUserWorkspaceOut(Schema):
    id: UUID
    name: str
    slug: str


class AdminUserOut(Schema):
    id: UUID
    email: str
    display_name: str
    is_active: bool
    is_staff: bool
    is_superuser: bool
    date_joined: datetime
    last_login: datetime | None = None
    workspace_count: int
    primary_workspace: AdminUserWorkspaceOut | None = None
    item_count: int
    container_count: int
    total_market_value: str
    tier: str = PlanTier.FREE
    subscription_source: str = AccountSubscription.Source.DEFAULT
    subscription_status: str = AccountSubscription.Status.ACTIVE
    owned_vault_count: int = 0
    active_item_count: int = 0


class AdminSubscriptionPatchIn(Schema):
    tier: str | None = None
    clear_override: bool = False
    admin_notes: str | None = None


class AdminUserPatchIn(Schema):
    is_active: bool | None = None
    is_staff: bool | None = None
    display_name: str | None = None


class AdminWorkspaceOut(Schema):
    id: UUID
    name: str
    slug: str
    default_currency: str
    owner_email: str
    member_count: int
    item_count: int
    container_count: int
    total_market_value: str
    total_melt_value: str
    configured_providers: list[str]
    created_at: datetime


def _decimal_str(val: Decimal | None) -> str:
    return str((val or Decimal("0.00")).quantize(Decimal("0.01")))


def _workspace_totals(workspace_id: UUID) -> tuple[int, int, Decimal, Decimal]:
    agg = CollectionItem.objects.filter(
        workspace_id=workspace_id, status=CollectionItem.Status.IN_COLLECTION
    ).aggregate(
        item_count=Count("id"),
        market=Sum(F("market_value_unit") * F("quantity")),
        melt=Sum(F("melt_value_unit") * F("quantity")),
    )
    container_count = Container.objects.filter(workspace_id=workspace_id).count()
    return (
        agg["item_count"] or 0,
        container_count,
        agg["market"] or Decimal("0.00"),
        agg["melt"] or Decimal("0.00"),
    )


def _serialize_admin_user(user: User) -> AdminUserOut:
    ws = get_owner_default_workspace(user) or resolve_user_workspace(user)
    ws_ids = list(
        WorkspaceMembership.objects.filter(user=user).values_list("workspace_id", flat=True)
    )
    ws_count = len(ws_ids)
    if ws is not None:
        primary_ws = AdminUserWorkspaceOut(id=ws.id, name=ws.name, slug=ws.slug)
    else:
        primary_ws = None

    if ws_ids:
        agg = CollectionItem.objects.filter(
            workspace_id__in=ws_ids, status=CollectionItem.Status.IN_COLLECTION
        ).aggregate(
            item_count=Count("id"),
            market=Sum(F("market_value_unit") * F("quantity")),
        )
        item_count = agg["item_count"] or 0
        container_count = Container.objects.filter(workspace_id__in=ws_ids).count()
        market_val = agg["market"] or Decimal("0.00")
    else:
        item_count, container_count, market_val = 0, 0, Decimal("0.00")

    ent = get_user_entitlement_status(user)
    return AdminUserOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        is_active=user.is_active,
        is_staff=user.is_staff,
        is_superuser=user.is_superuser,
        date_joined=user.date_joined,
        last_login=user.last_login,
        workspace_count=ws_count,
        primary_workspace=primary_ws,
        item_count=item_count,
        container_count=container_count,
        total_market_value=_decimal_str(market_val),
        tier=ent["tier"],
        subscription_source=ent["source"],
        subscription_status=ent["status"],
        owned_vault_count=ent["owned_vault_count"],
        active_item_count=ent["active_item_count"],
    )


@admin_router.get("/overview", response=AdminOverviewOut)
def get_admin_overview(request):
    now = timezone.now()
    seven_days_ago = now - timedelta(days=7)
    one_day_ago = now - timedelta(days=1)
    item_agg = CollectionItem.objects.filter(status=CollectionItem.Status.IN_COLLECTION).aggregate(
        total_items=Count("id"),
        market=Sum(F("market_value_unit") * F("quantity")),
        melt=Sum(F("melt_value_unit") * F("quantity")),
    )
    latest_spot = SpotPriceSnapshot.objects.order_by("-fetched_at").first()
    db_healthy, _ = check_db_health()
    redis_healthy, _ = check_redis_health()

    return AdminOverviewOut(
        total_users=User.objects.count(),
        active_users=User.objects.filter(is_active=True).count(),
        admin_users=User.objects.filter(Q(is_staff=True) | Q(is_superuser=True)).count(),
        recent_signups_7d=User.objects.filter(date_joined__gte=seven_days_ago).count(),
        total_workspaces=Workspace.objects.count(),
        total_items=item_agg["total_items"] or 0,
        total_containers=Container.objects.count(),
        total_market_value=_decimal_str(item_agg["market"]),
        total_melt_value=_decimal_str(item_agg["melt"]),
        last_spot_sync=latest_spot.fetched_at if latest_spot else None,
        pending_appraisals=AppraisalJob.objects.filter(status=AppraisalJob.Status.PENDING).count(),
        running_appraisals=AppraisalJob.objects.filter(status=AppraisalJob.Status.RUNNING).count(),
        failed_appraisals_24h=AppraisalJob.objects.filter(
            status=AppraisalJob.Status.FAILED, created_at__gte=one_day_ago
        ).count(),
        deferred_ai_items=CollectionItem.objects.filter(ai_enrichment_pending=True).count(),
        recent_identifications_24h=IdentificationJob.objects.filter(
            created_at__gte=one_day_ago
        ).count(),
        db_healthy=db_healthy,
        redis_healthy=redis_healthy,
    )


@admin_router.get("/users", response=list[AdminUserOut])
def list_admin_users(request, q: str = "", status: str = "all"):
    qs = User.objects.all().order_by("-date_joined")
    query = q.strip()
    if query:
        qs = qs.filter(Q(email__icontains=query) | Q(display_name__icontains=query))
    if status == "active":
        qs = qs.filter(is_active=True)
    elif status == "inactive":
        qs = qs.filter(is_active=False)
    elif status == "admins":
        qs = qs.filter(Q(is_staff=True) | Q(is_superuser=True))

    return [_serialize_admin_user(u) for u in qs[:200]]


@admin_router.patch("/users/{user_id}", response=AdminUserOut)
def update_admin_user(request, user_id: UUID, payload: AdminUserPatchIn):
    target = User.objects.filter(id=user_id).first()
    if target is None:
        raise HttpError(404, "User not found.")

    if target.id == request.user.id:
        if payload.is_active is False:
            raise HttpError(400, "You cannot deactivate your own admin account.")
        if payload.is_staff is False and not target.is_superuser:
            raise HttpError(400, "You cannot remove your own staff access.")

    if target.is_superuser and not request.user.is_superuser:
        raise HttpError(403, "Only a superuser can modify a superuser account.")
    if payload.is_staff is not None and not request.user.is_superuser:
        raise HttpError(403, "Only a superuser can modify staff privileges.")

    diff: dict[str, dict[str, object]] = {}
    update_fields: list[str] = []
    if payload.is_active is not None and payload.is_active != target.is_active:
        diff["is_active"] = {"from": target.is_active, "to": payload.is_active}
        target.is_active = payload.is_active
        update_fields.append("is_active")
    if payload.is_staff is not None and payload.is_staff != target.is_staff:
        diff["is_staff"] = {"from": target.is_staff, "to": payload.is_staff}
        target.is_staff = payload.is_staff
        update_fields.append("is_staff")
    if payload.display_name is not None:
        cleaned_name = payload.display_name.strip()
        if cleaned_name != target.display_name:
            diff["display_name"] = {"from": target.display_name, "to": cleaned_name}
        target.display_name = cleaned_name
        update_fields.append("display_name")

    if update_fields:
        target.save(update_fields=update_fields)
        record_audit_event(
            action="admin.user.update",
            actor=request.user,
            target_model="User",
            target_id=str(target.id),
            diff=diff,
            request=request,
        )

    return _serialize_admin_user(target)


@admin_router.post("/users/{user_id}/send-password-reset")
def admin_send_password_reset(request, user_id: UUID):
    """Email a password-reset link for the target user (admin-initiated)."""
    target = User.objects.filter(id=user_id).first()
    if target is None:
        raise HttpError(404, "User not found.")

    enforce_rate_limit(
        request,
        "admin_send_password_reset",
        identifier=f"{request.user.id}:{target.id}",
        limit=5,
        window_seconds=300,
    )

    raw_reset = secrets.token_urlsafe(32)
    PasswordResetToken.objects.create(
        user=target,
        token_hash=hash_token(raw_reset),
        expires_at=timezone.now() + timedelta(minutes=20),
    )
    sent = send_password_reset_email(to=target.email, raw_token=raw_reset)
    record_audit_event(
        action="admin.user.password_reset",
        actor=request.user,
        target_model="User",
        target_id=str(target.id),
        diff={"email": target.email, "sent": sent},
        request=request,
    )
    if not sent:
        raise HttpError(
            502,
            "Password reset email could not be sent. Check Resend configuration.",
        )
    return {"detail": f"Password reset email sent to {target.email}."}


@admin_router.get("/workspaces", response=list[AdminWorkspaceOut])
def list_admin_workspaces(request, q: str = ""):
    qs = Workspace.objects.select_related("owner").order_by("-created_at")
    query = q.strip()
    if query:
        qs = qs.filter(
            Q(name__icontains=query)
            | Q(slug__icontains=query)
            | Q(owner__email__icontains=query)
        )

    results: list[AdminWorkspaceOut] = []
    for ws in qs[:200]:
        item_count, container_count, market_val, melt_val = _workspace_totals(ws.id)
        member_count = WorkspaceMembership.objects.filter(workspace=ws).count()
        providers = list(
            ProviderCredential.objects.filter(workspace=ws)
            .exclude(encrypted_value="")
            .values_list("provider", flat=True)
        )
        results.append(
            AdminWorkspaceOut(
                id=ws.id,
                name=ws.name,
                slug=ws.slug,
                default_currency=ws.default_currency,
                owner_email=ws.owner.email,
                member_count=member_count,
                item_count=item_count,
                container_count=container_count,
                total_market_value=_decimal_str(market_val),
                total_melt_value=_decimal_str(melt_val),
                configured_providers=providers,
                created_at=ws.created_at,
            )
        )
    return results


@admin_router.patch("/users/{user_id}/subscription", response=AdminUserOut)
def update_user_subscription(
    request, user_id: UUID, payload: AdminSubscriptionPatchIn
):
    from .billing_api import sync_subscription_from_stripe

    if (payload.clear_override or payload.tier is not None) and not request.user.is_superuser:
        raise HttpError(403, "Only a superuser can grant or clear billing overrides.")

    target = User.objects.filter(id=user_id).first()
    if target is None:
        raise HttpError(404, "User not found.")

    sub = get_or_create_subscription(target)
    prev_tier, prev_source = sub.tier, sub.source
    if payload.clear_override:
        sync_subscription_from_stripe(sub)
    elif payload.tier is not None:
        tier = (payload.tier or "").strip().upper()
        if tier not in PlanTier.values:
            raise HttpError(400, f"Invalid plan tier: {payload.tier}")
        sub.tier = tier
        sub.source = AccountSubscription.Source.ADMIN_OVERRIDE
        sub.status = AccountSubscription.Status.ACTIVE

    if payload.admin_notes is not None:
        sub.admin_notes = payload.admin_notes.strip()
    sub.save()
    record_audit_event(
        action="admin.subscription.update",
        actor=request.user,
        target_model="AccountSubscription",
        target_id=str(sub.id),
        diff={"tier": {"from": prev_tier, "to": sub.tier}, "source": {"from": prev_source, "to": sub.source}},
        request=request,
    )
    return _serialize_admin_user(target)


class PlatformSettingItemOut(Schema):
    key: str
    label: str
    group: str
    input_type: str
    is_secret: bool
    description: str
    placeholder: str
    default_value: str = ""
    is_configured: bool
    source: str
    value: str = ""
    masked_hint: str = ""
    updated_at: datetime | None = None
    updated_by_email: str | None = None


class AdminBillingReadinessOut(Schema):
    stripe_live_mode: bool | None = None
    stripe_monthly_tiers_ready: list[str]
    stripe_annual_tiers_ready: list[str]
    stripe_checkout_ready: bool
    stripe_webhook_ready: bool
    apple_iap_ready: bool
    google_play_ready: bool
    enforce_tiers: bool
    app_base_url: str
    webhook_urls: dict[str, str]
    email_ready: bool = False
    platform_ai_ready: bool = False
    grading_apis_ready: list[str] = []
    syndication_ready: list[str] = []
    push_ready: bool = False
    mfa_enabled: bool = True


class AdminBillingSettingsOut(Schema):
    can_edit: bool
    readiness: AdminBillingReadinessOut
    settings: list[PlatformSettingItemOut]


class PlatformSettingUpsertIn(Schema):
    value: str


@admin_router.get("/settings/billing", response=AdminBillingSettingsOut)
def get_admin_billing_settings(request):
    """Return platform-wide billing settings (masked secrets) and live readiness status."""
    return build_admin_billing_settings_payload(can_edit=bool(request.user.is_superuser))


@admin_router.put("/settings/billing/{setting_key}", response=AdminBillingSettingsOut)
def upsert_admin_billing_setting(
    request, setting_key: str, payload: PlatformSettingUpsertIn
):
    """Save an encrypted platform billing setting override (superuser only)."""
    if not request.user.is_superuser:
        raise HttpError(403, "Only a superuser can modify platform billing settings.")
    spec = SETTING_SPECS_BY_KEY.get(setting_key)
    if spec is None:
        raise HttpError(400, "Unknown platform setting key.")
    try:
        cleaned = validate_platform_setting_value(setting_key, payload.value)
    except ValueError as exc:
        raise HttpError(400, str(exc)) from exc

    row, _ = PlatformSetting.objects.get_or_create(key=setting_key)
    row.set_value(cleaned, is_secret=spec.is_secret)
    row.updated_by = request.user
    row.save()

    audit_diff: dict[str, object] = (
        {"key": setting_key, "masked": True, "masked_hint": row.masked_hint}
        if spec.is_secret
        else {"key": setting_key, "value": cleaned}
    )
    record_audit_event(
        action="admin.platform_setting.update",
        actor=request.user,
        target_model="PlatformSetting",
        target_id=setting_key,
        diff=audit_diff,
        request=request,
    )
    return build_admin_billing_settings_payload(can_edit=True)


@admin_router.delete("/settings/billing/{setting_key}", response=AdminBillingSettingsOut)
def delete_admin_billing_setting(request, setting_key: str):
    """Remove a DB override so the setting reverts to its environment default (superuser only)."""
    if not request.user.is_superuser:
        raise HttpError(403, "Only a superuser can modify platform billing settings.")
    if setting_key not in SETTING_SPECS_BY_KEY:
        raise HttpError(400, "Unknown platform setting key.")

    PlatformSetting.objects.filter(key=setting_key).delete()
    record_audit_event(
        action="admin.platform_setting.delete",
        actor=request.user,
        target_model="PlatformSetting",
        target_id=setting_key,
        diff={"key": setting_key, "cleared": True},
        request=request,
    )
    return build_admin_billing_settings_payload(can_edit=True)


@admin_router.get("/settings/platform", response=AdminBillingSettingsOut)
def get_admin_platform_settings(request):
    """Return all global PaaS settings (masked secrets) and live readiness status."""
    return build_admin_billing_settings_payload(can_edit=bool(request.user.is_superuser))


@admin_router.put("/settings/platform/{setting_key}", response=AdminBillingSettingsOut)
def upsert_admin_platform_setting(
    request, setting_key: str, payload: PlatformSettingUpsertIn
):
    """Save an encrypted global PaaS setting override (superuser only)."""
    return upsert_admin_billing_setting(request, setting_key, payload)


@admin_router.delete("/settings/platform/{setting_key}", response=AdminBillingSettingsOut)
def delete_admin_platform_setting(request, setting_key: str):
    """Remove a DB override for a global PaaS setting (superuser only)."""
    return delete_admin_billing_setting(request, setting_key)
