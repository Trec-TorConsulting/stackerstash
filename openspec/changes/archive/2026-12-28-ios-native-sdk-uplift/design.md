# Design

## Context

See `proposal.md` for motivation and scope. Stacker Stash mobile runs Expo SDK 58 (`expo ~58.1.1`), React Native `0.88.1` (New Architecture + Hermes), `react-native-vision-camera ^5.2.5`, and iOS deployment target `17.0` with checked-in `ios/` and `android/` native projects. Builds and device deploys are local Xcode only (no EAS). CI validates `npm audit --omit=dev --audit-level=high`, `npx tsc --noEmit`, and Jest coverage thresholds (lines >= 90%, statements >= 87%, functions >= 87%, branches >= 80%).

## Goals / Non-Goals

**Goals:**
- Deliver all 8 native iOS SDK capabilities cleanly using official Expo SDK 58 modules where available and a single first-party Swift Expo Module (`mobile/modules/stackers-ios-native/`) for Apple frameworks without maintained zero-vuln RN 0.88 packages.
- Preserve existing Android/Web/Jest testability with zero crashes via `requireOptionalNativeModule('StackersIosNative')` and clean platform guards.
- Synchronize `Info.plist` and `StackerStash.entitlements` reproducibly via an Expo config plugin (`mobile/plugins/withStackersIosCapabilities.js`) while keeping checked-in `ios/` files aligned.
- Remove unused `expo-camera` to eliminate duplicate camera permissions and binary bloat.

**Non-Goals:**
- Backend API or database schema changes.
- Cloud build infrastructure (EAS), Android-specific NFC/BLE/widget native code (TS fallbacks handle Android cleanly), or App Store Connect portal enrollment steps performed manually by an operator.
- Modifying unrelated in-progress `vercel-step*` OpenSpec changes.

## Decisions

### Decision 1: Official Expo SDK 58 modules + one local Swift Expo Module
- **Choice**: Use `expo-apple-authentication@~58.0.3`, `expo-local-authentication@~58.0.3`, `expo-sensors@~58.0.5`, `expo-store-review@~58.0.3`, and `expo-crypto@~58.0.9` for Apple auth, Face ID/Touch ID, Core Motion, SKStoreReviewController, and CSPRNG key generation. Implement `AVAudioEngine` + `Accelerate/vDSP`, `Vision` (OCR/barcode/rectangle/iOS 17+ foreground subject lifting), `CoreNFC`, `CryptoKit` AES-GCM, `CoreBluetooth`, and `CoreSpotlight`/`WidgetKit` inside one local Swift Expo Module (`mobile/modules/stackers-ios-native/`) autolinked by `use_expo_modules!`.
- **Rationale**: Third-party JS packages (`react-native-nfc-manager`, `react-native-ble-plx`, `react-native-audio-record`) carry New Arch/RN 0.88 compatibility friction, extra CocoaPods bloat, and potential audit findings. A first-party Expo Swift module compiles cleanly with `ExpoModulesCore` 58.2.1 on Xcode 27.3 with zero external dependencies.
- **Alternative considered**: Adding separate third-party RN libraries per framework — rejected for compatibility and supply-chain risk.

### Decision 2: Live barcode scanning via VisionCamera v5 `useObjectOutput`
- **Choice**: Reuse `react-native-vision-camera`'s built-in `useObjectOutput` (`qr`, `code-128`, `code-39`, `data-matrix`, `pdf-417`, `ean-13`, `upc-e`) alongside the existing frame/photo outputs in `GuidedFrameCamera.tsx`, avoiding a second camera session or `expo-camera`.
- **Rationale**: Single `AVCaptureSession`, zero extra binary size, native Apple Vision/AVFoundation decoding.

### Decision 3: Backward-compatible AES-GCM cache encryption
- **Choice**: Prefix CryptoKit-encrypted payloads with `aesgcm:v1:<base64(nonce+ciphertext+tag)>`. `decryptCachePayload` detects the prefix and decrypts via `StackersIosNative.aesGcmDecrypt` (sync JS bridge via Expo Modules `Function`), falling back to legacy XOR decoding for older payloads or non-iOS/Jest environments. Generate the 256-bit hex key via `expo-crypto` `getRandomBytes(32)`.
- **Rationale**: Zero data loss on upgrade while moving iOS at-rest caches to authenticated encryption.

### Decision 4: App Group WidgetKit & App Intents source layout
- **Choice**: Place `StackersAppIntents.swift` in `mobile/ios/StackerStash/` (compiled directly into the main app target via `project.pbxproj`) and `StackerStashWidget.swift` in `mobile/ios/StackerStashWidgets/` (SwiftUI widget extension source ready for an operator to add as a WidgetKit extension target with its own provisioning profile if desired). Snapshot writes target App Group `group.com.stackerstash.mobile` with safe fallback to `UserDefaults.standard`.
- **Rationale**: Keeps the main app target compiling cleanly with Xcode automatic signing while delivering complete, production-ready WidgetKit & AppIntents code.

### Decision 5: Optional / graceful entitlements in local signing
- **Choice**: Always write the four `Info.plist` usage descriptions via `withStackersIosCapabilities.js`, and emit the four paid-team-only entitlements (`associated-domains`, `applesignin`, `nfc.readersession.formats`, `application-groups`) ONLY when `STACKERS_PAID_APPLE_ENTITLEMENTS=1`. Keep checked-in `StackerStash.entitlements` empty (`<dict/>`) so local builds on a Personal Apple Development Team (`XVL4U9KAL2`) sign and deploy cleanly to a physical iPhone with all non-restricted frameworks active.
- **Alternative considered**: Unconditionally writing paid entitlements into `StackerStash.entitlements` — rejected because Xcode refuses to create a provisioning profile on a Personal Apple Development Team for those capabilities.

## Risks / Trade-offs

- [Apple Developer Portal provisioning profile may not have all capabilities enabled yet] → Test `xcodebuild -allowProvisioningUpdates` early; if Apple rejects a specific capability on the free/managed profile, escalate cleanly before finalizing.
- [Simulator / Jest lack microphone, NFC, Bluetooth, and Motion hardware] → Every native bridge checks module availability and throws or returns typed unavailable errors handled cleanly in UI.
- [Live barcode output could collide with guided auto-snap] → Barcode detection is strictly non-blocking (shows a dismissible cert pill that passes `prefilledCert` to Scan Review on snap or tap).
- [Expo native module autolinking cache or CocoaPods mismatch] → Run `expo-modules-autolinking search --platform ios --json` and `pod install` explicitly and verify all pods appear in `Podfile.lock`.
- [Existing `releaseHardeningFiles.test.ts` checks security plugins & `Info.plist`] → Keep the three existing plugins intact and preserve `NSPinnedDomains`, `FLAG_SECURE`, `SceneDelegate`, and `dwarf-with-dsym`.
