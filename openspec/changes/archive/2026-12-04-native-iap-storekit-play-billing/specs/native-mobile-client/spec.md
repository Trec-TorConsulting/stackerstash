## ADDED Requirements

### Requirement: Native StoreKit / Play Billing purchase and restore
The mobile client SHALL offer Upgrade and Restore Purchases actions that use StoreKit 2 (iOS) and Google Play Billing (Android) for digital subscription SKUs mapped to backend product IDs, then call `verifyIapPurchase` before treating the user as upgraded. The client SHALL NOT claim a paid tier from a local-only status refetch that never contacted the store.

#### Scenario: Upgrade launches native product purchase
- **WHEN** an eligible user taps Upgrade on `SettingsScreen`
- **THEN** the app loads store products for the configured Stackers Stash monthly SKUs and starts a native purchase sheet for the selected product

#### Scenario: Restore contacts the store then the API
- **WHEN** the user taps Restore App Store Purchases or Restore Play Purchases
- **THEN** the app restores transactions from the platform billing library and posts each recoverable entitlement to `/billing/iap/verify` before showing success

#### Scenario: Store unavailable fails closed
- **WHEN** store products cannot be loaded (misconfigured Connect/Play, offline store, or unsupported simulator)
- **THEN** the UI shows a clear error and does not locally grant a paid plan
