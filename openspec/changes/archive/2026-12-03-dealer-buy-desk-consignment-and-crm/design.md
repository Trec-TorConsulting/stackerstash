# Design

## Context

Commercial coin shops require rapid over-the-counter intake with live spot math, statutory secondhand-dealer police holds, consignment/memo accounting, and customer want-list matching. Simultaneously, Stackers Stash's billing engine needs a `$59.99/mo` (`$599/yr`) `DEALER_PRO` tier and Annual Billing across all paid tiers.

## Goals / Non-Goals

- **Goals:**
  - Seamless transition from Buy Desk intake -> Vault inventory (with cost basis & hold lock) -> POS/Syndication.
  - Clean separation of owned inventory vs. `CONSIGNED_IN` vs. `MEMO_OUT` status so dealers never double-count consignment liability as their own equity.
  - Backward-compatible Stripe Price ID configuration supporting both `monthly` and `annual` intervals.
- **Non-Goals:**
  - Automated state/municipal police portal API transmissions (exportable CSV/PDF police blotter reports are provided instead).
  - Full double-entry general ledger (handled by QuickBooks/Xero sync in a separate change).

## Decisions

1. **Billing Tier & Interval Model:** Add `DEALER_PRO` to `SubscriptionTier` enum (`FREE`, `PLUS`, `UNLIMITED`, `DEALER_PRO`, `DEDICATED`) and `billing_interval` (`monthly`, `annual`) to `UserSubscription`. Map `(tier, interval)` to Stripe Price IDs via Django settings.
2. **Inventory Ownership Mode on Items:** Add `ownership_type` (`OWNED`, `CONSIGNED_IN`, `MEMO_OUT`) and `hold_until` (`DateTimeField`, nullable) on catalog items so existing vault rollups can filter/separate dealer-owned vs. consigned value.
3. **Want-List Matcher:** Implement an indexed rule evaluator (`WantListMatcherService`) triggered post-save on item creation/intake that matches `series`, `year`, `mint`, `grade_numeric`, and `metal_type` against active `CustomerWantListItem` rows in the same workspace.

## Data Model & API Surface

- `CustomerProfile`: `id`, `workspace`, `name`, `phone`, `email`, `customer_type` (`BUYER`, `SELLER`, `CONSIGNOR`, `WHOLESALE`), `dl_number_last4`, `id_photo_path`, `notes`.
- `ResaleCertificate`: `id`, `customer`, `state_code`, `cert_number`, `document_path`, `expires_at`.
- `BuyTicket`: `id`, `workspace`, `customer`, `total_payout`, `payment_method`, `hold_days`, `hold_until`, `signature_path`, `created_at`.
- `ConsignmentAgreement` & `MemoOutRecord`: `id`, `workspace`, `customer`, `item`, `commission_pct`, `flat_fee`, `due_date`, `status`, `settled_at`.
- `CustomerWantListItem`: `id`, `workspace`, `customer`, `criteria_json`, `max_price`, `is_active`.
- Endpoints: `/api/v1/dealer/buy-tickets/`, `/api/v1/dealer/consignments/`, `/api/v1/dealer/memos/`, `/api/v1/dealer/customers/`, `/api/v1/dealer/want-lists/`.

## Risks / Trade-offs

- **PII / Driver's License Storage:** Storing seller ID photos increases compliance surface; mitigate by encrypting media paths, restricting access to `OWNER`/`EDITOR` with audit logging, and supporting configurable auto-purge after police hold + statutory retention expires.
