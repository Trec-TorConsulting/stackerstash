# Design

## Architecture & Decisions
1. **Fail-Closed Production Settings (`backend/config/settings.py`)**:
   - Change `DEBUG = os.getenv("DJANGO_DEBUG", "false").lower() in {"1", "true", "yes"}`.
   - Remove hardcoded `SECRET_KEY` and `SECRET_KEY`-derived `FIELD_ENCRYPTION_KEY` fallbacks when `not DEBUG`; validate `len(SECRET_KEY) >= 50` and reject known dev strings.
   - When `not DEBUG`: require non-empty `DJANGO_ALLOWED_HOSTS` (rejecting `"*"`), `https://`-only `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS`, and `APP_BASE_URL`, and `postgresql` `DATABASE_URL` with `DB_SSLMODE="require"` and `CONN_HEALTH_CHECKS=True`.
   - Move `config.api.api_security_headers_middleware` immediately after `SecurityMiddleware`. Set `SECURE_CONTENT_TYPE_NOSNIFF = True` unconditionally, `X_FRAME_OPTIONS = "DENY"`, `SESSION_COOKIE_HTTPONLY = True`, `SESSION_COOKIE_SAMESITE = "Strict"`, `CSRF_COOKIE_HTTPONLY = True`, `SESSION_COOKIE_AGE = 3600`, `Content-Security-Policy`, and `Permissions-Policy`.
2. **`MultiFernet` Keyring & Rotation (`backend/apps/accounts/crypto.py`)**:
   - Parse `FIELD_ENCRYPTION_KEYS` (falling back to `FIELD_ENCRYPTION_KEY` for backwards compatibility), validate every key with `Fernet(k)` at module/app startup, and cache the `MultiFernet` instance.
   - Add `rotate_provider_credentials` management command iterating `ProviderCredential` in batched `@transaction.atomic` chunks using `MultiFernet.rotate()`.
3. **Global Secret Redaction & Header Auth**:
   - Replace `?key={api_key}` in `backend/apps/vision/services.py:289-292, 1453-1456` with `headers={"x-goog-api-key": api_key}`.
   - Configure `httpx` and `httpcore` loggers at `WARNING` in `LOGGING["loggers"]`, attach a `SecretRedactionFilter(logging.Filter)` to root/app handlers redacting `[?&](key|t|api_key|token)=[^&\s]+`, `key%3D...`, `x-goog-api-key`, `Authorization: Bearer ...`, and `AIza`/`gsk_`/`sk-` tokens.
   - Update `backend/apps/valuation/providers.py` exception handlers (including `lookup_pricecharting_card` at line 1164) to log sanitized messages rather than raw `httpx.HTTPStatusError` strings.
4. **`/readyz`, Media Signing & Container Hygiene**:
   - `backend/config/health.py`: Reuse a module-level `redis.ConnectionPool` (`max_connections=5`), memoize readiness checks for `2` seconds, log exceptions server-side, return generic `"service unavailable"`, and set `Cache-Control: no-store` on `/healthz` and `/readyz`.
   - `backend/config/media_signing.py`: Bound `exp` regex to `\d{1,12}`, reject missing/deleted workspaces with `Http404`, and support `MEDIA_SIGNING_KEYS`.
   - `backend/.dockerignore`: Exclude `.env`, `.env.*`, `.git`, `media/`, `staticfiles/`, `*.sqlite3*`, `*.db`, `*.log`, `*.pem`, `*.key`, `*.crt`.

## File-Level Plan
- `backend/config/settings.py`: Fail-closed defaults, startup validation, `LOGGING` filter + `httpx=WARNING`, middleware ordering, cookie/header settings, `FIELD_ENCRYPTION_KEYS`, `MEDIA_SIGNING_KEYS`.
- `backend/apps/accounts/crypto.py`: `MultiFernet` keyring + startup validation.
- `backend/apps/accounts/management/commands/rotate_provider_credentials.py` (New): Batched `MultiFernet.rotate()` command.
- `backend/apps/vision/services.py` & `backend/apps/valuation/providers.py`: `x-goog-api-key` header auth and sanitized exception logging.
- `backend/config/health.py`, `backend/config/urls.py`, `backend/config/media_signing.py`, `backend/.dockerignore`: `/readyz` hardening, `exp` bounds, `.dockerignore` exclusions.

## Risks & Mitigations
- **Local dev setup**: Developers without `.env` will need `DJANGO_DEBUG=true` set in `.env.example` / `docker-compose.yml` so local dev stays ergonomic while production fails closed.

## Verification Plan
- Unit tests asserting `RuntimeError` on missing/weak production settings (`DEBUG=False`), `MultiFernet` decryption & rotation across 2 keys, zero plaintext `AIza...`/`PriceCharting` keys in captured `logging` records, generic `/readyz` 503 payload, and `\d{1,12}` `exp` rejection in `media_signing.py`.
