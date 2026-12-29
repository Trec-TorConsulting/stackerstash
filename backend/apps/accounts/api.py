import logging
import secrets
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any
from urllib.parse import urlparse
from uuid import UUID

from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.models import update_last_login
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email as django_validate_email
from django.db import transaction
from django.db.models import Case, Count, F, IntegerField, Q, Sum, Value, When
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.utils.text import slugify
from ninja import Router, Schema, Status
from ninja.errors import HttpError

from apps.valuation.valuation_math import DEFAULT_BUYBACK_SPREADS

from .auth import (
    WorkspaceAuth,
    decode_access_token,
    enforce_rate_limit,
    get_client_ip,
    issue_access_token,
    issue_mfa_pending_token,
    require_owner,
    resolve_user_workspace,
)
from .email import (
    send_password_reset_email,
    send_verification_email,
    send_workspace_invite_email,
)
from .legal import POLICY_VERSION
from .models import (
    EmailVerificationToken,
    MFARecoveryCode,
    PasswordResetToken,
    ProductFeedback,
    ProviderCredential,
    User,
    UserMFADevice,
    UserSession,
    Workspace,
    WorkspaceInvitation,
    WorkspaceMembership,
    assert_can_create_vault,
    create_default_workspace_for_user,
    get_owner_default_workspace,
    get_user_entitlement_status,
    record_audit_event,
    validate_ollama_url,
)
from .totp import (
    build_otpauth_uri,
    generate_recovery_codes,
    generate_totp_secret,
    hash_token,
    verify_totp_code,
)

logger = logging.getLogger(__name__)
auth_router = Router(tags=["Auth"])
settings_router = Router(tags=["Settings"], auth=WorkspaceAuth())


class RegisterIn(Schema):
    email: str
    password: str
    display_name: str = ""
    workspace_name: str | None = None
    terms_accepted: bool = False
    privacy_accepted: bool = False
    plan: str = ""


ALLOWED_PENDING_CHECKOUT_TIERS = {
    "plus": "PLUS",
    "unlimited": "UNLIMITED",
    "dealer_pro": "DEALER_PRO",
    "dealer-pro": "DEALER_PRO",
}


class FeedbackIn(Schema):
    message: str
    route: str = ""
    reply_email: str = ""


class LoginIn(Schema):
    email: str
    password: str


class WorkspaceOut(Schema):
    id: UUID
    name: str
    slug: str
    description: str = ""
    default_currency: str
    auto_sort_enabled: bool = True
    collection_completeness_report_enabled: bool = True
    is_default: bool = False
    item_count: int = 0
    total_market_value: str = "0.00"
    role: str = WorkspaceMembership.Role.OWNER
    is_shared: bool = False
    owner_email: str = ""


class WorkspaceCreateIn(Schema):
    name: str
    description: str = ""
    default_currency: str = "USD"
    auto_sort_enabled: bool = True
    collection_completeness_report_enabled: bool = True


class WorkspaceUpdateIn(Schema):
    name: str | None = None
    description: str | None = None
    default_currency: str | None = None
    auto_sort_enabled: bool | None = None
    collection_completeness_report_enabled: bool | None = None
    buyback_spreads: dict[str, Decimal] | None = None


class WorkspaceSettingsOut(Schema):
    id: UUID
    name: str
    slug: str
    description: str = ""
    default_currency: str
    auto_sort_enabled: bool
    collection_completeness_report_enabled: bool = True
    buyback_spreads: dict[str, str] = {}
    is_default: bool = False
    role: str = WorkspaceMembership.Role.OWNER
    is_shared: bool = False
    owner_email: str = ""


class WorkspaceSettingsPatchIn(Schema):
    name: str | None = None
    description: str | None = None
    default_currency: str | None = None
    auto_sort_enabled: bool | None = None
    collection_completeness_report_enabled: bool | None = None
    buyback_spreads: dict[str, Decimal] | None = None


class PlanSummaryOut(Schema):
    tier: str
    name: str
    max_vaults: int | None = None
    max_items: int | None = None
    owned_vault_count: int = 0
    active_item_count: int = 0
    enforce_tiers: bool = True
    dealer_suite: bool = False
    billing_interval: str = "monthly"


class OnboardingStepsOut(Schema):
    has_items: bool = False
    has_import: bool = False
    has_vision_key: bool = False
    has_sample_items: bool = False


class UserOut(Schema):
    id: UUID
    email: str
    display_name: str
    experience_mode: str = User.ExperienceMode.BEGINNER
    email_verified: bool = False
    mfa_enabled: bool = False
    is_staff: bool
    is_superuser: bool
    onboarding_dismissed_at: datetime | None = None
    pending_checkout_tier: str = ""
    onboarding_steps: OnboardingStepsOut | None = None
    workspace: WorkspaceOut
    workspaces: list[WorkspaceOut] = []
    plan: PlanSummaryOut | None = None


class AuthResponse(Schema):
    access_token: str = ""
    refresh_token: str | None = None
    token_type: str = "bearer"  # noqa: S105  # nosec B105
    user: UserOut | None = None
    mfa_required: bool = False
    mfa_token: str = ""
    verification_required: bool = False
    detail: str = ""


class VerifyEmailIn(Schema):
    token: str


class RefreshIn(Schema):
    refresh_token: str = ""


class LogoutIn(Schema):
    refresh_token: str = ""
    push_token: str = ""


class SessionOut(Schema):
    id: UUID
    created_at: datetime
    last_used_at: datetime | None = None
    expires_at: datetime
    user_agent: str
    ip_address: str
    is_current: bool = False


class ForgotPasswordIn(Schema):
    email: str


class ResetPasswordIn(Schema):
    token: str
    new_password: str


class MfaVerifyIn(Schema):
    mfa_token: str
    code: str


class MfaCodeIn(Schema):
    code: str


class InviteTokenIn(Schema):
    token: str


class CredentialOut(Schema):
    provider: str
    label: str
    is_configured: bool
    masked_hint: str
    updated_at: datetime | None = None
    is_inherited: bool = False
    inherited_from_workspace_name: str | None = None


class CredentialIn(Schema):
    value: str


class MePatchIn(Schema):
    display_name: str | None = None
    experience_mode: str | None = None


class ChangePasswordIn(Schema):
    current_password: str
    new_password: str


class DeleteAccountIn(Schema):
    password: str = ""
    step_up_token: str = ""


class WorkspaceInviteCreateIn(Schema):
    email: str
    role: str = WorkspaceInvitation.Role.VIEWER


class WorkspaceInviteOut(Schema):
    id: UUID
    workspace_id: UUID
    workspace_name: str
    email: str
    role: str
    status: str
    token: str
    invite_path: str
    invited_by_email: str
    accepted_by_email: str | None = None
    expires_at: datetime
    is_expired: bool = False
    created_at: datetime
    responded_at: datetime | None = None


class InvitePreviewOut(Schema):
    id: UUID
    workspace_id: UUID
    workspace_name: str
    owner_email: str
    invited_by_email: str
    email: str
    role: str
    status: str
    expires_at: datetime
    is_expired: bool = False


class WorkspaceMemberOut(Schema):
    id: UUID
    user_id: UUID
    email: str
    display_name: str
    role: str
    is_owner: bool
    created_at: datetime


class WorkspaceMemberPatchIn(Schema):
    role: str


def _photo_variant_names(photo) -> list[str]:
    from apps.catalog.image_variants import variant_storage_names

    return variant_storage_names(photo)


def _serialize_workspace(
    ws: Workspace,
    item_count: int = 0,
    market_value: str = "0.00",
    role: str | None = None,
    user: User | None = None,
) -> WorkspaceOut:
    effective_role = role or (
        WorkspaceMembership.Role.OWNER
        if user is None or ws.owner_id == user.id
        else WorkspaceMembership.Role.VIEWER
    )
    owner_email = ws.owner.email if ws.owner_id else ""
    is_shared = (
        ws.owner_id != user.id
        if user is not None
        else effective_role != WorkspaceMembership.Role.OWNER
    )
    return WorkspaceOut(
        id=ws.id,
        name=ws.name,
        slug=ws.slug,
        description=ws.description,
        default_currency=ws.default_currency,
        auto_sort_enabled=ws.auto_sort_enabled,
        collection_completeness_report_enabled=ws.collection_completeness_report_enabled,
        is_default=ws.is_default,
        item_count=item_count,
        total_market_value=market_value,
        role=effective_role,
        is_shared=is_shared,
        owner_email=owner_email,
    )


def _list_user_workspaces(user: User) -> list[WorkspaceOut]:
    from decimal import Decimal

    from apps.catalog.models import CollectionItem

    memberships = list(
        WorkspaceMembership.objects.select_related("workspace", "workspace__owner")
        .filter(user=user)
        .annotate(
            is_owner_priority=Case(
                When(workspace__owner=user, then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            )
        )
        .order_by("is_owner_priority", "-workspace__is_default", "workspace__created_at")
    )
    ws_ids = [m.workspace_id for m in memberships]
    totals: dict[UUID, tuple[int, str]] = {}
    if ws_ids:
        agg_rows = (
            CollectionItem.objects.filter(
                workspace_id__in=ws_ids,
                status=CollectionItem.Status.IN_COLLECTION,
            )
            .values("workspace_id")
            .annotate(
                item_count=Count("id"),
                market=Sum(F("market_value_unit") * F("quantity")),
            )
        )
        for row in agg_rows:
            market_dec = (row["market"] or Decimal("0.00")).quantize(Decimal("0.01"))
            totals[row["workspace_id"]] = (int(row["item_count"] or 0), str(market_dec))

    return [
        _serialize_workspace(
            m.workspace,
            item_count=totals.get(m.workspace_id, (0, "0.00"))[0],
            market_value=totals.get(m.workspace_id, (0, "0.00"))[1],
            role=(
                WorkspaceMembership.Role.OWNER
                if m.workspace.owner_id == user.id
                else m.role
            ),
            user=user,
        )
        for m in memberships
    ]


def _serialize_user(user: User, workspace=None) -> UserOut:
    ws = workspace or resolve_user_workspace(user)
    if ws is None:
        ws = create_default_workspace_for_user(user)
    all_workspaces = _list_user_workspaces(user)
    active_out = next(
        (w for w in all_workspaces if w.id == ws.id),
        _serialize_workspace(ws, user=user),
    )
    ent = get_user_entitlement_status(user)
    from apps.accounts.models import AuditLog
    from apps.catalog.models import CollectionItem

    has_items = CollectionItem.objects.filter(workspace=ws).exists()
    has_sample_items = (
        CollectionItem.objects.filter(workspace=ws, is_sample=True).exists() if has_items else False
    )
    has_import = AuditLog.objects.filter(
        workspace_id=ws.id, action__startswith="catalog.import"
    ).exists()
    has_vision_key = ProviderCredential.objects.filter(
        workspace=ws,
        provider__in=[
            ProviderCredential.Provider.GEMINI,
            ProviderCredential.Provider.OPENAI_API_KEY,
            ProviderCredential.Provider.ANTHROPIC_API_KEY,
        ],
    ).exists()
    return UserOut(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        experience_mode=user.experience_mode or User.ExperienceMode.BEGINNER,
        email_verified=bool(user.email_verified),
        mfa_enabled=UserMFADevice.objects.filter(user=user, is_verified=True).exists(),
        is_staff=user.is_staff,
        is_superuser=user.is_superuser,
        onboarding_dismissed_at=user.onboarding_dismissed_at,
        pending_checkout_tier=user.pending_checkout_tier or "",
        onboarding_steps=OnboardingStepsOut(
            has_items=has_items,
            has_import=has_import,
            has_vision_key=has_vision_key,
            has_sample_items=has_sample_items,
        ),
        workspace=active_out,
        workspaces=all_workspaces,
        plan=PlanSummaryOut(
            tier=ent["tier"],
            name=ent["plan"]["name"],
            max_vaults=ent["max_vaults"],
            max_items=ent["max_items"],
            owned_vault_count=ent["owned_vault_count"],
            active_item_count=ent["active_item_count"],
            enforce_tiers=ent["enforce_tiers"],
            dealer_suite=bool(ent["plan"].get("dealer_suite")) or not ent["enforce_tiers"],
            billing_interval=ent["billing_interval"],
        ),
    )


def _is_web_client(request) -> bool:
    return (request.headers.get("X-Stacker-Client") or "").strip().lower() == "web"


def _refresh_cookie_name() -> str:
    return str(getattr(settings, "REFRESH_COOKIE_NAME", "stackerstash_refresh"))


def _set_refresh_cookie(response: HttpResponse, raw_refresh: str) -> None:
    ttl_seconds = int(getattr(settings, "JWT_REFRESH_TTL_SECONDS", 30 * 86400))
    response.set_cookie(
        key=_refresh_cookie_name(),
        value=raw_refresh,
        max_age=ttl_seconds,
        httponly=True,
        secure=not settings.DEBUG,
        samesite="Strict",
        path="/api/v1/auth",
    )


def _clear_refresh_cookie(response: HttpResponse) -> None:
    response.delete_cookie(
        key=_refresh_cookie_name(),
        path="/api/v1/auth",
        samesite="Strict",
    )


def _allowed_cookie_origins() -> set[str]:
    origins: set[str] = set()
    candidates = [getattr(settings, "APP_BASE_URL", "")]
    if settings.DEBUG:
        candidates.extend(getattr(settings, "CORS_ALLOWED_ORIGINS", []))
    for candidate in candidates:
        parsed = urlparse((candidate or "").strip())
        if parsed.scheme and parsed.netloc:
            origins.add(f"{parsed.scheme}://{parsed.netloc}".lower())
    return origins


def _validate_cookie_origin(request) -> None:
    raw = (request.headers.get("Origin") or request.headers.get("Referer") or "").strip()
    parsed = urlparse(raw)
    origin = f"{parsed.scheme}://{parsed.netloc}".lower() if parsed.scheme and parsed.netloc else ""
    if not origin or origin not in _allowed_cookie_origins():
        raise HttpError(403, "Invalid request origin.")


def _truncate_ip(ip: str) -> str:
    ip = ip.strip()
    if not ip:
        return ""
    if "." in ip and ":" not in ip:
        parts = ip.split(".")
        if len(parts) == 4:
            return f"{parts[0]}.{parts[1]}.{parts[2]}.x"
    if ":" in ip:
        parts = [p for p in ip.split(":") if p]
        return ":".join(parts[:3]) + "::" if parts else "::"
    return ip[:32]


def _issue_session_tokens(
    request,
    user: User,
    *,
    amr: list[str] | None = None,
    family_id=None,
) -> tuple[str, str]:
    raw_refresh = secrets.token_urlsafe(48)
    effective_amr = list(amr) if amr else ["pwd"]
    ttl_seconds = int(getattr(settings, "JWT_REFRESH_TTL_SECONDS", 30 * 86400))
    session_kwargs: dict[str, Any] = {
        "user": user,
        "token_hash": hash_token(raw_refresh),
        "amr": effective_amr,
        "user_agent": (request.headers.get("User-Agent") or "")[:255],
        "ip_address": get_client_ip(request)[:64],
        "expires_at": timezone.now() + timedelta(seconds=ttl_seconds),
    }
    if family_id is not None:
        session_kwargs["family_id"] = family_id
    session = UserSession.objects.create(**session_kwargs)
    return issue_access_token(user, amr=effective_amr, sid=str(session.id)), raw_refresh


@auth_router.post("/register", response={201: AuthResponse}, exclude_none=True)
@transaction.atomic
def register(request, payload: RegisterIn, response: HttpResponse):
    email = (payload.email or "").strip().lower()
    enforce_rate_limit(request, "auth_register", identifier=email)
    if not payload.terms_accepted or not payload.privacy_accepted:
        raise HttpError(400, "You must accept the Terms of Service and Privacy Policy.")
    try:
        django_validate_email(email)
    except ValidationError as exc:
        raise HttpError(400, "Valid email is required.") from exc
    try:
        validate_password(
            payload.password,
            user=User(email=email, username=email, display_name=payload.display_name.strip()),
        )
    except ValidationError as exc:
        raise HttpError(400, " ".join(exc.messages)) from exc
    if User.objects.filter(email=email).exists():
        # Non-enumerating response: do not reveal existing account or issue tokens
        return Status(
            201,
            AuthResponse(
                verification_required=True,
                detail="If this email is eligible, verification instructions have been sent.",
            ),
        )

    now = timezone.now()
    pending_tier = ALLOWED_PENDING_CHECKOUT_TIERS.get((payload.plan or "").strip().lower(), "")
    user = User.objects.create_user(
        email=email,
        password=payload.password,
        display_name=payload.display_name.strip(),
        email_verified=False,
        terms_accepted_at=now,
        privacy_accepted_at=now,
        accepted_policy_version=POLICY_VERSION,
        pending_checkout_tier=pending_tier,
    )
    raw_verify = secrets.token_urlsafe(32)
    EmailVerificationToken.objects.create(
        user=user,
        token_hash=hash_token(raw_verify),
        expires_at=now + timedelta(hours=24),
    )
    send_verification_email(to=user.email, raw_token=raw_verify)
    workspace = create_default_workspace_for_user(user, name=payload.workspace_name)
    access_token, refresh_token = _issue_session_tokens(request, user)
    is_web = _is_web_client(request)
    if is_web:
        _set_refresh_cookie(response, refresh_token)
    return Status(
        201,
        AuthResponse(
            access_token=access_token,
            refresh_token=None if is_web else refresh_token,
            user=_serialize_user(user, workspace),
            verification_required=True,
        ),
    )


@auth_router.post("/verify-email")
@transaction.atomic
def verify_email(request, payload: VerifyEmailIn):
    enforce_rate_limit(request, "auth_verify_email")
    tok_hash = hash_token(payload.token)
    rec = (
        EmailVerificationToken.objects.select_for_update()
        .select_related("user")
        .filter(token_hash=tok_hash)
        .first()
    )
    if rec is None or rec.used_at is not None or rec.expires_at <= timezone.now():
        raise HttpError(400, "Invalid or expired verification token.")
    rec.used_at = timezone.now()
    rec.save(update_fields=["used_at"])
    user = rec.user
    user.email_verified = True
    user.email_verified_at = timezone.now()
    user.save(update_fields=["email_verified", "email_verified_at"])
    return {"detail": "Email verified.", "email_verified": True}


@auth_router.post("/login", response=AuthResponse, exclude_none=True)
def login(request, payload: LoginIn, response: HttpResponse):
    email = payload.email.strip().lower()
    enforce_rate_limit(request, "auth_login", identifier=email)
    user = authenticate(request, username=email, password=payload.password)
    if not user or not user.is_active:
        raise HttpError(401, "Invalid email or password.")
    update_last_login(None, user)
    if getattr(settings, "MFA_ENABLED", False):
        mfa_dev = UserMFADevice.objects.filter(user=user, is_verified=True).first()
        if mfa_dev is not None:
            return AuthResponse(
                mfa_required=True,
                mfa_token=issue_mfa_pending_token(user),
                detail="MFA verification required.",
            )
    access_token, refresh_token = _issue_session_tokens(request, user, amr=["pwd"])
    is_web = _is_web_client(request)
    if is_web:
        _set_refresh_cookie(response, refresh_token)
    return AuthResponse(
        access_token=access_token,
        refresh_token=None if is_web else refresh_token,
        user=_serialize_user(user),
    )


@auth_router.post("/refresh", response=AuthResponse, exclude_none=True)
def refresh_session(request, response: HttpResponse, payload: RefreshIn | None = None):
    enforce_rate_limit(request, "auth_refresh")
    body_token = (payload.refresh_token or "").strip() if payload else ""
    cookie_token = (request.COOKIES.get(_refresh_cookie_name()) or "").strip()
    if body_token:
        raw_token = body_token
        used_cookie = False
    elif cookie_token:
        _validate_cookie_origin(request)
        raw_token = cookie_token
        used_cookie = True
    else:
        raise HttpError(401, "Invalid refresh token.")

    tok_hash = hash_token(raw_token)
    reuse_detected = False
    expired = False
    next_raw = ""
    next_session_id = ""
    session_user = None
    session_amr: list[str] = ["pwd"]

    with transaction.atomic():
        session = (
            UserSession.objects.select_for_update()
            .select_related("user")
            .filter(token_hash=tok_hash)
            .first()
        )
        if session is None:
            raise HttpError(401, "Invalid refresh token.")
        if session.revoked_at is not None:
            # Refresh token reuse detected -> revoke entire token family (committed!)
            UserSession.objects.filter(
                family_id=session.family_id, revoked_at__isnull=True
            ).update(revoked_at=timezone.now())
            session.user.rotate_token_version()
            reuse_detected = True
        elif session.expires_at <= timezone.now() or not session.user.is_active:
            session.revoked_at = timezone.now()
            session.save(update_fields=["revoked_at"])
            expired = True
        else:
            now = timezone.now()
            next_raw = secrets.token_urlsafe(48)
            ttl_seconds = int(getattr(settings, "JWT_REFRESH_TTL_SECONDS", 30 * 86400))
            session_amr = (
                [str(m) for m in session.amr if m]
                if isinstance(session.amr, list) and session.amr
                else ["pwd"]
            )
            next_session = UserSession.objects.create(
                user=session.user,
                family_id=session.family_id,
                token_hash=hash_token(next_raw),
                amr=session_amr,
                user_agent=(request.headers.get("User-Agent") or "")[:255],
                ip_address=get_client_ip(request)[:64],
                expires_at=now + timedelta(seconds=ttl_seconds),
                last_used_at=now,
            )
            session.revoked_at = now
            session.replaced_by = next_session
            session.last_used_at = now
            session.save(update_fields=["revoked_at", "replaced_by", "last_used_at"])
            next_session_id = str(next_session.id)
            session_user = session.user

    if reuse_detected:
        if used_cookie or _is_web_client(request):
            err_resp = JsonResponse(
                {"detail": "Refresh token reuse detected. All sessions in family revoked."},
                status=401,
            )
            _clear_refresh_cookie(err_resp)
            return err_resp
        raise HttpError(401, "Refresh token reuse detected. All sessions in family revoked.")
    if expired or session_user is None:
        if used_cookie or _is_web_client(request):
            err_resp = JsonResponse({"detail": "Refresh token expired."}, status=401)
            _clear_refresh_cookie(err_resp)
            return err_resp
        raise HttpError(401, "Refresh token expired.")

    access_token = issue_access_token(session_user, amr=session_amr, sid=next_session_id)
    set_cookie = used_cookie or _is_web_client(request)
    if set_cookie:
        _set_refresh_cookie(response, next_raw)
    return AuthResponse(
        access_token=access_token,
        refresh_token=None if set_cookie else next_raw,
        user=_serialize_user(session_user),
    )


@auth_router.post("/logout", auth=WorkspaceAuth())
def logout(request, response: HttpResponse, payload: LogoutIn | None = None):
    tokens_to_revoke: list[str] = []
    if payload and payload.refresh_token:
        tokens_to_revoke.append(payload.refresh_token)
    cookie_token = (request.COOKIES.get(_refresh_cookie_name()) or "").strip()
    if cookie_token:
        tokens_to_revoke.append(cookie_token)
    for raw_tok in tokens_to_revoke:
        UserSession.objects.filter(
            user=request.user,
            token_hash=hash_token(raw_tok),
            revoked_at__isnull=True,
        ).update(revoked_at=timezone.now())
    if payload and payload.push_token:
        from apps.alerts.models import DevicePushToken

        DevicePushToken.objects.filter(
            user=request.user, token=payload.push_token.strip()
        ).delete()
    if _is_web_client(request) or cookie_token:
        _clear_refresh_cookie(response)
    return {"detail": "Logged out."}


@auth_router.post("/logout-all", auth=WorkspaceAuth())
@transaction.atomic
def logout_all(request, response: HttpResponse):
    from apps.alerts.models import DevicePushToken

    request.user.rotate_token_version()
    UserSession.objects.filter(user=request.user, revoked_at__isnull=True).update(
        revoked_at=timezone.now()
    )
    DevicePushToken.objects.filter(user=request.user).delete()
    if _is_web_client(request) or _refresh_cookie_name() in request.COOKIES:
        _clear_refresh_cookie(response)
    return {"detail": "All sessions revoked."}


@auth_router.get("/sessions", response=list[SessionOut], auth=WorkspaceAuth())
def list_sessions(request):
    now = timezone.now()
    current_sid = getattr(request, "token_sid", "") or ""
    rows = UserSession.objects.filter(
        user=request.user,
        revoked_at__isnull=True,
        expires_at__gt=now,
    ).order_by("-last_used_at", "-created_at")
    return [
        SessionOut(
            id=s.id,
            created_at=s.created_at,
            last_used_at=s.last_used_at,
            expires_at=s.expires_at,
            user_agent=(s.user_agent or "")[:120],
            ip_address=_truncate_ip(s.ip_address or ""),
            is_current=bool(current_sid) and str(s.id) == current_sid,
        )
        for s in rows
    ]


@auth_router.delete("/sessions/{session_id}", auth=WorkspaceAuth())
@transaction.atomic
def revoke_session(request, session_id: UUID, response: HttpResponse):
    session = UserSession.objects.filter(id=session_id, user=request.user).first()
    if session is None:
        raise HttpError(404, "Session not found.")
    now = timezone.now()
    UserSession.objects.filter(
        user=request.user,
        family_id=session.family_id,
        revoked_at__isnull=True,
    ).update(revoked_at=now)
    current_sid = getattr(request, "token_sid", "") or ""
    is_current = bool(current_sid) and str(session.id) == current_sid
    if is_current and (_is_web_client(request) or _refresh_cookie_name() in request.COOKIES):
        _clear_refresh_cookie(response)
    return {"detail": "Session revoked.", "is_current": is_current}


@auth_router.get("/me", response=UserOut, auth=WorkspaceAuth())
def me(request):
    return _serialize_user(request.user, request.workspace)


@auth_router.patch("/me", response=UserOut, auth=WorkspaceAuth())
def update_me(request, payload: MePatchIn):
    user = request.user
    updated_fields: list[str] = []
    if payload.display_name is not None:
        user.display_name = payload.display_name.strip()[:120]
        updated_fields.append("display_name")
    if payload.experience_mode is not None:
        mode = payload.experience_mode.strip().upper()
        if mode not in set(User.ExperienceMode.values):
            raise HttpError(
                400,
                f"Invalid experience_mode '{payload.experience_mode}'. Must be one of: BEGINNER, ADVANCED, DEALER.",
            )
        user.experience_mode = mode
        updated_fields.append("experience_mode")
    if updated_fields:
        user.save(update_fields=updated_fields)
    return _serialize_user(user, request.workspace)


@auth_router.post("/change-password", auth=WorkspaceAuth())
@transaction.atomic
def change_password(request, payload: ChangePasswordIn, response: HttpResponse):
    user = request.user
    enforce_rate_limit(request, "auth_change_password", identifier=str(user.id))
    if not user.check_password(payload.current_password):
        raise HttpError(400, "Current password is incorrect.")
    try:
        validate_password(payload.new_password, user=user)
    except ValidationError as exc:
        raise HttpError(400, " ".join(exc.messages)) from exc
    user.set_password(payload.new_password)
    user.token_version = __import__("uuid").uuid4()
    user.save(update_fields=["password", "token_version"])
    UserSession.objects.filter(user=user, revoked_at__isnull=True).update(
        revoked_at=timezone.now()
    )
    access_token, refresh_token = _issue_session_tokens(
        request, user, amr=getattr(request, "token_amr", ["pwd"])
    )
    body: dict[str, Any] = {
        "detail": "Password updated.",
        "access_token": access_token,
    }
    if _is_web_client(request):
        _set_refresh_cookie(response, refresh_token)
    else:
        body["refresh_token"] = refresh_token
    return body


@auth_router.post("/forgot-password")
def forgot_password(request, payload: ForgotPasswordIn):
    email = (payload.email or "").strip().lower()
    enforce_rate_limit(request, "auth_forgot_password", identifier=email)
    user = User.objects.filter(email=email, is_active=True).first()
    if user is not None:
        raw_reset = secrets.token_urlsafe(32)
        PasswordResetToken.objects.create(
            user=user,
            token_hash=hash_token(raw_reset),
            expires_at=timezone.now() + timedelta(minutes=20),
        )
        send_password_reset_email(to=user.email, raw_token=raw_reset)
    return {"detail": "If an account exists for that email, a password reset link has been sent."}


@auth_router.post("/reset-password")
@transaction.atomic
def reset_password(request, payload: ResetPasswordIn):
    enforce_rate_limit(request, "auth_reset_password")
    tok_hash = hash_token(payload.token)
    rec = (
        PasswordResetToken.objects.select_for_update()
        .select_related("user")
        .filter(token_hash=tok_hash)
        .first()
    )
    if rec is None or rec.used_at is not None or rec.expires_at <= timezone.now():
        raise HttpError(400, "Invalid or expired password reset token.")
    user = rec.user
    try:
        validate_password(payload.new_password, user=user)
    except ValidationError as exc:
        raise HttpError(400, " ".join(exc.messages)) from exc
    rec.used_at = timezone.now()
    rec.save(update_fields=["used_at"])
    user.set_password(payload.new_password)
    user.token_version = __import__("uuid").uuid4()
    user.save(update_fields=["password", "token_version"])
    UserSession.objects.filter(user=user, revoked_at__isnull=True).update(
        revoked_at=timezone.now()
    )
    return {"detail": "Password has been reset."}


@auth_router.post("/mfa/setup", auth=WorkspaceAuth())
@transaction.atomic
def mfa_setup(request):
    user = request.user
    secret = generate_totp_secret()
    device, _ = UserMFADevice.objects.get_or_create(user=user)
    device.set_secret(secret)
    device.is_verified = False
    device.verified_at = None
    device.save(update_fields=["encrypted_secret", "is_verified", "verified_at"])
    return {
        "secret": secret,
        "otpauth_uri": build_otpauth_uri(user.email, secret),
    }


@auth_router.post("/mfa/enable", auth=WorkspaceAuth())
@transaction.atomic
def mfa_enable(request, payload: MfaCodeIn, response: HttpResponse):
    user = request.user
    enforce_rate_limit(request, "auth_mfa_enable", identifier=str(user.id))
    device = UserMFADevice.objects.select_for_update().filter(user=user).first()
    if device is None or not verify_totp_code(device.get_secret(), payload.code):
        raise HttpError(400, "Invalid MFA verification code.")
    device.is_verified = True
    device.verified_at = timezone.now()
    device.save(update_fields=["is_verified", "verified_at"])
    MFARecoveryCode.objects.filter(user=user).delete()
    codes = generate_recovery_codes()
    MFARecoveryCode.objects.bulk_create(
        [MFARecoveryCode(user=user, code_hash=hash_token(c)) for c in codes]
    )
    access_token, refresh_token = _issue_session_tokens(request, user, amr=["pwd", "totp"])
    body: dict[str, Any] = {
        "detail": "MFA enabled.",
        "recovery_codes": codes,
        "access_token": access_token,
    }
    if _is_web_client(request):
        _set_refresh_cookie(response, refresh_token)
    else:
        body["refresh_token"] = refresh_token
    return body


@auth_router.post("/mfa/verify", response=AuthResponse, exclude_none=True)
@transaction.atomic
def mfa_verify(request, payload: MfaVerifyIn, response: HttpResponse):
    enforce_rate_limit(request, "auth_mfa_verify")
    decoded = decode_access_token(payload.mfa_token, expected_typ="mfa_pending")
    if not decoded or "sub" not in decoded:
        raise HttpError(401, "Invalid or expired MFA challenge token.")
    user = User.objects.filter(id=decoded["sub"], is_active=True).first()
    if user is None or str(decoded.get("ver")) != str(user.token_version):
        raise HttpError(401, "Invalid or expired MFA challenge token.")
    device = UserMFADevice.objects.filter(user=user, is_verified=True).first()
    if device is None:
        raise HttpError(400, "MFA is not enabled on this account.")

    code = (payload.code or "").strip()
    verified = verify_totp_code(device.get_secret(), code)
    if not verified:
        rec = (
            MFARecoveryCode.objects.select_for_update()
            .filter(user=user, code_hash=hash_token(code.upper()), used_at__isnull=True)
            .first()
        )
        if rec is None:
            raise HttpError(401, "Invalid MFA code.")
        rec.used_at = timezone.now()
        rec.save(update_fields=["used_at"])

    access_token, refresh_token = _issue_session_tokens(request, user, amr=["pwd", "totp"])
    is_web = _is_web_client(request)
    if is_web:
        _set_refresh_cookie(response, refresh_token)
    return AuthResponse(
        access_token=access_token,
        refresh_token=None if is_web else refresh_token,
        user=_serialize_user(user),
    )


@auth_router.post("/mfa/disable", auth=WorkspaceAuth())
@transaction.atomic
def mfa_disable(request, payload: MfaCodeIn):
    user = request.user
    device = UserMFADevice.objects.filter(user=user, is_verified=True).first()
    if device is None:
        raise HttpError(400, "MFA is not enabled.")
    if not verify_totp_code(device.get_secret(), payload.code):
        raise HttpError(400, "Invalid MFA code.")
    device.delete()
    MFARecoveryCode.objects.filter(user=user).delete()
    for active_session in UserSession.objects.filter(user=user, revoked_at__isnull=True):
        if isinstance(active_session.amr, list) and "totp" in active_session.amr:
            active_session.amr = [m for m in active_session.amr if m != "totp"] or ["pwd"]
            active_session.save(update_fields=["amr"])
    return {"detail": "MFA disabled."}


def _schedule_media_cleanup(media_cleanup: list[tuple[Any, str]]) -> None:
    if not media_cleanup:
        return

    def _delete_files() -> None:
        for storage, name in media_cleanup:
            try:
                storage.delete(name)
            except Exception as exc:
                logger.debug("Media cleanup failed for %s: %s", name, exc)

    transaction.on_commit(_delete_files)


@auth_router.delete("/me", response={204: None}, auth=WorkspaceAuth())
@transaction.atomic
def delete_me(request, payload: DeleteAccountIn):
    from apps.accounts.billing_api import cancel_stripe_subscription_for_user
    from apps.catalog.models import ItemPhoto

    user = User.objects.select_for_update().get(pk=request.user.pk)
    enforce_rate_limit(request, "auth_delete_me", identifier=str(user.id))
    from apps.accounts.auth import verify_step_up_token

    if payload.step_up_token:
        if not verify_step_up_token(user, payload.step_up_token):
            raise HttpError(403, "Invalid or expired step-up token.")
    elif payload.password:
        if not user.check_password(payload.password):
            raise HttpError(403, "Password verification failed.")
    else:
        raise HttpError(400, "Password or step-up reauthentication token is required.")

    cancel_stripe_subscription_for_user(user)

    owned_workspaces = list(Workspace.objects.filter(owner=user))
    media_cleanup: list[tuple[Any, str]] = []
    if owned_workspaces:
        for photo in ItemPhoto.objects.filter(workspace__in=owned_workspaces):
            if photo.image and photo.image.name:
                media_cleanup.append((photo.image.storage, photo.image.name))
            if photo.thumbnail and photo.thumbnail.name:
                media_cleanup.append((photo.thumbnail.storage, photo.thumbnail.name))
            for _vn in _photo_variant_names(photo):
                media_cleanup.append((photo.image.storage, _vn))
        Workspace.objects.filter(id__in=[ws.id for ws in owned_workspaces]).delete()

    user.delete()
    _schedule_media_cleanup(media_cleanup)
    return Status(204, None)


@auth_router.get("/workspaces", response=list[WorkspaceOut], auth=WorkspaceAuth())
def list_workspaces(request):
    return _list_user_workspaces(request.user)


@auth_router.post("/workspaces", response={201: WorkspaceOut}, auth=WorkspaceAuth())
@transaction.atomic
def create_workspace(request, payload: WorkspaceCreateIn):
    import uuid as _uuid

    assert_can_create_vault(request.user)
    name = (payload.name or "").strip()[:120]
    if not name:
        raise HttpError(400, "Vault name is required.")
    currency = (payload.default_currency or "USD").strip().upper()[:3] or "USD"
    description = (payload.description or "").strip()[:240]
    base_slug = slugify(name) or "vault"
    slug = f"{base_slug}-{str(_uuid.uuid4())[:6]}"
    ws = Workspace.objects.create(
        name=name,
        slug=slug,
        description=description,
        owner=request.user,
        default_currency=currency,
        auto_sort_enabled=payload.auto_sort_enabled,
        collection_completeness_report_enabled=payload.collection_completeness_report_enabled,
        is_default=False,
    )
    WorkspaceMembership.objects.create(
        workspace=ws,
        user=request.user,
        role=WorkspaceMembership.Role.OWNER,
    )
    return Status(201, _serialize_workspace(ws, user=request.user))


def _get_owned_workspace(user: User, workspace_id: UUID) -> Workspace:
    ws = Workspace.objects.select_related("owner").filter(id=workspace_id).first()
    if ws is None:
        raise HttpError(404, "Vault not found.")
    if ws.owner_id != user.id:
        raise HttpError(403, "Only the vault owner can perform this action.")
    return ws


def _get_member_workspace(user: User, workspace_id: UUID) -> Workspace:
    ws = Workspace.objects.select_related("owner").filter(id=workspace_id).first()
    if ws is None:
        raise HttpError(404, "Vault not found.")
    if not WorkspaceMembership.objects.filter(workspace=ws, user=user).exists():
        raise HttpError(403, "You do not have access to this vault.")
    return ws


def _mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    return f"{local[0]}***@{domain}"


def _serialize_invite(
    inv: WorkspaceInvitation, *, raw_token: str = ""
) -> WorkspaceInviteOut:
    is_active_pending = (
        inv.status == WorkspaceInvitation.Status.PENDING and not inv.is_expired
    )
    exposed_token = raw_token if (is_active_pending and raw_token) else ""
    return WorkspaceInviteOut(
        id=inv.id,
        workspace_id=inv.workspace_id,
        workspace_name=inv.workspace.name,
        email=inv.email,
        role=inv.role,
        status=inv.status,
        token=exposed_token,
        invite_path=f"/invite/{exposed_token}" if exposed_token else "",
        invited_by_email=inv.invited_by.email,
        accepted_by_email=inv.accepted_by.email if inv.accepted_by_id else None,
        expires_at=inv.expires_at,
        is_expired=inv.is_expired,
        created_at=inv.created_at,
        responded_at=inv.responded_at,
    )


def _serialize_member(m: WorkspaceMembership, owner_id: UUID) -> WorkspaceMemberOut:
    is_owner = m.user_id == owner_id
    return WorkspaceMemberOut(
        id=m.id,
        user_id=m.user_id,
        email=m.user.email,
        display_name=m.user.display_name,
        role=WorkspaceMembership.Role.OWNER if is_owner else m.role,
        is_owner=is_owner,
        created_at=m.created_at,
    )


@auth_router.patch("/workspaces/{workspace_id}", response=WorkspaceOut, auth=WorkspaceAuth())
def update_workspace(request, workspace_id: UUID, payload: WorkspaceUpdateIn):
    ws = _get_owned_workspace(request.user, workspace_id)
    update_fields: list[str] = []
    if payload.name is not None:
        cleaned = payload.name.strip()[:120]
        if not cleaned:
            raise HttpError(400, "Vault name cannot be empty.")
        ws.name = cleaned
        update_fields.append("name")
    if payload.description is not None:
        ws.description = payload.description.strip()[:240]
        update_fields.append("description")
    if payload.default_currency is not None and payload.default_currency.strip():
        ws.default_currency = payload.default_currency.strip().upper()[:3]
        update_fields.append("default_currency")
    if payload.auto_sort_enabled is not None:
        ws.auto_sort_enabled = payload.auto_sort_enabled
        update_fields.append("auto_sort_enabled")
    if payload.collection_completeness_report_enabled is not None:
        ws.collection_completeness_report_enabled = payload.collection_completeness_report_enabled
        update_fields.append("collection_completeness_report_enabled")
    if payload.buyback_spreads is not None:
        ws.buyback_spreads = _merge_buyback_spreads(ws, payload.buyback_spreads)
        update_fields.append("buyback_spreads")
    if update_fields:
        ws.save(update_fields=update_fields)
    all_ws = _list_user_workspaces(request.user)
    return next((w for w in all_ws if w.id == ws.id), _serialize_workspace(ws))


@auth_router.post(
    "/workspaces/{workspace_id}/set-default",
    response=WorkspaceOut,
    auth=WorkspaceAuth(),
)
@transaction.atomic
def set_default_workspace(request, workspace_id: UUID):
    ws = _get_owned_workspace(request.user, workspace_id)
    Workspace.objects.filter(owner=request.user).update(is_default=False)
    ws.is_default = True
    ws.save(update_fields=["is_default"])
    all_ws = _list_user_workspaces(request.user)
    return next((w for w in all_ws if w.id == ws.id), _serialize_workspace(ws))


@auth_router.delete("/workspaces/{workspace_id}", response={204: None}, auth=WorkspaceAuth())
@transaction.atomic
def delete_workspace(request, workspace_id: UUID):
    from apps.catalog.models import ItemPhoto

    User.objects.select_for_update().get(pk=request.user.pk)
    ws = _get_owned_workspace(request.user, workspace_id)
    owned_count = Workspace.objects.filter(owner=request.user).count()
    if owned_count <= 1:
        raise HttpError(400, "Cannot delete your last remaining vault.")

    if ws.is_default:
        new_default = (
            Workspace.objects.filter(owner=request.user)
            .exclude(id=ws.id)
            .order_by("created_at")
            .first()
        )
        if new_default is not None:  # pragma: no branch - owned_count > 1 guarantees a sibling vault
            new_default.is_default = True
            new_default.save(update_fields=["is_default"])
            existing_providers = set(
                ProviderCredential.objects.filter(workspace=new_default).values_list(
                    "provider", flat=True
                )
            )
            for cred in ProviderCredential.objects.filter(workspace=ws):
                if cred.provider not in existing_providers:
                    ProviderCredential.objects.create(
                        workspace=new_default,
                        provider=cred.provider,
                        encrypted_value=cred.encrypted_value,
                        masked_hint=cred.masked_hint,
                    )

    media_cleanup: list[tuple[Any, str]] = []
    for photo in ItemPhoto.objects.filter(workspace=ws):
        if photo.image and photo.image.name:
            media_cleanup.append((photo.image.storage, photo.image.name))
        if photo.thumbnail and photo.thumbnail.name:
            media_cleanup.append((photo.thumbnail.storage, photo.thumbnail.name))
        for _vn in _photo_variant_names(photo):
            media_cleanup.append((photo.image.storage, _vn))

    ws.delete()
    _schedule_media_cleanup(media_cleanup)
    return Status(204, None)


@auth_router.get(
    "/workspaces/{workspace_id}/invites",
    response=list[WorkspaceInviteOut],
    auth=WorkspaceAuth(),
)
def list_workspace_invites(request, workspace_id: UUID):
    ws = _get_owned_workspace(request.user, workspace_id)
    invites = (
        WorkspaceInvitation.objects.select_related(
            "workspace", "invited_by", "accepted_by"
        )
        .filter(workspace=ws)
        .order_by("-created_at")
    )
    return [_serialize_invite(inv) for inv in invites]


@auth_router.post(
    "/workspaces/{workspace_id}/invites",
    response={201: WorkspaceInviteOut},
    auth=WorkspaceAuth(),
)
@transaction.atomic
def create_workspace_invite(request, workspace_id: UUID, payload: WorkspaceInviteCreateIn):
    import re

    enforce_rate_limit(request, "invite_create", identifier=str(request.user.id))
    ws = _get_owned_workspace(request.user, workspace_id)
    email = (payload.email or "").strip().lower()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        raise HttpError(400, "A valid email address is required.")

    role = (payload.role or "").strip().upper()
    if role not in {WorkspaceInvitation.Role.EDITOR, WorkspaceInvitation.Role.VIEWER}:
        raise HttpError(400, "Invitation role must be EDITOR or VIEWER.")

    if email == ws.owner.email.lower():
        raise HttpError(400, "Cannot invite yourself to a vault you own.")

    if WorkspaceMembership.objects.filter(workspace=ws, user__email=email).exists():
        raise HttpError(409, "This user is already a member of this vault.")

    WorkspaceInvitation.objects.filter(
        workspace=ws,
        email=email,
        status=WorkspaceInvitation.Status.PENDING,
    ).update(
        status=WorkspaceInvitation.Status.REVOKED,
        responded_at=timezone.now(),
    )

    raw_token = secrets.token_urlsafe(32)
    inv = WorkspaceInvitation.objects.create(
        workspace=ws,
        invited_by=request.user,
        email=email,
        role=role,
        token=None,
        token_hash=hash_token(raw_token),
    )
    send_workspace_invite_email(
        to=email,
        raw_token=raw_token,
        workspace_name=ws.name,
        invited_by_email=request.user.email,
        role=role,
    )
    return Status(201, _serialize_invite(inv, raw_token=raw_token))


@auth_router.delete(
    "/workspaces/{workspace_id}/invites/{invite_id}",
    response={204: None},
    auth=WorkspaceAuth(),
)
def revoke_workspace_invite(request, workspace_id: UUID, invite_id: UUID):
    ws = _get_owned_workspace(request.user, workspace_id)
    inv = WorkspaceInvitation.objects.filter(workspace=ws, id=invite_id).first()
    if inv is None:
        raise HttpError(404, "Invitation not found.")
    if inv.status != WorkspaceInvitation.Status.PENDING:
        raise HttpError(400, "Only pending invitations can be revoked.")
    inv.status = WorkspaceInvitation.Status.REVOKED
    inv.responded_at = timezone.now()
    inv.save(update_fields=["status", "responded_at"])
    return Status(204, None)


@auth_router.get(
    "/workspaces/{workspace_id}/members",
    response=list[WorkspaceMemberOut],
    auth=WorkspaceAuth(),
)
def list_workspace_members(request, workspace_id: UUID):
    ws = _get_member_workspace(request.user, workspace_id)
    memberships = (
        WorkspaceMembership.objects.select_related("user")
        .filter(workspace=ws)
        .annotate(
            is_owner_priority=Case(
                When(user_id=ws.owner_id, then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            )
        )
        .order_by("is_owner_priority", "created_at")
    )
    return [_serialize_member(m, ws.owner_id) for m in memberships]


@auth_router.patch(
    "/workspaces/{workspace_id}/members/{membership_id}",
    response=WorkspaceMemberOut,
    auth=WorkspaceAuth(),
)
def update_workspace_member(
    request, workspace_id: UUID, membership_id: UUID, payload: WorkspaceMemberPatchIn
):
    ws = _get_owned_workspace(request.user, workspace_id)
    role = (payload.role or "").strip().upper()
    if role not in {WorkspaceInvitation.Role.EDITOR, WorkspaceInvitation.Role.VIEWER}:
        raise HttpError(400, "Member role must be EDITOR or VIEWER.")

    membership = (
        WorkspaceMembership.objects.select_related("user")
        .filter(workspace=ws, id=membership_id)
        .first()
    )
    if membership is None:
        raise HttpError(404, "Vault member not found.")
    if membership.user_id == ws.owner_id:
        raise HttpError(400, "Cannot change the role of the vault owner.")

    old_role = membership.role
    membership.role = role
    membership.save(update_fields=["role"])
    record_audit_event(
        action="vault.member.role_update",
        actor=request.user,
        target_model="WorkspaceMembership",
        target_id=str(membership.id),
        workspace_id=ws.id,
        diff={"role": {"from": old_role, "to": role}},
        request=request,
    )
    return _serialize_member(membership, ws.owner_id)


@auth_router.delete(
    "/workspaces/{workspace_id}/members/{membership_id}",
    response={204: None},
    auth=WorkspaceAuth(),
)
def remove_workspace_member(request, workspace_id: UUID, membership_id: UUID):
    ws = _get_owned_workspace(request.user, workspace_id)
    membership = WorkspaceMembership.objects.filter(
        workspace=ws, id=membership_id
    ).first()
    if membership is None:
        raise HttpError(404, "Vault member not found.")
    if membership.user_id == ws.owner_id:
        raise HttpError(400, "Cannot remove the vault owner.")
    mid = str(membership.id)
    membership.delete()
    Workspace.objects.filter(id=ws.id).update(media_key_version=F("media_key_version") + 1)
    record_audit_event(
        action="vault.member.remove",
        actor=request.user,
        target_model="WorkspaceMembership",
        target_id=mid,
        workspace_id=ws.id,
        request=request,
    )
    return Status(204, None)


@auth_router.post(
    "/workspaces/{workspace_id}/leave",
    response={204: None},
    auth=WorkspaceAuth(),
)
def leave_workspace(request, workspace_id: UUID):
    ws = Workspace.objects.filter(id=workspace_id).first()
    if ws is None:
        raise HttpError(404, "Vault not found.")
    if ws.owner_id == request.user.id:
        raise HttpError(400, "Vault owners cannot leave their own vault.")
    membership = WorkspaceMembership.objects.filter(
        workspace=ws, user=request.user
    ).first()
    if membership is None:
        raise HttpError(404, "You are not a member of this vault.")
    mid = str(membership.id)
    membership.delete()
    Workspace.objects.filter(id=ws.id).update(media_key_version=F("media_key_version") + 1)
    record_audit_event(
        action="vault.member.remove",
        actor=request.user,
        target_model="WorkspaceMembership",
        target_id=mid,
        workspace_id=ws.id,
        request=request,
    )
    return Status(204, None)


def _find_invitation(raw_token: str) -> WorkspaceInvitation | None:
    cleaned = (raw_token or "").strip()
    if not cleaned:
        return None
    return (
        WorkspaceInvitation.objects.select_related(
            "workspace", "workspace__owner", "invited_by"
        )
        .filter(Q(token_hash=hash_token(cleaned)) | Q(token=cleaned))
        .first()
    )


def _require_verified_email(user: User) -> None:
    if not getattr(user, "email_verified", False):
        raise HttpError(403, "Please verify your email address before managing vault invitations.")


@auth_router.get(
    "/invites/pending",
    response=list[WorkspaceInviteOut],
    auth=WorkspaceAuth(),
)
def list_pending_invites(request):
    _require_verified_email(request.user)
    invites = (
        WorkspaceInvitation.objects.select_related(
            "workspace", "workspace__owner", "invited_by", "accepted_by"
        )
        .filter(
            email=request.user.email.lower(),
            status=WorkspaceInvitation.Status.PENDING,
            expires_at__gt=timezone.now(),
        )
        .order_by("-created_at")
    )
    return [_serialize_invite(inv) for inv in invites]


def _build_invite_preview(request, token: str) -> InvitePreviewOut:
    enforce_rate_limit(request, "invite_preview")
    inv = _find_invitation(token)
    if inv is None:
        raise HttpError(404, "Invitation not found.")
    if inv.status != WorkspaceInvitation.Status.PENDING or inv.is_expired:
        raise HttpError(410, "This invitation is no longer active or has expired.")
    auth_header = (request.headers.get("Authorization") or "").strip()
    unmask = False
    if auth_header.lower().startswith("bearer "):
        caller = WorkspaceAuth().authenticate(request, auth_header[7:].strip())
        if caller and caller.email.lower() in {
            inv.email.lower(),
            inv.workspace.owner.email.lower(),
        }:
            unmask = True
    return InvitePreviewOut(
        id=inv.id,
        workspace_id=inv.workspace_id,
        workspace_name=inv.workspace.name,
        owner_email=inv.workspace.owner.email if unmask else _mask_email(inv.workspace.owner.email),
        invited_by_email=inv.invited_by.email if unmask else _mask_email(inv.invited_by.email),
        email=inv.email if unmask else _mask_email(inv.email),
        role=inv.role,
        status=inv.status,
        expires_at=inv.expires_at,
        is_expired=False,
    )


def _accept_invite_token(request, token: str) -> WorkspaceOut:
    enforce_rate_limit(request, "invite_accept", identifier=str(request.user.id))
    _require_verified_email(request.user)
    inv = _find_invitation(token)
    if inv is None:
        raise HttpError(404, "Invitation not found.")
    if inv.email.lower() != request.user.email.lower():
        raise HttpError(403, "This invitation is addressed to a different email address.")
    if inv.status == WorkspaceInvitation.Status.REVOKED:
        raise HttpError(410, "This invitation has been revoked.")
    if inv.status != WorkspaceInvitation.Status.PENDING:
        raise HttpError(400, f"Invitation is already {inv.status.lower()}.")
    if inv.is_expired:
        raise HttpError(410, "This invitation has expired.")
    if inv.workspace.owner_id == request.user.id:
        raise HttpError(400, "You already own this vault.")
    if WorkspaceMembership.objects.filter(
        workspace=inv.workspace, user=request.user
    ).exists():
        raise HttpError(409, "You are already a member of this vault.")

    membership = WorkspaceMembership.objects.create(
        workspace=inv.workspace,
        user=request.user,
        role=inv.role,
    )

    inv.status = WorkspaceInvitation.Status.ACCEPTED
    inv.accepted_by = request.user
    inv.responded_at = timezone.now()
    inv.save(update_fields=["status", "accepted_by", "responded_at"])

    all_ws = _list_user_workspaces(request.user)
    return next(
        (w for w in all_ws if w.id == inv.workspace_id),
        _serialize_workspace(inv.workspace, role=membership.role, user=request.user),
    )


def _decline_invite_token(request, token: str) -> Status:
    enforce_rate_limit(request, "invite_decline", identifier=str(request.user.id))
    _require_verified_email(request.user)
    inv = _find_invitation(token)
    if inv is None:
        raise HttpError(404, "Invitation not found.")
    if inv.email.lower() != request.user.email.lower():
        raise HttpError(403, "This invitation is addressed to a different email address.")
    if inv.status == WorkspaceInvitation.Status.REVOKED:
        raise HttpError(410, "This invitation has been revoked.")
    if inv.status != WorkspaceInvitation.Status.PENDING:
        raise HttpError(400, f"Invitation is already {inv.status.lower()}.")
    if inv.is_expired:
        raise HttpError(410, "This invitation has expired.")

    inv.status = WorkspaceInvitation.Status.DECLINED
    inv.responded_at = timezone.now()
    inv.save(update_fields=["status", "responded_at"])
    return Status(204, None)


@auth_router.post("/invites/preview", response=InvitePreviewOut)
def preview_invite_body(request, payload: InviteTokenIn):
    return _build_invite_preview(request, payload.token)


@auth_router.post("/invites/accept", response=WorkspaceOut, auth=WorkspaceAuth())
@transaction.atomic
def accept_invite_body(request, payload: InviteTokenIn):
    return _accept_invite_token(request, payload.token)


@auth_router.post("/invites/decline", response={204: None}, auth=WorkspaceAuth())
def decline_invite_body(request, payload: InviteTokenIn):
    return _decline_invite_token(request, payload.token)


@auth_router.get("/invites/{token}", response=InvitePreviewOut)
def preview_invite(request, token: str):
    return _build_invite_preview(request, token)


@auth_router.post("/invites/{token}/accept", response=WorkspaceOut, auth=WorkspaceAuth())
@transaction.atomic
def accept_invite(request, token: str):
    return _accept_invite_token(request, token)


@auth_router.post("/invites/{token}/decline", response={204: None}, auth=WorkspaceAuth())
def decline_invite(request, token: str):
    return _decline_invite_token(request, token)


def _merge_buyback_spreads(ws: Workspace, incoming: dict[str, Decimal]) -> dict[str, str]:
    merged = dict(ws.buyback_spreads or {})
    for key, pct in incoming.items():
        norm_key = str(key).strip().upper()
        if norm_key not in DEFAULT_BUYBACK_SPREADS:
            raise HttpError(400, f"Unknown buyback spread key: {key}")
        if not (Decimal("-100") <= pct <= Decimal("100")):
            raise HttpError(400, "Buyback spread must be between -100 and 100 percent.")
        merged[norm_key] = str(pct)
    return merged


def _effective_buyback_spreads(ws: Workspace) -> dict[str, str]:
    merged = dict(DEFAULT_BUYBACK_SPREADS)
    merged.update({str(k).upper(): str(v) for k, v in (ws.buyback_spreads or {}).items()})
    return merged


@settings_router.get("/workspace", response=WorkspaceSettingsOut)
def get_workspace_settings(request):
    ws = request.workspace
    return WorkspaceSettingsOut(
        id=ws.id,
        name=ws.name,
        slug=ws.slug,
        description=ws.description,
        default_currency=ws.default_currency,
        auto_sort_enabled=ws.auto_sort_enabled,
        collection_completeness_report_enabled=ws.collection_completeness_report_enabled,
        buyback_spreads=_effective_buyback_spreads(ws),
        is_default=ws.is_default,
        role=request.workspace_role,
        is_shared=ws.owner_id != request.user.id,
        owner_email=ws.owner.email,
    )


@settings_router.patch("/workspace", response=WorkspaceSettingsOut)
def update_workspace_settings(request, payload: WorkspaceSettingsPatchIn):
    require_owner(request)
    ws = request.workspace
    update_fields: list[str] = []
    if payload.name is not None:
        cleaned_name = payload.name.strip()[:120]
        if not cleaned_name:
            raise HttpError(400, "Vault name cannot be empty.")
        ws.name = cleaned_name
        update_fields.append("name")
    if payload.description is not None:
        ws.description = payload.description.strip()[:240]
        update_fields.append("description")
    if payload.default_currency is not None and payload.default_currency.strip():
        ws.default_currency = payload.default_currency.strip().upper()[:3]
        update_fields.append("default_currency")
    if payload.auto_sort_enabled is not None:
        ws.auto_sort_enabled = payload.auto_sort_enabled
        update_fields.append("auto_sort_enabled")
    if payload.collection_completeness_report_enabled is not None:
        ws.collection_completeness_report_enabled = payload.collection_completeness_report_enabled
        update_fields.append("collection_completeness_report_enabled")
    if payload.buyback_spreads is not None:
        ws.buyback_spreads = _merge_buyback_spreads(ws, payload.buyback_spreads)
        update_fields.append("buyback_spreads")
    if update_fields:
        ws.save(update_fields=update_fields)
    return WorkspaceSettingsOut(
        id=ws.id,
        name=ws.name,
        slug=ws.slug,
        description=ws.description,
        default_currency=ws.default_currency,
        auto_sort_enabled=ws.auto_sort_enabled,
        collection_completeness_report_enabled=ws.collection_completeness_report_enabled,
        buyback_spreads=_effective_buyback_spreads(ws),
        is_default=ws.is_default,
        role=request.workspace_role,
        is_shared=ws.owner_id != request.user.id,
        owner_email=ws.owner.email,
    )


@settings_router.get("/credentials", response=list[CredentialOut])
def list_credentials(request):
    require_owner(request)
    local_creds = {
        c.provider: c
        for c in ProviderCredential.objects.filter(workspace=request.workspace)
    }
    default_ws = get_owner_default_workspace(request.workspace.owner)
    default_creds = (
        {c.provider: c for c in ProviderCredential.objects.filter(workspace=default_ws)}
        if default_ws is not None and default_ws.id != request.workspace.id
        else {}
    )
    results: list[CredentialOut] = []
    for provider_code, label in ProviderCredential.Provider.choices:
        local = local_creds.get(provider_code)
        if local is not None:
            results.append(
                CredentialOut(
                    provider=provider_code,
                    label=label,
                    is_configured=True,
                    masked_hint=local.masked_hint,
                    updated_at=local.updated_at,
                    is_inherited=False,
                    inherited_from_workspace_name=None,
                )
            )
            continue
        inherited = default_creds.get(provider_code)
        if inherited is not None and default_ws is not None:
            results.append(
                CredentialOut(
                    provider=provider_code,
                    label=label,
                    is_configured=True,
                    masked_hint=inherited.masked_hint,
                    updated_at=inherited.updated_at,
                    is_inherited=True,
                    inherited_from_workspace_name=default_ws.name,
                )
            )
            continue
        results.append(
            CredentialOut(
                provider=provider_code,
                label=label,
                is_configured=False,
                masked_hint="",
                updated_at=None,
                is_inherited=False,
                inherited_from_workspace_name=None,
            )
        )
    return results


@settings_router.put("/credentials/{provider}", response=CredentialOut)
def upsert_credential(request, provider: str, payload: CredentialIn):
    require_owner(request)
    if provider == "POKEMON_TCG_API_KEY":
        raise HttpError(
            400,
            "POKEMON_TCG_API_KEY has been retired. Pokémon card lookups now use the keyless TCGdex API.",
        )
    valid_providers = dict(ProviderCredential.Provider.choices)
    if provider not in valid_providers:
        raise HttpError(400, f"Unsupported provider: {provider}")
    secret_value = payload.value.strip()
    if not secret_value:
        raise HttpError(400, "Credential value cannot be empty.")
    if provider == ProviderCredential.Provider.OLLAMA_URL:
        try:
            secret_value = validate_ollama_url(secret_value)
        except ValueError as exc:
            raise HttpError(400, str(exc)) from exc

    cred, _ = ProviderCredential.objects.get_or_create(
        workspace=request.workspace,
        provider=provider,
        defaults={"encrypted_value": ""},
    )
    cred.set_secret(secret_value)
    cred.save()
    record_audit_event(
        action="settings.credential.upsert",
        actor=request.user,
        target_model="ProviderCredential",
        target_id=str(cred.id),
        workspace_id=request.workspace.id,
        diff={"provider": provider},
        request=request,
    )
    return CredentialOut(
        provider=cred.provider,
        label=valid_providers[cred.provider],
        is_configured=True,
        masked_hint=cred.masked_hint,
        updated_at=cred.updated_at,
    )


@settings_router.delete("/credentials/{provider}", response={204: None})
def delete_credential(request, provider: str):
    require_owner(request)
    if provider == "POKEMON_TCG_API_KEY":
        raise HttpError(
            400,
            "POKEMON_TCG_API_KEY has been retired. Pokémon card lookups now use the keyless TCGdex API.",
        )
    if provider not in dict(ProviderCredential.Provider.choices):
        raise HttpError(400, f"Unsupported provider: {provider}")
    ProviderCredential.objects.filter(
        workspace=request.workspace,
        provider=provider,
    ).delete()
    record_audit_event(
        action="settings.credential.delete",
        actor=request.user,
        target_model="ProviderCredential",
        target_id=provider,
        workspace_id=request.workspace.id,
        diff={"provider": provider},
        request=request,
    )
    return Status(204, None)


@auth_router.post("/onboarding/dismiss", response=UserOut, auth=WorkspaceAuth())
def dismiss_onboarding(request):
    user = request.user
    if user.onboarding_dismissed_at is None:
        user.onboarding_dismissed_at = timezone.now()
        user.save(update_fields=["onboarding_dismissed_at"])
    return _serialize_user(user, request.workspace)


@auth_router.post("/pending-checkout/clear", response=UserOut, auth=WorkspaceAuth())
def clear_pending_checkout(request):
    user = request.user
    if user.pending_checkout_tier:
        user.pending_checkout_tier = ""
        user.save(update_fields=["pending_checkout_tier"])
    return _serialize_user(user, request.workspace)


feedback_router = Router(tags=["Feedback"], auth=WorkspaceAuth())


@feedback_router.post("", response={201: dict})
def submit_feedback(request, payload: FeedbackIn):
    enforce_rate_limit(request, "feedback_submit", identifier=str(request.user.id))
    message = (payload.message or "").strip()
    if not message:
        raise HttpError(400, "Feedback message is required.")
    if len(message) > 4000:
        raise HttpError(400, "Feedback message must be 4,000 characters or fewer.")
    reply_email = (payload.reply_email or "").strip()[:254]
    if reply_email:
        try:
            django_validate_email(reply_email)
        except ValidationError as exc:
            raise HttpError(400, "Reply email must be valid.") from exc
    route = (payload.route or "").strip()[:255]
    fb = ProductFeedback.objects.create(
        user=request.user,
        route=route,
        reply_email=reply_email,
        message=message,
    )
    if getattr(settings, "RESEND_API_KEY", ""):
        from .email import send_email

        try:
            send_email(
                to=getattr(settings, "SUPPORT_EMAIL", "support@stackerstash.com"),
                subject=f"[Stacker Stash Feedback] {route or 'App'}",
                text=(
                    f"User: {request.user.email}\n"
                    f"Reply-To: {reply_email or request.user.email}\n"
                    f"Route: {route or '/'}\n\n"
                    f"{message}\n"
                ),
            )
        except Exception:
            logger.warning("Best-effort feedback email delivery failed for %s", fb.id)
    return Status(201, {"id": str(fb.id), "detail": "Feedback received."})

