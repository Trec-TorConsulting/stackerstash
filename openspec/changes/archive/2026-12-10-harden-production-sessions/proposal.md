# Proposal

## Why

Public launch leaves vault sessions weaker than the identity spec already requires. The access-token default is 24 days while the spec says 15 minutes, the web app stores the bearer token in `localStorage`, production leaves MFA off, and registration does not record acceptance of the published Terms and Privacy Policy.

## What Changes

- Make the unset `JWT_ACCESS_TTL_SECONDS` default `900` seconds (15 minutes). Refresh sessions stay rotating, hashed, and single-use for 30 days.
- **BREAKING** for the web app: stop persisting access or refresh tokens in `localStorage` or `sessionStorage`. The browser refresh token moves to an `HttpOnly`, `Secure` (production), `SameSite=Strict` cookie. The access token stays in memory. Native clients keep receiving the refresh token in the JSON body and storing it in the platform secure store.
- Expose the existing `UserSession` rows in Settings: list this device and others, revoke one session, and keep `POST /api/v1/auth/logout-all`.
- When `DJANGO_DEBUG` is false, default `MFA_ENABLED` and `ADMIN_REQUIRE_MFA` to true. Collectors may enroll; staff and superusers still cannot use admin surfaces without a verified TOTP session. Local debug and pytest stay opted out unless the env var is set.
- Require an explicit Terms and Privacy acceptance on registration, stored with `LEGAL_POLICY_VERSION` and a timestamp. Billing and invites remain blocked until email verification, which already exists.

Assumptions: access lifetime stays 15 minutes (already specified), not 60. Cookie name is `stackerstash_refresh`. Mobile is not moved onto cookies.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `identity-tenancy`: Access-token default, browser refresh cookie, session management UI, production MFA default, and legal acceptance on signup.

## Impact

- `backend/config/settings.py`, `backend/apps/accounts/api.py`, `backend/apps/accounts/models.py`, auth tests.
- `frontend/src/lib/api.ts`, `frontend/src/App.tsx`, `frontend/src/pages/AuthPage.tsx`, `frontend/src/components/settings/ProfileSecuritySection.tsx`.
- Mobile login stays on the JSON refresh token. No new third-party auth providers in this change.
