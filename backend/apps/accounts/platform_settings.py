from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

from django.conf import settings
from django.db import OperationalError, ProgrammingError

from .crypto import mask_secret

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SettingSpec:
    key: str
    label: str
    group: str
    input_type: str
    is_secret: bool
    description: str
    placeholder: str
    default_value: str = ""


SETTING_SPECS: tuple[SettingSpec, ...] = (
    # General & Enforcement
    SettingSpec(
        key="BILLING_ENFORCE_TIERS",
        label="Enforce Plan Tiers & Quotas",
        group="general",
        input_type="boolean",
        is_secret=False,
        description="Enforce vault/item limits, Dealer Suite gating, and fail-closed IAP verification.",
        placeholder="true",
        default_value="true",
    ),
    SettingSpec(
        key="APP_BASE_URL",
        label="App Base URL",
        group="general",
        input_type="url",
        is_secret=False,
        description="Canonical HTTPS origin used for Stripe return URLs and webhook display.",
        placeholder="https://stackerstash.com",
        default_value="https://stackerstash.com",
    ),
    # Stripe Web Checkout & Portal
    SettingSpec(
        key="STRIPE_SECRET_KEY",
        label="Stripe Secret Key",
        group="stripe",
        input_type="secret",
        is_secret=True,
        description="Secret or restricted API key (sk_live_/sk_test_/rk_live_/rk_test_) for Checkout & Portal.",
        placeholder="sk_live_...",
    ),
    SettingSpec(
        key="STRIPE_WEBHOOK_SECRET",
        label="Stripe Webhook Signing Secret",
        group="stripe",
        input_type="secret",
        is_secret=True,
        description="Signing secret (whsec_...) for verifying incoming Stripe webhook events.",
        placeholder="whsec_...",
    ),
    SettingSpec(
        key="STRIPE_PRICE_PLUS",
        label="Stripe Price ID — Plus (Monthly)",
        group="stripe",
        input_type="text",
        is_secret=False,
        description="Recurring monthly Price ID ($9.99/mo) for the Plus tier.",
        placeholder="price_...",
    ),
    SettingSpec(
        key="STRIPE_PRICE_UNLIMITED",
        label="Stripe Price ID — Unlimited (Monthly)",
        group="stripe",
        input_type="text",
        is_secret=False,
        description="Recurring monthly Price ID ($19.99/mo) for the Unlimited tier.",
        placeholder="price_...",
    ),
    SettingSpec(
        key="STRIPE_PRICE_DEALER_PRO",
        label="Stripe Price ID — Dealer Pro (Monthly)",
        group="stripe",
        input_type="text",
        is_secret=False,
        description="Recurring monthly Price ID ($59.99/mo) for the Dealer / Shop Pro tier.",
        placeholder="price_...",
    ),
    SettingSpec(
        key="STRIPE_PRICE_PLUS_ANNUAL",
        label="Stripe Price ID — Plus (Annual)",
        group="stripe",
        input_type="text",
        is_secret=False,
        description="Recurring annual Price ID ($99/yr) for the Plus tier.",
        placeholder="price_...",
    ),
    SettingSpec(
        key="STRIPE_PRICE_UNLIMITED_ANNUAL",
        label="Stripe Price ID — Unlimited (Annual)",
        group="stripe",
        input_type="text",
        is_secret=False,
        description="Recurring annual Price ID ($199/yr) for the Unlimited tier.",
        placeholder="price_...",
    ),
    SettingSpec(
        key="STRIPE_PRICE_DEALER_PRO_ANNUAL",
        label="Stripe Price ID — Dealer Pro (Annual)",
        group="stripe",
        input_type="text",
        is_secret=False,
        description="Recurring annual Price ID ($599/yr) for the Dealer / Shop Pro tier.",
        placeholder="price_...",
    ),
    # Apple App Store IAP
    SettingSpec(
        key="APPLE_SHARED_SECRET",
        label="Apple App Store Shared Secret",
        group="apple_iap",
        input_type="secret",
        is_secret=True,
        description="App-specific shared secret for StoreKit receipt verification and ASN enforcement.",
        placeholder="App Store shared secret",
    ),
    SettingSpec(
        key="APPLE_BUNDLE_ID",
        label="Apple Bundle ID",
        group="apple_iap",
        input_type="text",
        is_secret=False,
        description="Expected iOS bundle identifier for App Store purchases.",
        placeholder="com.stackerstash.mobile",
        default_value="com.stackerstash.mobile",
    ),
    # Google Play IAP
    SettingSpec(
        key="GOOGLE_PLAY_SERVICE_ACCOUNT_JSON",
        label="Google Play Service Account JSON",
        group="google_play",
        input_type="json_secret",
        is_secret=True,
        description="Full JSON key for the Google Play service account used for IAP/RTDN enforcement.",
        placeholder='{"type": "service_account", "client_email": "...", ...}',
    ),
    SettingSpec(
        key="GOOGLE_PLAY_PACKAGE_NAME",
        label="Google Play Package Name",
        group="google_play",
        input_type="text",
        is_secret=False,
        description="Expected Android package name for Play Billing purchases and RTDN events.",
        placeholder="com.stackerstash.mobile",
        default_value="com.stackerstash.mobile",
    ),
    # Transactional Email (Resend)
    SettingSpec(
        key="RESEND_API_KEY",
        label="Resend API Key",
        group="email",
        input_type="secret",
        is_secret=True,
        description="API key (re_...) used for sending transactional verification, reset, invite, and alert emails.",
        placeholder="re_...",
    ),
    SettingSpec(
        key="EMAIL_FROM",
        label="From Email Header",
        group="email",
        input_type="text",
        is_secret=False,
        description="Verified sender identity shown on outbound emails.",
        placeholder="Stacker Stash <noreply@stackerstash.com>",
        default_value="Stacker Stash <noreply@stackerstash.com>",
    ),
    SettingSpec(
        key="EMAIL_REPLY_TO",
        label="Reply-To Email Address",
        group="email",
        input_type="text",
        is_secret=False,
        description="Default Reply-To address applied to outbound transactional emails.",
        placeholder="noreply@stackerstash.com",
        default_value="noreply@stackerstash.com",
    ),
    # Platform AI Vision & Pricing Sync
    SettingSpec(
        key="PLATFORM_GEMINI_API_KEY",
        label="Platform Gemini API Key",
        group="ai_vision",
        input_type="secret",
        is_secret=True,
        description="Server-only Gemini API key for metered scans on vaults without BYOK vision keys.",
        placeholder="AIza...",
    ),
    SettingSpec(
        key="PLATFORM_GEMINI_MODEL",
        label="Platform Gemini Model",
        group="ai_vision",
        input_type="text",
        is_secret=False,
        description="Optional Gemini model override for platform vision requests.",
        placeholder="gemini-2.5-flash",
    ),
    SettingSpec(
        key="GEMINI_SEARCH_GROUNDING_ENABLED",
        label="Gemini Search Grounding",
        group="ai_vision",
        input_type="boolean",
        is_secret=False,
        description="Enable grounded web search fallback during daily local pricing sync.",
        placeholder="true",
        default_value="true",
    ),
    SettingSpec(
        key="PLATFORM_OLLAMA_URL",
        label="Platform Ollama VLM URL",
        group="ai_vision",
        input_type="url",
        is_secret=False,
        description="Optional self-hosted Ollama endpoint tried before metered Platform Gemini.",
        placeholder="https://ollama.example.com",
    ),
    SettingSpec(
        key="PLATFORM_OLLAMA_TEXT_URL",
        label="Platform Ollama Text / CPU URL",
        group="ai_vision",
        input_type="url",
        is_secret=False,
        description="Optional separate Ollama endpoint for text normalization and text-only appraisal (falls back to Platform Ollama VLM URL when blank).",
        placeholder="http://ollama-cpu.ollama.svc.cluster.local:11434",
    ),
    SettingSpec(
        key="PLATFORM_OLLAMA_VISION_MODEL",
        label="Platform Ollama Vision Model",
        group="ai_vision",
        input_type="text",
        is_secret=False,
        description="Vision model tag hosted on the Platform Ollama server.",
        placeholder="qwen3-vl:8b",
        default_value="qwen3-vl:8b",
    ),
    SettingSpec(
        key="PLATFORM_OLLAMA_TEXT_MODEL",
        label="Platform Ollama Text / Normalization Model",
        group="ai_vision",
        input_type="text",
        is_secret=False,
        description="Text model tag hosted on the Platform Ollama server for title normalization and text-only appraisal.",
        placeholder="qwen3:8b",
        default_value="qwen3:8b",
    ),
    SettingSpec(
        key="PLATFORM_OLLAMA_TIMEOUT_SECONDS",
        label="Platform Ollama Timeout (s)",
        group="ai_vision",
        input_type="number",
        is_secret=False,
        description="Request timeout in seconds for Platform Ollama vision calls.",
        placeholder="18.0",
        default_value="18.0",
    ),
    SettingSpec(
        key="PLATFORM_OLLAMA_MIN_CONFIDENCE",
        label="Platform Ollama Min Confidence",
        group="ai_vision",
        input_type="number",
        is_secret=False,
        description="Confidence threshold (0.0 to 1.0) required to accept an Ollama result without fallback.",
        placeholder="0.70",
        default_value="0.70",
    ),
    SettingSpec(
        key="NUMISTA_SYNC_API_KEY",
        label="Numista Sync API Key",
        group="ai_vision",
        input_type="secret",
        is_secret=True,
        description="API key used by the daily local pricing sync worker to query Numista.",
        placeholder="Numista API key",
    ),
    SettingSpec(
        key="LOCAL_PRICING_NUMISTA_DAILY_BUDGET",
        label="Numista Daily Sync Budget",
        group="ai_vision",
        input_type="integer",
        is_secret=False,
        description="Maximum Numista API calls allowed per day during local pricing sync.",
        placeholder="50",
        default_value="50",
    ),
    SettingSpec(
        key="LOCAL_PRICING_GROUNDED_DAILY_CAP",
        label="Grounded Search Daily Cap",
        group="ai_vision",
        input_type="integer",
        is_secret=False,
        description="Maximum grounded Gemini searches allowed per day during local pricing sync.",
        placeholder="20",
        default_value="20",
    ),
    # Grading & Cert Verification APIs
    SettingSpec(
        key="PLATFORM_PCGS_API_TOKEN",
        label="Platform PCGS API Token",
        group="grading_certs",
        input_type="secret",
        is_secret=True,
        description="Server-level PCGS Public API token for cert verification and population lookups.",
        placeholder="PCGS bearer token",
    ),
    SettingSpec(
        key="PLATFORM_PSA_API_TOKEN",
        label="Platform PSA API Token",
        group="grading_certs",
        input_type="secret",
        is_secret=True,
        description="Server-level PSA Public API token for trading card cert verification.",
        placeholder="PSA bearer token",
    ),
    SettingSpec(
        key="PLATFORM_NGC_API_TOKEN",
        label="Platform NGC API Token (Optional)",
        group="grading_certs",
        input_type="secret",
        is_secret=True,
        description="Optional — private NGC partner API only (NGC has no public self-serve API; slabs still link to ngccoin.com/certlookup/).",
        placeholder="Optional private NGC API token",
    ),
    # Marketplace Syndication (eBay & Shopify)
    SettingSpec(
        key="EBAY_OAUTH_ENV",
        label="eBay OAuth Environment",
        group="syndication",
        input_type="text",
        is_secret=False,
        description="Target eBay environment: production or sandbox.",
        placeholder="production",
        default_value="production",
    ),
    SettingSpec(
        key="EBAY_OAUTH_CLIENT_ID",
        label="eBay OAuth Client ID",
        group="syndication",
        input_type="text",
        is_secret=False,
        description="Platform-level eBay OAuth App ID (vaults can override with BYOK).",
        placeholder="eBay App ID",
    ),
    SettingSpec(
        key="EBAY_OAUTH_CLIENT_SECRET",
        label="eBay OAuth Client Secret",
        group="syndication",
        input_type="secret",
        is_secret=True,
        description="Platform-level eBay OAuth Cert ID secret.",
        placeholder="eBay Client Secret",
    ),
    SettingSpec(
        key="EBAY_OAUTH_RU_NAME",
        label="eBay OAuth RuName",
        group="syndication",
        input_type="text",
        is_secret=False,
        description="eBay Redirect URL name (RuName) registered for OAuth callbacks.",
        placeholder="eBay RuName",
    ),
    SettingSpec(
        key="EBAY_MARKETPLACE_VERIFICATION_TOKEN",
        label="eBay Account Deletion Verification Token",
        group="syndication",
        input_type="secret",
        is_secret=True,
        description="32-80 char verification token configured in eBay Developer Portal for Marketplace Account Deletion notifications.",
        placeholder="32-80 character alphanumeric, hyphen, or underscore token",
    ),
    SettingSpec(
        key="SHOPIFY_APP_CLIENT_ID",
        label="Shopify App Client ID",
        group="syndication",
        input_type="text",
        is_secret=False,
        description="Shopify Partner App Client ID for dealer storefront syndication.",
        placeholder="Shopify Client ID",
    ),
    SettingSpec(
        key="SHOPIFY_APP_CLIENT_SECRET",
        label="Shopify App Client Secret",
        group="syndication",
        input_type="secret",
        is_secret=True,
        description="Shopify Partner App Client Secret.",
        placeholder="Shopify Client Secret",
    ),
    SettingSpec(
        key="SHOPIFY_API_VERSION",
        label="Shopify API Version",
        group="syndication",
        input_type="text",
        is_secret=False,
        description="Shopify Admin API version string.",
        placeholder="2025-01",
        default_value="2025-01",
    ),
    SettingSpec(
        key="SHOPIFY_OAUTH_SCOPES",
        label="Shopify OAuth Scopes",
        group="syndication",
        input_type="text",
        is_secret=False,
        description="Comma-separated Shopify OAuth permission scopes.",
        placeholder="read_products,write_products,read_inventory,write_inventory",
        default_value="read_products,write_products,read_inventory,write_inventory",
    ),
    # Web Push Alerts (VAPID)
    SettingSpec(
        key="VAPID_PUBLIC_KEY",
        label="VAPID Public Key",
        group="push_notifications",
        input_type="text",
        is_secret=False,
        description="Public Web Push application server key served to browsers.",
        placeholder="Base64url VAPID public key",
    ),
    SettingSpec(
        key="VAPID_PRIVATE_KEY",
        label="VAPID Private Key",
        group="push_notifications",
        input_type="secret",
        is_secret=True,
        description="Private Web Push signing key used to send browser notifications.",
        placeholder="VAPID private key",
    ),
    SettingSpec(
        key="VAPID_CLAIM_EMAIL",
        label="VAPID Claim Email",
        group="push_notifications",
        input_type="text",
        is_secret=False,
        description="Contact mailto: URI included in Web Push VAPID JWT claims.",
        placeholder="mailto:noreply@stackerstash.com",
        default_value="mailto:noreply@stackerstash.com",
    ),
    # Auth, OAuth, MFA & Passkeys
    SettingSpec(
        key="MFA_ENABLED",
        label="Enable MFA Challenges",
        group="auth_security",
        input_type="boolean",
        is_secret=False,
        description="Master switch for TOTP/passkey MFA challenges across the platform.",
        placeholder="true",
        default_value="true",
    ),
    SettingSpec(
        key="ADMIN_REQUIRE_MFA",
        label="Require MFA for Admins",
        group="auth_security",
        input_type="boolean",
        is_secret=False,
        description="Require staff/superusers to verify MFA when MFA is enabled.",
        placeholder="true",
        default_value="true",
    ),
    SettingSpec(
        key="GOOGLE_OAUTH_CLIENT_IDS",
        label="Google OAuth Client IDs",
        group="auth_security",
        input_type="text",
        is_secret=False,
        description="Comma-separated Google OAuth Client IDs accepted for Sign in with Google.",
        placeholder="client-id.apps.googleusercontent.com",
    ),
    SettingSpec(
        key="APPLE_OAUTH_CLIENT_IDS",
        label="Apple OAuth Client IDs",
        group="auth_security",
        input_type="text",
        is_secret=False,
        description="Comma-separated Apple Service/Bundle IDs accepted for Sign in with Apple.",
        placeholder="com.stackerstash.web,com.stackerstash.mobile",
    ),
    SettingSpec(
        key="WEBAUTHN_RP_ID",
        label="WebAuthn RP ID",
        group="auth_security",
        input_type="text",
        is_secret=False,
        description="Relying Party domain identifier for passkeys.",
        placeholder="stackerstash.com",
        default_value="stackerstash.com",
    ),
    SettingSpec(
        key="WEBAUTHN_RP_NAME",
        label="WebAuthn RP Name",
        group="auth_security",
        input_type="text",
        is_secret=False,
        description="Human-readable Relying Party name shown in passkey prompts.",
        placeholder="Stacker Stash",
        default_value="Stacker Stash",
    ),
    SettingSpec(
        key="WEBAUTHN_ORIGINS",
        label="WebAuthn Allowed Origins",
        group="auth_security",
        input_type="text",
        is_secret=False,
        description="Comma-separated HTTPS origins allowed for passkey ceremonies.",
        placeholder="https://stackerstash.com,https://www.stackerstash.com",
    ),
    SettingSpec(
        key="STEP_UP_TTL_SECONDS",
        label="Step-Up Auth TTL (s)",
        group="auth_security",
        input_type="integer",
        is_secret=False,
        description="Seconds a step-up MFA verification stays valid for sensitive actions.",
        placeholder="300",
        default_value="300",
    ),
    SettingSpec(
        key="JWT_ACCESS_TTL_SECONDS",
        label="JWT Access Token TTL (s)",
        group="auth_security",
        input_type="integer",
        is_secret=False,
        description="Access token lifetime in seconds.",
        placeholder="900",
        default_value="900",
    ),
    SettingSpec(
        key="JWT_REFRESH_TTL_SECONDS",
        label="JWT Refresh Token TTL (s)",
        group="auth_security",
        input_type="integer",
        is_secret=False,
        description="Refresh session lifetime in seconds (default 30 days = 2592000).",
        placeholder="2592000",
        default_value="2592000",
    ),
    # Dealer Desk Global Defaults
    SettingSpec(
        key="DEALER_ID_RETENTION_DAYS",
        label="Dealer Seller ID Retention (Days)",
        group="dealer_compliance",
        input_type="integer",
        is_secret=False,
        description="Default days seller ID photos/signatures remain stored after police hold ends before purge.",
        placeholder="730",
        default_value="730",
    ),
    SettingSpec(
        key="DEALER_MAX_HOLD_DAYS",
        label="Dealer Max Police Hold (Days)",
        group="dealer_compliance",
        input_type="integer",
        is_secret=False,
        description="Upper limit in days allowed for Buy Desk police hold periods.",
        placeholder="365",
        default_value="365",
    ),
    SettingSpec(
        key="DEALER_CERT_EXPIRY_WARNING_DAYS",
        label="Resale Cert Expiry Warning (Days)",
        group="dealer_compliance",
        input_type="integer",
        is_secret=False,
        description="Days before expiration to surface EXEMPT_CERT_EXPIRING alerts.",
        placeholder="30",
        default_value="30",
    ),
)

SETTING_SPECS_BY_KEY: dict[str, SettingSpec] = {spec.key: spec for spec in SETTING_SPECS}
SECRET_KEYS: frozenset[str] = frozenset(spec.key for spec in SETTING_SPECS if spec.is_secret)
_STRIPE_PRICE_KEYS: frozenset[str] = frozenset(
    {
        "STRIPE_PRICE_PLUS",
        "STRIPE_PRICE_UNLIMITED",
        "STRIPE_PRICE_DEALER_PRO",
        "STRIPE_PRICE_PLUS_ANNUAL",
        "STRIPE_PRICE_UNLIMITED_ANNUAL",
        "STRIPE_PRICE_DEALER_PRO_ANNUAL",
    }
)
_BOOL_TRUE = frozenset({"1", "true", "yes"})
_BOOL_FALSE = frozenset({"0", "false", "no"})


def _db_setting_row(key: str):
    from .models import PlatformSetting

    try:
        return PlatformSetting.objects.select_related("updated_by").filter(key=key).first()
    except (OperationalError, ProgrammingError):
        return None


def _env_setting_raw(key: str, default: str = "") -> str:
    val = getattr(settings, key, default)
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, (list, tuple)):
        return ", ".join(str(item).strip() for item in val if str(item).strip())
    return str(val or default).strip()


def get_platform_setting(key: str, default: str = "") -> str:
    """Resolve a platform setting: encrypted DB override -> Django settings/env -> default."""
    row = _db_setting_row(key)
    if row is not None:
        try:
            decrypted = row.get_value().strip()
            if decrypted:
                return decrypted
        except Exception as exc:
            logger.warning("Failed to decrypt PlatformSetting %s: %s", key, exc)
    return _env_setting_raw(key, default)


def resolve_ebay_app_credentials(workspace) -> tuple[str, str]:
    """Return (client_id, client_secret) from workspace BYOK or Global Settings fallback."""
    from apps.accounts.models import ProviderCredential, resolve_workspace_secret

    cid = resolve_workspace_secret(workspace, ProviderCredential.Provider.EBAY_CLIENT_ID)
    secret = resolve_workspace_secret(workspace, ProviderCredential.Provider.EBAY_CLIENT_SECRET)
    if cid and secret:
        return cid, secret
    return (
        cid or get_platform_setting("EBAY_OAUTH_CLIENT_ID"),
        secret or get_platform_setting("EBAY_OAUTH_CLIENT_SECRET"),
    )


def get_platform_bool(key: str, default: bool = False) -> bool:
    """Resolve a boolean platform setting: DB override -> Django settings/env -> default."""
    row = _db_setting_row(key)
    if row is not None:
        try:
            decrypted = row.get_value().strip().lower()
            if decrypted in _BOOL_TRUE:
                return True
            if decrypted in _BOOL_FALSE:
                return False
        except Exception as exc:
            logger.warning("Failed to decrypt boolean PlatformSetting %s: %s", key, exc)
    return bool(getattr(settings, key, default))


def mask_setting_value(key: str, plaintext: str, *, is_secret: bool) -> str:
    """Generate a safe masked preview without leaking secret plaintext."""
    if not plaintext:
        return ""
    if key == "GOOGLE_PLAY_SERVICE_ACCOUNT_JSON":
        try:
            parsed = json.loads(plaintext)
            email = str(parsed.get("client_email") or "").strip() if isinstance(parsed, dict) else ""
            return f"JSON ({mask_secret(email)})" if email else "JSON configured"
        except ValueError:
            return "JSON configured"
    if is_secret:
        return mask_secret(plaintext)
    return plaintext[:64]


def validate_platform_setting_value(key: str, raw_value: str) -> str:
    """Validate and normalize a platform setting value before persisting."""
    spec = SETTING_SPECS_BY_KEY.get(key)
    if spec is None:
        raise ValueError("Unknown platform setting key.")

    value = (raw_value or "").strip()
    if not value:
        raise ValueError("Value cannot be empty. Use reset/delete to clear a setting.")

    if key == "STRIPE_SECRET_KEY":
        if not value.startswith(("sk_live_", "sk_test_", "rk_live_", "rk_test_")):
            raise ValueError(
                "STRIPE_SECRET_KEY must start with sk_live_, sk_test_, rk_live_, or rk_test_."
            )
        return value

    if key == "STRIPE_WEBHOOK_SECRET":
        if not value.startswith("whsec_"):
            raise ValueError("STRIPE_WEBHOOK_SECRET must start with whsec_.")
        return value

    if key in _STRIPE_PRICE_KEYS:
        if not value.startswith("price_"):
            raise ValueError(f"{key} must start with price_.")
        return value

    if key == "GOOGLE_PLAY_SERVICE_ACCOUNT_JSON":
        try:
            parsed = json.loads(value)
        except ValueError as exc:
            raise ValueError("GOOGLE_PLAY_SERVICE_ACCOUNT_JSON must be valid JSON.") from exc
        if not isinstance(parsed, dict) or not parsed:
            raise ValueError("GOOGLE_PLAY_SERVICE_ACCOUNT_JSON must be a non-empty JSON object.")
        return value

    if key == "RESEND_API_KEY":
        if not value.startswith("re_"):
            raise ValueError("RESEND_API_KEY must start with re_.")
        return value

    if key == "EBAY_OAUTH_ENV":
        lowered = value.lower()
        if lowered not in {"production", "sandbox"}:
            raise ValueError("EBAY_OAUTH_ENV must be production or sandbox.")
        return lowered

    if key == "EBAY_MARKETPLACE_VERIFICATION_TOKEN" and value:
        if not re.fullmatch(r"[A-Za-z0-9_-]{32,80}", value):
            raise ValueError(
                "EBAY_MARKETPLACE_VERIFICATION_TOKEN must be 32-80 characters of letters, numbers, underscores, or hyphens."
            )
        return value

    if spec.input_type == "boolean":
        lowered = value.lower()
        if lowered in _BOOL_TRUE:
            return "true"
        if lowered in _BOOL_FALSE:
            return "false"
        raise ValueError(f"{key} must be true or false.")

    if spec.input_type == "integer":
        try:
            int_val = int(value)
        except ValueError as exc:
            raise ValueError(f"{key} must be a whole number.") from exc
        if int_val < 0 or int_val > 31_536_000:
            raise ValueError(f"{key} must be between 0 and 31536000.")
        return str(int_val)

    if spec.input_type == "number":
        try:
            num_val = float(value)
        except ValueError as exc:
            raise ValueError(f"{key} must be a number.") from exc
        if key == "PLATFORM_OLLAMA_MIN_CONFIDENCE":
            if not 0.0 <= num_val <= 1.0:
                raise ValueError(f"{key} must be between 0.0 and 1.0.")
        elif num_val <= 0:
            raise ValueError(f"{key} must be greater than 0.")
        return str(num_val)

    if key in {"PLATFORM_OLLAMA_URL", "PLATFORM_OLLAMA_TEXT_URL"}:
        parsed = urlparse(value)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.query or parsed.fragment:
            raise ValueError("PLATFORM_OLLAMA_URL must be a clean http:// or https:// origin URL.")
        return value.rstrip("/")

    if key == "APP_BASE_URL":
        parsed = urlparse(value)
        if not parsed.netloc or parsed.query or parsed.fragment:
            raise ValueError("APP_BASE_URL must be a clean origin URL without query or fragment.")
        if getattr(settings, "DEBUG", False):
            if parsed.scheme not in {"http", "https"}:
                raise ValueError("APP_BASE_URL must use http:// or https://.")
        else:
            if parsed.scheme != "https":
                raise ValueError("APP_BASE_URL must use https:// in production.")
        return value.rstrip("/")

    if len(value) > 512:
        raise ValueError(f"{key} must be 512 characters or fewer.")
    return value


def build_admin_billing_settings_payload(*, can_edit: bool) -> dict[str, Any]:
    """Assemble the serialized payload for GET/PUT/DELETE /api/v1/admin/settings/billing."""
    from .models import PlatformSetting

    try:
        rows_by_key = {
            row.key: row
            for row in PlatformSetting.objects.select_related("updated_by").all()
        }
    except (OperationalError, ProgrammingError):
        rows_by_key = {}

    items: list[dict[str, Any]] = []
    effective: dict[str, str] = {}

    for spec in SETTING_SPECS:
        row = rows_by_key.get(spec.key)
        env_raw = _env_setting_raw(spec.key, "")
        env_obj = getattr(settings, spec.key, None) if hasattr(settings, spec.key) else None
        env_has_explicit = hasattr(settings, spec.key) and (
            isinstance(env_obj, (bool, int, float)) or bool(env_raw)
        )

        source = "unset"
        eff_val = ""
        hint = ""
        updated_at = None
        updated_by_email = None

        if row is not None:
            try:
                eff_val = row.get_value().strip()
            except Exception as exc:
                logger.warning("Failed to decrypt PlatformSetting %s: %s", spec.key, exc)
                eff_val = ""
            if eff_val:
                source = "database"
                hint = row.masked_hint or mask_setting_value(spec.key, eff_val, is_secret=spec.is_secret)
                updated_at = row.updated_at
                updated_by_email = row.updated_by.email if row.updated_by_id else None

        if source == "unset" and env_has_explicit:
            source = "environment"
            eff_val = env_raw
            hint = mask_setting_value(spec.key, env_raw, is_secret=spec.is_secret)

        if source == "unset" and spec.default_value:
            eff_val = spec.default_value

        effective[spec.key] = eff_val
        is_configured = source != "unset" and bool(eff_val)

        items.append(
            {
                "key": spec.key,
                "label": spec.label,
                "group": spec.group,
                "input_type": spec.input_type,
                "is_secret": spec.is_secret,
                "description": spec.description,
                "placeholder": spec.placeholder,
                "default_value": spec.default_value,
                "is_configured": is_configured,
                "source": source,
                "value": "" if spec.is_secret else eff_val,
                "masked_hint": hint,
                "updated_at": updated_at,
                "updated_by_email": updated_by_email,
            }
        )

    stripe_secret = effective.get("STRIPE_SECRET_KEY", "")
    stripe_live_mode: bool | None = None
    if stripe_secret.startswith(("sk_live_", "rk_live_")):
        stripe_live_mode = True
    elif stripe_secret.startswith(("sk_test_", "rk_test_")):
        stripe_live_mode = False

    tier_monthly_keys = (
        ("PLUS", "STRIPE_PRICE_PLUS"),
        ("UNLIMITED", "STRIPE_PRICE_UNLIMITED"),
        ("DEALER_PRO", "STRIPE_PRICE_DEALER_PRO"),
    )
    tier_annual_keys = (
        ("PLUS", "STRIPE_PRICE_PLUS_ANNUAL"),
        ("UNLIMITED", "STRIPE_PRICE_UNLIMITED_ANNUAL"),
        ("DEALER_PRO", "STRIPE_PRICE_DEALER_PRO_ANNUAL"),
    )
    stripe_monthly_tiers_ready = [
        tier for tier, key in tier_monthly_keys if stripe_secret and effective.get(key)
    ]
    stripe_annual_tiers_ready = [
        tier for tier, key in tier_annual_keys if stripe_secret and effective.get(key)
    ]

    app_base_url = (effective.get("APP_BASE_URL") or "https://stackerstash.com").rstrip("/")
    enforce_raw = effective.get("BILLING_ENFORCE_TIERS", "true").lower()
    enforce_tiers = enforce_raw in _BOOL_TRUE

    grading_apis_ready = [
        name
        for name, key in (
            ("PCGS", "PLATFORM_PCGS_API_TOKEN"),
            ("PSA", "PLATFORM_PSA_API_TOKEN"),
            ("NGC", "PLATFORM_NGC_API_TOKEN"),
        )
        if effective.get(key)
    ]
    syndication_ready = [
        name
        for name, id_key, sec_key in (
            ("EBAY", "EBAY_OAUTH_CLIENT_ID", "EBAY_OAUTH_CLIENT_SECRET"),
            ("SHOPIFY", "SHOPIFY_APP_CLIENT_ID", "SHOPIFY_APP_CLIENT_SECRET"),
        )
        if effective.get(id_key) and effective.get(sec_key)
    ]

    readiness = {
        "stripe_live_mode": stripe_live_mode,
        "stripe_monthly_tiers_ready": stripe_monthly_tiers_ready,
        "stripe_annual_tiers_ready": stripe_annual_tiers_ready,
        "stripe_checkout_ready": bool(stripe_monthly_tiers_ready or stripe_annual_tiers_ready),
        "stripe_webhook_ready": bool(effective.get("STRIPE_WEBHOOK_SECRET")),
        "apple_iap_ready": bool(effective.get("APPLE_SHARED_SECRET")),
        "google_play_ready": bool(effective.get("GOOGLE_PLAY_SERVICE_ACCOUNT_JSON")),
        "enforce_tiers": enforce_tiers,
        "app_base_url": app_base_url,
        "webhook_urls": {
            "stripe": f"{app_base_url}/api/v1/billing/webhook",
            "apple_asn": f"{app_base_url}/api/v1/billing/iap/apple-notifications",
            "google_rtdn": f"{app_base_url}/api/v1/billing/iap/google-rtdn",
        },
        "email_ready": bool(effective.get("RESEND_API_KEY")),
        "platform_ai_ready": bool(effective.get("PLATFORM_GEMINI_API_KEY") or effective.get("PLATFORM_OLLAMA_URL")),
        "grading_apis_ready": grading_apis_ready,
        "syndication_ready": syndication_ready,
        "push_ready": bool(effective.get("VAPID_PUBLIC_KEY") and effective.get("VAPID_PRIVATE_KEY")),
        "mfa_enabled": effective.get("MFA_ENABLED", "true").lower() in _BOOL_TRUE,
    }

    return {
        "can_edit": can_edit,
        "readiness": readiness,
        "settings": items,
    }
