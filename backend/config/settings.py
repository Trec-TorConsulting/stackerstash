"""Django settings for Stacker Stash."""

from __future__ import annotations

import base64
import hashlib
import ipaddress as _ipaddress
import os
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from celery.schedules import crontab
from corsheaders.defaults import default_headers
from cryptography.fernet import Fernet

BASE_DIR = Path(__file__).resolve().parent.parent

_INSECURE_SECRET_KEYS = {
    "dev-insecure-secret-key-change-in-production",
    "local-compose-secret",
    "changeme",
    "secret",
}

_default_debug = "true" if "pytest" in sys.modules else "false"
DEBUG = os.getenv("DJANGO_DEBUG", _default_debug).lower() in {"1", "true", "yes"}
SECRET_KEY = os.getenv(
    "DJANGO_SECRET_KEY",
    "dev-insecure-secret-key-change-in-production" if DEBUG else "",
).strip()
if not SECRET_KEY:
    raise RuntimeError("DJANGO_SECRET_KEY must be set when DJANGO_DEBUG is false.")
if not DEBUG and (len(SECRET_KEY) < 50 or SECRET_KEY in _INSECURE_SECRET_KEYS):
    raise RuntimeError(
        "DJANGO_SECRET_KEY must be at least 50 characters and not a known dev secret when DJANGO_DEBUG is false."
    )

# Fernet key(s) for encrypting BYOK provider credentials at rest (supports MultiFernet rotation).
_raw_enc_keys = os.getenv("FIELD_ENCRYPTION_KEYS", "").strip() or os.getenv("FIELD_ENCRYPTION_KEY", "").strip()
if _raw_enc_keys:
    FIELD_ENCRYPTION_KEYS = [k.strip().encode("utf-8") for k in _raw_enc_keys.split(",") if k.strip()]
    for _fk in FIELD_ENCRYPTION_KEYS:
        Fernet(_fk)
    FIELD_ENCRYPTION_KEY = FIELD_ENCRYPTION_KEYS[0]
elif DEBUG:
    digest = hashlib.sha256(SECRET_KEY.encode("utf-8")).digest()
    FIELD_ENCRYPTION_KEY = base64.urlsafe_b64encode(digest)
    FIELD_ENCRYPTION_KEYS = [FIELD_ENCRYPTION_KEY]
else:
    raise RuntimeError("FIELD_ENCRYPTION_KEY or FIELD_ENCRYPTION_KEYS must be set when DJANGO_DEBUG is false.")

_raw_media_keys = os.getenv("MEDIA_SIGNING_KEYS", "").strip()
MEDIA_SIGNING_KEYS = [k.strip() for k in _raw_media_keys.split(",") if k.strip()]

_default_allowed_hosts = "localhost,127.0.0.1,0.0.0.0" if DEBUG else ""
ALLOWED_HOSTS = [
    h.strip()
    for h in os.getenv("DJANGO_ALLOWED_HOSTS", _default_allowed_hosts).split(",")
    if h.strip()
]
if not DEBUG and (not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS or "0.0.0.0" in ALLOWED_HOSTS):  # noqa: S104  # nosec B104
    raise RuntimeError(
        "DJANGO_ALLOWED_HOSTS must be explicitly set without '*' or '0.0.0.0' when DJANGO_DEBUG is false."
    )

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "apps.accounts",
    "apps.catalog",
    "apps.valuation",
    "apps.vision",
    "apps.alerts",
    "apps.tax",
    "apps.dealer_desk",
    "apps.pos",
    "apps.registry",
    "apps.syndication",
    "apps.developer",
    "apps.liquidity",
    "apps.grading",
    "apps.group_grading",
    "apps.reports",
    "apps.emergency",
    "apps.verification",
    "apps.releases",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "config.correlation.RequestCorrelationMiddleware",
    "config.api.api_security_headers_middleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


def _build_databases() -> dict:
    db_url = os.getenv("DATABASE_URL", "").strip()
    if not db_url:
        if not DEBUG and "check" not in sys.argv:
            raise RuntimeError("DATABASE_URL must be configured when DJANGO_DEBUG is false.")
        return {
            "default": {
                "ENGINE": "django.db.backends.sqlite3",
                "NAME": BASE_DIR / "db.sqlite3",
            }
        }
    parsed = urlparse(db_url)
    if parsed.scheme in {"postgres", "postgresql"}:
        query_params = parse_qs(parsed.query)
        sslmode = (
            (query_params.get("sslmode") or [""])[0].strip()
            or os.getenv("DB_SSLMODE", "" if DEBUG else "require").strip()
        )
        db_cfg: dict = {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": parsed.path.lstrip("/"),
            "USER": parsed.username or "",
            "PASSWORD": parsed.password or "",
            "HOST": parsed.hostname or "localhost",
            "PORT": str(parsed.port or 5432),
            "CONN_MAX_AGE": int(os.getenv("DB_CONN_MAX_AGE", "60")),
            "CONN_HEALTH_CHECKS": True,
        }
        if sslmode:
            db_cfg["OPTIONS"] = {"sslmode": sslmode}
        return {"default": db_cfg}
    raise ValueError(f"Unsupported DATABASE_URL scheme: {parsed.scheme}")


DATABASES = _build_databases()

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}

MEDIA_URL = "/media/"
MEDIA_ROOT = Path(os.getenv("MEDIA_ROOT", str(BASE_DIR / "media")))

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# CORS & CSRF
_default_cors_origins = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000" if DEBUG else "https://stackerstash.com"
CORS_ALLOWED_ORIGINS = [
    o.strip()
    for o in os.getenv("CORS_ALLOWED_ORIGINS", _default_cors_origins).split(",")
    if o.strip()
]
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_HEADERS = [*default_headers, "x-workspace-id", "x-stacker-client"]
SECURE_HSTS_PRELOAD = not DEBUG
# TLS is terminated at Traefik/Nginx; SECURE_PROXY_SSL_HEADER handles HTTPS detection
SILENCED_SYSTEM_CHECKS = ["security.W008", "security.W021"]

_default_csrf_origins = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000" if DEBUG else "https://stackerstash.com"
CSRF_TRUSTED_ORIGINS = [
    o.strip()
    for o in os.getenv("CSRF_TRUSTED_ORIGINS", _default_csrf_origins).split(",")
    if o.strip()
]

if not DEBUG:
    for _origin in [*CORS_ALLOWED_ORIGINS, *CSRF_TRUSTED_ORIGINS]:
        if "*" in _origin or not _origin.startswith("https://"):
            raise RuntimeError(f"Production CORS/CSRF origin must use https:// without wildcards: {_origin}")

# Security headers & cookies
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Strict"
CSRF_COOKIE_HTTPONLY = True
SESSION_COOKIE_AGE = 3600

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = os.getenv("SECURE_SSL_REDIRECT", "false").lower() in {"1", "true", "yes"}
    SECURE_HSTS_SECONDS = int(os.getenv("SECURE_HSTS_SECONDS", "31536000"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = os.getenv("SECURE_HSTS_PRELOAD", "false").lower() in {"1", "true", "yes"}

READY_CHECK_REDIS = os.getenv("READY_CHECK_REDIS", "false" if DEBUG else "true").lower() in {
    "1",
    "true",
    "yes",
}
READYZ_CACHE_TTL = float(os.getenv("READYZ_CACHE_TTL", "0.0" if DEBUG else "2.0"))
# Master switch for MFA challenges/enforcement. Enabled by default in production
# (DJANGO_DEBUG=false) and disabled in local debug unless explicitly configured.
MFA_ENABLED = os.getenv("MFA_ENABLED", "false" if DEBUG else "true").lower() in {
    "1",
    "true",
    "yes",
}
ADMIN_REQUIRE_MFA = MFA_ENABLED and os.getenv(
    "ADMIN_REQUIRE_MFA", "false" if DEBUG else "true"
).lower() in {
    "1",
    "true",
    "yes",
}

# Cache (Redis in production, LocMem in local dev/pytest unless USE_REDIS_CACHE=true)
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0").strip()
if not DEBUG and not REDIS_URL:
    raise RuntimeError("REDIS_URL must be configured when DJANGO_DEBUG is false.")

if (not DEBUG or os.getenv("USE_REDIS_CACHE", "false").lower() in {"1", "true", "yes"}) and "pytest" not in sys.modules:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        }
    }

# Trusted reverse-proxy CIDRs for client IP extraction

TRUSTED_PROXY_CIDRS = [
    _ipaddress.ip_network(cidr.strip(), strict=False)
    for cidr in os.getenv(
        "TRUSTED_PROXY_CIDRS",
        "127.0.0.1/32,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16",
    ).split(",")
    if cidr.strip()
]

# JWT config (15m access tokens, rotating refresh sessions, dedicated signing keys with kid)
JWT_ACCESS_TTL_SECONDS = int(os.getenv("JWT_ACCESS_TTL_SECONDS", "900"))
JWT_REFRESH_TTL_SECONDS = int(os.getenv("JWT_REFRESH_TTL_SECONDS", str(30 * 86400)))
REFRESH_COOKIE_NAME = "stackerstash_refresh"
JWT_ISSUER = os.getenv("JWT_ISSUER", "stackerstash").strip()
JWT_AUDIENCE = os.getenv("JWT_AUDIENCE", "stackerstash-api").strip()

_raw_jwt_keys = os.getenv("JWT_SIGNING_KEYS", "").strip()
if _raw_jwt_keys:
    JWT_SIGNING_KEYS: list[tuple[str, str]] = []
    for _entry in _raw_jwt_keys.split(","):
        _entry = _entry.strip()
        if ":" in _entry:
            _kid, _sec = _entry.split(":", 1)
            JWT_SIGNING_KEYS.append((_kid.strip(), _sec.strip()))
        elif _entry:
            JWT_SIGNING_KEYS.append((f"k{len(JWT_SIGNING_KEYS) + 1}", _entry))
else:
    _derived_jwt = base64.urlsafe_b64encode(
        hashlib.sha256(f"stackerstash.jwt.v1:{SECRET_KEY}".encode()).digest()
    ).decode("ascii")
    JWT_SIGNING_KEYS = [("v1", _derived_jwt)]

# Self-hosted Ollama SSRF allowlist (fail-closed in production unless explicitly configured)
_DEFAULT_OLLAMA_HOSTS = "ollama.local,localhost,127.0.0.1" if DEBUG else ""
OLLAMA_ALLOWED_HOSTS = [
    h.strip().lower().rstrip(".")
    for h in os.getenv("OLLAMA_ALLOWED_HOSTS", _DEFAULT_OLLAMA_HOSTS).split(",")
    if h.strip()
]
OLLAMA_ALLOWED_PORTS = {
    int(p.strip())
    for p in os.getenv("OLLAMA_ALLOWED_PORTS", "80,443,11434").split(",")
    if p.strip()
}

# Subscription Tiers & Stripe Billing
APP_BASE_URL = os.getenv(
    "APP_BASE_URL",
    "http://localhost:5173" if DEBUG else "https://stackerstash.com",
).rstrip("/")
if not DEBUG and not APP_BASE_URL.startswith("https://"):
    raise RuntimeError("APP_BASE_URL must use https:// when DJANGO_DEBUG is false.")

# Transactional email (Resend). Empty API key skips sends in DEBUG; production logs errors.
RESEND_API_KEY = os.getenv("RESEND_API_KEY", "").strip()
EMAIL_FROM = os.getenv("EMAIL_FROM", "Stacker Stash <noreply@stackerstash.com>").strip()
EMAIL_REPLY_TO = os.getenv("EMAIL_REPLY_TO", "noreply@stackerstash.com").strip()

BILLING_ENFORCE_TIERS = os.getenv("BILLING_ENFORCE_TIERS", "true").lower() in {
    "1",
    "true",
    "yes",
}
# Server-only platform Gemini for vaults with no vision BYOK. Never return or log this key.
PLATFORM_GEMINI_API_KEY = os.getenv("PLATFORM_GEMINI_API_KEY", "").strip()
PLATFORM_GEMINI_MODEL = os.getenv("PLATFORM_GEMINI_MODEL", "").strip()
CORPUS_GROUNDED_IDENTIFY_ENABLED = os.getenv(
    "CORPUS_GROUNDED_IDENTIFY_ENABLED", "true"
).lower() in {"1", "true", "yes"}

# Stage 2B: optional CPU ONNX visual embedding narrowing (disabled when path is empty)
VISUAL_EMBEDDING_MODEL_PATH = os.getenv("VISUAL_EMBEDDING_MODEL_PATH", "").strip()
VISUAL_EMBEDDING_MODEL_VERSION = (
    os.getenv("VISUAL_EMBEDDING_MODEL_VERSION", "siglip-base-v1").strip() or "siglip-base-v1"
)
VISUAL_EMBEDDING_USE_PGVECTOR = os.getenv("VISUAL_EMBEDDING_USE_PGVECTOR", "false").lower() in {
    "1",
    "true",
    "yes",
}

# Stage 2C: optional server-side self-hosted Ollama VLM before metered Platform Gemini
PLATFORM_OLLAMA_URL = os.getenv("PLATFORM_OLLAMA_URL", "").strip()
PLATFORM_OLLAMA_TEXT_URL = os.getenv("PLATFORM_OLLAMA_TEXT_URL", "").strip()
PLATFORM_OLLAMA_VISION_MODEL = (
    os.getenv("PLATFORM_OLLAMA_VISION_MODEL", "qwen3-vl:8b").strip() or "qwen3-vl:8b"
)
PLATFORM_OLLAMA_TEXT_MODEL = (
    os.getenv("PLATFORM_OLLAMA_TEXT_MODEL", "qwen3:8b").strip() or "qwen3:8b"
)
PLATFORM_OLLAMA_TIMEOUT_SECONDS = float(os.getenv("PLATFORM_OLLAMA_TIMEOUT_SECONDS", "18.0"))
PLATFORM_OLLAMA_MIN_CONFIDENCE = float(os.getenv("PLATFORM_OLLAMA_MIN_CONFIDENCE", "0.70"))
PLATFORM_OLLAMA_COOLDOWN_SECONDS = int(os.getenv("PLATFORM_OLLAMA_COOLDOWN_SECONDS", "60"))
PLATFORM_PCGS_API_TOKEN = os.getenv("PLATFORM_PCGS_API_TOKEN", "").strip()
PLATFORM_PSA_API_TOKEN = os.getenv("PLATFORM_PSA_API_TOKEN", "").strip()
PLATFORM_NGC_API_TOKEN = os.getenv("PLATFORM_NGC_API_TOKEN", "").strip()
# Omnichannel listing syndication: platform-level OAuth app credentials (eBay falls back to the vault's
# EBAY_CLIENT_ID/EBAY_CLIENT_SECRET provider credentials when these are unset).
EBAY_OAUTH_ENV = os.getenv("EBAY_OAUTH_ENV", "production").strip().lower()
EBAY_OAUTH_CLIENT_ID = os.getenv("EBAY_OAUTH_CLIENT_ID", "").strip()
EBAY_OAUTH_CLIENT_SECRET = os.getenv("EBAY_OAUTH_CLIENT_SECRET", "").strip()
EBAY_OAUTH_RU_NAME = os.getenv("EBAY_OAUTH_RU_NAME", "").strip()
SHOPIFY_APP_CLIENT_ID = os.getenv("SHOPIFY_APP_CLIENT_ID", "").strip()
SHOPIFY_APP_CLIENT_SECRET = os.getenv("SHOPIFY_APP_CLIENT_SECRET", "").strip()
SHOPIFY_API_VERSION = os.getenv("SHOPIFY_API_VERSION", "2025-01").strip()
SHOPIFY_OAUTH_SCOPES = os.getenv(
    "SHOPIFY_OAUTH_SCOPES", "read_products,write_products,read_inventory,write_inventory"
).strip()

# Web Push (VAPID) for spot/GSR alerts. Generate keys with `vapid --gen` (py-vapid).
VAPID_PRIVATE_KEY = os.getenv("VAPID_PRIVATE_KEY", "").strip()
VAPID_PUBLIC_KEY = os.getenv("VAPID_PUBLIC_KEY", "").strip()
VAPID_CLAIM_EMAIL = os.getenv("VAPID_CLAIM_EMAIL", "mailto:noreply@stackerstash.com").strip()

STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY", "").strip()
STRIPE_WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET", "").strip()
STRIPE_PRICE_PLUS = os.getenv("STRIPE_PRICE_PLUS", "").strip()
STRIPE_PRICE_UNLIMITED = os.getenv("STRIPE_PRICE_UNLIMITED", "").strip()
STRIPE_PRICE_DEALER_PRO = os.getenv("STRIPE_PRICE_DEALER_PRO", "").strip()
# Annual (2 months free) Stripe Price IDs: $99/yr Plus, $199/yr Unlimited, $599/yr Dealer Pro.
STRIPE_PRICE_PLUS_ANNUAL = os.getenv("STRIPE_PRICE_PLUS_ANNUAL", "").strip()
STRIPE_PRICE_UNLIMITED_ANNUAL = os.getenv("STRIPE_PRICE_UNLIMITED_ANNUAL", "").strip()
STRIPE_PRICE_DEALER_PRO_ANNUAL = os.getenv("STRIPE_PRICE_DEALER_PRO_ANNUAL", "").strip()

# Native IAP verification (StoreKit / Play Billing). Required when BILLING_ENFORCE_TIERS=true.
APPLE_SHARED_SECRET = os.getenv("APPLE_SHARED_SECRET", "").strip()
APPLE_BUNDLE_ID = os.getenv("APPLE_BUNDLE_ID", "com.stackerstash.mobile").strip()
GOOGLE_PLAY_PACKAGE_NAME = os.getenv("GOOGLE_PLAY_PACKAGE_NAME", "com.stackerstash.mobile").strip()
GOOGLE_PLAY_SERVICE_ACCOUNT_JSON = os.getenv("GOOGLE_PLAY_SERVICE_ACCOUNT_JSON", "").strip()

# Dealer Buy Desk: seller-ID photos/signatures are auto-purged this many days after the police hold ends.
DEALER_ID_RETENTION_DAYS = int(os.getenv("DEALER_ID_RETENTION_DAYS", "730"))
DEALER_MAX_HOLD_DAYS = 365
DEALER_CERT_EXPIRY_WARNING_DAYS = 30

# Celery / Redis
CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", REDIS_URL)
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", REDIS_URL)
CELERY_TASK_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_RESULT_SERIALIZER = "json"
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_TASK_ALWAYS_EAGER = os.getenv(
    "CELERY_TASK_ALWAYS_EAGER", "true" if "pytest" in sys.modules else "false"
).lower() in {
    "1",
    "true",
    "yes",
}

CELERY_BEAT_SCHEDULE = {
    "record-jobs-heartbeat-every-minute": {
        "task": "config.celery.record_heartbeat",
        "schedule": 60.0,
    },
    "refresh-spot-prices-every-5-minutes": {
        "task": "apps.valuation.tasks.refresh_spot_prices_task",
        "schedule": 300.0,
    },
    "refresh-fx-rates-hourly": {
        "task": "apps.valuation.tasks.refresh_fx_rates_task",
        "schedule": crontab(minute=2),
    },
    "process-deferred-ai-enrichment-every-15-minutes": {
        "task": "apps.valuation.tasks.process_deferred_ai_enrichment_task",
        "schedule": 900.0,
    },
    "recover-orphaned-appraisal-jobs-every-5-minutes": {
        "task": "apps.valuation.tasks.recover_orphaned_appraisal_jobs_task",
        "schedule": 300.0,
    },
    "reappraise-stale-items-daily": {
        "task": "apps.valuation.tasks.reappraise_stale_items_task",
        "schedule": crontab(minute=30, hour=4),
    },
    "daily-vault-review-and-cleanup": {
        "task": "apps.catalog.tasks.daily_vault_review_and_cleanup_task",
        "schedule": crontab(minute=45, hour=4),
    },
    "check-kb-updates-hourly": {
        "task": "apps.catalog.tasks.check_kb_updates_and_propagate_task",
        "schedule": crontab(minute=25),
    },
    "hourly-spot-melt-if-market-open": {
        "task": "apps.catalog.tasks.hourly_spot_melt_if_open_task",
        "schedule": crontab(minute=8),
    },

    "snapshot-vault-valuations-daily": {
        "task": "apps.valuation.tasks.snapshot_vault_valuations_task",
        "schedule": crontab(minute=55, hour=23),
    },
    "sync-weekly-static-catalog": {
        "task": "apps.catalog.tasks.sync_weekly_static_catalog_task",
        "schedule": crontab(minute=0, hour=3, day_of_week=0),
    },
    "sync-daily-reference-baselines": {
        "task": "apps.catalog.tasks.sync_daily_reference_baselines_task",
        "schedule": crontab(minute=0, hour=4),
    },
    "sync-daily-local-pricing": {
        "task": "apps.valuation.tasks.sync_daily_local_pricing_task",
        "schedule": crontab(minute=15, hour=4),
    },
    "sync-hourly-market-baselines": {
        "task": "apps.catalog.tasks.sync_hourly_market_baselines_task",
        "schedule": crontab(minute=5),
    },
    "dealer-desk-daily-alerts": {
        "task": "apps.dealer_desk.tasks.send_dealer_alert_digests_task",
        "schedule": crontab(minute=15, hour=13),
    },
    "dealer-desk-purge-seller-ids-daily": {
        "task": "apps.dealer_desk.tasks.purge_expired_seller_ids_task",
        "schedule": crontab(minute=45, hour=3),
    },
    "sync-cert-populations-daily": {
        "task": "apps.catalog.tasks.sync_cert_populations_task",
        "schedule": crontab(minute=30, hour=3),
    },
    "capture-annual-tax-snapshots-jan-1-utc": {
        "task": "apps.tax.tasks.capture_annual_tax_snapshots_task",
        "schedule": crontab(minute=0, hour=0, day_of_month=1, month_of_year=1),
    },
    "syndication-spot-pegged-price-sync-every-5-minutes": {
        "task": "apps.syndication.tasks.sync_spot_pegged_prices_task",
        "schedule": 300.0,
    },
    "developer-retry-webhooks-every-minute": {
        "task": "apps.developer.tasks.retry_pending_webhooks_task",
        "schedule": 60.0,
    },
    "liquidity-evaluate-deal-alerts-every-15-minutes": {
        "task": "apps.liquidity.tasks.evaluate_deal_alerts_task",
        "schedule": 900.0,
    },
    "check-want-list-targets-every-6-hours": {
        "task": "apps.registry.tasks.check_want_list_targets_task",
        "schedule": crontab(minute=20, hour="*/6"),
    },
    "emergency-dead-mans-switch-hourly": {
        "task": "apps.emergency.tasks.process_emergency_access_requests_task",
        "schedule": crontab(minute=10),
    },
    "sync-upcoming-releases-daily": {
        "task": "apps.releases.tasks.sync_upcoming_releases_task",
        "schedule": crontab(minute=0, hour=5),
    },
}

_LOG_FORMAT = os.getenv("LOG_FORMAT", "standard" if DEBUG else "json").strip().lower()
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "secret_redaction": {
            "()": "config.logging_filters.SecretRedactionFilter",
        },
        "correlation": {
            "()": "config.correlation.CorrelationContextFilter",
        },
    },
    "formatters": {
        "standard": {
            "format": "%(asctime)s %(levelname)s [%(name)s] [req=%(request_id)s] %(message)s",
        },
        "json": {
            "()": "config.correlation.JsonFormatter",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json" if _LOG_FORMAT == "json" else "standard",
            "filters": ["correlation", "secret_redaction"],
        },
    },
    "loggers": {
        "httpx": {"level": "WARNING"},
        "httpcore": {"level": "WARNING"},
    },
    "root": {
        "handlers": ["console"],
        "level": os.getenv("LOG_LEVEL", "INFO"),
    },
}

SENTRY_DSN = os.getenv("SENTRY_DSN", "").strip()
OTEL_EXPORTER_OTLP_ENDPOINT = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip()
if SENTRY_DSN and "pytest" not in sys.modules:  # pragma: no cover
    try:
        import sentry_sdk

        sentry_sdk.init(
            dsn=SENTRY_DSN,
            send_default_pii=False,
            traces_sample_rate=float(os.getenv("SENTRY_TRACES_SAMPLE_RATE", "0.1")),
        )
    except Exception as exc:
        import logging

        logging.getLogger(__name__).debug("Sentry init skipped: %s", exc)

MEDIA_STORAGE_BACKEND = os.getenv("MEDIA_STORAGE_BACKEND", "local").strip().lower()
USE_X_ACCEL_REDIRECT = os.getenv("USE_X_ACCEL_REDIRECT", "false").lower() in {"1", "true", "yes"}
# Explicit operator acknowledgement that nginx and the backend share the media mount.
MEDIA_ACCEL_VOLUME = os.getenv("MEDIA_ACCEL_VOLUME", "false").lower() in {"1", "true", "yes"}
MEDIA_IMG_ORIGINS = os.getenv("MEDIA_IMG_ORIGINS", "").strip()
# Seconds a client may reuse the 302 to the presigned S3/CDN URL (must stay below the URL lifetime).
MEDIA_REDIRECT_MAX_AGE = int(os.getenv("MEDIA_REDIRECT_MAX_AGE_SECONDS", "3000"))
if MEDIA_STORAGE_BACKEND == "s3":
    STORAGES = {
        "default": {
            "BACKEND": "storages.backends.s3.S3Storage",
            "OPTIONS": {
                "bucket_name": os.getenv("AWS_STORAGE_BUCKET_NAME", ""),
                "endpoint_url": os.getenv("AWS_S3_ENDPOINT_URL", "") or None,
                "region_name": os.getenv("AWS_S3_REGION_NAME", "auto"),
                "default_acl": "private",
                "querystring_auth": True,
                # Presigned redirect target lifetime. Keep >= the redirect's own cache window
                # (see MEDIA_REDIRECT_MAX_AGE) so a cached 302 never points at an expired URL.
                "querystring_expire": int(os.getenv("MEDIA_S3_URL_EXPIRE_SECONDS", "3600")),
                # Variant/original object paths are uuid-versioned, hence safe to cache forever.
                "object_parameters": {"CacheControl": "private, max-age=31536000, immutable"},
                "custom_domain": os.getenv("AWS_S3_CUSTOM_DOMAIN", "") or None,
                "signature_version": "s3v4",
                "file_overwrite": False,
            },
        },
        "staticfiles": {
            "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
        },
    }

if not DEBUG and MEDIA_STORAGE_BACKEND != "s3":
    # Production must not stream media bytes from Gunicorn via django.views.static.serve.
    # Allowed: S3 redirect, or X-Accel / local serve only when MEDIA_ACCEL_VOLUME=true.
    if USE_X_ACCEL_REDIRECT and not MEDIA_ACCEL_VOLUME:
        raise RuntimeError(
            "USE_X_ACCEL_REDIRECT requires MEDIA_ACCEL_VOLUME=true so nginx can read the "
            "same media mount the backend writes. Otherwise set MEDIA_STORAGE_BACKEND=s3."
        )
    if not USE_X_ACCEL_REDIRECT and not MEDIA_ACCEL_VOLUME:
        raise RuntimeError(
            "Production media must not be streamed by django.views.static.serve. "
            "Set MEDIA_STORAGE_BACKEND=s3, or enable USE_X_ACCEL_REDIRECT with "
            "MEDIA_ACCEL_VOLUME=true on a shared media mount."
        )

GOOGLE_OAUTH_CLIENT_IDS = [
    c.strip() for c in os.getenv("GOOGLE_OAUTH_CLIENT_IDS", "").split(",") if c.strip()
]
APPLE_OAUTH_CLIENT_IDS = [
    c.strip() for c in os.getenv("APPLE_OAUTH_CLIENT_IDS", "").split(",") if c.strip()
]
WEBAUTHN_RP_ID = os.getenv("WEBAUTHN_RP_ID", "localhost" if DEBUG else "stackerstash.com").strip()
WEBAUTHN_RP_NAME = os.getenv("WEBAUTHN_RP_NAME", "Stacker Stash").strip()
WEBAUTHN_ORIGINS = [
    o.strip()
    for o in os.getenv(
        "WEBAUTHN_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,https://stackerstash.com,https://www.stackerstash.com",
    ).split(",")
    if o.strip()
]
STEP_UP_TTL_SECONDS = int(os.getenv("STEP_UP_TTL_SECONDS", "300"))

LOCAL_PRICING_MAX_SYNC_BYTES = int(os.getenv("LOCAL_PRICING_MAX_SYNC_BYTES", str(25 * 1024 * 1024)))
LOCAL_PRICING_NUMISTA_DAILY_BUDGET = int(os.getenv("LOCAL_PRICING_NUMISTA_DAILY_BUDGET", "50"))
LOCAL_PRICING_GROUNDED_DAILY_CAP = int(os.getenv("LOCAL_PRICING_GROUNDED_DAILY_CAP", "20"))
NUMISTA_SYNC_API_KEY = os.getenv("NUMISTA_SYNC_API_KEY", "").strip()
GEMINI_SEARCH_GROUNDING_ENABLED = (
    os.getenv("GEMINI_SEARCH_GROUNDING_ENABLED", "true").strip().lower() in {"1", "true", "yes"}
)


