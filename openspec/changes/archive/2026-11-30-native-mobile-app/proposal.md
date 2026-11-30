# Proposal

## Why

The current web Progressive Web App (PWA) relies on browser WebKit/Chromium camera APIs (`navigator.mediaDevices.getUserMedia`), which cannot access hardware macro lens switching, torch controls on iOS, or low-latency camera frame streams. This limits the collectible intake experience compared to dedicated native tools like CoinSnap. Introducing a full native iOS and Android application built with React Native / Expo delivers 60 FPS real-time on-device bounding-box tracking, top-down item detection, native macro focus, and tactile haptic feedback, while consuming the existing REST and intake APIs as a unified API-first client.

## What Changes

- Create a new `mobile/` directory at the repository root containing a complete React Native / Expo application targeting iOS and Android.
- Implement an on-device camera scanning engine using native frame processors (`react-native-vision-camera` or native camera vision bridge) supporting coins/rounds (circles), slabs and bars (rectangles), banknotes and goldbacks (elongated rectangles), and trading cards.
- Support bird's-eye / top-down perspective scanning with real-time bounding box snapping, edge detection, glare detection, auto-shutter capture, and haptic vibration feedback.
- Implement the full application scope on mobile matching the web application:
  - Secure authentication (session persistence via secure device storage, workspace switching).
  - Collectible intake & auto-cropping flow with obverse and reverse capture.
  - Full collection vault browsing, searching, filtering, and item detail views.
  - Portfolio valuation summaries, asset breakdown charts, and real-time spot price tickers.
  - Multi-workspace and vault management, invitations, and member settings.
- Maintain a strict API-first backend architecture: the native app interacts directly with the existing Django REST endpoints (`/api/...`, `/auth/...`) with no custom server-side dependencies.

## Capabilities

### New Capabilities
- `native-mobile-client`: Complete native iOS and Android client application providing native hardware camera intake, local secure authentication, collection portfolio management, and offline-tolerant REST synchronization with the backend API.

### Modified Capabilities
<!-- No requirement changes to existing web or backend capabilities; backend remains API-first and existing specs remain intact. -->

## Impact

- **Codebase**: Adds `/mobile` root directory containing Expo configuration (`app.json`, `package.json`, `tsconfig.json`), shared API types/client, navigation, and screen components.
- **Backend API**: Zero breaking changes. Uses existing authenticated endpoints (`/auth/login`, `/auth/me`, `/api/items/`, `/api/valuation/`, `/api/catalog/`).
- **Dependencies**: Uses Expo SDK, React Native, VisionCamera / CameraX / AVFoundation, and native secure storage.
