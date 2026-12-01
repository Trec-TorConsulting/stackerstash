# Design

## Architecture & Decisions
1. **Trusted Proxy & Atomic Redis Rate Limiting**:
   - Configure `CACHES` in `backend/config/settings.py` using `django.core.cache.backends.redis.RedisCache` backed by `REDIS_URL` (raise `RuntimeError` at startup when `not DEBUG` and `REDIS_URL` is missing).
   - Add `get_client_ip(request)` in `backend/apps/accounts/auth.py` using `TRUSTED_PROXY_CIDRS`: if `REMOTE_ADDR` is not in `TRUSTED_PROXY_CIDRS`, ignore `X-Forwarded-For`; otherwise walk right-to-left skipping trusted proxy CIDRs.
   - Implement atomic Redis Lua `INCR` + `EXPIRE` in `enforce_rate_limit` with dual independent buckets (`ip` and `account`), returning `HttpError(429, ...)` with a `Retry-After` header. Apply to auth, invite create/decline, billing checkout/portal, admin login, and `/vision/identify` + `/vision/convert-image`.
2. **Email Verification, Invite Token Hashing & User Schema**:
   - Add `email_verified` (`BooleanField(default=False)`), `email_verified_at`, and `token_version` (`UUIDField(default=uuid.uuid4)`) to `User` (`backend/apps/accounts/models.py`), and set `username = None` (or `max_length=254`) to prevent 151–254 char email `DataError`.
   - Add `EmailVerificationToken` and `PasswordResetToken` models storing `sha256(token)` hashes, `expires_at`, and `used_at`.
   - Gate `GET /api/v1/auth/invites/pending` and `POST /api/v1/auth/invites/accept` on `request.user.email_verified is True`. Store `WorkspaceInvitation.token_hash` and move token submission to POST request bodies.
   - Call `update_last_login(None, user)` in `login`.
3. **Short-Lived JWTs, Refresh Rotation & Dedicated Signing Keys**:
   - Default `JWT_ACCESS_TTL_SECONDS = 900` (15 min). Sign JWTs using `JWT_SIGNING_KEYS` (separate from `SECRET_KEY`, supporting `kid` header for zero-downtime key rotation).
   - Include `jti`, `iss`, `aud`, `nbf`, `typ="access"`, and `ver=str(user.token_version)` (removing `_password_fingerprint`); enforce `require=["exp", "iat", "sub", "jti", "iss", "aud", "nbf"]` on decode.
   - Add `UserSession` / `RefreshToken` model (`family_id`, `token_hash`, `expires_at`, `revoked_at`, `replaced_by`). On `/auth/refresh`, rotate single-use refresh token; if a previously rotated token is replayed, revoke the entire `family_id`. Add `/auth/logout` and `/auth/logout-all`.
4. **TOTP MFA/2FA**:
   - Add `UserMFADevice` (`encrypted_secret` via `MultiFernet`, `is_verified`, `created_at`) and `MFARecoveryCode` (`code_hash`, `used_at`).
   - `/auth/login` returns `{mfa_required: true, mfa_token: ...}` (`typ="mfa_pending"`, 5-min TTL) when MFA is enabled; `/auth/mfa/verify` exchanges TOTP/recovery code + `mfa_token` for access + refresh tokens with `amr: ["pwd", "totp"]`.
   - Enforce `amr` MFA claim on `GlobalAdminAuth` and `django-otp` (or custom TOTP middleware) on `/super-admin/`.

## File-Level Plan
- `backend/config/settings.py`: Configure Redis `CACHES`, `TRUSTED_PROXY_CIDRS`, `JWT_ACCESS_TTL_SECONDS=900`, `JWT_SIGNING_KEYS`.
- `backend/apps/accounts/models.py`: Update `User` (`email_verified`, `token_version`, `username=None`), `WorkspaceInvitation` (`token_hash`), and add `UserSession`, `EmailVerificationToken`, `PasswordResetToken`, `UserMFADevice`, `MFARecoveryCode`.
- `backend/apps/accounts/auth.py`: Implement `get_client_ip`, atomic Redis `enforce_rate_limit`, `JWT_SIGNING_KEYS` with `kid`, `token_version` validation, and `amr` MFA check.
- `backend/apps/accounts/api.py`: Update `/register`, `/login`, `/change-password`, `/invites/*`; add `/verify-email`, `/refresh`, `/logout`, `/logout-all`, `/forgot-password`, `/reset-password`, `/mfa/*`.
- `backend/apps/accounts/admin_api.py`, `billing_api.py`, `backend/apps/vision/api.py`: Apply rate limits and MFA enforcement on admin.

## Risks & Mitigations
- **Existing active users & tests**: Data migration sets `email_verified=True` for pre-existing users created before this migration, while new registrations start `email_verified=False`.
- **Frontend token refresh**: Frontend API client must intercept `401` and call `/auth/refresh` transparently before retrying.

## Verification Plan
- Unit and integration tests for spoofed `X-Forwarded-For`, Redis atomic rate limit `429` + `Retry-After`, email verification gating on `/invites/pending` and `/invites/accept`, refresh token reuse family revocation, `/logout` & `/logout-all`, password reset session invalidation, and mandatory TOTP MFA on `/api/v1/admin/*`.
