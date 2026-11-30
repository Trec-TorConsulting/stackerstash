# Tasks

## 1. Project Initialization and Native Scaffolding

- [x] 1.1 Initialize Expo TypeScript project in `/mobile` with native prebuild configuration and verify `package.json`, `app.json`, and `tsconfig.json` are established
- [x] 1.2 Configure native permissions and entitlements for Camera, Microphone, and Photo Library in `app.json` and generate `ios/` and `android/` native folders via `npx expo prebuild`
- [x] 1.3 Verify that the iOS project compiles cleanly in Xcode or via `npx expo run:ios` targeting iOS Simulator / connected device

## 2. API Client and Secure Storage Layer

- [x] 2.1 Implement API client service in `mobile/src/services/api.ts` mirroring backend endpoints (`/auth/login`, `/auth/me`, `/api/items/`, `/api/valuation/`, `/api/catalog/`) and verify unit tests mock and validate requests
- [x] 2.2 Implement secure token and workspace storage using `expo-secure-store` and verify token persistence and automatic authorization header injection
- [x] 2.3 Configure TanStack Query client with caching and background revalidation and verify test queries succeed

## 3. Navigation and Authentication Shell

- [x] 3.1 Implement root navigation shell with React Navigation / Expo Router including Auth Stack (Login / Register) and Main Tab Navigator (Vault, Scan, Portfolio, Settings)
- [x] 3.2 Implement Login and Registration screens and verify successful authentication redirects to the main app shell and stores credentials
- [x] 3.3 Implement Workspace Switcher modal in Settings and verify selecting a workspace updates the active workspace header and invalidates collection queries

## 4. Native Camera Viewfinder and Real-Time Detection

- [x] 4.1 Integrate native camera engine (`react-native-vision-camera`) with full-screen viewfinder, hardware macro lens switching on supported devices, and torch control
- [x] 4.2 Implement real-time top-down shape contour detection with animated overlays for circular coins, rectangular slabs/bars, and elongated banknotes/goldbacks
- [x] 4.3 Implement auto-snap stability detector that fires the native high-resolution shutter and triggers a haptic pulse when framing is locked for 300ms
- [x] 4.4 Implement guided obverse-to-reverse two-sided capture staging flow with auto-crop preview and manual retake/override controls

## 5. Intake Upload and Valuation Integration

- [x] 5.1 Implement intake staging screen allowing user to review obverse/reverse captures, set category, and trigger AI recognition and vault creation
- [x] 5.2 Implement multipart image upload pipeline to the backend ingestion endpoint and verify successful intake response handling and error alerts

## 6. Vault, Portfolio, and Spot Prices

- [x] 6.1 Implement Vault screen with search bar, category filtering (Coins, Bullion, Currency, Cards), and infinite-scroll item cards
- [x] 6.2 Implement Item Detail screen displaying item specifications, obverse/reverse photo gallery, grade estimates, and valuation history
- [x] 6.3 Implement Portfolio dashboard displaying total collection value, asset allocation breakdown, and live precious metal spot prices
- [x] 6.4 Implement Settings screen with account info, workspace management, and logout flow

## 7. End-to-End Verification and Device Testing

- [x] 7.1 Verify end-to-end user journey on physical iPhone: login, camera scan of a coin and note with auto-snap, vault upload, and portfolio view
- [x] 7.2 Document iOS deployment and free Apple ID local device signing procedure in `mobile/README.md`

## Workflow follow-up

- Archive the change after implementation and verification are complete.
- Verify the archived specs match the repository baseline.
