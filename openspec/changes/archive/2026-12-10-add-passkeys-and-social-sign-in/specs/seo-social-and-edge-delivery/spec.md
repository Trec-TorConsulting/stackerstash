# Spec Delta

## ADDED Requirements

### Requirement: Sign-in provider origins in the document policy
When Google or Apple sign-in is enabled, HTML document responses SHALL allow the script, connect, and frame origins those buttons require (`accounts.google.com`, `apis.google.com`, and `appleid.apple.com`) in `Content-Security-Policy`. Those origins SHALL NOT be added to API responses, whose policy remains `default-src 'none'`. The policy SHALL NOT add `unsafe-inline` to `script-src`. Passkey ceremonies SHALL remain same-origin and SHALL NOT require a third-party script.

#### Scenario: Configured Google button is not blocked by CSP
- **WHEN** Google sign-in is configured and a browser loads `/login`
- **THEN** the document CSP allows the Google sign-in script and connection endpoints used by that button, and an API response does not

#### Scenario: Passkey registration does not widen script-src
- **WHEN** a user registers a passkey
- **THEN** the ceremony uses the same-origin WebAuthn API and the document policy does not grant `script-src 'unsafe-inline'`
