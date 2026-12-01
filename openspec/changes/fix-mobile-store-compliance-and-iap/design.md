# Design: Fix Mobile Store Compliance, Native Security, and In-App Purchases

## Context

Audit Pod 8 (`pod8_mobile_native_core.md`) reviewed all 39 files of the Expo SDK 58 / React Native 0.88.1 iOS & Android app and identified critical App Store / Google Play rejection blockers, OWASP MASVS security gaps, and API contract mismatches.

## Key Architectural Decisions

### 1. Android Release Signing & iOS Bundle Hygiene
- **Android Keystore (`mobile/android/app/build.gradle`):** Configure `signingConfigs.release` to read `RELEASE_STORE_FILE`, `RELEASE_STORE_PASSWORD`, `RELEASE_KEY_ALIAS`, and `RELEASE_KEY_PASSWORD` from env/untracked `keystore.properties` and throw a Gradle `GradleException` if missing during release tasks (never falling back to `debug.keystore`).
- **iOS `main.jsbundle` Removal:** Delete `mobile/ios/main.jsbundle` and `mobile/ios/StackersStash/main.jsbundle`, remove their references from `project.pbxproj` `PBXResourcesBuildPhase`, add `*.jsbundle` to `mobile/ios/.gitignore`, and restore standard `#if DEBUG` Metro / `#else` bundle resolution in `AppDelegate.swift`.

### 2. Store Compliance: Account Deletion, Native IAP & Privacy Manifest
- **In-App Account Deletion:** Add `api.deleteAccount(password)` (`DELETE /api/v1/auth/me`) in `mobile/src/services/api.ts` and a two-step password-verified Danger Zone modal in `SettingsScreen.tsx` that clears `SecureStore`, `queryClient`, and auth state on 204.
- **Native StoreKit 2 & Google Play Billing:** Replace the hardcoded `COLLECTOR PRO` badge (`SettingsScreen.tsx:149-153`) with live `user.plan` and quota usage (`GET /billing/status`). Integrate native IAP (`expo-iap` or RevenueCat) with a "Restore Purchases" button, backed by new Django endpoints in `backend/apps/accounts/billing_api.py` verifying App Store Server Notifications v2 (JWS) and Google Play RTDN / Play Developer API receipts to update `AccountSubscription`.
- **iOS Metadata & Build Settings:** Populate `NSPrivacyCollectedDataTypes` in `PrivacyInfo.xcprivacy`, add `ITSAppUsesNonExemptEncryption: false` to `Info.plist`/`app.json`, set `DEBUG_INFORMATION_FORMAT = "dwarf-with-dsym"`, and remove hardcoded personal `DEVELOPMENT_TEAM` / `"iPhone Developer"` from Release configs.

### 3. OWASP MASVS Hardening & Encrypted Local Cache
- **Permissions:** Strip `SYSTEM_ALERT_WINDOW` from `src/main/AndroidManifest.xml`, set `recordAudioAndroid: false` / `microphonePermission: false` (removing `RECORD_AUDIO` and `NSMicrophoneUsageDescription`), remove `READ_EXTERNAL_STORAGE`/`WRITE_EXTERNAL_STORAGE`, and remove unused `com.stackerstash.mobile` scheme.
- **Screen-Capture & Network:** Set `FLAG_SECURE` in `MainActivity.onCreate()`, add `UIVisualEffectView` blur curtain in `SceneDelegate.swift` (`sceneWillResignActive` / `sceneDidBecomeActive`), set `android:allowBackup="false"` with full exclusion XMLs, add `network_security_config.xml` + iOS `NSPinnedDomains` with SPKI pins, and restrict `NSAllowsLocalNetworking` to Debug builds.
- **Keychain & Encrypted Local Cache:** Pass `keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY`, purge orphaned Keychain keys via a first-launch file sentinel in `initStorage()`, encrypt temporary local photos/CSV exports using a `SecureStore`-backed symmetric key before writing to `FileSystem.cacheDirectory`, and purge temp files on logout/exit.

### 4. Auth Isolation & Production Screen Fixes
- Invoke `queryClient.cancelQueries(); queryClient.clear();` on `logout()` and global `401` (via `setOnUnauthorizedHandler` in `api.ts`), and `queryClient.invalidateQueries()` on `switchWorkspace()`.
- Wrap `api.ts` path parameters in `encodeURIComponent()`, restrict `resolveMediaUrl()` to `https:` in production, and update `PortfolioScreen.tsx` (`GOLD`/`SILVER`/`PLATINUM`/`PALLADIUM`, `unrealized_pnl`, `category_breakdown`) and `SettingsScreen.tsx` (live `GET /settings/credentials` + `OWNER` gating + Privacy/Terms links).
