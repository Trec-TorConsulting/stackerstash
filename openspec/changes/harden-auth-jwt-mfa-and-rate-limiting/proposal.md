# Proposal

## Why
The authentication, session, and rate-limiting architecture in `backend/apps/accounts/` has critical security and enterprise-readiness gaps:
1. **Complete Rate-Limit Bypass (`P1-SEC-02`, `P3-PERF-01`)**: `enforce_rate_limit` (`backend/apps/accounts/auth.py:20-48`) trusts the spoofable leftmost `X-Forwarded-For` IP, uses per-worker `LocMemCache` (no `CACHES` in `backend/config/settings.py`), has a non-atomic `get`/`set` race, and omits rate limits on invite creation/decline, billing checkout/portal, Django Admin login, and `/vision/identify` / `/vision/convert-image`.
2. **Unverified Registration & Shared Vault Takeover (`P1-SEC-03`, `P1-SEC-17`, `P1-SEC-18`)**: `register` (`backend/apps/accounts/api.py:322-347`) activates accounts with zero email verification and leaks account existence (`409`), `GET /auth/invites/pending` exposes raw invite tokens, `WorkspaceInvitation.token` (`backend/apps/accounts/models.py:142-144`) is stored in plaintext and passed in URL paths, and `login` never updates `last_login`.
3. **Weak JWT Session Lifecycle (`P1-SEC-07`)**: `JWT_ACCESS_TTL_SECONDS` (`backend/config/settings.py:189`) defaults to `86400` (24 hours) with no `/auth/refresh`, `/auth/logout`, or `/auth/logout-all`, embeds `_password_fingerprint(user)` (`auth.py:50-61`), omits `jti`/`iss`/`aud`/`nbf`/`typ`, and shares `settings.SECRET_KEY` without `kid` rotation.
4. **Missing Password Reset & MFA/2FA (`P1-SEC-08`)**: No self-service password reset exists, and neither standard accounts nor Global Admins (`is_staff`/`is_superuser`) support or require TOTP MFA/2FA.

## What Changes
- Configure a shared Redis `CACHES` backend (`REDIS_URL`, fail-fast in production), extract client IPs using `TRUSTED_PROXY_CIDRS` (rightmost untrusted hop), implement atomic Redis rate limiting with `429` + `Retry-After` and dual IP + account buckets, and extend throttling to invites, billing, admin login, and vision endpoints.
- Add `email_verified` / `email_verified_at` on `User` (`models.py`), a single-use hashed email-verification token workflow, non-enumerating registration, `EmailValidator` (`<= 254` chars, resolving `User.username` 150-char overflow), `update_last_login` on login, and gate invite discovery/acceptance on `email_verified=True`.
- Store `WorkspaceInvitation` tokens as `token_hash` (`sha256`) and accept tokens in POST request bodies instead of URL paths.
- Replace 24h static JWTs with `15`-minute access tokens (`jti`, `iss`, `aud`, `nbf`, `typ`, `token_version` UUID, dedicated `JWT_SIGNING_KEYS` with `kid`) paired with hashed, single-use rotating `RefreshToken` sessions (with reuse detection) and `/auth/refresh`, `/auth/logout`, `/auth/logout-all` endpoints.
- Implement `/auth/forgot-password` and `/auth/reset-password` (single-use hashed DB tokens, non-enumerating responses, `token_version` rotation) and TOTP MFA/2FA (`MultiFernet`-encrypted seed, recovery codes, `mfa_pending` challenge), mandatory for `is_staff` and `is_superuser`.

## Capabilities
- `identity-tenancy` [MODIFIED]: Add trusted-proxy Redis rate limiting, mandatory email verification, short-lived JWTs with refresh rotation and server-side revocation, password reset, and TOTP MFA/2FA (mandatory for admins).

## Impact
- **Backend Modules:** `backend/config/settings.py`, `backend/apps/accounts/models.py`, `backend/apps/accounts/auth.py`, `backend/apps/accounts/api.py`, `backend/apps/accounts/admin_api.py`, `backend/apps/accounts/billing_api.py`, `backend/apps/vision/api.py`, `backend/apps/accounts/migrations/`.
- **Frontend / Clients:** Clients must handle `15m` access token refresh via `/auth/refresh`, MFA challenge step on login, and email verification before accepting vault invites.
