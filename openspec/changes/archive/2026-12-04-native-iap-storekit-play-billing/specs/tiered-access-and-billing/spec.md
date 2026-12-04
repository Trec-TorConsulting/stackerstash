## MODIFIED Requirements

### Requirement: Subscription tiers and quota enforcement
The system SHALL display the user's live subscription tier (`user.plan.plan_name` / billing status) and real vault/item quota counters in the mobile app, integrate native Apple StoreKit 2 (iOS) and Google Play Billing (Android) in-app subscriptions for digital tier upgrades alongside a mandatory **Restore Purchases** action in `SettingsScreen`, and synchronize subscription entitlements with Django's `AccountSubscription` via client verify plus signed App Store Server Notifications v2 and Google Play Real-Time Developer Notifications.

#### Scenario: Free user sees accurate tier and can upgrade via native IAP
- **WHEN** a `FREE`-tier user opens `SettingsScreen` on iOS or Android and taps Upgrade
- **THEN** the badge displays `Free` with live quota usage, and the client presents StoreKit 2 or Google Play Billing products (not external Stripe Checkout) for configured `com.stackerstash.*.monthly` SKUs

#### Scenario: Successful purchase verifies and refreshes entitlements
- **WHEN** a native purchase completes for a known product ID
- **THEN** the mobile client posts `POST /billing/iap/verify` with `platform`, `product_id`, `transaction_id`, and receipt/JWS or purchase token, and Settings reflects the updated tier and quotas

#### Scenario: Restore Purchases syncs store entitlements
- **WHEN** a user taps Restore App Store / Play Purchases
- **THEN** the client runs the platform restore API, verifies recovered transactions with the backend, and updates displayed entitlements (it MUST NOT only refetch billing status without contacting the store)

#### Scenario: Native IAP purchase or renewal updates backend entitlement
- **WHEN** Apple App Store Server Notifications v2 or Google Play RTDN delivers a signed subscription event
- **THEN** the backend verifies the cryptographic signature (when enforcement secrets are configured) and updates `AccountSubscription` tier and `max_vaults`/`max_items` entitlements
