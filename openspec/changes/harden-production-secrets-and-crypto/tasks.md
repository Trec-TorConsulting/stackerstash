# Tasks

- [ ] Update `backend/config/settings.py` to default `DJANGO_DEBUG=false`, remove hardcoded production secrets, enforce `SECRET_KEY` entropy, and validate `ALLOWED_HOSTS` (no `*`), `https://` CORS/CSRF/`APP_BASE_URL`, and PostgreSQL `DB_SSLMODE=require` + `CONN_HEALTH_CHECKS=True` when `not DEBUG`.
- [ ] Reorder `api_security_headers_middleware` after `SecurityMiddleware` in `backend/config/settings.py` and configure `CSP`, `Permissions-Policy`, `X_FRAME_OPTIONS=DENY`, and hardened session/CSRF cookie flags.
- [ ] Upgrade `backend/apps/accounts/crypto.py` to `MultiFernet` with `FIELD_ENCRYPTION_KEYS` startup validation and create `rotate_provider_credentials` management command.
- [ ] Switch Gemini API calls in `backend/apps/vision/services.py` from `?key=` query strings to `x-goog-api-key` headers and expand `_sanitize_error_message`.
- [ ] Set `httpx` and `httpcore` loggers to `WARNING`, install a global `SecretRedactionFilter` in `LOGGING`, and sanitize all `httpx` exception logs in `backend/apps/valuation/providers.py` (including `lookup_pricecharting_card`).
- [ ] Harden `/readyz` and `/healthz` in `backend/config/health.py` and `backend/config/urls.py` (generic error responses, pooled Redis client, 2s memoization, `Cache-Control: no-store`).
- [ ] Harden `backend/config/media_signing.py` (`\d{1,12}` `exp` bound, `MEDIA_SIGNING_KEYS`, `Http404` on missing workspaces) and expand `backend/.dockerignore` to exclude `.env*`, `.git`, `media/`, and key/cert files.
- [ ] Add unit and integration tests covering fail-closed startup checks, `MultiFernet` rotation, log redaction, `/readyz` error suppression, and media signing bounds.
