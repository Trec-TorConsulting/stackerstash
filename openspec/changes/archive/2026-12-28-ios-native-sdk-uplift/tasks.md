# Tasks

## 1. Dependencies, Cleanup & Config Plugins

- [x] 1.1 Remove unused `expo-camera` from `mobile/package.json` and `mobile/app.json`, install `expo-apple-authentication@~58.0.3`, `expo-local-authentication@~58.0.3`, `expo-sensors@~58.0.5`, `expo-store-review@~58.0.3`, and `expo-crypto@~58.0.9`, wire `stackers-ios-native` local dependency, and verify `npm audit --omit=dev --audit-level=high` exits 0
- [x] 1.2 Create `mobile/plugins/withStackersIosCapabilities.js`, register Expo plugins in `mobile/app.json`, sync checked-in `mobile/ios/StackerStash/Info.plist`, gate paid-team entitlements behind `STACKERS_PAID_APPLE_ENTITLEMENTS=1` (keeping checked-in `StackerStash.entitlements` empty for Personal Team signing), document the flag in `mobile/README.md`, and verify plugin assertions pass in Jest

## 2. First-Party Swift Expo Module (`stackers-ios-native`)

- [x] 2.1 Scaffold `mobile/modules/stackers-ios-native/` (`package.json`, `expo-module.config.json`, `ios/StackersIosNative.podspec`, `ios/StackersIosNativeModule.swift`, `index.ts`) and verify Expo autolinking discovers `stackers-ios-native`
- [x] 2.2 Implement `AcousticPingEngine.swift` (`AVAudioEngine` measurement mode + `Accelerate/vDSP` Hann FFT) and `VisionProcessor.swift` (`VNRecognizeTextRequest`, `VNDetectBarcodesRequest`, `VNDetectRectanglesRequest`, iOS 17+ `VNGenerateForegroundInstanceMaskRequest`) inside the module and verify Swift files compile in Xcode
- [x] 2.3 Implement `NfcSessionBridge.swift`, `CryptoBridge.swift`, `BluetoothHardwareBridge.swift`, and `SpotlightAndWidgetsBridge.swift` inside the module and verify Swift files compile in Xcode
- [x] 2.4 Add `mobile/ios/StackerStash/StackersAppIntents.swift` (registered in `project.pbxproj`) and `mobile/ios/StackerStashWidgets/StackerStashWidget.swift` and verify the main app target builds cleanly

## 3. Acoustic Ping, Vision, NFC & Sensor Services + UI

- [x] 3.1 Implement `mobile/src/services/nativeAcousticPing.ts`, `mobile/src/hooks/useCameraLevel.ts`, and `mobile/src/hooks/useMagnetometerCheck.ts`, wire them into `VerificationLabCard.tsx` and `CaptureScreen.tsx`, and verify `iosNativeAcousticAndSensors.test.tsx` passes
- [x] 3.2 Implement `mobile/src/services/nativeVision.ts` and `mobile/src/services/nativeNfc.ts`, add live `useObjectOutput` slab barcode scanning to `GuidedFrameCamera.tsx` and `CaptureScreen.tsx`, add OCR/background-removal and `prefilledCert` support to `ScanReviewScreen.tsx`, add NFC tag read/write actions to `EmergencyScreen`, and verify `iosNativeVisionAndNfc.test.tsx` passes

## 4. Sign in with Apple, Biometric Lock & CryptoKit AES-GCM

- [x] 4.1 Implement `mobile/src/services/biometricLock.ts` and `mobile/src/components/BiometricLockOverlay.tsx`, upgrade `mobile/src/services/storage.ts` and `mobile/src/services/cachePersistence.ts` to CSPRNG `expo-crypto` keys and `CryptoKit` AES-GCM (`aesgcm:v1:`) with legacy XOR compatibility, wire `loginWithApple()` in `AuthContext.tsx` and `LoginScreen.tsx`, mount `BiometricLockOverlay` in `RootNavigator.tsx`, add Face ID toggle in `SettingsScreen.tsx`, and verify `iosNativeAuthCryptoAndLock.test.tsx` passes

## 5. Bluetooth, Widgets, CoreSpotlight & Native iOS Polish

- [x] 5.1 Implement `mobile/src/services/nativeBluetooth.ts`, `mobile/src/services/nativeSpotlightAndWidgets.ts`, `mobile/src/services/storeReview.ts`, and `mobile/src/components/VaultItemActions.ts`; wire BLE scale in `VerificationLabCard.tsx`, BLE thermal labels in `ItemDetailScreen.tsx` and `PosScreen`, widget snapshot sync in `PortfolioScreen.tsx`, Spotlight index + `ActionSheetIOS` quick actions in `VaultHomeScreen.tsx`, deep links and iOS `formSheet` modals in `RootNavigator.tsx`, Spotlight/widget clearing on logout/switch/401 in `AuthContext.tsx`, and review trigger in `ScanReviewScreen.tsx`; verify `iosNativeBluetoothWidgetsPolish.test.tsx` passes

## 6. Integration Checks, CocoaPods & Device Build

- [x] 6.1 Run `cd mobile && npx tsc --noEmit && npm test -- --ci --runInBand --forceExit --testTimeout=15000` and confirm all 63 suites pass (plus verify >= 90% coverage on newly added services; note pre-existing `domutils <= 4.0.2` audit advisory and pre-existing uncovered files)
- [x] 6.2 Run `cd mobile/ios && pod install`, verify `StackersIosNative` and new Expo pods link (and `ExpoCamera` is removed), and build + install natively onto connected iPhone `00008160-00141CA01480000A`

## Workflow follow-up

- Sync delta specs to `openspec/specs/native-mobile-client/spec.md` and archive the change to `openspec/changes/archive/2026-12-28-ios-native-sdk-uplift`.
- Commit, push, open PR, wait for CI, merge to `main`, and deploy final build to the connected iPhone.
