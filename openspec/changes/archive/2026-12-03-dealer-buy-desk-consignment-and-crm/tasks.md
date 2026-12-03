# Tasks

## 1. Billing Tier & Annual Plan Expansion
- [x] 1.1 Add `DEALER_PRO` tier and `billing_interval` (`monthly`/`annual`) to `UserSubscription`, Stripe Price ID settings, `/api/v1/billing/plans`, and `/api/v1/billing/checkout`.
- [x] 1.2 Add `DEALER_PRO` feature-gate helper (`require_tier("DEALER_PRO")`) respecting `BILLING_ENFORCE_TIERS`.
- [x] 1.3 Update Marketing `#tiers` and Settings Billing UI with 5-tier grid and Monthly/Annual (`Save 2 months`) toggle.

## 2. Dealer Buy Desk & Police Hold Compliance
- [x] 2.1 Implement `BuyTicket` model, live-spot scrap/junk/slab payout calculator service, and atomic vault item ingestion.
- [x] 2.2 Implement seller ID photo/barcode metadata capture, signature upload, and `hold_until` enforcement blocking premature sales (`HTTP 409`).

## 3. Consignment-In & Memo-Out Ledgers
- [x] 3.1 Implement `ConsignmentAgreement` and `MemoOutRecord` models, item `ownership_type` separation, and overdue memo alerts.
- [x] 3.2 Build Consignor Settlement Statement PDF/CSV generator and settle-payout action.

## 4. Customer CRM & Want-List Auto-Match
- [x] 4.1 Implement `CustomerProfile`, `ResaleCertificate` (with 30-day expiry alerts), and `CustomerWantListItem` CRUD APIs.
- [x] 4.2 Implement `WantListMatcherService` hook on item intake/buy-desk and frontend Dealer Desk UI + toast notifications.
- [x] 4.3 Add unit/API tests for annual/Dealer Pro billing, buy-desk math, police hold locks, consignments, and want-list matching.
