# Tasks: Fix Mobile Store Compliance, Native Security, and In-App Purchases

## 1. Store Build, Signing & Manifest Compliance
- [x] 1.1 Configure `signingConfigs.release` in `mobile/android/app/build.gradle` to require `RELEASE_STORE_FILE`, `RELEASE_STORE_PASSWORD`, `RELEASE_KEY_ALIAS`, and `RELEASE_KEY_PASSWORD` and fail release builds if unset.
- [x] 1.2 Remove `mobile/ios/main.jsbundle`, `mobile/ios/StackersStash/main.jsbundle`, `project.pbxproj` `PBXResourcesBuildPhase` entries, and `AppDelegate.swift` `main.jsbundle` debug override; add `*.jsbundle` to `mobile/ios/.gitignore`.
- [x] 1.3 Populate `NSPrivacyCollectedDataTypes` in `PrivacyInfo.xcprivacy`, add `ITSAppUsesNonExemptEncryption: false` to `Info.plist`/`app.json`, set `DEBUG_INFORMATION_FORMAT = "dwarf-with-dsym"`, and remove personal `DEVELOPMENT_TEAM` / `"iPhone Developer"` from Release configs.
- [x] 1.4 Strip `SYSTEM_ALERT_WINDOW`, `RECORD_AUDIO`, `NSMicrophoneUsageDescription`, `READ_EXTERNAL_STORAGE`, `WRITE_EXTERNAL_STORAGE`, and `com.stackerstash.mobile` scheme.

## 2. Account Deletion & Native In-App Purchases (StoreKit 2 / Play Billing)
- [x] 2.1 Add `api.deleteAccount(password)` (`DELETE /api/v1/auth/me`) in `mobile/src/services/api.ts` and a two-step password-verified Delete Account modal in `SettingsScreen.tsx`.
- [x] 2.2 Add `plan` to `AuthUser`, add `api.getBillingStatus()`, replace the hardcoded `COLLECTOR PRO` badge with live plan and quota usage, and add Privacy Policy / Terms of Service links in `SettingsScreen.tsx`.
- [x] 2.3 Integrate native StoreKit 2 (iOS) and Google Play Billing (Android) subscriptions with a "Restore Purchases" button in `SettingsScreen.tsx` and backend receipt/webhook verification (App Store Server Notifications v2 & Google Play RTDN) updating `AccountSubscription`.

## 3. OWASP MASVS Security, Encrypted Cache & API Contract Fixes
- [x] 3.1 Enable `FLAG_SECURE` in `MainActivity.kt` and add a `UIVisualEffectView` privacy curtain in `SceneDelegate.swift` (`sceneWillResignActive` / `sceneDidBecomeActive`).
- [x] 3.2 Set `android:allowBackup="false"`, add `network_security_config.xml` and iOS `NSPinnedDomains` (removing `NSAllowsLocalNetworking` in Release), and encrypt temporary local photo/CSV cache files using a `SecureStore`-backed key.
- [x] 3.3 Pass `SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY`, add fresh-install Keychain purge in `storage.ts`, clear `queryClient` on `logout()`/401, invalidate queries on `switchWorkspace()`, wrap `api.ts` path params in `encodeURIComponent()`, and enforce HTTPS-only `resolveMediaUrl()`.
- [x] 3.4 Fix `PortfolioScreen.tsx` (`GOLD`/`SILVER`/`PLATINUM`/`PALLADIUM`, `unrealized_pnl`, `category_breakdown`) and `SettingsScreen.tsx` dynamic `GET /settings/credentials` + `OWNER` role gating, and update Jest/unit tests.
