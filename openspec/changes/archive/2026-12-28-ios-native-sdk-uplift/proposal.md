# Proposal

## Why

The Stacker Stash iOS client (Expo 58 / React Native 0.88, iOS 17.0 deployment target) currently ships strong camera framing and security foundations, but several high-value Apple native SDKs remain unused or only partially wired: acoustic coin ping FFT matching lacks microphone capture, live slab barcode/OCR/background removal lacks Apple Vision and VisionCamera object scanning, Emergency/slab tags lack CoreNFC read/write, the Sign in with Apple button has no native SDK binding, local query cache encryption uses a JS XOR cipher instead of CryptoKit AES-GCM, there is no Face ID vault lock, no WidgetKit/CoreSpotlight/AppIntents integration, no Core Motion level/magnetometer assist, no CoreBluetooth scale/thermal label support, and `StackerStash.entitlements` is empty while unused `expo-camera` remains linked. Adding these native iOS SDKs unlocks authentic hardware-assisted numismatic workflows, closes App Store Guideline 4.8 compliance, strengthens at-rest security, and polishes everyday collector and dealer UX.

## What Changes

- **1. Acoustic Coin Ping (`AVAudioEngine` + `Accelerate/vDSP`)**: Add live microphone PCM capture in measurement mode with hardware-accelerated Hann-windowed FFT peak extraction feeding the existing `pcmFft` resonance matcher and `VerificationLabCard` (`ACOUSTIC_PING` verification logs).
- **2. Apple Vision & Live Slab Barcode/QR (`Vision` + `react-native-vision-camera` `useObjectOutput`)**: Add live viewfinder barcode/QR detection feeding `parseSlabBarcode` with non-blocking slab cert prefill into `ScanReview`, plus on-device `VNRecognizeTextRequest` OCR, `VNDetectBarcodesRequest` still decode, `VNDetectRectanglesRequest` document detection, and iOS 17+ `VNGenerateForegroundInstanceMaskRequest` subject lifting (background removal).
- **3. Core NFC (`CoreNFC`)**: Add NDEF read/write support for graded slab NFC verification (PCGS/NGC/PSA URL parsing) and container/emergency tag scanning and writing in `CaptureScreen` and `EmergencyScreen`.
- **4. Sign in with Apple, Face ID Vault Lock & CryptoKit AES-GCM**: Wire `expo-apple-authentication` into `AuthContext` and `LoginScreen` (and handle Google button gracefully), add `expo-local-authentication` biometric vault lock (`BiometricLockOverlay` + `SettingsScreen` toggle), replace JS XOR-only cache encryption with `CryptoKit` AES-GCM (`aesgcm:v1:...`) keyed by `expo-crypto` CSPRNG bytes (keeping backward-compatible XOR decrypt for legacy caches).
- **5. WidgetKit, CoreSpotlight & App Intents**: Add App Group snapshot bridge (`WidgetKit` SwiftUI widget source + `PortfolioScreen` sync), `CoreSpotlight` vault item indexing and deep-link routing (`stackerstash://item/:itemId`), and iOS 17+ `AppIntents` (`ScanCollectibleIntent`, `VaultSummaryIntent`, `StackersAppShortcuts`).
- **6. Core Motion (`expo-sensors`)**: Add real-time top-down bubble level assist in `CaptureScreen` (`useCameraLevel`) and an advisory magnetometer ferromagnetic delta pre-screen in `VerificationLabCard` (`useMagnetometerCheck`).
- **7. Core Bluetooth (`CoreBluetooth`)**: Add BLE device scanning, pocket gram scale readout directly into `VerificationLabCard`, and TSPL portable thermal label printing in `ItemDetailScreen` and `PosScreen`.
- **8. Native iOS Polish & Hygiene**: Add `expo-store-review` rating prompt gating on scan saves, native iOS `ActionSheetIOS` item quick-action menus in `VaultHomeScreen`, iOS `formSheet` modal presentation for `Containers` and `ImportCsv`, a config plugin (`withStackersIosCapabilities`) keeping `Info.plist` usage descriptions and `StackerStash.entitlements` in sync, and remove unused `expo-camera` dependency and plugin.

## Capabilities

### New Capabilities

None. All additions extend the existing `native-mobile-client` capability.

### Modified Capabilities

- `native-mobile-client`: Modify `Complete Web/PWA Feature Parity on Native Mobile` to intentionally retain `NSMicrophoneUsageDescription` for acoustic coin ping authentication (while continuing to strip `SYSTEM_ALERT_WINDOW`, `READ_EXTERNAL_STORAGE`, and `WRITE_EXTERNAL_STORAGE`), and add requirements covering all eight native iOS SDK enhancements (Acoustic Ping, Apple Vision & Live Barcode, Core NFC, Sign in with Apple / Biometric Lock / CryptoKit AES-GCM, WidgetKit / CoreSpotlight / App Intents, Core Motion, Core Bluetooth, and Native Polish & Entitlement Hygiene).

## Impact

- `mobile/package.json`, `mobile/package-lock.json`, `mobile/app.json`, `mobile/jest.setup.js`
- `mobile/plugins/withStackersIosCapabilities.js`
- `mobile/modules/stackers-ios-native/` (new first-party local Swift Expo Module + podspec + TS facade)
- `mobile/ios/StackerStash/Info.plist`, `mobile/ios/StackerStash/StackerStash.entitlements`, `mobile/ios/StackerStash/StackersAppIntents.swift`, `mobile/ios/StackerStashWidgets/StackerStashWidget.swift`, `mobile/ios/Podfile.lock`, `mobile/ios/StackerStash.xcodeproj/project.pbxproj`
- `mobile/src/services/` (`nativeAcousticPing.ts`, `nativeVision.ts`, `nativeNfc.ts`, `biometricLock.ts`, `storage.ts`, `cachePersistence.ts`, `nativeSpotlightAndWidgets.ts`, `nativeBluetooth.ts`, `storeReview.ts`)
- `mobile/src/hooks/` (`useCameraLevel.ts`, `useMagnetometerCheck.ts`)
- `mobile/src/components/` (`BiometricLockOverlay.tsx`, `VaultItemActions.ts`, `VerificationLabCard.tsx`)
- `mobile/src/context/AuthContext.tsx`, `mobile/src/navigation/RootNavigator.tsx`
- `mobile/src/scan/camera/GuidedFrameCamera.tsx`
- `mobile/src/screens/` (`LoginScreen.tsx`, `CaptureScreen.tsx`, `ScanReviewScreen.tsx`, `VaultHomeScreen.tsx`, `ItemDetailScreen.tsx`, `PortfolioScreen.tsx`, `SettingsScreen.tsx`, `parityScreens.tsx`)
- `mobile/src/__tests__/` (four new comprehensive native SDK test suites)
- No backend API schema changes required (uses existing `/auth/oauth/apple`, `/catalog/items/{id}/verifications`, `/emergency/tags`, and `/portfolio` contracts).
