# Design

## Context

Backend already exposes:

- `GET /billing/status`
- `POST /billing/iap/verify` with product→tier map (`com.stackerstash.plus.monthly`, `unlimited`, `dealer_pro`, `dedicated`)
- Stub webhooks: `POST /billing/iap/apple-notifications`, `POST /billing/iap/google-rtdn`

Mobile already calls `getBillingStatus` and labels Restore, but never calls StoreKit/Play or `verifyIapPurchase`.

## Goals / Non-Goals

**Goals**

- Free users can upgrade via native IAP on device.
- Restore recovers prior store purchases and syncs entitlements.
- Verify path is fail-closed when tier enforcement is enabled.

**Non-Goals**

- Replacing Stripe for web.
- Offering lifetime SKUs or consumables in this change.
- Building a full paywall marketing screen beyond Settings Upgrade.

## Decisions

1. **Library:** Prefer `expo-iap` (StoreKit 2 + Play Billing) over custom native modules to stay on Expo SDK 58.
2. **Product IDs:** Use the existing Django `_IAP_PRODUCT_TO_TIER` keys; do not invent parallel IDs.
3. **Client flow:** `getProducts` → user picks tier → `requestPurchase` → on success `api.verifyIapPurchase` → `refetchBilling` + `refreshProfile`.
4. **Restore:** Platform restore APIs first; for each active entitlement transaction, call verify (idempotent on backend).
5. **Webhooks:** Treat ASN v2 / RTDN as source of truth for renewals/cancellations; client verify covers immediate post-purchase UX.
6. **Dev without store:** When store products are unavailable (simulator without StoreKit config), show a clear non-crash message; never fake a paid tier client-side.

## Risks / Trade-offs

- Apple/Google sandbox setup is operationally heavy; ship behind feature flag or graceful empty-product UI until Connect/Play products exist.
- Legacy `verifyReceipt` path in backend should migrate toward StoreKit 2 JWS verification for production enforcement.
- Dual billing (Stripe web + IAP mobile) can desync tiers — document “last verified source wins” via `AccountSubscription.source`.

## Migration

No schema required beyond existing `iap_transaction_id`. Configure secrets and store products before enabling `BILLING_ENFORCE_TIERS` in production.
