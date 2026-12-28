# Spec Delta

## MODIFIED Requirements

### Requirement: Complete Web/PWA Feature Parity on Native Mobile
The system SHALL ship production-compliant iOS and Android binaries by signing Android Release builds with an external upload keystore (failing if `RELEASE_STORE_FILE`/credentials are absent rather than using `debug.keystore`), removing pre-built `main.jsbundle` from `Resources` and `AppDelegate.swift` debug overrides, populating `PrivacyInfo.xcprivacy` `NSPrivacyCollectedDataTypes`, setting `ITSAppUsesNonExemptEncryption: false` and `dwarf-with-dsym`, enabling `FLAG_SECURE` (Android) and a `SceneDelegate` blur curtain (iOS), encrypting local photo/CSV caches with `android:allowBackup="false"`, configuring `network_security_config.xml` and `NSPinnedDomains` (removing `NSAllowsLocalNetworking` in Release), and stripping unused permissions (`SYSTEM_ALERT_WINDOW`, `RECORD_AUDIO`, `READ_EXTERNAL_STORAGE`, `WRITE_EXTERNAL_STORAGE`) while intentionally retaining `NSMicrophoneUsageDescription` on iOS solely for Verification Lab acoustic coin ping capture. Beyond release hardening, the native client SHALL also match PWA authenticated feature surfaces listed under native PWA feature-surface parity, excluding only camera behavior and checkout rail.

#### Scenario: Release builds enforce store signing, privacy manifest, and screen-capture protection
- **WHEN** an Android or iOS Release build is archived and launched on a device
- **THEN** Android fails if release keystore secrets are missing, iOS loads JS from the Release bundle with populated `PrivacyInfo.xcprivacy` and dSYMs, `FLAG_SECURE` / iOS blur curtain hide sensitive vault balances on backgrounding, and no unused overlay or legacy storage permissions are requested while `NSMicrophoneUsageDescription` explains acoustic coin ping verification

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

## ADDED Requirements

### Requirement: Live Acoustic Coin Ping Verification via AVAudioEngine and vDSP
The iOS client SHALL provide live acoustic coin ping capture in the Verification Lab using measurement-mode microphone input and hardware-accelerated FFT peak extraction, comparing measured flexural resonance frequencies against the item's canonical `(f1_hz, f2_hz, f3_hz)` profile and recording verification results with method `ACOUSTIC_PING`. On unsupported platforms or simulators, capture SHALL fail gracefully with a clear message without crashing.

#### Scenario: Collector runs live acoustic coin ping test
- **WHEN** a collector taps "Listen for Coin Ping" in Verification Lab on an iPhone with microphone access granted and strikes the coin
- **THEN** the app captures raw PCM audio in measurement mode, extracts dominant resonance peaks via accelerated FFT, displays the measured Hz values and match verdict against the target profile, and can submit or queue an `ACOUSTIC_PING` verification log

#### Scenario: Acoustic ping unavailable or permission denied
- **WHEN** microphone permission is denied or native audio capture is unavailable
- **THEN** Verification Lab surfaces a clear non-blocking status message while manual weight, dimension, and specific-gravity checks remain fully usable

### Requirement: On-Device Apple Vision Assist and Live Slab Barcode Scanning
The iOS client SHALL detect slab barcodes and QR codes in the live camera viewfinder without requiring photo upload, prefill parsed grading service, certificate number, and grade into Scan Review, and provide on-device OCR, still barcode decode, rectangle detection, and iOS 17+ foreground subject lifting (background removal) from staged photos.

#### Scenario: Live viewfinder detects graded slab barcode
- **WHEN** the user frames a PCGS, NGC, PMG, PSA, BGS, CGC, or URL QR slab barcode in Capture
- **THEN** the app parses the barcode on-device, triggers a light haptic pulse, displays a non-blocking certificate pill, and passes the parsed cert metadata to Scan Review

#### Scenario: Collector runs on-device OCR or background removal in Scan Review
- **WHEN** the user triggers On-Device OCR or Remove Background on a staged capture in Scan Review
- **THEN** native Apple Vision extracts recognized text (including serial/cert candidates) or produces a foreground-masked cutout image locally and updates the staged preview without blocking manual save

### Requirement: Core NFC Slab Authentication and Container Tag Read/Write
The iOS client SHALL support NDEF NFC tag reading for graded slab authentication URLs and Stacker Stash container/emergency URLs, and NDEF URL writing for container/emergency tags, degrading gracefully when NFC hardware is unavailable.

#### Scenario: Collector scans an NFC slab or emergency tag
- **WHEN** the user initiates NFC scanning from Capture or Emergency Access and taps a compatible NDEF tag
- **THEN** the app parses slab certificate URLs or Stacker Stash emergency/container links and displays or routes the decoded record

#### Scenario: Writing an emergency container URL to an NFC tag
- **WHEN** an editor selects Write NFC Tag for an emergency tag in Emergency Access on a supported iPhone
- **THEN** the app writes the tag's NDEF URI record and reports success or a clear error if the tag is read-only or cancelled

### Requirement: Native Sign in with Apple, Biometric Vault Lock, and Hardware AES-GCM Cache Encryption
The iOS client SHALL wire Sign in with Apple to the native authentication flow and backend `/auth/oauth/apple` endpoint, provide an opt-in Face ID / Touch ID vault lock protecting app resume in `SettingsScreen` and an unlock overlay, and encrypt persisted query caches with native AES-GCM (`aesgcm:v1:...`) using a CSPRNG 256-bit key stored in Keychain while remaining backward-compatible with legacy cached payloads.

#### Scenario: User signs in with Apple on iOS
- **WHEN** a signed-out user taps Sign in with Apple on `LoginScreen` and completes Apple authorization
- **THEN** the client submits the Apple identity token to `/auth/oauth/apple`, stores only the Stacker Stash session in Keychain, and enters the authenticated vault; cancellation produces no error alert

#### Scenario: Biometric vault lock guards app resume
- **WHEN** a user enables Face ID / Touch ID Vault Lock in Settings and the app returns from background to active state
- **THEN** a full-screen lock overlay covers vault contents until biometric authentication succeeds or the user signs out

#### Scenario: Persisted query cache uses hardware AES-GCM encryption
- **WHEN** the client writes the offline query cache on iOS
- **THEN** the payload is encrypted with AES-GCM under a CSPRNG-generated 256-bit Keychain key, prefixed with `aesgcm:v1:`, and legacy XOR-encoded cache payloads remain readable

### Requirement: iOS WidgetKit Spot/Vault Snapshot, CoreSpotlight Indexing, and App Intents
The iOS client SHALL publish a compact spot-price and portfolio valuation snapshot (with privacy masking support) to an App Group container for WidgetKit and App Intents, index loaded vault items in CoreSpotlight with deep-link routing (`stackerstash://item/:itemId`), clear both Spotlight and widget snapshots on logout/workspace switch/401, and provide iOS App Intents for launching scan capture and querying vault summary via Siri, Shortcuts, or Action Button.

#### Scenario: Portfolio refresh updates WidgetKit snapshot
- **WHEN** `PortfolioScreen` fetches a `PortfolioSummary`
- **THEN** spot prices, computed gold/silver ratio, total market value, melt value, item count, and currency are written to the shared snapshot and widget timelines reload

#### Scenario: Spotlight search opens matching vault item
- **WHEN** vault items load in `VaultHomeScreen` and the user selects an indexed item from iOS Spotlight
- **THEN** the app opens directly to that item's detail route via `stackerstash://item/:itemId`

#### Scenario: Logout clears indexed private data
- **WHEN** the user logs out, switches workspaces, or receives HTTP 401
- **THEN** the client clears the CoreSpotlight index and wipes the shared widget snapshot

### Requirement: Core Motion Camera Level Assist and Magnetometer Pre-Screen
The mobile client SHALL provide a subtle top-down bubble level indicator in `CaptureScreen` using device motion sensors to encourage flat coin photography, and an advisory magnetometer ferromagnetic delta pre-screen in `VerificationLabCard` clearly labeled as a screening aid alongside a real neodymium magnet.

#### Scenario: Capture viewfinder shows tilt leveling feedback
- **WHEN** the user tilts the phone more than 6 degrees off flat while capturing
- **THEN** the level indicator shows the tilt angle and directional cue; within 6 degrees it indicates Level

#### Scenario: Verification Lab runs magnetometer pre-screen
- **WHEN** the user taps Mag Pre-Screen in Verification Lab
- **THEN** the client captures ambient baseline magnetic field (µT), tracks peak delta, classifies `NON_MAGNETIC`, `WEAKLY_MAGNETIC`, or `STRONGLY_MAGNETIC`, and updates the magnetic response selector with an advisory disclaimer

### Requirement: Core Bluetooth Scale Readout and Thermal Label Printing
The mobile client SHALL support scanning Bluetooth Low Energy (BLE) pocket gram scales to populate item weight in `VerificationLabCard` and printing 2x1 inch TSPL barcode/label payloads to BLE portable thermal label printers from `ItemDetailScreen` and `PosScreen`.

#### Scenario: Collector reads gram weight from BLE pocket scale
- **WHEN** the user taps BLE Scale in Verification Lab and a compatible scale peripheral broadcasts or notifies weight bytes
- **THEN** the parsed gram measurement populates the weight input and re-evaluates physical tolerances immediately

#### Scenario: Dealer prints TSPL thermal label over BLE
- **WHEN** an editor or dealer triggers Print BLE Label on an item or POS transaction
- **THEN** the client builds a valid TSPL label command buffer containing item title, metal/weight/grade metadata, and barcode/cert value, writes it in MTU-sized chunks, and reports delivery or falls back gracefully with a clear error

### Requirement: Native iOS Review Prompts, Quick-Action Menus, Form Sheets, and Entitlement Hygiene
The iOS client SHALL request native App Store review prompts only after sufficient successful scan saves with a 90-day cooldown, offer native iOS `ActionSheetIOS` quick actions on long-press of vault items, present `Containers` and `ImportCsv` modals using iOS `formSheet` presentation, remove unused `expo-camera`, and keep `Info.plist` usage descriptions and `StackerStash.entitlements` synchronized via an Expo config plugin.

#### Scenario: Long-press on vault item opens native quick-action menu
- **WHEN** a user long-presses an item card in `VaultHomeScreen` on iOS
- **THEN** a native `ActionSheetIOS` menu offers quick actions (View Details, Verify Authenticity, Print Label, Share Summary) with haptic selection feedback

#### Scenario: Store review prompt respects threshold and cooldown
- **WHEN** the user completes their 3rd successful scan save and has not been prompted within 90 days
- **THEN** the client requests a native App Store review prompt once and records the prompt timestamp

#### Scenario: Unused camera dependency removed and entitlements synchronized
- **WHEN** inspecting `mobile/package.json`, `mobile/app.json`, and `mobile/plugins/withStackersIosCapabilities.js`
- **THEN** `expo-camera` is absent, `Info.plist` usage descriptions are always synchronized, and the four paid-team-only entitlements (associated domains, Sign in with Apple, NFC NDEF, and App Group) are emitted when `STACKERS_PAID_APPLE_ENTITLEMENTS=1` so Personal Apple Development Team local builds remain signable
