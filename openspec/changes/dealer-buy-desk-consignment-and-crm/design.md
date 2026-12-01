# Design: Dealer Mode v1 Foundation

## Context

Stackers Stash today models collector vaults (`Workspace`) with `OWNER`/`EDITOR`/`VIEWER` memberships and a four-tier `PlanTier` on `AccountSubscription`. Dealers need commercial intake and compliance without mixing shop inventory into personal collections. Downstream changes (POS/labels, syndication, public API) must consume this design—not redefine billing or tenancy.

## Goals / Non-Goals

- **Goals:**
  - Canonical five-tier ladder + annual interval as the single billing source of truth.
  - Strict separation: `PERSONAL` vs `SHOP` workspaces; dealer features only on `SHOP`.
  - Buy Desk → vault inventory with cost basis and police-hold lock.
  - Consignment/memo ownership that never double-counts consigned liability as shop equity.
  - Customer CRM + want-list match on intake.
  - Staff = real invited users (existing RBAC); no PIN-only identities in v1.
- **Non-Goals:**
  - Offline POS, thermal labels, staff PIN, TV board (v1.5).
  - Marketplace syndication, public API keys, QuickBooks/Xero (v2).
  - Automated police-portal API filing (exportable blotter CSV/PDF only).
  - Full double-entry GL (accounting sync is v2).

## Decisions

1. **Billing model (`PlanTier` + `AccountSubscription`):**
   - Extend existing `PlanTier` with `DEALER_PRO` (do not invent `UserSubscription` / `SubscriptionTier`).
   - Add `billing_interval` (`monthly` | `annual`, default `monthly`) on `AccountSubscription`.
   - Map Stripe Price IDs via settings: `STRIPE_PRICE_{TIER}_{INTERVAL}` (e.g. `STRIPE_PRICE_DEALER_PRO_ANNUAL`).
   - `DEDICATED` inherits all `DEALER_PRO` commercial entitlements.
   - Feature gate helper: `require_dealer_tier(request)` → effective tier in `{DEALER_PRO, DEDICATED}` when `BILLING_ENFORCE_TIERS`, else allow.

2. **Shop vs personal tenancy:**
   - `Workspace.workspace_kind` = `PERSONAL` | `SHOP` (default `PERSONAL`; signup vault always `PERSONAL`).
   - `POST /api/v1/auth/workspaces` accepts optional `workspace_kind`; `SHOP` rejected with HTTP `402` unless dealer tier.
   - Dealer router middleware/guards: reject with HTTP `403` (`SHOP_WORKSPACE_REQUIRED`) if active workspace is not `SHOP`.
   - Portfolio rollups for `SHOP` exclude `CONSIGNED_IN` from "owned equity" totals (show separately as consignment liability).

3. **Inventory ownership on catalog items:**
   - `ownership_type`: `OWNED` | `CONSIGNED_IN` | `MEMO_OUT` (default `OWNED`).
   - `hold_until`: nullable `DateTimeField`; when in the future, block mark-sold, POS sync (v1.5), and syndication export (v2) with HTTP `409` (`HOLD_PERIOD_ACTIVE`).
   - Vault `OWNER` may override hold with audited reason (immutable audit event).

4. **Buy Desk intake:**
   - `BuyTicket` + line items compute payout from live spot / face multipliers / slab bid %.
   - Commit is transactional: ticket + catalog items + optional seller ID media + `hold_until` from workspace default hold days.
   - Payout becomes item `purchase_price` (lot cost basis).

5. **Staff (v1):**
   - Invite staff via existing `WorkspaceInvitation` / membership APIs into the `SHOP` workspace.
   - No `StaffPinProfile` in v1. v1.5 binds PIN → `WorkspaceMembership.user`.

6. **Seller ID compliance:**
   - Store ID photos in private signed media; encrypt paths; RBAC OWNER/EDITOR only.
   - Configurable retention: purge ID media after `hold_until + retention_days` (workspace setting, default statutory-friendly window documented in ops notes).
   - Store `dl_number_last4` only—never full DL number in plaintext fields.

## Data Model & API Surface

**Billing**
- `PlanTier.DEALER_PRO`; `AccountSubscription.billing_interval`
- `GET /api/v1/billing/plans` (monthly + annual prices, feature flags including `dealer_suite`)
- `POST /api/v1/billing/checkout` body: `{ tier, billing_interval }`

**Tenancy**
- `Workspace.workspace_kind`
- `POST /api/v1/auth/workspaces` with `workspace_kind`

**Dealer (`/api/v1/dealer/…`, SHOP + dealer tier)**
- `CustomerProfile`, `ResaleCertificate`, `CustomerWantListItem`
- `BuyTicket` (+ lines), `ConsignmentAgreement`, `MemoOutRecord`
- Item fields: `ownership_type`, `hold_until`, `buy_ticket_id` (nullable FK)
- Settlement: `POST .../consignments/{id}/settle` → PDF/CSV

## Risks / Trade-offs

- **PII surface:** Mitigated by encryption, last4-only, retention purge, audit on override.
- **Tier migration:** Existing Unlimited dealers must upgrade to Dealer Pro; marketing copy must make the split clear (collector Unlimited vs shop Dealer Pro).
- **Cross-phase contracts:** Hold lock and `ownership_type` are stable APIs that v1.5/v2 must call—document in specs so later changes do not fork semantics.
