# Tasks

## 1. Provider token verification

- [x] 1.1 Add `ExternalIdentity` and `POST /api/v1/auth/oauth/google` plus `POST /api/v1/auth/oauth/apple` that verify provider tokens, reject unverified emails, link an existing user, or create a user with an unusable password and a verified email. Verify backend tests with fixture tokens for create, link, and reject, and that the provider subject is stored and the raw token is not.

## 2. Passkeys

- [x] 2.1 Add the WebAuthn credential model and register/login/delete endpoints using `py_webauthn`, with a five-minute challenge and relying party `stackerstash.com` (or `localhost` in debug). Verify a backend test of a mocked ceremony, sign counter update, and deletion of one credential while another remains.
- [x] 2.2 Add the web passkey buttons with `@simplewebauthn/browser` on the auth pages and in Settings. Verify a frontend test that start-registration calls the API and renders the new passkey label.
- [x] 2.3 Confirm an Expo SDK 58 passkey module against the current Expo docs, add it, and put Google, Apple, and passkey actions on the native auth screens, with Apple visible whenever Google is visible. Verify the native auth test for that coupling and that a mocked passkey success stores only the Stacker Stash session.

## 3. Step-up for passwordless accounts

- [x] 3.1 Issue a five-minute step-up token after a fresh password, passkey, or linked-provider ceremony, and accept it on account deletion and set-password. Verify an API test that a social-only user deletes the account with step-up and that a missing step-up returns HTTP 400.

## 4. CSP and privacy copy

- [x] 4.1 Allow `accounts.google.com`, `apis.google.com`, and `appleid.apple.com` on the document CSP only, without `script-src 'unsafe-inline'`. Verify an nginx or frontend header test that `/login` includes those origins and `/api/v1/auth/me` does not.
- [x] 4.2 Add an optional Google and Apple sign-in row to the privacy subprocessor table. Verify the marketing privacy test shows those rows and still hides the buttons when client ids are empty.

## 5. Docs for this change

- [x] 5.1 Document the operator env vars (`GOOGLE_OAUTH_CLIENT_IDS`, `APPLE_OAUTH_CLIENT_IDS`) in `.env.example` and `docs/USER_GUIDE.md`. Verify the example file contains the names and no secret values.
