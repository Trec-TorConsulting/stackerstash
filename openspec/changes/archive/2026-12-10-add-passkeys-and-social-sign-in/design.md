# Design

## Context

See proposal.md. Password login, TOTP, and email verification already issue `UserSession` rows. Account deletion already requires the current password in `DELETE /api/v1/auth/me`. Document CSP is a static nginx snippet and currently has no Google or Apple origins.

## Goals / Non-Goals

**Goals:**

- Verify Google and Apple identity tokens on the server and link them by verified email.
- Register and assert passkeys for `stackerstash.com` on web and native.
- Let a user with an unusable password delete the account or set a password after a fresh ceremony.
- Allow the sign-in scripts in the document CSP without `unsafe-inline`.

**Non-Goals:**

- Changing the 15-minute access token or the refresh cookie from `harden-production-sessions`. This change calls the same session issuer.
- Enterprise SAML.
- Importing contacts from Google or Apple.

## Decisions

1. **Server verifies tokens; the client never sends a trusted email.** Google ID tokens are checked with `google-auth` against `GOOGLE_OAUTH_CLIENT_IDS` (comma-separated web, iOS, and Android client ids). Apple identity tokens are checked against Apple's JWKS and `APPLE_OAUTH_CLIENT_IDS`. Unverified `email_verified` is a hard reject.
2. **Link table, unusable password.** `ExternalIdentity` stores provider, subject, and user. New users get `set_unusable_password()`, `email_verified=true`, and must have passed the same legal booleans (the native and web buttons sit behind the same acceptance controls on the create screen; sign-in of an existing user does not re-prompt).
3. **WebAuthn library split.** Backend uses `py_webauthn`. Web uses `@simplewebauthn/browser`. Native uses a passkey module that works with Expo SDK 58; apply must confirm the module against the Expo 58 docs before adding it, and must add a config plugin if the module needs one. Relying party id is `stackerstash.com` in production and `localhost` when `DEBUG` is true. Challenge rows expire in five minutes.
4. **Reauthentication is a short-lived step-up token.** A successful password, passkey, or provider ceremony for the already authenticated user returns a five-minute `step_up` token. Delete account and set-password accept either the current password or that token. This avoids pretending a social user has a password.
5. **CSP origins are static.** Nginx cannot see Django settings. The document CSP always allows `https://accounts.google.com`, `https://apis.google.com`, and `https://appleid.apple.com` for script, connect, and frame. API CSP is unchanged. Buttons render only when the public config endpoint reports the provider client ids. Those client ids are public by nature; secrets (Apple private key) stay server-side and are only needed if we later send pushes through Apple, not for ID-token verification. Apple JWKS verification does not need the private key. The private key is therefore not required for this change and is not added. Alternative considered: server-side OAuth code flow. Rejected as more moving parts than ID-token sign-in for a first-party app.

## Risks / Trade-offs

- [Email takeover if a provider lies about verification] → Reject tokens that do not assert `email_verified`.
- [Native passkey library churn] → Pin the Expo-compatible version in `package.json` after the docs check, and cover the ceremony parser with unit tests even when the device sheet is mocked.
- [iOS review] → The iOS screen shows Apple whenever the Google button is rendered. A test locks that coupling.

## Migration Plan

Empty tables, no backfill. Providers stay hidden until client ids are set, so a deploy before the operator creates the OAuth apps changes nothing visible. Rollback is hiding the buttons and leaving unused tables.

## Open Questions

None that change the approach. The Expo passkey package name is chosen at apply time from the SDK 58 docs, not left as a product decision.
