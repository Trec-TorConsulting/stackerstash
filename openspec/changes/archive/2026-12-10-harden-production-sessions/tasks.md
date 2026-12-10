# Tasks

## 1. Access token lifetime and session claim

- [x] 1.1 Change the unset `JWT_ACCESS_TTL_SECONDS` default in `backend/config/settings.py` to `900` and add `sid` to newly issued access tokens in `backend/apps/accounts/auth.py`. Verify with a backend test that an unset env yields a 900-second expiry and that the token payload includes the `UserSession` id.

## 2. Refresh cookie and web client storage

- [x] 2.1 Set and clear the `stackerstash_refresh` cookie from login, refresh, logout, and logout-all when `X-Stacker-Client: web`, omit `refresh_token` from those JSON bodies, and require a matching `Origin` for cookie-only refresh. Verify `backend/tests/test_accounts.py` covers cookie set, JSON omission, origin rejection, native JSON refresh still succeeding, and logout expiring the cookie.
- [x] 2.2 Keep the web access token in memory, send `credentials: "include"` and `X-Stacker-Client: web`, and stop writing either token to `localStorage` or `sessionStorage` in `frontend/src/lib/api.ts` and `frontend/src/App.tsx`. Verify a frontend test that login does not call `localStorage.setItem` for the token keys and that a reload calls `POST /auth/refresh` with credentials.

## 3. Session list

- [x] 3.1 Add `GET /api/v1/auth/sessions` and `DELETE /api/v1/auth/sessions/{session_id}` scoped to the current user, without token hashes, and mark the `sid` session as current. Verify API tests for own-session listing, cross-user 404, single revoke, and logout-all.
- [x] 3.2 Add the session list, revoke, and Sign out all devices controls to `frontend/src/components/settings/ProfileSecuritySection.tsx`. Verify the settings test renders another device and calls the delete endpoint.

## 4. Production MFA default

- [x] 4.1 Default `MFA_ENABLED` to true when `DJANGO_DEBUG` is false and the env var is unset, and keep the debug default false. Verify a settings test for both branches and that an explicit `MFA_ENABLED=false` still wins in production.

## 5. Legal acceptance

- [x] 5.1 Add the acceptance columns and reject `POST /api/v1/auth/register` unless both booleans are true, storing `accepted_policy_version` equal to the frontend `LEGAL_POLICY_VERSION`. Verify the accounts test for HTTP 400, the stored version, and a string-equality test between the Python constant and `marketingCatalog.ts`.
- [x] 5.2 Add the unchecked Terms and Privacy control to `frontend/src/pages/AuthPage.tsx` and the native register screen, and block submit until it is checked. Verify the web auth test and the mobile register test.

## 6. Docs for this change

- [x] 6.1 Update `docs/USER_GUIDE.md` to say web sessions use a 15-minute access token and an HTTP-only refresh cookie, and that admins need MFA in production. Verify the guide no longer tells the reader to look for the access token in browser local storage.
