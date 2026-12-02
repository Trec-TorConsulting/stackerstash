# Spec Delta

## Purpose
Hardens identity, session, and abuse controls with trusted-proxy Redis rate limiting, email verification, short-lived rotating JWT + refresh sessions, server-side logout, password reset, and TOTP MFA/2FA.

## MODIFIED Requirements

### Requirement: User registration and authentication
The system SHALL enforce `EmailValidator` and `AUTH_PASSWORD_VALIDATORS` on registration, require email verification before invite/billing access, issue `15`-minute access JWTs (`jti`, `iss`, `aud`, `nbf`, `token_version`) paired with rotating hashed refresh tokens, support `/auth/refresh`, `/auth/logout`, and `/auth/logout-all`, and update `last_login` on login.

#### Scenario: User signs up and logs in
- **WHEN** a new user submits valid registration credentials and logs in
- **THEN** the system creates a dedicated default workspace for that user and issues an authenticated session

#### Scenario: Invalid credentials rejected
- **WHEN** a user submits an incorrect password or unknown email
- **THEN** the system rejects the request with HTTP 401 and does not leak account existence

#### Scenario: Common or numeric-only password rejected on registration and password change
- **WHEN** a user attempts to register or change their password using a common password (such as `"password123"`) or a purely numeric password (such as `"12345678"`)
- **THEN** the system evaluates Django's configured `AUTH_PASSWORD_VALIDATORS` and rejects the request with HTTP 400 and a descriptive validation message

#### Scenario: Password change immediately revokes prior JWT access tokens
- **WHEN** an authenticated user changes their password via `POST /api/v1/auth/change-password`
- **THEN** any JWT access token issued before the password change fails authentication with HTTP 401 on subsequent API requests, and the password-change response (or re-login) provides a fresh valid token

#### Scenario: Registration requires email verification and does not enumerate accounts
- **WHEN** a user submits `POST /api/v1/auth/register` with a valid email and password
- **THEN** the system creates an unverified user (`email_verified=false`) or handles an existing email without leaking existence, sends a single-use hashed verification token, and blocks `/invites/pending` and `/invites/accept` until verified

#### Scenario: Short-lived access token refreshed and revoked on logout or password change
- **WHEN** an authenticated user refreshes via `POST /api/v1/auth/refresh`, logs out via `POST /api/v1/auth/logout` or `/auth/logout-all`, or changes their password
- **THEN** refresh tokens rotate single-use (revoking the token family on replay), logout revokes the session immediately, and rotating `token_version` invalidates prior access tokens with HTTP 401

## ADDED Requirements

### Requirement: Trusted-proxy atomic Redis rate limiting
The system SHALL extract client IPs using `TRUSTED_PROXY_CIDRS` (ignoring spoofed `X-Forwarded-For` from untrusted peers), enforce atomic Redis rate limits with dual per-IP and per-account buckets returning HTTP `429` and `Retry-After`, and throttle auth, invite, billing, admin login, and vision endpoints.

#### Scenario: Spoofed X-Forwarded-For ignored and distributed bursts throttled
- **WHEN** an attacker rotates `X-Forwarded-For` headers across multiple Gunicorn workers targeting `/api/v1/auth/login` or `/api/v1/vision/identify`
- **THEN** the rate limiter keys on the trusted peer IP and target account identifier in shared Redis and returns HTTP `429` with `Retry-After` once the threshold is exceeded

### Requirement: Self-service password reset flow
The system SHALL provide `/api/v1/auth/forgot-password` and `/api/v1/auth/reset-password` using single-use, hashed DB tokens (`15`-`30` minute TTL), non-enumerating responses, strict rate limits, and automatic `token_version` rotation and session revocation on reset.

#### Scenario: Password reset revokes all existing sessions
- **WHEN** a user completes `POST /api/v1/auth/reset-password` with a valid single-use reset token
- **THEN** the system updates the password, rotates `token_version`, revokes all active refresh sessions, and rejects prior tokens with HTTP 401

### Requirement: TOTP MFA/2FA with mandatory admin enforcement
The system SHALL support RFC 6238 TOTP MFA (`MultiFernet`-encrypted seed and hashed single-use recovery codes) via a two-step `mfa_pending` login challenge, and SHALL require MFA enrollment for all `is_staff` and `is_superuser` accounts across `/api/v1/admin/*` and `/super-admin/`.

#### Scenario: Staff or superuser without MFA blocked from admin endpoints
- **WHEN** an `is_staff` or `is_superuser` user authenticates without an enrolled and verified MFA session
- **THEN** `/api/v1/admin/*` and `/super-admin/` deny access until TOTP MFA enrollment and challenge verification succeed
