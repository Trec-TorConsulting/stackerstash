# Spec Delta

## ADDED Requirements

### Requirement: Google and Sign in with Apple
The web and native apps SHALL offer Google and Sign in with Apple when those client ids are configured, and SHALL hide a provider that is not configured. The server SHALL verify the identity token, reject an unverified email, link a matching user, or create a user with an unusable password and a verified email. iOS SHALL show Apple whenever it shows Google.

#### Scenario: New collector uses a verified Google account
- **WHEN** Google sign-in is configured and a new user completes Google sign-in with a verified email
- **THEN** the system creates the user, marks the email verified, creates the default vault, and issues a normal Stacker Stash session

#### Scenario: Existing email links instead of duplicating the user
- **WHEN** a verified Apple or Google email matches an existing Stacker Stash user
- **THEN** the system links the provider to that user and does not create a second account

#### Scenario: Unverified provider email is rejected
- **WHEN** the provider token does not assert a verified email
- **THEN** the system returns HTTP 400 and does not create or link an account

#### Scenario: iOS shows Apple when Google is offered
- **WHEN** the native iOS sign-in screen shows Google
- **THEN** it also shows Sign in with Apple

### Requirement: Passkeys
A signed-in user SHALL be able to register and delete passkeys for `stackerstash.com` on web and native. Passkey sign-in SHALL issue the same session as a password, including TOTP when enrolled. The stored credential SHALL be a public key and sign counter, not a replayable shared secret.

#### Scenario: User adds a passkey from Settings
- **WHEN** a signed-in user completes the passkey registration ceremony
- **THEN** Settings lists that passkey and a later sign-in can use it

#### Scenario: Passkey sign-in still steps up for TOTP
- **WHEN** a user with verified TOTP signs in with a passkey
- **THEN** the system returns the existing MFA challenge and does not issue a full session until the TOTP code succeeds

#### Scenario: User removes one passkey
- **WHEN** a user deletes one of their passkeys
- **THEN** that credential can no longer sign in and any other passkeys for that user still work

### Requirement: Reauthentication without a password
Account deletion, password set, and passkey removal SHALL accept a recent authenticated session plus one of: the current password, a fresh passkey ceremony, or a fresh provider sign-in for a linked provider. Users created with an unusable password SHALL be able to set a password from Settings after that reauthentication. The system SHALL NOT require a password the user never had.

#### Scenario: Social-only user deletes the account
- **WHEN** a user with an unusable password confirms deletion with a fresh passkey or provider ceremony
- **THEN** the system deletes the account using the same cancellation and media-cleanup behavior as password deletion

#### Scenario: Social-only user sets a password
- **WHEN** that user submits a new password that passes `AUTH_PASSWORD_VALIDATORS` after reauthentication
- **THEN** the password is stored, `token_version` rotates, and other refresh sessions are revoked
