# Proposal

## Why

Email and password plus optional TOTP is enough for operators, and it is a poor first run for a public collector product. People expect Google, Sign in with Apple, and passkeys. Offering Google on iOS without Sign in with Apple also fails App Store review.

## What Changes

- Add Google sign-in and Sign in with Apple on the web app and the native app. A provider assertion with a verified email creates or links the account and marks the email verified.
- Add passkeys (WebAuthn) on the web app and the native app, bound to `stackerstash.com`, with the same session issuance used by password login (including MFA when the user has enrolled TOTP).
- If Google is offered on iOS, Sign in with Apple is offered on that same screen.
- Social-only and passkey-only users have an unusable password until they set one. Account deletion and step-up actions that currently require the password gain a signed-in reauthentication path (recent session, passkey, or password).
- Extend the document Content-Security-Policy so the sign-in buttons can load Google and Apple origins. The base header policy from `fix-production-edge-media-and-trust` stays intact.

Assumptions: one Google OAuth client and one Apple Services ID, configured by env, not committed. Linking is by verified email only. Unverified provider emails are rejected.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `identity-tenancy`: Social sign-in, passkeys, and reauthentication for accounts with no password.
- `seo-social-and-edge-delivery`: Sign-in provider origins allowed by CSP.
- `native-mobile-client`: Google, Apple, and passkey actions on the native auth screens.

## Impact

- New account models and `/api/v1/auth/oauth/*` plus `/api/v1/auth/passkeys/*`.
- Web auth pages, native login/register, CSP in `frontend/nginx-security-headers.conf`, privacy disclosure that Google and Apple are optional sign-in processors.
- Operator secrets: Google client id, Apple client id, team id, key id, and private key. Local dev can hide the buttons when those env vars are empty.
