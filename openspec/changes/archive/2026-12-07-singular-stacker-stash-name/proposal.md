# Proposal

## Why

The product name is **Stacker Stash**, but the native Welcome Back screen, iOS and Android home-screen labels, and several generated documents still said **Stackers Stash**. Collectors see two names for one app.

## What Changes

- Use the singular display name `Stacker Stash` (`STACKER STASH` on the native login badge) on native auth, home-screen labels, permission prompts, invite share text, the PWA insurance report, and generated PDF/vendor titles.
- Keep technical identifiers unchanged: `stackerstash.com`, `com.stackerstash.mobile`, `stackerstash://`, storage keys, and the existing Xcode target name `StackersStash`.
- Align README, user guide, and OpenSpec project context with the singular name. Leave phrases that mean precious-metals collectors (for example "Precious-Metals Stackers") unchanged.

## Capabilities

### New Capabilities

- (none)

### Modified Capabilities

- `native-mobile-client`: Native login, home-screen name, permission copy, and invite share text use the singular product name on iOS and Android.
- `platform-readiness-and-ux-polish`: PWA insurance reports and other user-visible generated titles use `Stacker Stash`.
- `user-documentation`: README, user guide, and mobile README use unified `Stacker Stash` branding.

## Impact

- **Mobile:** `LoginScreen`, `RegisterScreen`, `CaptureScreen`, `SettingsScreen`, invite share copy, `app.json` display name and permission strings. Local generated `Info.plist` `CFBundleDisplayName` and Android `app_name` follow the same display name. Bundle id, URL scheme, and Xcode target stay as they are.
- **PWA / backend:** Collection insurance report heading; tax, label, and dealer PDF titles; syndication vendor; vision provider `X-Title`.
- **Docs / OpenSpec:** `README.md`, `docs/USER_GUIDE.md`, `mobile/README.md`, `openspec/config.yaml` app name.
