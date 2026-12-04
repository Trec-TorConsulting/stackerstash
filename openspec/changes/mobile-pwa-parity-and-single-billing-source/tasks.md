# Tasks

## 1. Backend single-rail exclusivity

- [x] 1.1 Add a locked `assert_paid_rail_allowed` helper (row lock) and wire it into `POST /billing/checkout` and `POST /billing/iap/verify`; return HTTP `409` `BILLING_RAIL_CONFLICT` with `locked_source` — verify with API tests for Stripe↔Apple, Stripe↔Google, and Apple↔Google conflicts
- [x] 1.2 Extend `GET /billing/status` with `purchase_rail`, `can_start_stripe_checkout`, `can_start_native_iap`, and `manage_hint`; verify response schema tests for FREE, STRIPE, APPLE_IAP, GOOGLE_PLAY, and ADMIN_OVERRIDE
- [x] 1.3 Keep same-rail renew/restore/idempotent IAP verify allowed; verify re-verify of the same `transaction_id` returns 200 without dual-source mutation

## 2. Production IAP verification and store webhooks

- [x] 2.1 Fail-closed Apple + Google verify when `BILLING_ENFORCE_TIERS=true` (missing secrets → 503, invalid proof → 402); verify unit/API tests cover enforce-on and enforce-off paths
- [x] 2.2 Implement App Store Server Notifications v2 handler that renews/revokes `AccountSubscription` with signature verification + idempotency; verify renewal and revoke fixtures update tier/source
- [x] 2.3 Implement Google Play RTDN handler that renews/revokes entitlements with Pub/Sub auth + idempotency; verify cancel/revoke fixtures return user to FREE/DEFAULT
- [x] 2.4 Add audit events for rail conflicts and store lifecycle transitions; verify audit assertions in the new billing tests

## 3. PWA + mobile billing UX for single rail

- [x] 3.1 Update PWA `BillingPlansSection` to honor `can_start_stripe_checkout` / locked IAP source (disable Checkout, show store manage copy); verify frontend billing tests
- [x] 3.2 Update mobile Settings IAP Upgrade/Restore to honor `can_start_native_iap` and surface Stripe-locked manage guidance on `409`; verify Jest coverage for locked vs eligible paths
- [x] 3.3 Document operator checklist (Apple/Google secrets, webhook URLs, dual-rail account audit) in `docs/` or billing README section and verify the checklist lists every required env var referenced in code

## 4. Native API client parity scaffolding

- [x] 4.1 Extend `mobile/src/services/api.ts` (or domain modules) with typed clients for registry/albums, wantlist, alerts, liquidity/deals, dealer, POS, tax, grading, group-grading, emergency, verification, and syndication matching existing backend routes — verify `apiEndpoints` (or equivalent) tests cover the new methods
- [x] 4.2 Add a reachable More/Features navigation hub in `RootNavigator` for the new surfaces without breaking Vault/Scan/Portfolio/Settings — verify navigator tests

## 5. Native collector surfaces (albums, wantlist, alerts, deals)

- [x] 5.1 Implement Albums/Registry screen(s) with list/create/edit against `/registry` APIs and RBAC gating — verify screen tests for OWNER/EDITOR success and VIEWER read-only
- [x] 5.2 Implement Want List screen against `/wantlist` APIs with the same RBAC rules — verify create/delete tests
- [x] 5.3 Implement Alerts screen against `/alerts` APIs (list/create/toggle) — verify screen tests
- [x] 5.4 Implement Deal Finder screen against `/liquidity` (or existing deals) APIs — verify load + empty/error states

## 6. Native commercial / compliance surfaces

- [x] 6.1 Implement Dealer Desk screen(s) calling `/dealer` APIs with `DEALER_PRO`/`DEDICATED` gate UX matching PWA — verify 402 upgrade path test
- [x] 6.2 Implement POS screen against `/pos` APIs with the same tier gate — verify smoke + gate tests
- [x] 6.3 Implement Tax Center screen against `/tax` APIs — verify list/export smoke tests
- [x] 6.4 Implement Grading Submissions + Group Grading screens against `/grading` and `/group-grading` — verify list/create smoke tests

## 7. Native emergency, verification, syndication

- [x] 7.1 Implement Emergency Access management screen against `/emergency` APIs — verify create/list smoke tests
- [x] 7.2 Implement Verification Lab screen against verification APIs — verify load + submit smoke tests
- [x] 7.3 Implement Syndication screen against `/syndication` APIs — verify list/connect smoke tests and tier gate behavior

## 8. Integration verification

- [x] 8.1 Run backend billing exclusivity + webhook test suite and confirm all new conflict/lifecycle cases pass
- [x] 8.2 Run mobile typecheck/Jest for navigator, billing lock UX, and new parity screens; fix regressions until green
- [x] 8.3 Manually confirm capability matrix: PWA vs native differ only on camera architecture and checkout rail (Stripe vs IAP), with single-source lock enforced both ways

## Workflow follow-up

- Open PR via `branch -> commit -> push -> PR -> merge` (never push directly to `main`).
- Archive this change after review/merge when implementation is complete.
- Before enabling `BILLING_ENFORCE_TIERS` in production, complete the dual-rail account audit and store webhook secret checklist.
