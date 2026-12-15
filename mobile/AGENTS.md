This is a React Native mobile application (`mobile/`). Prioritize mobile-first patterns, performance, and cross-platform compatibility.

## Build & install (local only)

Do **not** use Expo Application Services (EAS), `eas-cli`, Expo cloud accounts, or OTA update channels. Device builds are local:

- JS refresh onto an existing Debug device `.app`: `make ios-install` (repo root) or `mobile/scripts/stage-and-install-ios.sh`
- Full native rebuild: `make ios-run` or `cd mobile && npx expo run:ios --device`
- Android: `cd mobile && npx expo run:android` (local SDK / emulator or USB device)

The `expo` CLI and `expo-*` packages remain as local React Native tooling and libraries only.

## Commands

```bash
cd mobile
npm install
npm start                 # Metro
npm test
npx tsc --noEmit
npx expo run:ios --device # native rebuild + install
```

Run lint and typecheck before declaring any task done.

## Navigation & Routing

Use **React Navigation** (`@react-navigation/native`, native-stack, bottom-tabs). Screen code lives under `src/screens/` and related modules — not file-based Expo Router.

## Native projects

`ios/` and `android/` are checked in. Prefer editing them when fixing native behavior; keep `app.json` plugins in sync when adding native modules. After adding a library with native code, run a full local rebuild (`npx expo run:ios|android`).
