from __future__ import annotations

import json
import logging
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

    if key == "BILLING_ENFORCE_TIERS":
        lowered = value.lower()
        if lowered in _BOOL_TRUE:
            return "true"
        if lowered in _BOOL_FALSE:
            return "false"
        raise ValueError("BILLING_ENFORCE_TIERS must be true or false.")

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
        env_has_explicit = hasattr(settings, spec.key) and (
            isinstance(getattr(settings, spec.key), bool) or bool(env_raw)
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
    }

    return {
        "can_edit": can_edit,
        "readiness": readiness,
        "settings": items,
    }
