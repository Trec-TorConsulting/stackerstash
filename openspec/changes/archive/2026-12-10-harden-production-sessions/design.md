# Design

## Context

See proposal.md. `identity-tenancy` already requires 15-minute access tokens, rotating refresh sessions, logout-all, and admin MFA. `UserSession` and `UserMFADevice` already exist. `JWT_ACCESS_TTL_SECONDS` defaults to `24 * 86400` in `backend/config/settings.py`. The web client stores the bearer token in `localStorage` (`frontend/src/lib/api.ts`). Registration creates the user before email verification and does not store a policy version. `LEGAL_POLICY_VERSION` already lives in `frontend/src/data/marketingCatalog.ts`.

## Goals / Non-Goals

**Goals:**

- Make the code default match the 15-minute access contract.
- Move the browser refresh token into an HTTP-only cookie and keep the access token in memory.
- Show and revoke `UserSession` rows in Settings.
- Turn MFA on by default only when debug is off.
- Record Terms and Privacy acceptance at registration.

**Non-Goals:**

- Passkeys, Google, and Apple (separate change).
- Shortening the 30-day refresh lifetime.
- Forcing every collector to enroll TOTP.
- Changing the native secure-store refresh flow, except that native responses still include `refresh_token`.

## Decisions

1. **Cookie plus JSON, split by client header.** The web app sends `X-Stacker-Client: web`. Those auth responses set `stackerstash_refresh` and omit `refresh_token` from JSON. Every other client, including native and the API tests, keeps the JSON refresh token and does not need the cookie. Alternative considered: cookies for every client. Rejected because React Native does not share the browser cookie jar with the API helper.
2. **Current session id is an access-token claim.** New access tokens include `sid` set to the `UserSession.id` that minted them. `GET /auth/sessions` marks that id as current. Older tokens without `sid` still authenticate; the list shows no current row until the next refresh. Alternative: infer the current session from the cookie only. Rejected because a JSON-refresh native client also needs the current flag.
3. **Cookie refresh checks Origin.** `POST /auth/refresh` with the cookie and no JSON token succeeds only when `Origin` or `Referer` is `APP_BASE_URL` (and local dev origins in debug). `SameSite=Strict` is the main CSRF control; the origin check is the second. JSON refresh is unchanged and does not require Origin.
4. **Legal acceptance is server-side.** Add `terms_accepted_at`, `privacy_accepted_at`, and `accepted_policy_version` on `User`. The client sends booleans; the server writes the timestamp and the policy version constant duplicated in Python (`accounts.legal.POLICY_VERSION`) kept equal to `LEGAL_POLICY_VERSION`. A test asserts the two strings match.
5. **MFA default is a settings expression.** `MFA_ENABLED` defaults to `"false"` when `DEBUG` else `"true"`. `ADMIN_REQUIRE_MFA` stays implied by `MFA_ENABLED` plus its existing production default. Explicit `MFA_ENABLED=false` still opts out.

## Risks / Trade-offs

- [Existing browser sessions die on deploy] → Expected. The 24-day localStorage token will 401 after the server enforces 15 minutes, and the next login sets the cookie. Release note in What's New belongs to the UX change; this change's help text says to sign in again.
- [CORS credentialed requests] → `CORS_ALLOW_CREDENTIALS` is already true. The web `fetch` must set `credentials: "include"`. Tests that mock `fetch` need the new header.
- [Cookie on localhost] → `Secure` is off when `DEBUG` is true so Vite on `http://localhost` can store it.

## Migration Plan

Deploy backend and frontend together. No data migration beyond the new user columns (nullable for existing rows). Existing users are not forced back through the legal checkbox until the next registration; login does not grow a blocking interstitial in this change. Rollback is reverting the TTL default and the web storage path; long-lived tokens issued after the change expire in 15 minutes either way.

## Open Questions

None. The 15-minute lifetime is the existing spec, not a new product choice.
