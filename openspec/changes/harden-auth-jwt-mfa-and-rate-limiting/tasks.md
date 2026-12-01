# Tasks

- [ ] Configure Redis `CACHES` (`REDIS_URL`, fail-closed when `not DEBUG`) and `TRUSTED_PROXY_CIDRS` / `JWT_SIGNING_KEYS` / `JWT_ACCESS_TTL_SECONDS=900` in `backend/config/settings.py`.
- [ ] Implement `get_client_ip` (rightmost untrusted `X-Forwarded-For` hop) and atomic Redis dual-bucket `enforce_rate_limit` returning HTTP `429` with `Retry-After` in `backend/apps/accounts/auth.py`.
- [ ] Apply rate limits to invite create/decline (`accounts/api.py`), billing checkout/portal (`accounts/billing_api.py`), Django Admin login, and `/vision/identify` + `/vision/convert-image` (`vision/api.py`).
- [ ] Add `email_verified`, `email_verified_at`, `token_version` (and resolve `username` 150-char limit) on `User`, plus `EmailVerificationToken`, `PasswordResetToken`, `UserSession`, `UserMFADevice`, `MFARecoveryCode`, and `WorkspaceInvitation.token_hash` migrations.
- [ ] Update `/auth/register` and `/auth/login` (`EmailValidator`, non-enumerating registration, `update_last_login`), add `/auth/verify-email`, and gate `/invites/pending` and `/invites/accept` on `email_verified=True` with POST-body tokens.
- [ ] Implement short-lived access JWTs (`jti`, `iss`, `aud`, `nbf`, `typ`, `ver`, `kid`), rotating `RefreshToken` sessions with reuse detection, and `/auth/refresh`, `/auth/logout`, `/auth/logout-all`.
- [ ] Implement `/auth/forgot-password` and `/auth/reset-password` with single-use hashed tokens and automatic `token_version` + session revocation.
- [ ] Implement TOTP MFA/2FA enrollment, recovery codes, `mfa_pending` login challenge, and mandatory MFA enforcement for `is_staff`/`is_superuser` across `/api/v1/admin/*` and `/super-admin/`.
- [ ] Add full regression tests for rate limiting, email verification, JWT rotation/revocation, password reset, and MFA enforcement.
