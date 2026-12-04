# Design

## Context

- One `AccountSubscription` per user already tracks `source` (`DEFAULT` | `STRIPE` | `APPLE_IAP` | `GOOGLE_PLAY` | `ADMIN_OVERRIDE`), Stripe IDs, and `iap_transaction_id`.
- Observed gap: `POST /billing/iap/verify` overwrites tier/source even when Stripe is active; `POST /billing/checkout` only blocks a second Stripe sub, not an active IAP rail. Apple/Google verify falls open when secrets are missing and `BILLING_ENFORCE_TIERS` is false; ASN v2 / RTDN endpoints acknowledge payloads without mutating entitlements.
- Mobile already has core vault/scan/portfolio/settings + `expo-iap`; PWA already has the full Dec 3 surface area and Stripe Checkout/Portal. Native lacks albums, wantlist, alerts, deals, dealer, POS, tax, grading hubs, emergency, verification, syndication API clients/screens.
- Intentional diffs remain: camera architecture (PWA soft-assist vs native Capture) and checkout rail (Stripe vs store IAP).

## Goals / Non-Goals

**Goals:**

- Exactly one consumer paid billing rail per account (Stripe XOR Apple XOR Google), enforced on the API.
- Production-grade verify + store lifecycle webhooks when tier enforcement is on.
- PWA and native billing UIs that refuse the wrong rail and explain the lock.
- Native navigation + API coverage matching PWA authenticated surfaces (except camera).

**Non-Goals:**

- Replacing Stripe on the PWA with IAP, or replacing native IAP with in-app Stripe Checkout as the primary purchase path.
- Changing plan tier prices/SKU catalog beyond mapping already defined.
- Implementing native Vision Camera soft-assist in this change.
- Building a new shared React Native Web codebase; parity is API + feature surface, not identical UI chrome.
- Automatic cross-rail migration that cancels Apple/Google from the server (stores own cancel UX); we block dual activation and guide users.

## Decisions

1. **Exclusivity helper on the server**  
   Centralize `assert_paid_rail_allowed(sub, target_rail)` under row lock (`select_for_update`). Treat paid-active as `status ∈ {ACTIVE, TRIALING}` and `source ∈ {STRIPE, APPLE_IAP, GOOGLE_PLAY}` (plus active `stripe_subscription_id` for Stripe even if source drift). Return HTTP `409` with stable code e.g. `BILLING_RAIL_CONFLICT` and payload `{ locked_source, allowed_actions }`.

2. **No silent cancel of the other processor**  
   Do not auto-cancel Stripe when verifying IAP (or vice versa). Dual activation is a support/refund hazard; fail closed and tell the user to cancel the locked rail first. Same-rail renew/restore/idempotent verify stays allowed.

3. **Fail-closed verification under enforcement**  
   When `BILLING_ENFORCE_TIERS=true`, require configured Apple (ASN/JWS or shared-secret path) and Google Play service-account verification. Missing config → `503`; invalid proof → `402`. Dev/self-host with enforcement off may keep looser verify for local sandbox.

4. **Webhooks become authoritative for renew/revoke**  
   Implement ASN v2 and RTDN handlers to update the same `AccountSubscription` fields as verify, with signature checks and idempotency ledgers analogous to `StripeWebhookEvent`. Client verify remains for immediate post-purchase UX only.

5. **`GET /billing/status` contract extension**  
   Add explicit fields such as `purchase_rail`, `can_start_stripe_checkout`, `can_start_native_iap`, `manage_hint` so PWA and mobile do not hard-code conflict rules. Keep existing tier/quota fields.

6. **Native parity delivery shape**  
   Extend `mobile/src/services/api.ts` with domain modules mirroring frontend `*Api.ts` contracts; add stack/tab screens under `mobile/src/screens/` and wire `RootNavigator` (More/Features hub if tab budget is tight). Reuse existing auth headers, workspace scope, and VIEWER gating helpers. Dealer/POS/tax/grading screens may be navigation-complete MVP UIs that call full CRUD APIs rather than pixel-perfect PWA clones.

7. **PWA billing UI change**  
   `BillingPlansSection` must read `source` / `can_start_stripe_checkout` and disable Checkout when IAP-locked, showing store manage copy. No second Stripe subscription for the same Stackers account.

## Risks / Trade-offs

- **Orphan store charges:** User pays Apple while Stripe still active → verify 409; they must cancel one rail in its store/portal. Mitigate with clear copy + support runbook; optional admin tools later.
- **ASN/RTDN crypto complexity:** Prefer well-supported verification libraries; ship behind secrets checklist before enabling enforcement in prod.
- **Parity scope size:** Many screens; phase tasks by domain but keep one change so exclusivity + parity ship as one product decision.
- **Tab overload on mobile:** A “More” hub avoids stuffing 12 tabs; still counts as surface parity if routes exist.

## Migration Plan

1. Deploy API exclusivity + status fields first (safe 409s).
2. Update PWA + mobile billing UX to honor status flags.
3. Turn on real Apple/Google verify + webhooks in prod with secrets; set `BILLING_ENFORCE_TIERS=true` only after checklist.
4. Audit existing accounts for dual-rail anomalies (Stripe IDs + IAP source) and resolve manually before enforcement.
5. Ship native feature screens incrementally behind the same API; no schema fork per domain beyond billing status fields if needed.

## Open Questions

- Whether annual IAP SKUs are required in v1 (monthly SKUs already exist); defer annual store products unless Connect/Play already has them.
- Exact placement of native “More” hub vs additional tabs — implementer’s call as long as all surfaces are reachable.
