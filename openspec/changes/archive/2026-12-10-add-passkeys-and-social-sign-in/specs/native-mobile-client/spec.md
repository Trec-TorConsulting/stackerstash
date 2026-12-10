# Spec Delta

## ADDED Requirements

### Requirement: Native Google, Apple, and passkey sign-in
The native sign-in and registration screens SHALL offer the same Google, Sign in with Apple, and passkey actions as the web app when those providers are configured. iOS SHALL show Sign in with Apple whenever Google is shown. Successful native sign-in SHALL use the existing secure-store session and SHALL NOT store provider tokens in AsyncStorage. The native app SHALL keep the email-and-password form.

#### Scenario: iOS sign-in offers Apple beside Google
- **WHEN** a signed-out user opens the iOS login screen and Google sign-in is configured
- **THEN** Sign in with Apple is visible on that screen

#### Scenario: Android passkey sign-in stores only the Stacker Stash session
- **WHEN** an Android user completes passkey sign-in
- **THEN** the app stores the Stacker Stash refresh token in the platform secure store and does not persist the provider identity token
