# Stacker Stash Mobile (React Native / Expo)

Native iOS and Android client for **Stacker Stash**, built with Expo SDK 58 and React Native.

## Local Development

```bash
cd mobile
npm install
npx expo start
```

Run tests:

```bash
npm test
npx tsc --noEmit
```

## EAS Build Profiles (`mobile/eas.json`)

- **`development`**: Internal dev client (`developmentClient: true`) for local device/simulator iteration.
- **`preview`**: Internal distribution build (`channel: preview`) for TestFlight / internal QA.
- **`production`**: Store-ready iOS `.ipa` and Android App Bundle (`.aab`) using EAS remote signing credentials (never the debug keystore).

### Build Commands

```bash
# Development build
npx eas build --profile development --platform all

# Internal preview build
npx eas build --profile preview --platform all

# Store production build
npx eas build --profile production --platform ios
npx eas build --profile production --platform android
```

### Store Submission Commands

```bash
npx eas submit --platform ios --profile production
npx eas submit --platform android --profile production
```

> **Operator note:** Signing certificates, APNs/FCM push credentials, App Store Connect / Play Console accounts, store listing copy, and screenshots are configured directly in EAS and the Apple/Google consoles by the operator. Never commit store credentials, keys, or secrets to this repository.

## Universal Links & App Links

Production universal/app links (`https://stackerstash.com/invite/*` and `/items/*`) are generated at container startup from the `APPLE_TEAM_ID` and `ANDROID_CERT_SHA256` environment variables. When unset, the `/.well-known/` files return HTTP 404 rather than publishing placeholder IDs.
