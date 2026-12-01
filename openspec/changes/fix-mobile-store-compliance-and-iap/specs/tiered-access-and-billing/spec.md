# tiered-access-and-billing Delta Specification

## MODIFIED Requirements

### Requirement: Tiered pricing, billing dashboard, and quota-limit UX
The system SHALL display the user's live subscription tier (`user.plan.plan_name`) and real vault/item quota counters in the mobile app (removing the hardcoded `COLLECTOR PRO` badge), integrate native Apple StoreKit 2 (iOS) and Google Play Billing (Android) in-app subscriptions for digital tier upgrades alongside a mandatory **Restore Purchases** action in `SettingsScreen`, and synchronize subscription entitlements with Django's `AccountSubscription` via signed App Store Server Notifications v2 and Google Play Real-Time Developer Notifications.

#### Scenario: Free user sees accurate tier and can upgrade via native IAP
- **WHEN** a `FREE`-tier user opens `SettingsScreen` on iOS or Android
- **THEN** the badge displays `Free` with live quota usage, and tapping Upgrade initiates StoreKit 2 or Google Play Billing instead of external Stripe checkout

#### Scenario: Native IAP purchase or renewal updates backend entitlement
- **WHEN** Apple App Store Server Notifications v2 or Google Play RTDN delivers a signed subscription event
- **THEN** the backend verifies the cryptographic signature and updates `AccountSubscription` tier and `max_vaults`/`max_items` entitlements

#### Scenario: Marketing page displays four-tier pricing grid
- **WHEN** a visitor views the `#tiers` section of the Marketing page
- **THEN** all four tiers (`Free`, `$9.99/mo`, `$19.99/mo`, and `$99.99/mo Dedicated Servers`) are presented with accurate vault and item entitlements

#### Scenario: Settings Billing card shows live usage and upgrade actions
- **WHEN** a signed-in user opens Settings while `enforce_tiers` is `true`
- **THEN** the Plan & Billing section shows their current tier, owned vaults used vs. limit, active items used vs. limit, and buttons to upgrade via Stripe Checkout or open the Billing Portal

#### Scenario: Quota limit HTTP 402 triggers upgrade prompt
- **WHEN** a user hits the `1`-vault or `100`-item cap during vault creation, Scan/Add save, or CSV import
- **THEN** the UI presents a clear message explaining the tier cap alongside a direct link/action to upgrade in Settings Billing
