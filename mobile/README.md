# Stacker Stash Mobile (React Native)

Native iOS and Android client for **Stacker Stash**. Builds and installs happen **locally** with Xcode / Android Studio — no cloud build account.

## Local Development

```bash
cd mobile
npm install
npm start
```

Run tests:

```bash
npm test
npx tsc --noEmit
```

## iOS — install on a connected device

**JS-only updates** (reuse an existing Xcode Debug `.app` in DerivedData):

```bash
# from repo root
make ios-install
# or
make ios-install IOS_UDID=<your-udid>
```

**Full native rebuild** (first time, or after native dependency changes):

```bash
make ios-run
# or
cd mobile && npx expo run:ios --device
```

Helpers:

- `mobile/scripts/stage-and-install-ios.sh` — export Hermes bundle, stage DerivedData `.app`, resign, `devicectl` install
- `mobile/scripts/install-staged-ios.sh` — install an already-staged `/tmp/StackersStash.app`

Signing uses your local Apple Development identity and the embedded team provisioning profile from the Xcode build. Store listing copy and screenshots stay in App Store Connect / Play Console; never commit store credentials to this repo.

## Universal Links & App Links

Production universal/app links (`https://stackerstash.com/invite/*` and `/items/*`) are generated at container startup from the `APPLE_TEAM_ID` and `ANDROID_CERT_SHA256` environment variables. When unset, the `/.well-known/` files return HTTP 404 rather than publishing placeholder IDs.
