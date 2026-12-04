# Proposal: Native IAP (StoreKit 2 + Play Billing)

## Why

Mobile Settings already shows live tier/quota and a “Restore App Store Purchases” control, but restore only refetches `/billing/status` — there is no StoreKit 2 / Google Play Billing purchase path. That violates App Store Guideline 3.1.1 for digital subscriptions and leaves the existing backend IAP verify + webhook stubs unused from the client.

## What Changes

- Wire real native in-app subscription purchase + restore on iOS (StoreKit 2) and Android (Play Billing), preferably via `expo-iap` (or equivalent) against App Store Connect / Play Console product IDs already mapped in Django (`com.stackerstash.*.monthly`).
- On successful purchase or restore, call `POST /billing/iap/verify` with platform, `product_id`, `transaction_id`, and receipt/JWS (or purchase token), then refresh billing status / profile.
- Replace the current restore stub with StoreKit/Play restore that surfaces store transactions, then verifies with the backend.
- Add an Upgrade action that presents native product sheets (not external Stripe Checkout) for Free → paid tiers on mobile.
- Harden backend Apple/Google verification when `BILLING_ENFORCE_TIERS` is on (real JWS / Play Developer API), and ensure App Store Server Notifications v2 / Play RTDN endpoints update entitlements (beyond `{received: true}` stubs if still incomplete).

## Capabilities

### New Capabilities

_(none)_

### Modified Capabilities

- `tiered-access-and-billing`: Native Upgrade + Restore must initiate real store purchases and sync entitlements.
- `native-mobile-client`: Settings IAP UX and store compliance for subscription upgrades.

## Impact

- **Mobile:** `SettingsScreen`, new IAP service module, `package.json` dependency, possibly Expo config plugins.
- **Backend:** `billing_api.py` IAP verify + Apple/Google notification handlers, secrets (`APPLE_SHARED_SECRET` / StoreKit keys, `GOOGLE_PLAY_SERVICE_ACCOUNT_JSON`).
- **Ops:** App Store Connect + Play Console subscription products must match `_IAP_PRODUCT_TO_TIER`.
- **Out of scope:** Changing Stripe web billing; Dedicated server provisioning beyond existing tier mapping; camera/scan work.
