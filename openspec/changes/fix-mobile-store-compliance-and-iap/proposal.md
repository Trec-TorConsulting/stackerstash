# Change: Fix Mobile Store Compliance, Native Security, and In-App Purchases

## Why

Audit Pod 8 (`pod8_mobile_native_core.md`) identified 4 Critical and 12 High store-compliance, security, and functional defects that guarantee rejection on both the Apple App Store and Google Play Store:

1. **Guaranteed Store Rejections (`P8-SEC-01`, `P8-PROD-01`, `P8-PROD-02`, `P8-PROD-03`, `P8-PROD-06`):**
   - `mobile/android/app/build.gradle:115` signs Release builds with the publicly committed `debug.keystore`.
   - `SettingsScreen.tsx` has zero in-app account deletion despite `RegisterScreen.tsx` supporting registration and the backend already exposing `DELETE /api/v1/auth/me` (violating Apple Guideline 5.1.1(v) and Google Play Account Deletion Policy).
   - `SettingsScreen.tsx:149-153` hardcodes a fake `COLLECTOR PRO` badge on every user with zero StoreKit 2 / Google Play Billing IAP integration (violating Apple Guideline 3.1.1 and Google Play Payments Policy).
   - Stale `main.jsbundle` files are embedded in `project.pbxproj` `PBXResourcesBuildPhase` and forced ahead of `#if DEBUG` in `AppDelegate.swift:16-20, 42-44`.
   - `PrivacyInfo.xcprivacy:32-33` declares an empty `NSPrivacyCollectedDataTypes`, `Info.plist` omits `ITSAppUsesNonExemptEncryption`, and `project.pbxproj:417,572` uses `"iPhone Developer"` and `dwarf` without dSYMs.
2. **OWASP MASVS Security & Privacy Gaps (`P8-SEC-02` – `P8-SEC-09`):**
   - Production `AndroidManifest.xml:4-8` declares `SYSTEM_ALERT_WINDOW`, `RECORD_AUDIO`, and legacy storage permissions; `Info.plist:52-53` declares `NSMicrophoneUsageDescription`.
   - `android:allowBackup="true"` leaves cached vault photos/CSVs eligible for cloud backup; `networkSecurityConfig` and TLS pinning are absent; iOS Release builds keep `NSAllowsLocalNetworking=true`.
   - Missing `FLAG_SECURE` (`MainActivity.kt`) and iOS app-switcher privacy curtain (`SceneDelegate.swift`); `SecureStore` omits `WHEN_UNLOCKED_THIS_DEVICE_ONLY` and fresh-install Keychain purge; `logout()`/`401` never clears `queryClient`; `resolveMediaUrl()` passes through `http://`/`file://`/`data:`; `api.ts` interpolates unencoded path params.
3. **Broken Production Screens (`P8-PROD-04`, `P8-PROD-05`):** `PortfolioScreen.tsx` reads lowercase `spots.gold` and nonexistent `total_gain_loss`/`asset_breakdown`; `SettingsScreen.tsx` sends `['openai', 'anthropic', 'gemini']` instead of backend uppercase provider codes.

## What Changes

- Configure `mobile/android/app/build.gradle` `signingConfigs.release` to require `RELEASE_STORE_FILE`/`PASSWORD`/`KEY_ALIAS`/`KEY_PASSWORD` and fail Release builds if missing.
- Implement password-verified in-app account deletion (`DELETE /auth/me`) and native StoreKit 2 + Google Play Billing IAP (`expo-iap` / RevenueCat) with backend webhook/receipt sync (`App Store Server Notifications v2` & `Google Play RTDN`), live `user.plan` display, and "Restore Purchases" in `SettingsScreen.tsx`.
- Remove `main.jsbundle` from disk and `project.pbxproj`, and restore clean `#if DEBUG` Metro / `#else` bundle loading in `AppDelegate.swift`.
- Populate `PrivacyInfo.xcprivacy` `NSPrivacyCollectedDataTypes`, add `ITSAppUsesNonExemptEncryption: false`, enable `dwarf-with-dsym` + `Apple Distribution`, remove `NSAllowsLocalNetworking` from Release `Info.plist`, and add `NSPinnedDomains` + `network_security_config.xml`.
- Add `FLAG_SECURE` (`MainActivity.kt`), iOS `UIVisualEffectView` privacy curtain (`SceneDelegate.swift`), `WHEN_UNLOCKED_THIS_DEVICE_ONLY` + fresh-install Keychain purge (`storage.ts`), `android:allowBackup="false"` + encrypted local photo/CSV cache, and strip unused permissions (`SYSTEM_ALERT_WINDOW`, `RECORD_AUDIO`, `NSMicrophoneUsageDescription`, legacy storage).
- Fix `PortfolioScreen.tsx`, `SettingsScreen.tsx` BYOK providers, `queryClient.clear()` on logout/401, `encodeURIComponent()` in `api.ts`, and HTTPS-only `resolveMediaUrl()`.

## Impact

- **Affected Specs:** `native-mobile-client` (MODIFIED), `tiered-access-and-billing` (MODIFIED)
- **Affected Code:** `mobile/android/`, `mobile/ios/`, `mobile/app.json`, `mobile/src/{services,context,navigation,screens}/`, `backend/apps/accounts/{billing_api.py,models.py}`
