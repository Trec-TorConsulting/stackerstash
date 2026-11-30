# Design

## Context

Stackers Stash operates with a Django REST API backend (`backend/`) and a React 19 + Tailwind web frontend (`frontend/`). The web app provides a PWA experience with `GuidedCameraModal`, but browser APIs on mobile devices (specifically WebKit on iOS) restrict hardware flashlight/torch access, hardware macro lens switching, and low-latency camera frame evaluation. 

To achieve a seamless, CoinSnap-like scanning experience, a native mobile application is created under `/mobile` using Expo / React Native. The backend remains strictly API-first with no mobile-specific server modifications required.

See `proposal.md` for background motivation and `specs/native-mobile-client/spec.md` for behavioral requirements.

## Goals / Non-Goals

**Goals:**
- Provide a responsive native iOS (and Android) mobile application in `/mobile` utilizing Expo with native directory prebuild (`ios/` and `android/`).
- Build an on-device camera scanner running at 60 FPS with real-time geometric contour/bounding-box tracking for coins (circles), slabs/bars (rectangles), and banknotes/goldbacks (elongated rectangles).
- Provide native macro focus switching, torch controls, auto-shutter capture on focus lock, and physical haptic feedback.
- Provide full-scope native UI matching the web frontend: Authentication, Workspace switcher, Collection list with search/filtering, Item detail inspection, Portfolio valuation summaries, and Spot price tickers.
- Communicate with the Django backend purely via standard REST endpoints (`/auth/...`, `/api/...`) with Bearer token authentication and `X-Workspace-Id` headers.
- Enable zero-cost local development and device testing on iOS using Xcode and free Personal Apple ID code signing.

**Non-Goals:**
- Modifying backend database models or creating mobile-exclusive server endpoints (the backend remains 100% API-first and platform-agnostic).
- Deprecating or replacing the web frontend (the web application remains fully supported and active).
- Developing a custom proprietary on-device machine learning model from scratch; on-device detection uses native computer vision contour/shape heuristics and Apple Vision / ML Kit, while deep catalog classification and valuation stay on the server.

## Decisions

### 1. Expo with Prebuild (Continuous Native Generation)
- **Choice**: Expo SDK with Prebuild (`ios/` and `android/` native targets).
- **Rationale**: Expo provides an outstanding developer experience with TypeScript, Expo Router / React Navigation, and cross-platform components, while Prebuild generates the standard native Xcode `.xcworkspace` and Android Studio project. This allows low-level native modules (like camera frame processors and haptics) while retaining rapid TypeScript iteration.
- **Alternatives Considered**: 
  - *Pure React Native CLI*: More manual setup and boilerplate without Expo's ecosystem.
  - *Capacitor*: WebView wrapper unable to deliver 60 FPS native frame processing or macro camera control.

### 2. Camera Pipeline: Native Camera with Top-Down Shape Detection
- **Choice**: `react-native-vision-camera` (v4) with frame processors or a dedicated native camera view bridge.
- **Rationale**: VisionCamera gives direct access to camera hardware (selecting ultra-wide/macro lenses on iOS Pro models, locking focus, setting torch, and receiving native frame buffers). Top-down contour detection detects circular coins or rectangular slabs/banknotes and tracks stability before auto-firing the shutter.
- **Alternatives Considered**: 
  - *Standard `expo-camera`*: Lacks frame processor support for real-time 60 FPS contour tracking and native ML bridges.

### 3. State Management, Query Caching, and API Client
- **Choice**: `@tanstack/react-query` + Axios / `fetch` + `expo-secure-store`.
- **Rationale**: Matches the frontend's TanStack Query architecture. Enables instant cache invalidation, background refreshes, optimistic updates, and shared TypeScript models between `frontend/` and `mobile/`. Auth tokens and active workspace IDs are persisted in hardware-backed `expo-secure-store` (Keychain on iOS).

### 4. Navigation Architecture
- **Choice**: Native Bottom Tabs + Stack Navigation (via React Navigation / Expo Router).
  - Tab 1: **Vault** (Collection browsing, filters, search, item detail)
  - Tab 2: **Scan** (CoinSnap-style camera scanner with obverse/reverse flow)
  - Tab 3: **Portfolio** (Net worth, charts, spot prices for gold/silver/platinum)
  - Tab 4: **Settings** (Account, workspaces, preferences)

## Risks / Trade-offs

- **[Risk] Native Camera Plugin Native Compilation Complexity** → *Mitigation*: Use Expo Config Plugins to handle permissions, camera entitlements, and pod dependencies automatically during prebuild. Test early on local iOS device via Xcode.
- **[Risk] Free Apple ID 7-day Provisioning Limit** → *Mitigation*: Running the app on your personal iPhone with a free Apple ID requires rebuilding via Xcode once every 7 days when the profile expires. This costs \$0 and is seamless during active local development.
- **[Risk] Code Duplication between Web and Mobile** → *Mitigation*: Keep API types and domain schemas aligned; organize `mobile/` with modular service layers mirroring `frontend/src/lib/api.ts`.
