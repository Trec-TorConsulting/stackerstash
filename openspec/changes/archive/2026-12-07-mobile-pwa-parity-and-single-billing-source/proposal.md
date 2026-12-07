# Proposal

## Why

Native mobile still lacks most of the PWA’s product surfaces, so clients are not 1:1 outside the intentional camera gap. Billing also is not production-safe: IAP verify can overwrite an active Stripe subscription (and the reverse path is incomplete), Apple/Google verification falls open when secrets are missing, and store server notifications are stubs that do not update entitlements. Users must have exactly one paid billing rail per account.

## What Changes

- Bring native mobile to **feature parity with the PWA** for albums, want-list, alerts, deal finder, dealer desk, POS, tax center, grading / group-grading hubs, emergency access, verification lab, and listing syndication (plus matching API client coverage).
- Keep **camera** and **checkout rail** as the only intentional PWA↔native diffs (PWA guided soft-assist vs native hardware capture; Stripe Checkout/Portal on web vs StoreKit/Play on native).
- Enforce **single active paid billing source** per account: Stripe **XOR** Apple IAP **XOR** Google Play (admin override remains above both). Starting or verifying a second paid rail returns a clear conflict and does not create dual entitlements.
- Harden billing to **enterprise / production** quality: fail-closed receipt verification when `BILLING_ENFORCE_TIERS` is on, real App Store Server Notifications v2 and Google Play RTDN handling that renew/cancel/revoke tiers, idempotent verify, audit events, and client UX that shows the locked rail and how to change/cancel.
- **BREAKING** (API behavior): `POST /billing/checkout` rejects when an active IAP entitlement exists; `POST /billing/iap/verify` rejects when an active Stripe subscription exists (instead of silently overwriting).

## Capabilities

### New Capabilities

- (none)

### Modified Capabilities

- `tiered-access-and-billing`: Single paid billing source exclusivity; production-grade IAP verification and store lifecycle webhooks; conflict responses and manage/cancel guidance by rail.
- `native-mobile-client`: Full PWA feature parity screens/navigation/API usage except camera; billing Settings UX respects single-source lock and native IAP-only purchase path.

## Impact

- **Backend:** `apps/accounts/billing_api.py`, `AccountSubscription` constraints/helpers, Stripe checkout/portal gates, IAP verify, Apple ASN v2 + Google RTDN handlers, tests under `backend/tests/`.
- **Mobile:** new screens + navigation for parity domains; extend `mobile/src/services/api.ts`; billing/IAP Settings flows; parity tests.
- **Frontend PWA:** billing UI must surface active IAP rail (read-only manage messaging) when `source` is Apple/Google so web cannot start a second Stripe checkout.
- **Ops:** App Store Connect / Play Console products, Apple shared secret or ASN keys, Google Play service account, webhook URLs on production `stackerstash.com`.
