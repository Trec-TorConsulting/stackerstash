# Proposal

## Why
The production configuration, cryptographic key management, logging pipeline, and readiness endpoint currently fail open and risk exposing secrets:
1. **Fail-Open Debug & Host/Origin Defaults (`P1-SEC-04`, `P1-SEC-09`, `P1-PROD-02`)**: `DJANGO_DEBUG` (`backend/config/settings.py:16`) defaults to `"true"` (activating hardcoded `SECRET_KEY`, deterministic `FIELD_ENCRYPTION_KEY`, debug tracebacks, and bypassing HSTS/Secure cookies); `ALLOWED_HOSTS` (`settings.py:34-38`) defaults to `*`; `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS` (`settings.py:150-169`) default to `http://localhost:*` even when `DEBUG=False`; `DATABASE_URL` falls back to SQLite and `APP_BASE_URL` defaults to `http://localhost:5173`.
2. **No Fernet Key Rotation or Startup Validation (`P1-SEC-10`)**: `backend/apps/accounts/crypto.py:7-21` uses single-key `Fernet` instead of `MultiFernet`, has no startup key validation, and has no key-rotation command.
3. **Plaintext BYOK Key Leakage in Logs (`P3-SEC-02`, `P4A-SEC-02`)**: Gemini requests (`backend/apps/vision/services.py:289-292, 1453-1456`) pass `?key={api_key}` in the URL while `httpx` logs full URLs at `INFO` level; PriceCharting (`backend/apps/valuation/providers.py:1114-1118, 1164-1165`) passes `?t={api_key}` and logs raw `httpx.HTTPStatusError` exceptions containing the query string.
4. **`/readyz` Info Leak & DoS (`P1-SEC-15`)**: `backend/config/health.py:8-55` returns raw `psycopg`/`redis-py` exception strings to unauthenticated callers and opens a new unpooled Redis client per request without `Cache-Control: no-store`.
5. **Security Headers, Cookie Hardening & `.dockerignore` (`P1-HARD-02`, `P1-SEC-11`, `P1-SEC-16`)**: `api_security_headers_middleware` (`settings.py:54-65`) runs last (bypassed on early middleware returns), `X_FRAME_OPTIONS`/`SESSION_COOKIE_SAMESITE`/`CSP`/`Permissions-Policy` are missing, `backend/.dockerignore` omits `.env*` and `.git`, and `media_signing.py` uses unbounded `exp` regex and couples to `SECRET_KEY`.

## What Changes
- Invert `DJANGO_DEBUG` default to `"false"`, remove hardcoded production fallback secrets, enforce `SECRET_KEY` entropy (`>= 50` chars), and fail startup when `not DEBUG` if `DJANGO_ALLOWED_HOSTS` (rejecting `*`), `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`, `DATABASE_URL` (PostgreSQL + `DB_SSLMODE="require"` + `CONN_HEALTH_CHECKS=True`), or `https://` `APP_BASE_URL` are missing/invalid.
- Upgrade `backend/apps/accounts/crypto.py` to `MultiFernet` backed by `FIELD_ENCRYPTION_KEYS` with startup `Fernet(k)` validation and a `rotate_provider_credentials` management command.
- Move Gemini auth from `?key=` to the `x-goog-api-key` header, set `httpx`/`httpcore` loggers to `WARNING`, install a global secret-redacting `logging.Filter`, and sanitize all exception logs in `providers.py` and `vision/services.py`.
- Harden `/readyz` (`health.py`) to return generic `"service unavailable"` errors, use a pooled Redis client with short-TTL memoization, and emit `Cache-Control: no-store` on `/healthz` and `/readyz`.
- Reorder `api_security_headers_middleware` immediately after `SecurityMiddleware`, add `CSP`, `Permissions-Policy`, `X_FRAME_OPTIONS = "DENY"`, hardened session/CSRF cookies, expand `backend/.dockerignore`, and harden `media_signing.py` (`\d{1,12}` `exp`, `MEDIA_SIGNING_KEYS`, `Http404` on missing workspaces).

## Capabilities
- `quality-and-security-assurance` [MODIFIED]: Enforce fail-closed production settings, `MultiFernet` key rotation, global log secret redaction, `/readyz` hardening, security headers/cookies, and container build hygiene.

## Impact
- **Backend Modules:** `backend/config/settings.py`, `backend/config/health.py`, `backend/config/api.py`, `backend/config/urls.py`, `backend/config/media_signing.py`, `backend/apps/accounts/crypto.py`, `backend/apps/accounts/management/commands/rotate_provider_credentials.py` (new), `backend/apps/vision/services.py`, `backend/apps/valuation/providers.py`, `backend/.dockerignore`.
- **Operations:** Production environments must explicitly provide `DJANGO_SECRET_KEY`, `FIELD_ENCRYPTION_KEYS`, `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`, `DATABASE_URL`, and `APP_BASE_URL`.
