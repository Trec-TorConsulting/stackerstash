# Proposal

## Why

The native app already has camera, vault, portfolio, settings, purchase restore, and account deletion. The rest of the product is still a generic list that invents titles like "Album 2026-12-10". There is no `eas.json`, no Universal Links, no native push, and the marketing site sends people to the GitHub tree to "download" the app.

## What Changes

- Replace list-only More screens with real flows for Albums, Want List, Alerts, and Verification, and with openable detail screens for Deal Finder, Dealer Desk, POS, Tax, Grading, Group Grading, Emergency, and Syndication. Creating a row requires the user to enter the name or the rule, not an ISO date.
- Deliver spot, GSR, portfolio, and want-list alerts to iOS and Android through Expo push, in addition to existing email and web push. Users can enable or disable native push per device.
- Add `mobile/eas.json` development, preview, and production profiles, and document the store submit commands. This change does not upload a binary.
- Serve Apple App Site Association and Android asset links for `https://stackerstash.com` invite and item links, and handle those URLs in the app.
- Marketing native CTAs use App Store and Play Store URLs when configured. Until those URLs exist, the primary CTA is the web app and the help article, and the GitHub tree is only a secondary source link.
- Account deletion and Restore Purchases already exist. This change does not rebuild them. It does require the store build profile to keep those screens.

Assumptions: push delivery uses Expo's push service with the app's EAS project id. APNs and FCM credentials are configured in EAS, not in git. Store listing copy is an operator step recorded in `mobile/README.md`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `native-mobile-client`: Real More flows, EAS profiles, and Universal Links.
- `spot-gsr-alerts`: Native push as a delivery channel.
- `public-marketing-website`: Store download CTAs instead of a source-tree download.

## Impact

- `mobile/src/screens/more/*`, new detail screens, `mobile/eas.json`, `mobile/app.json` associated domains, `frontend/public/.well-known/`.
- Device token model and alert fan-out in `backend/apps/alerts`.
- `frontend/src/data/marketingCatalog.ts` and `MarketingPage.tsx`.
- Help articles for iPhone scan stay accurate; add a short "install the app" note when store URLs exist.
