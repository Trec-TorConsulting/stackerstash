## ADDED Requirements

### Requirement: Native PWA feature-surface parity excluding camera and checkout rail
The native mobile client SHALL expose the same authenticated product surfaces as the PWA, except guided camera behavior and the payment checkout rail, using the same backend APIs, RBAC, and tier gates.

#### Scenario: Collector surfaces reachable from native navigation
- **WHEN** an authenticated collector opens the native app
- **THEN** they can navigate to Albums, Want List, Alerts, and Deal Finder screens that load and mutate data via the corresponding `/registry`, `/wantlist`, `/alerts`, and `/liquidity` APIs

#### Scenario: Commercial and compliance surfaces respect tier gates
- **WHEN** a `DEALER_PRO` or `DEDICATED` user opens Dealer Desk, POS, Tax, Grading, Group Grading, Emergency, Verification, or Syndication on native
- **THEN** the screens load against the same backend endpoints and feature gates as the PWA; lower tiers receive the same HTTP `402` / upgrade UX

#### Scenario: VIEWER role remains fail-closed on new surfaces
- **WHEN** a `VIEWER` opens any newly added mutating surface
- **THEN** create/update/delete actions are disabled or rejected consistently with existing mobile RBAC

#### Scenario: Camera and billing rails remain the only intentional diffs
- **WHEN** comparing PWA and native product capability matrices after this change
- **THEN** the only intentional functional diffs are guided camera soft-assist vs native capture architecture, and Stripe Checkout/Portal vs StoreKit/Play purchase UI

## MODIFIED Requirements

### Requirement: Complete Web/PWA Feature Parity on Native Mobile
The system SHALL ship production-compliant iOS and Android binaries by signing Android Release builds with an external upload keystore (failing if `RELEASE_STORE_FILE`/credentials are absent rather than using `debug.keystore`), removing pre-built `main.jsbundle` from `Resources` and `AppDelegate.swift` debug overrides, populating `PrivacyInfo.xcprivacy` `NSPrivacyCollectedDataTypes`, setting `ITSAppUsesNonExemptEncryption: false` and `dwarf-with-dsym`, enabling `FLAG_SECURE` (Android) and a `SceneDelegate` blur curtain (iOS), encrypting local photo/CSV caches with `android:allowBackup="false"`, configuring `network_security_config.xml` and `NSPinnedDomains` (removing `NSAllowsLocalNetworking` in Release), and stripping unused permissions (`SYSTEM_ALERT_WINDOW`, `RECORD_AUDIO`, `NSMicrophoneUsageDescription`, `READ_EXTERNAL_STORAGE`, `WRITE_EXTERNAL_STORAGE`). Beyond release hardening, the native client SHALL also match PWA authenticated feature surfaces listed under native PWA feature-surface parity, excluding only camera behavior and checkout rail.

#### Scenario: Release builds enforce store signing, privacy manifest, and screen-capture protection
- **WHEN** an Android or iOS Release build is archived and launched on a device
- **THEN** Android fails if release keystore secrets are missing, iOS loads JS from the Release bundle with populated `PrivacyInfo.xcprivacy` and dSYMs, `FLAG_SECURE` / iOS blur curtain hide sensitive vault balances on backgrounding, and no unused microphone, overlay, or legacy storage permissions are requested

#### Scenario: Local photo and CSV caches are encrypted and excluded from device backups
- **WHEN** the mobile app caches captured photos or exported CSVs locally
- **THEN** files are encrypted at rest inside app-private storage and excluded from iCloud/Google Drive backups (`android:allowBackup="false"`)

#### Scenario: User imports collection CSV on mobile
- **WHEN** a user accesses the Import screen on the mobile app and selects a CSV file (e.g. CoinSnap export) via the system document picker
- **THEN** the mobile app parses headers, previews mapped columns, validates rows, and uploads items to the active vault with progress feedback

#### Scenario: User manages multiple vaults and collaborators on mobile
- **WHEN** a user opens the Vault management tab in the mobile client
- **THEN** the user can create new vaults, switch active vaults, invite collaborators via email, and assign roles (Owner, Admin, Member, Viewer)

#### Scenario: User applies advanced faceted filters on mobile
- **WHEN** a user opens the filter modal on the mobile collection list
- **THEN** the user can filter simultaneously by category, metal type, grading service, grade range, year range, containers, tags, and value range

#### Scenario: User configures custom AI API keys (BYOK) on mobile
- **WHEN** a user opens Settings in the mobile app and enters custom API keys (OpenAI, Anthropic, Gemini)
- **THEN** the mobile app securely persists the keys to the user's workspace credentials on the backend

#### Scenario: Newly required PWA surfaces are present on native
- **WHEN** a user with sufficient role and tier navigates the native app
- **THEN** Albums, Want List, Alerts, Deals, Dealer Desk, POS, Tax, Grading hubs, Emergency, Verification, and Syndication are available and functional against the shared backend APIs

### Requirement: Native StoreKit / Play Billing purchase and restore
The mobile client SHALL offer Upgrade and Restore Purchases actions that use StoreKit 2 (iOS) and Google Play Billing (Android) for digital subscription SKUs mapped to backend product IDs, then call `verifyIapPurchase` before treating the user as upgraded. The client SHALL NOT claim a paid tier from a local-only status refetch that never contacted the store. Purchase and restore MUST honor single paid-rail exclusivity from `GET /billing/status`: when `source` is `STRIPE` (active), Upgrade/Restore MUST NOT start a competing IAP path; when `source` is the device store rail, Upgrade/Restore remain available for same-rail renewals and restores.

#### Scenario: Upgrade launches native product purchase
- **WHEN** an eligible user with no conflicting Stripe rail taps Upgrade on `SettingsScreen`
- **THEN** the app loads store products for the configured Stackers Stash monthly SKUs and starts a native purchase sheet for the selected product

#### Scenario: Restore contacts the store then the API
- **WHEN** the user taps Restore App Store Purchases or Restore Play Purchases and Stripe is not the locked active rail
- **THEN** the app restores transactions from the platform billing library and posts each recoverable entitlement to `/billing/iap/verify` before showing success

#### Scenario: Store unavailable fails closed
- **WHEN** store products cannot be loaded (misconfigured Connect/Play, offline store, or unsupported simulator)
- **THEN** the UI shows a clear error and does not locally grant a paid plan

#### Scenario: Stripe-locked account cannot start native upgrade
- **WHEN** `GET /billing/status` reports an active `STRIPE` source
- **THEN** Upgrade presents manage-on-web / Billing Portal guidance instead of a StoreKit/Play purchase sheet, and a `409` from verify is shown as a conflict rather than success
