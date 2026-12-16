from __future__ import annotations

import ipaddress
import re
import secrets
import uuid
from datetime import timedelta
from typing import Any
from urllib.parse import urlparse

from django.conf import settings
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models, transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.text import slugify

from .crypto import decrypt_secret, encrypt_secret, mask_secret


class UserManager(BaseUserManager["User"]):
    """Custom manager for email-based User accounts."""

    use_in_migrations = True

    def _create_user(self, email: str, password: str | None, **extra_fields) -> User:
        if not email:
            raise ValueError("An email address is required.")
        normalized_email = self.normalize_email(email).lower()
        extra_fields.setdefault("email_verified", True)
        user = self.model(email=normalized_email, username=normalized_email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, email: str, password: str | None = None, **extra_fields) -> User:
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email: str, password: str | None = None, **extra_fields) -> User:
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self._create_user(email, password, **extra_fields)


class User(AbstractUser):
    """Email-authenticated user model."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    username = models.CharField(max_length=254, unique=True)
    email = models.EmailField(unique=True)
    display_name = models.CharField(max_length=120, blank=True, default="")
    email_verified = models.BooleanField(default=False)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    terms_accepted_at = models.DateTimeField(null=True, blank=True)
    privacy_accepted_at = models.DateTimeField(null=True, blank=True)
    accepted_policy_version = models.CharField(max_length=32, blank=True, default="")
    onboarding_dismissed_at = models.DateTimeField(null=True, blank=True)
    pending_checkout_tier = models.CharField(max_length=24, blank=True, default="")
    token_version = models.UUIDField(default=uuid.uuid4)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []

    objects = UserManager()

    def rotate_token_version(self) -> None:
        """Rotate token_version to immediately invalidate all previously issued JWTs."""
        self.token_version = uuid.uuid4()
        self.save(update_fields=["token_version"])

    def __str__(self) -> str:
        return self.email


class Workspace(models.Model):
    """Tenant isolation boundary for a collector or household/team stack."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True)
    description = models.CharField(max_length=240, blank=True, default="")
    owner = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="owned_workspaces"
    )
    default_currency = models.CharField(max_length=3, default="USD")
    auto_sort_enabled = models.BooleanField(default=True)
    collection_completeness_report_enabled = models.BooleanField(default=True)
    last_uplifted_at = models.DateTimeField(null=True, blank=True)
    buyback_spreads = models.JSONField(default=dict, blank=True)
    is_default = models.BooleanField(default=False)
    media_key_version = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_default", "created_at"]

    def __str__(self) -> str:
        return f"{self.name} ({self.slug})"


class WorkspaceMembership(models.Model):
    """Maps users to workspaces with role-based access."""

    class Role(models.TextChoices):
        OWNER = "OWNER", "Owner"
        EDITOR = "EDITOR", "Editor"
        VIEWER = "VIEWER", "Viewer"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace, on_delete=models.CASCADE, related_name="memberships"
    )
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="workspace_memberships"
    )
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.OWNER)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("workspace", "user")

    def __str__(self) -> str:
        return f"{self.user.email} -> {self.workspace.slug} ({self.role})"


def _default_invitation_token() -> str:
    return secrets.token_urlsafe(32)


def _default_invitation_expiry():
    return timezone.now() + timedelta(days=14)


class WorkspaceInvitation(models.Model):
    """Email-targeted invitation granting Editor or Viewer access to a shared vault."""

    class Role(models.TextChoices):
        EDITOR = "EDITOR", "Editor"
        VIEWER = "VIEWER", "Viewer"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        ACCEPTED = "ACCEPTED", "Accepted"
        DECLINED = "DECLINED", "Declined"
        REVOKED = "REVOKED", "Revoked"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace, on_delete=models.CASCADE, related_name="invitations"
    )
    invited_by = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="sent_workspace_invitations"
    )
    email = models.EmailField()
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.VIEWER)
    token = models.CharField(
        max_length=128, null=True, blank=True, default=None
    )
    token_hash = models.CharField(
        max_length=64, unique=True, null=True, blank=True, db_index=True
    )
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.PENDING
    )
    expires_at = models.DateTimeField(default=_default_invitation_expiry)
    accepted_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="accepted_workspace_invitations",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=("email", "status")),
            models.Index(fields=("workspace", "status")),
        ]
        ordering = ("-created_at",)

    @property
    def is_expired(self) -> bool:
        return timezone.now() >= self.expires_at

    def save(self, *args, **kwargs) -> None:
        from .totp import hash_token

        self.email = (self.email or "").strip().lower()
        if self.token and not self.token_hash:
            self.token_hash = hash_token(self.token)
        elif not self.token and not self.token_hash:
            raw = _default_invitation_token()
            self.token = raw
            self.token_hash = hash_token(raw)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.email} -> {self.workspace.slug} ({self.role}, {self.status})"


class EmailVerificationToken(models.Model):
    """Single-use hashed email verification token."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="email_verification_tokens"
    )
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class PasswordResetToken(models.Model):
    """Single-use hashed password reset token."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="password_reset_tokens"
    )
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class UserSession(models.Model):
    """Rotating single-use refresh token session with reuse-detection family tracking."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="auth_sessions"
    )
    family_id = models.UUIDField(default=uuid.uuid4, db_index=True)
    token_hash = models.CharField(max_length=64, unique=True)
    user_agent = models.CharField(max_length=255, blank=True, default="")
    ip_address = models.CharField(max_length=64, blank=True, default="")
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    replaced_by = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="replaces",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=("user", "revoked_at")),
            models.Index(fields=("family_id", "revoked_at")),
        ]


class UserMFADevice(models.Model):
    """Encrypted TOTP authenticator device for a user."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="mfa_device"
    )
    encrypted_secret = models.TextField()
    is_verified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    verified_at = models.DateTimeField(null=True, blank=True)

    def set_secret(self, raw_secret: str) -> None:
        self.encrypted_secret = encrypt_secret(raw_secret)

    def get_secret(self) -> str:
        return decrypt_secret(self.encrypted_secret)


class MFARecoveryCode(models.Model):
    """Single-use hashed MFA recovery code."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="mfa_recovery_codes"
    )
    code_hash = models.CharField(max_length=64)
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=("user", "used_at"))]


class AuditLog(models.Model):
    """Append-only security and admin audit trail."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="audit_logs"
    )
    actor_email = models.CharField(max_length=254, blank=True, default="")
    action = models.CharField(max_length=80, db_index=True)
    target_model = models.CharField(max_length=80, blank=True, default="")
    target_id = models.CharField(max_length=64, blank=True, default="")
    workspace_id = models.UUIDField(null=True, blank=True, db_index=True)
    diff = models.JSONField(default=dict, blank=True)
    client_ip = models.CharField(max_length=64, blank=True, default="")
    user_agent = models.CharField(max_length=255, blank=True, default="")
    correlation_id = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=("action", "created_at"))]


def record_audit_event(
    *,
    action: str,
    actor: User | None = None,
    target_model: str = "",
    target_id: str = "",
    workspace_id=None,
    diff: dict[str, Any] | None = None,
    request=None,
) -> AuditLog:
    """Persist an immutable AuditLog entry and emit a structured security.audit log."""
    import logging

    client_ip = ""
    user_agent = ""
    correlation_id = ""
    if request is not None:
        from .auth import get_client_ip

        client_ip = get_client_ip(request)[:64]
        user_agent = (request.headers.get("User-Agent") or "")[:255]
        correlation_id = (request.headers.get("X-Request-ID") or "")[:64]

    entry = AuditLog.objects.create(
        actor=actor if (actor and getattr(actor, "pk", None)) else None,
        actor_email=(getattr(actor, "email", "") or "")[:254],
        action=action[:80],
        target_model=target_model[:80],
        target_id=str(target_id)[:64],
        workspace_id=workspace_id,
        diff=diff or {},
        client_ip=client_ip,
        user_agent=user_agent,
        correlation_id=correlation_id,
    )
    logging.getLogger("security.audit").info(
        "audit action=%s actor=%s target=%s:%s workspace=%s ip=%s",
        entry.action,
        entry.actor_email or "system",
        entry.target_model,
        entry.target_id,
        entry.workspace_id,
        entry.client_ip,
    )
    return entry


class ProviderCredential(models.Model):
    """Encrypted BYOK credentials for external AI and valuation providers."""

    class Provider(models.TextChoices):
        GEMINI = "GEMINI", "Google Gemini API"
        OPENAI_API_KEY = "OPENAI_API_KEY", "OpenAI API Key"
        ANTHROPIC_API_KEY = "ANTHROPIC_API_KEY", "Anthropic Claude API Key"
        GROQ_API_KEY = "GROQ_API_KEY", "Groq API Key (Free Tier)"
        OPENROUTER_API_KEY = "OPENROUTER_API_KEY", "OpenRouter API Key (Free Models)"
        PCGS = "PCGS", "PCGS API Token"
        GREYSHEET_KEY = "GREYSHEET_KEY", "Greysheet API Key"
        GREYSHEET_TOKEN = "GREYSHEET_TOKEN", "Greysheet API Token"
        NUMISTA_KEY = "NUMISTA_KEY", "Numista API Key"
        NUMISMEDIA_KEY = "NUMISMEDIA_KEY", "NumisMedia FMV API Key"
        EBAY_CLIENT_ID = "EBAY_CLIENT_ID", "eBay App Client ID"
        EBAY_CLIENT_SECRET = "EBAY_CLIENT_SECRET", "eBay App Client Secret"
        PRICECHARTING_API_KEY = "PRICECHARTING_API_KEY", "PriceCharting API Key"
        PSA_API_TOKEN = "PSA_API_TOKEN", "PSA Cert API Token"
        POKEMON_TCG_API_KEY = "POKEMON_TCG_API_KEY", "Pokémon TCG API Key"
        TCGPLAYER_CLIENT_ID = "TCGPLAYER_CLIENT_ID", "TCGplayer API Client ID"
        TCGPLAYER_CLIENT_SECRET = "TCGPLAYER_CLIENT_SECRET", "TCGplayer API Client Secret"
        COLLECTR_API_KEY = "COLLECTR_API_KEY", "Collectr API Key"
        OLLAMA_URL = "OLLAMA_URL", "Self-Hosted Ollama URL"
        OLLAMA_MODEL = "OLLAMA_MODEL", "Self-Hosted Ollama Vision Model"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace, on_delete=models.CASCADE, related_name="provider_credentials"
    )
    provider = models.CharField(max_length=32, choices=Provider.choices)
    encrypted_value = models.TextField()
    masked_hint = models.CharField(max_length=32, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("workspace", "provider")

    def set_secret(self, plaintext: str) -> None:
        self.encrypted_value = encrypt_secret(plaintext)
        if self.provider in {self.Provider.OLLAMA_URL, self.Provider.OLLAMA_MODEL}:
            self.masked_hint = plaintext[:32]
        else:
            self.masked_hint = mask_secret(plaintext)

    def get_secret(self) -> str:
        return decrypt_secret(self.encrypted_value)

    def __str__(self) -> str:
        return f"{self.workspace.slug}:{self.provider}"


def get_owner_default_workspace(user: User) -> Workspace | None:
    """Return the user's designated default owned workspace, falling back to earliest."""
    return (
        Workspace.objects.filter(owner=user)
        .order_by("-is_default", "created_at")
        .first()
    )


def resolve_workspace_credential(
    workspace: Workspace, provider: str
) -> tuple[ProviderCredential | None, bool]:
    """
    Resolve a BYOK credential for ``workspace`` checking vault-level overrides first
    and falling back to the vault owner's default vault credential.

    Returns ``(credential_or_none, is_inherited)``.
    """
    override = ProviderCredential.objects.filter(
        workspace=workspace, provider=provider
    ).first()
    if override is not None:
        return override, False

    default_ws = get_owner_default_workspace(workspace.owner)
    if default_ws is not None and default_ws.id != workspace.id:
        inherited = ProviderCredential.objects.filter(
            workspace=default_ws, provider=provider
        ).first()
        if inherited is not None:
            return inherited, True

    return None, False


def resolve_workspace_secret(workspace: Workspace, provider: str) -> str:
    """Decrypt a provider credential using vault-override -> owner-default inheritance."""
    cred, _ = resolve_workspace_credential(workspace, provider)
    return cred.get_secret() if cred is not None else ""


_BLOCKED_OLLAMA_HOST_SUFFIXES = (
    ".svc",
    ".cluster.local",
    ".internal",
    ".amazonaws.com",
    ".metadata",
)
_BLOCKED_OLLAMA_EXACT_HOSTS = {
    "169.254.169.254",
    "100.100.100.200",
    "metadata.google.internal",
    "metadata",
    "kubernetes",
    "kubernetes.default",
    "postgres",
    "postgresql",
    "redis",
    "stackerstash-backend",
    "stackerstash-frontend",
    "stackerstash-redis",
}


def validate_ollama_url(raw_url: str) -> str:
    """Validate an OLLAMA_URL credential against SSRF, cloud metadata, and internal cluster services."""
    from config.safe_http import is_global_ip

    cleaned = (raw_url or "").strip().rstrip("/")
    parsed = urlparse(cleaned)
    scheme = (parsed.scheme or "").lower()
    if scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("OLLAMA_URL must be a valid http:// or https:// URL.")
    if parsed.username or parsed.password:
        raise ValueError("OLLAMA_URL must not contain embedded credentials.")
    if parsed.path not in {"", "/"} or parsed.params or parsed.query or parsed.fragment:
        raise ValueError("OLLAMA_URL must not contain a path, query string, or fragment.")

    hostname = parsed.hostname.strip().lower().rstrip(".")
    if not hostname:
        raise ValueError("OLLAMA_URL must be a valid http:// or https:// URL.")

    allowed_ports = set(getattr(settings, "OLLAMA_ALLOWED_PORTS", {80, 443, 11434}))
    port = parsed.port or (443 if scheme == "https" else 80)
    if port not in allowed_ports:
        raise ValueError(f"Port {port} is not allowed for OLLAMA_URL.")

    # Always block cloud metadata endpoints
    if (
        hostname in {"169.254.169.254", "100.100.100.200", "metadata.google.internal", "metadata"}
        or hostname.endswith(".metadata")
    ):
        raise ValueError(f"Blocked internal or metadata host for OLLAMA_URL: {hostname}")

    # Reject non-canonical numeric/hex/octal IPv4 literals (e.g. 2130706433, 0x7f000001, 0177.0.0.1)
    if hostname.isdigit() or hostname.startswith("0x") or (
        all(part.isdigit() or part.startswith("0x") for part in hostname.split("."))
        and any(
            (len(part) > 1 and part.startswith("0")) or part.startswith("0x")
            for part in hostname.split(".")
        )
    ):
        raise ValueError(f"Non-canonical IP literal rejected for OLLAMA_URL: {hostname}")

    allowed_hosts = {
        h.strip().lower().rstrip(".")
        for h in getattr(settings, "OLLAMA_ALLOWED_HOSTS", [])
        if h.strip()
    }

    # If the host is explicitly allowlisted by cluster operator or settings, permit it
    if hostname in allowed_hosts:
        return f"{scheme}://{parsed.netloc}"

    if hostname in _BLOCKED_OLLAMA_EXACT_HOSTS or hostname.endswith(_BLOCKED_OLLAMA_HOST_SUFFIXES):
        raise ValueError(f"Blocked internal or metadata host for OLLAMA_URL: {hostname}")
    try:
        ip = ipaddress.ip_address(hostname.split("%", 1)[0])
    except ValueError:
        ip = None

    if ip is not None:
        if not is_global_ip(str(ip)):
            raise ValueError(f"Blocked non-global IP address for OLLAMA_URL: {hostname}")
    elif hostname in {"localhost", "localhost.localdomain"} or hostname.endswith((".localhost", ".local")):
        raise ValueError(f"Local hostname for OLLAMA_URL is not allowlisted: {hostname}")

    return f"{scheme}://{parsed.netloc}"


def create_default_workspace_for_user(
    user: User, name: str | None = None, description: str = ""
) -> Workspace:
    """Create a default workspace and owner membership for a newly registered user."""
    base_name = name or (user.display_name or user.email.split("@")[0])
    ws_name = f"{base_name}'s Vault" if not name else name.strip()[:120]
    base_slug = slugify(base_name) or "vault"
    slug = f"{base_slug}-{str(uuid.uuid4())[:6]}"
    has_default = Workspace.objects.filter(owner=user, is_default=True).exists()
    workspace = Workspace.objects.create(
        name=ws_name,
        slug=slug,
        description=(description or "").strip()[:240],
        owner=user,
        is_default=not has_default,
    )
    WorkspaceMembership.objects.create(
        workspace=workspace,
        user=user,
        role=WorkspaceMembership.Role.OWNER,
    )
    return workspace


class PlanTier(models.TextChoices):
    """Supported subscription tiers."""

    FREE = "FREE", "Free"
    PLUS = "PLUS", "Plus ($9.99/mo)"
    UNLIMITED = "UNLIMITED", "Unlimited ($19.99/mo)"
    DEALER_PRO = "DEALER_PRO", "Dealer / Shop Pro ($59.99/mo)"
    DEDICATED = "DEDICATED", "Dedicated Server ($99.99/mo)"


class BillingInterval(models.TextChoices):
    """Stripe billing cadence for paid tiers (annual = 2 months free)."""

    MONTHLY = "monthly", "Monthly"
    ANNUAL = "annual", "Annual"


# Ascending entitlement order; a higher rank includes every lower rank's features.
TIER_RANK: dict[str, int] = {
    PlanTier.FREE: 0,
    PlanTier.PLUS: 1,
    PlanTier.UNLIMITED: 2,
    PlanTier.DEALER_PRO: 3,
    PlanTier.DEDICATED: 4,
}

PLAN_CATALOG: dict[str, dict[str, Any]] = {
    PlanTier.FREE: {
        "tier": PlanTier.FREE,
        "name": "Collector Vault (Free)",
        "monthly_price_cents": 0,
        "annual_price_cents": 0,
        "price_display": "Free",
        "annual_price_display": "Free",
        "max_vaults": 1,
        "max_items": 100,
        "dedicated_server": False,
        "dealer_suite": False,
        "summary": "1 Vault / 100 Items",
    },
    PlanTier.PLUS: {
        "tier": PlanTier.PLUS,
        "name": "Plus",
        "monthly_price_cents": 999,
        "annual_price_cents": 9900,
        "price_display": "$9.99/mo",
        "annual_price_display": "$99/yr",
        "max_vaults": 10,
        "max_items": None,
        "dedicated_server": False,
        "dealer_suite": False,
        "summary": "10 Vaults / Unlimited Items",
    },
    PlanTier.UNLIMITED: {
        "tier": PlanTier.UNLIMITED,
        "name": "Unlimited",
        "monthly_price_cents": 1999,
        "annual_price_cents": 19900,
        "price_display": "$19.99/mo",
        "annual_price_display": "$199/yr",
        "max_vaults": None,
        "max_items": None,
        "dedicated_server": False,
        "dealer_suite": False,
        "summary": "Unlimited Vaults / Unlimited Items",
    },
    PlanTier.DEALER_PRO: {
        "tier": PlanTier.DEALER_PRO,
        "name": "Dealer / Shop Pro",
        "monthly_price_cents": 5999,
        "annual_price_cents": 59900,
        "price_display": "$59.99/mo",
        "annual_price_display": "$599/yr",
        "max_vaults": None,
        "max_items": None,
        "dedicated_server": False,
        "dealer_suite": True,
        "summary": "Unlimited Vaults / Items + Buy Desk, Consignment & Customer CRM",
    },
    PlanTier.DEDICATED: {
        "tier": PlanTier.DEDICATED,
        "name": "Dedicated Server",
        "monthly_price_cents": 9999,
        "annual_price_cents": 99900,
        "price_display": "$99.99/mo",
        "annual_price_display": "$999/yr",
        "max_vaults": None,
        "max_items": None,
        "dedicated_server": True,
        "dealer_suite": True,
        "summary": "Dedicated Servers with Unlimited Vaults / Unlimited Items + Dealer Suite",
    },
}


class AccountSubscription(models.Model):
    """Stores the subscription tier, Stripe billing linkage, and admin overrides per User."""

    class Source(models.TextChoices):
        DEFAULT = "DEFAULT", "Default Free"
        STRIPE = "STRIPE", "Stripe Subscription"
        APPLE_IAP = "APPLE_IAP", "Apple App Store IAP"
        GOOGLE_PLAY = "GOOGLE_PLAY", "Google Play Billing"
        ADMIN_OVERRIDE = "ADMIN_OVERRIDE", "Global Admin Override"

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        TRIALING = "TRIALING", "Trialing"
        PAST_DUE = "PAST_DUE", "Past Due"
        PAUSED = "PAUSED", "Paused"
        CANCELED = "CANCELED", "Canceled"
        INCOMPLETE = "INCOMPLETE", "Incomplete"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="subscription"
    )
    tier = models.CharField(
        max_length=16, choices=PlanTier.choices, default=PlanTier.FREE
    )
    source = models.CharField(
        max_length=24, choices=Source.choices, default=Source.DEFAULT
    )
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.ACTIVE
    )
    stripe_tier = models.CharField(
        max_length=16, choices=PlanTier.choices, default=PlanTier.FREE
    )
    stripe_status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.ACTIVE
    )
    stripe_customer_id = models.CharField(max_length=128, blank=True, default="")
    stripe_subscription_id = models.CharField(max_length=128, blank=True, default="")
    stripe_price_id = models.CharField(max_length=128, blank=True, default="")
    billing_interval = models.CharField(
        max_length=8, choices=BillingInterval.choices, default=BillingInterval.MONTHLY
    )
    iap_transaction_id = models.CharField(max_length=256, blank=True, default="", db_index=True)
    current_period_end = models.DateTimeField(null=True, blank=True)
    last_stripe_event_created = models.DateTimeField(null=True, blank=True)
    cancel_at_period_end = models.BooleanField(default=False)
    admin_notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["stripe_customer_id"],
                condition=~Q(stripe_customer_id=""),
                name="uniq_nonempty_stripe_customer_id",
            ),
            models.UniqueConstraint(
                fields=["stripe_subscription_id"],
                condition=~Q(stripe_subscription_id=""),
                name="uniq_nonempty_stripe_subscription_id",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user.email}: {self.tier} ({self.source}/{self.status})"


class StripeWebhookEvent(models.Model):
    """Idempotency ledger for processed Stripe webhook event IDs."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event_id = models.CharField(max_length=128, unique=True)
    event_type = models.CharField(max_length=128)
    stripe_created = models.DateTimeField(null=True, blank=True)
    processed_at = models.DateTimeField(auto_now_add=True)


class StoreWebhookEvent(models.Model):
    """Idempotency ledger for Apple ASN v2 and Google Play RTDN notifications."""

    class Provider(models.TextChoices):
        APPLE = "APPLE", "Apple App Store"
        GOOGLE = "GOOGLE", "Google Play"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    provider = models.CharField(max_length=16, choices=Provider.choices)
    event_id = models.CharField(max_length=256)
    event_type = models.CharField(max_length=128, blank=True, default="")
    processed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "event_id"],
                name="uniq_store_webhook_provider_event",
            )
        ]


_SUBDOMAIN_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{1,61}[a-z0-9])?$")
_RESERVED_SUBDOMAINS = {
    "www",
    "api",
    "admin",
    "super-admin",
    "app",
    "mail",
    "smtp",
    "ftp",
    "status",
    "docs",
    "support",
    "billing",
    "auth",
    "cdn",
    "media",
    "static",
}


def validate_dedicated_subdomain(raw: str, *, exclude_user_id=None) -> str:
    """Validate RFC 1035 dedicated subdomain format, reserved list, and uniqueness."""
    cleaned = (raw or "").strip().lower()
    if not cleaned:
        return ""
    if not _SUBDOMAIN_RE.fullmatch(cleaned):
        raise ValueError(
            "Subdomain must be 3-63 lowercase alphanumeric characters or hyphens."
        )
    if cleaned in _RESERVED_SUBDOMAINS:
        raise ValueError(f"Subdomain '{cleaned}' is reserved.")
    qs = DedicatedServerInstance.objects.filter(requested_subdomain__iexact=cleaned)
    if exclude_user_id is not None:
        qs = qs.exclude(user_id=exclude_user_id)
    if qs.exists():
        raise ValueError(f"Subdomain '{cleaned}' is already taken.")
    return cleaned


def validate_dedicated_url(raw: str) -> str:
    """Validate dedicated_url is HTTPS, <= 200 chars, and matches configured base domain."""
    cleaned = (raw or "").strip()
    if not cleaned:
        return ""
    if len(cleaned) > 200:
        raise ValueError("Dedicated URL must be at most 200 characters.")
    parsed = urlparse(cleaned)
    if (parsed.scheme or "").lower() != "https" or not parsed.hostname:
        raise ValueError("Dedicated URL must use https://.")
    base_domain = (getattr(settings, "DEDICATED_HOST_BASE_DOMAIN", "") or "").strip().lower()
    host = parsed.hostname.strip().lower()
    if base_domain and not (host == base_domain or host.endswith(f".{base_domain}")):
        raise ValueError(f"Dedicated URL host must end with .{base_domain}.")
    return cleaned


class DedicatedServerInstance(models.Model):
    """Tracks provisioning state and host URL for $99.99 Dedicated Server accounts."""

    class Status(models.TextChoices):
        REQUESTED = "REQUESTED", "Requested"
        PROVISIONING = "PROVISIONING", "Provisioning"
        ACTIVE = "ACTIVE", "Active"
        SUSPENDED = "SUSPENDED", "Suspended"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="dedicated_instance"
    )
    status = models.CharField(
        max_length=24, choices=Status.choices, default=Status.REQUESTED
    )
    requested_subdomain = models.CharField(max_length=80, blank=True, default="")
    dedicated_url = models.URLField(blank=True, default="")
    admin_notes = models.TextField(blank=True, default="")
    provisioned_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"{self.user.email}: {self.status} ({self.dedicated_url or 'pending'})"


class PlanLimitExceeded(Exception):
    """Raised when an account exceeds its active tier vault or item quota."""

    def __init__(
        self,
        *,
        detail: str,
        limit_type: str,
        current_usage: int,
        limit: int,
        current_tier: str,
        required_tier: str | None = None,
    ) -> None:
        super().__init__(detail)
        self.detail = detail
        self.limit_type = limit_type
        self.current_usage = current_usage
        self.limit = limit
        self.current_tier = current_tier
        self.required_tier = required_tier


def get_or_create_subscription(user: User) -> AccountSubscription:
    """Lazy-create or return the user's AccountSubscription defaulting to FREE."""
    sub, _ = AccountSubscription.objects.get_or_create(user=user)
    return sub


def ensure_dedicated_instance(
    user: User, requested_subdomain: str = ""
) -> DedicatedServerInstance:
    """Create or update a DedicatedServerInstance tracking record when DEDICATED activates."""
    cleaned_sub = validate_dedicated_subdomain(requested_subdomain, exclude_user_id=user.id)
    inst, created = DedicatedServerInstance.objects.get_or_create(
        user=user,
        defaults={"requested_subdomain": cleaned_sub},
    )
    if not created and cleaned_sub and not inst.requested_subdomain:
        inst.requested_subdomain = cleaned_sub
        inst.save(update_fields=["requested_subdomain", "updated_at"])
    return inst


def _resolve_effective_tier(sub: AccountSubscription) -> str:
    if sub.source == AccountSubscription.Source.ADMIN_OVERRIDE:
        return sub.tier
    if sub.tier == PlanTier.FREE:
        return PlanTier.FREE
    if sub.status in {
        AccountSubscription.Status.ACTIVE,
        AccountSubscription.Status.TRIALING,
    }:
        return sub.tier
    return PlanTier.FREE


def get_user_usage_counts(user: User) -> tuple[int, int]:
    """Return `(owned_vault_count, active_item_count)` across vaults owned by `user`."""
    from apps.catalog.models import CollectionItem

    owned_vaults = Workspace.objects.filter(owner=user).count()
    active_items = (
        CollectionItem.objects.filter(workspace__owner=user)
        .exclude(status=CollectionItem.Status.SOLD)
        .count()
    )
    return owned_vaults, active_items


def get_user_entitlement_status(user: User) -> dict[str, Any]:
    """Evaluate active tier limits, enforcement toggle, usage counts, and dedicated server info."""
    enforce = bool(getattr(settings, "BILLING_ENFORCE_TIERS", True))
    sub = get_or_create_subscription(user)
    effective_tier = _resolve_effective_tier(sub)
    plan = PLAN_CATALOG.get(effective_tier, PLAN_CATALOG[PlanTier.FREE])
    owned_vault_count, active_item_count = get_user_usage_counts(user)
    dedicated = DedicatedServerInstance.objects.filter(user=user).first()
    return {
        "tier": effective_tier,
        "plan": plan,
        "source": sub.source,
        "status": sub.status,
        "enforce_tiers": enforce,
        "max_vaults": plan["max_vaults"] if enforce else None,
        "max_items": plan["max_items"] if enforce else None,
        "owned_vault_count": owned_vault_count,
        "active_item_count": active_item_count,
        "cancel_at_period_end": sub.cancel_at_period_end,
        "current_period_end": sub.current_period_end,
        "has_stripe_customer": bool(sub.stripe_customer_id),
        "billing_interval": sub.billing_interval,
        "dedicated_instance": dedicated,
    }


def get_remaining_active_item_slots(user: User) -> int | None:
    """Return remaining non-SOLD catalog item slots for `user`, or None when unlimited."""
    ent = get_user_entitlement_status(user)
    if not ent["enforce_tiers"] or ent["max_items"] is None:
        return None
    return max(0, int(ent["max_items"]) - int(ent["active_item_count"]))


def assert_can_create_vault(user: User, adding: int = 1) -> None:
    """Raise `PlanLimitExceeded` if creating another owned vault exceeds the user's tier."""
    if adding <= 0:
        return
    with transaction.atomic():
        locked_user = User.objects.select_for_update().get(pk=user.pk)
        ent = get_user_entitlement_status(locked_user)
        if not ent["enforce_tiers"] or ent["max_vaults"] is None:
            return
        if ent["owned_vault_count"] + adding > ent["max_vaults"]:
            raise PlanLimitExceeded(
                detail=(
                    f"Your {ent['plan']['name']} plan includes up to "
                    f"{ent['max_vaults']} owned vault(s). Upgrade your plan to add more vaults."
                ),
                limit_type="vaults",
                current_usage=ent["owned_vault_count"],
                limit=ent["max_vaults"],
                current_tier=ent["tier"],
            )


def assert_can_add_active_items(user: User, adding: int = 1) -> None:
    """Raise `PlanLimitExceeded` if adding non-SOLD catalog items exceeds `user`'s tier."""
    if adding <= 0:
        return
    with transaction.atomic():
        locked_user = User.objects.select_for_update().get(pk=user.pk)
        ent = get_user_entitlement_status(locked_user)
        if not ent["enforce_tiers"] or ent["max_items"] is None:
            return
        if ent["active_item_count"] + adding > ent["max_items"]:
            raise PlanLimitExceeded(
                detail=(
                    f"Your {ent['plan']['name']} plan includes up to "
                    f"{ent['max_items']} active items across your vaults. "
                    "Upgrade your plan or mark sold items as Sold to add more."
                ),
                limit_type="items",
                current_usage=ent["active_item_count"],
                limit=ent["max_items"],
                current_tier=ent["tier"],
            )



def tier_includes(tier: str, minimum_tier: str) -> bool:
    """True when `tier` ranks at or above `minimum_tier` (DEDICATED includes DEALER_PRO)."""
    return TIER_RANK.get(tier, 0) >= TIER_RANK.get(minimum_tier, 0)


def require_tier(user: User, minimum_tier: str, *, feature: str = "This feature") -> dict[str, Any]:
    """Feature gate: raise `PlanLimitExceeded` (HTTP 402) unless `user` holds `minimum_tier` or higher.

    Respects `BILLING_ENFORCE_TIERS`; when enforcement is off every tier passes. Returns the
    entitlement status dict so callers can reuse it.
    """
    ent = get_user_entitlement_status(user)
    if not ent["enforce_tiers"] or tier_includes(ent["tier"], minimum_tier):
        return ent
    label = PLAN_CATALOG.get(minimum_tier, {}).get("name", minimum_tier)
    raise PlanLimitExceeded(
        detail=f"{feature} requires the {label} plan or higher. Upgrade to unlock.",
        limit_type="tier_feature",
        current_usage=0,
        limit=0,
        current_tier=ent["tier"],
        required_tier=str(minimum_tier),
    )


def require_dealer_pro(user: User, *, feature: str = "The Dealer Suite") -> dict[str, Any]:
    """Shortcut for `require_tier(user, "DEALER_PRO")` (DEALER_PRO or DEDICATED)."""
    return require_tier(user, PlanTier.DEALER_PRO, feature=feature)


def has_dealer_suite(user: User) -> bool:
    """Non-raising check: True when `user` may use the Dealer Suite (or tiers are not enforced)."""
    ent = get_user_entitlement_status(user)
    return (not ent["enforce_tiers"]) or tier_includes(ent["tier"], PlanTier.DEALER_PRO)


class PlatformVisionUsage(models.Model):
    """UTC-month ledger of platform Gemini vision units consumed by an account owner.

    Editors spend the vault owner's row. ``used`` is incremented under
    ``select_for_update`` immediately before a platform HTTP call and decremented
    on provider failure so at most one unit can leak if a worker crashes mid-call.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="platform_vision_usage")
    period = models.CharField(max_length=7, db_index=True, help_text="UTC calendar month YYYY-MM")
    used = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "period"], name="uniq_platform_vision_user_period"),
        ]
        indexes = [
            models.Index(fields=["user", "-period"], name="plat_vis_user_period_idx"),
        ]

    def __str__(self) -> str:
        return f"PlatformVisionUsage({self.user_id}, {self.period}, used={self.used})"


class ProductFeedback(models.Model):
    """Signed-in collector feedback note stored for operators (no secrets or tokens)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="feedback_notes")
    route = models.CharField(max_length=255, blank=True, default="")
    reply_email = models.EmailField(blank=True, default="")
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Feedback({self.user.email}, {self.route})"


class NewsletterSubscriber(models.Model):
    """Double opt-in marketing newsletter subscriber."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SUBSCRIBED = "subscribed", "Subscribed"
        UNSUBSCRIBED = "unsubscribed", "Unsubscribed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    confirm_token_hash = models.CharField(max_length=64, blank=True, default="", db_index=True)
    unsubscribe_token_hash = models.CharField(max_length=64, blank=True, default="", db_index=True)
    last_confirm_sent_at = models.DateTimeField(null=True, blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    unsubscribed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Newsletter({self.email}, {self.status})"


class ExternalIdentity(models.Model):
    """Links an external OAuth/OIDC provider subject (Google or Apple) to a User.

    Stores only the provider name and stable subject identifier — never raw ID or access tokens.
    """

    class Provider(models.TextChoices):
        GOOGLE = "google", "Google"
        APPLE = "apple", "Apple"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="external_identities")
    provider = models.CharField(max_length=20, choices=Provider.choices)
    subject = models.CharField(max_length=255)
    email = models.EmailField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "subject"],
                name="uniq_external_identity_provider_subject",
            )
        ]

    def __str__(self) -> str:
        return f"{self.provider}:{self.subject}"


class WebAuthnCredential(models.Model):
    """Registered WebAuthn passkey public key + sign counter for a user."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="webauthn_credentials")
    credential_id = models.CharField(max_length=512, unique=True)
    public_key = models.BinaryField()
    sign_count = models.PositiveIntegerField(default=0)
    label = models.CharField(max_length=120, default="Passkey")
    transports = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Passkey({self.user.email}, {self.label})"


class WebAuthnChallenge(models.Model):
    """Short-lived (5-minute) single-use WebAuthn registration, login, or step-up challenge."""

    class Purpose(models.TextChoices):
        REGISTER = "register", "Register"
        LOGIN = "login", "Login"
        STEP_UP = "step_up", "Step Up"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="webauthn_challenges",
    )
    challenge = models.CharField(max_length=255, db_index=True)
    purpose = models.CharField(max_length=20, choices=Purpose.choices)
    expires_at = models.DateTimeField(db_index=True)
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"WebAuthnChallenge({self.purpose}, {self.id})"



