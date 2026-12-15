# Billing operator checklist (single paid rail)

Use before enabling `BILLING_ENFORCE_TIERS=true` in production (`stackerstash.com`).

## Required environment variables

| Variable | Used for |
|---|---|
| `STRIPE_SECRET_KEY` | Stripe Checkout / Portal / webhooks |
| `STRIPE_WEBHOOK_SECRET` | Stripe signature verification |
| `STRIPE_PRICE_PLUS` / `_UNLIMITED` / `_DEALER_PRO` / `_DEDICATED` | Monthly Price IDs |
| `STRIPE_PRICE_*_ANNUAL` | Annual Price IDs |
| `APPLE_SHARED_SECRET` | StoreKit receipt / ASN enforcement |
| `APPLE_BUNDLE_ID` | App Store bundle id (default `com.stackerstash.mobile`) |
| `GOOGLE_PLAY_SERVICE_ACCOUNT_JSON` | Play purchase verify + RTDN enforcement |
| `GOOGLE_PLAY_PACKAGE_NAME` | Play package (default `com.stackerstash.mobile`) |
| `BILLING_ENFORCE_TIERS` | Quota + fail-closed IAP (`true` in prod) |
| `APP_BASE_URL` | Stripe success/cancel return URLs |

## Webhook endpoints

- Stripe: `POST https://stackerstash.com/api/v1/billing/webhook`
- Apple ASN v2: `POST https://stackerstash.com/api/v1/billing/iap/apple-notifications`
- Google RTDN Pub/Sub push: `POST https://stackerstash.com/api/v1/billing/iap/google-rtdn`

## Single-rail rules

- One Stacker Stash account may have **one** active paid rail: `STRIPE` **or** `APPLE_IAP` **or** `GOOGLE_PLAY`.
- Cross-rail checkout/verify returns HTTP `409` `BILLING_RAIL_CONFLICT`.
- Audit existing accounts for dual signals (`stripe_subscription_id` set **and** `source` in `APPLE_IAP`/`GOOGLE_PLAY`) and resolve manually before enforcement.

## Pre-flight

1. Configure store SKUs matching `com.stackerstash.*.monthly`.
2. Set Apple + Google secrets; confirm verify returns `503` without them when enforce is on.
3. Deliver a sandbox ASN / RTDN and confirm `StoreWebhookEvent` idempotency + tier updates.
4. Confirm PWA hides Stripe Checkout when `can_start_stripe_checkout=false`.
5. Confirm native Upgrade/Restore respect `can_start_native_iap=false`.
