# Tasks

## 1. Billing: DEALER_PRO + Annual Interval
- [ ] 1.1 Add `PlanTier.DEALER_PRO` and `AccountSubscription.billing_interval` (`monthly`/`annual`); extend `PLAN_CATALOG` with monthly/annual cents and `dealer_suite` feature flag; map Stripe Price IDs via settings.
- [ ] 1.2 Update `/api/v1/billing/plans` and `/api/v1/billing/checkout` to accept `billing_interval` and `DEALER_PRO`; webhook persists tier + interval; `DEDICATED` inherits dealer entitlements.
- [ ] 1.3 Add `require_dealer_tier` helper (respects `BILLING_ENFORCE_TIERS`) and Marketing `#tiers` + Settings Billing 5-tier Monthly/Annual (`Save 2 months`) UI.

## 2. Shop vs Personal Workspaces
- [ ] 2.1 Add `Workspace.workspace_kind` (`PERSONAL` | `SHOP`), migrate existing workspaces to `PERSONAL`, keep signup default `PERSONAL`.
- [ ] 2.2 Gate `POST /api/v1/auth/workspaces` with `workspace_kind=SHOP` to `DEALER_PRO`/`DEDICATED` (HTTP 402 otherwise); expose kind on workspace list/me payloads.
- [ ] 2.3 Frontend: vault create kind picker; hide Dealer Desk nav/routes unless active workspace is `SHOP` and tier allows.

## 3. Buy Desk & Police Hold
- [ ] 3.1 Implement `BuyTicket` (+ lines), live-spot scrap/junk/slab payout calculator, and atomic commit → catalog items with payout cost basis in the active `SHOP` workspace.
- [ ] 3.2 Capture seller ID photo + `dl_number_last4` + signature; set `hold_until` from workspace default hold days; enforce `HOLD_PERIOD_ACTIVE` (HTTP 409) on sell/export with audited OWNER override.

## 4. Consignment-In & Memo-Out
- [ ] 4.1 Add item `ownership_type` (`OWNED` | `CONSIGNED_IN` | `MEMO_OUT`); implement `ConsignmentAgreement` and `MemoOutRecord` APIs; separate consigned liability from owned equity in shop rollups.
- [ ] 4.2 Build consignor settlement statement PDF/CSV and settle-payout action with overdue memo alerts.

## 5. Customer CRM, Want-List & Verification
- [ ] 5.1 Implement `CustomerProfile`, `ResaleCertificate` (30-day expiry alerts), and `CustomerWantListItem` CRUD under `/api/v1/dealer/` (SHOP + dealer tier only).
- [ ] 5.2 Implement `WantListMatcherService` on buy-desk/import intake with frontend Dealer Desk UI + match toasts.
- [ ] 5.3 Add API/unit tests: annual/Dealer Pro checkout, shop workspace gating, buy-desk math, hold locks, consignments, want-list match, personal-workspace dealer API rejection.
