# Spec Delta

## ADDED Requirements

### Requirement: Store application ids match the shipped mobile app
`APPLE_BUNDLE_ID` and `GOOGLE_PLAY_PACKAGE_NAME` SHALL default to `com.stackerstash.mobile`, the same bundle id and Android package as `mobile/app.json`. IAP verification SHALL reject a receipt or purchase token whose bundle or package does not match the configured id.

#### Scenario: Android purchase token for a different package is rejected
- **WHEN** `BILLING_ENFORCE_TIERS` is true and a client submits a Google purchase whose package is not `GOOGLE_PLAY_PACKAGE_NAME`
- **THEN** verification does not activate a paid tier

#### Scenario: Defaults match the Expo application id
- **WHEN** both env vars are unset
- **THEN** Apple and Google verification use `com.stackerstash.mobile`
