# Spec Delta

## ADDED Requirements

### Requirement: Access token default is fifteen minutes
The unset default for `JWT_ACCESS_TTL_SECONDS` SHALL be `900` seconds. The default SHALL NOT be `24 * 86400` or any other multi-day access lifetime. An operator MAY set a longer lifetime only by explicitly configuring `JWT_ACCESS_TTL_SECONDS`. Refresh sessions remain rotating, hashed, and single-use with the existing 30-day refresh lifetime.

#### Scenario: Process starts without an access-token override
- **WHEN** the backend starts with `JWT_ACCESS_TTL_SECONDS` unset
- **THEN** newly issued access tokens expire 900 seconds after issue

#### Scenario: Explicit override is honored
- **WHEN** an operator sets `JWT_ACCESS_TTL_SECONDS` to a positive integer
- **THEN** newly issued access tokens use that lifetime and the code default is not applied

### Requirement: Web refresh token is an HTTP-only cookie
The web app SHALL keep the access token in memory and the refresh token in an HTTP-only `SameSite=Strict` cookie named `stackerstash_refresh` (`Secure` when debug is off). It SHALL NOT write either token to web storage. Native clients SHALL still receive `refresh_token` in JSON and store it in the platform secure store. Cookie refresh SHALL NOT echo the cookie in JSON.

#### Scenario: Browser login does not persist the refresh token in web storage
- **WHEN** a user signs in from the web app
- **THEN** the response sets `stackerstash_refresh` as an HTTP-only cookie, the JSON body omits `refresh_token`, and neither token is written to `localStorage` or `sessionStorage`

#### Scenario: Browser reload refreshes from the cookie
- **WHEN** a signed-in web user reloads the app and the refresh cookie is still valid
- **THEN** the app calls `POST /api/v1/auth/refresh` with credentials included, receives a new access token in memory, and continues the session

#### Scenario: Native login still receives a refresh token
- **WHEN** the native app signs in and no refresh cookie is sent
- **THEN** the JSON body includes `refresh_token` and the app stores it in the platform secure store

#### Scenario: Logout clears the cookie
- **WHEN** the web app calls `POST /api/v1/auth/logout` or `POST /api/v1/auth/logout-all`
- **THEN** the server revokes the refresh session and expires `stackerstash_refresh`

### Requirement: Settings lists and revokes sessions
The system SHALL let an authenticated user list their own non-expired refresh sessions and revoke one session or all sessions. The list SHALL include a stable session id, created time, last-used time, a truncated user agent, a truncated client IP, and whether the row is the current session. The list SHALL NOT include refresh token hashes or raw tokens. Revoking the current session SHALL sign that client out.

#### Scenario: User reviews other devices
- **WHEN** an authenticated user opens Settings security and requests `GET /api/v1/auth/sessions`
- **THEN** the response lists that user's active sessions and no other user's sessions

#### Scenario: User revokes one other session
- **WHEN** the user deletes another session id via `DELETE /api/v1/auth/sessions/{session_id}`
- **THEN** that refresh family is revoked and the current session remains valid

#### Scenario: User signs out every device
- **WHEN** the user chooses Sign out all devices
- **THEN** the client calls `POST /api/v1/auth/logout-all`, every refresh session for that user is revoked, and the web refresh cookie is expired

### Requirement: Production enables MFA by default
With `MFA_ENABLED` unset, MFA and admin MFA SHALL default on when debug is off and off when debug is on. An explicit `MFA_ENABLED` value SHALL win. Collectors SHALL NOT be forced to enroll. Staff admin access stays behind the existing TOTP requirement.

#### Scenario: Production process without an MFA override
- **WHEN** the backend starts with `DJANGO_DEBUG=false` and `MFA_ENABLED` unset
- **THEN** `MFA_ENABLED` and `ADMIN_REQUIRE_MFA` are true

#### Scenario: Local debug process without an MFA override
- **WHEN** the backend starts with `DJANGO_DEBUG=true` and `MFA_ENABLED` unset
- **THEN** `MFA_ENABLED` is false

#### Scenario: Collector is not forced to enroll
- **WHEN** a non-staff user with no MFA device signs in while MFA is enabled
- **THEN** the system issues a normal session and still allows that user to enroll from Settings

### Requirement: Registration records legal acceptance
`POST /api/v1/auth/register` SHALL reject the request with HTTP 400 unless the client sends `terms_accepted=true` and `privacy_accepted=true`. On success the system SHALL store the accepted `LEGAL_POLICY_VERSION` and the UTC acceptance time on the user. The web and native registration forms SHALL require an explicit unchecked-by-default control that links to `/terms` and `/privacy`. Email verification remains required before invites and billing.

#### Scenario: Registration without acceptance is rejected
- **WHEN** a client submits a valid email and password with `terms_accepted` false or omitted
- **THEN** the system returns HTTP 400 and does not create a user

#### Scenario: Accepted registration stores the policy version
- **WHEN** a client submits `terms_accepted=true` and `privacy_accepted=true` for a new email
- **THEN** the stored user records the current legal policy version and an acceptance timestamp
