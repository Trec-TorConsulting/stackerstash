# Change: Dealer Mode v1 — Billing, Shop Workspaces, Buy Desk, Consignment & CRM

## Why

Local Coin Shops (LCS) and full-time numismatic dealers pay `$69/mo`–`$399/mo` for legacy POS tools that lack Stackers Stash's Vision AI intake and vault model. Collectors who also run a shop need a **dedicated shop workspace** separate from personal holdings, plus buy-desk intake, police-hold compliance, consignment/memo ledgers, and customer CRM. This change is the **canonical Dealer Mode foundation** (v1): billing ladder + shop tenancy + buy-desk suite. POS/labels (v1.5) and syndication/API (v2) depend on it and must not redefine tiers.

## What Changes

- **Tier & Billing (`tiered-access-and-billing`):**
  - Add **`DEALER_PRO`** to `PlanTier`: `$59.99/mo` or `$599/yr`, unlimited owned vaults & active items, unlocks commercial dealer suite.
  - Ladder: `FREE` → `PLUS` (`$9.99/mo` / `$99/yr`) → `UNLIMITED` (`$19.99/mo` / `$199/yr`) → `DEALER_PRO` (`$59.99/mo` / `$599/yr`) → `DEDICATED` (`$99.99/mo` / `$999/yr`, includes all Dealer Pro features + dedicated host).
  - Add **`billing_interval`** (`monthly` | `annual`) on `AccountSubscription` with Stripe Price ID map `(tier, interval)` (annual = 2 months free).
  - Marketing `#tiers` and Settings Billing: 5-tier grid + Monthly/Annual toggle.
- **Shop vs Personal Workspaces (`identity-tenancy`):**
  - Add `workspace_kind`: `PERSONAL` | `SHOP` on `Workspace`.
  - Signup default vault remains `PERSONAL`. Creating a `SHOP` workspace requires effective tier `DEALER_PRO` or `DEDICATED`.
  - All dealer APIs and UI (Buy Desk, CRM, consignments, memos) operate **only** on `SHOP` workspaces. Personal vaults never expose dealer surfaces.
- **Dealer Buy Desk, Consignment & CRM (`dealer-buy-desk-and-crm`):**
  - Live-spot Buy-Desk calculator → atomic vault intake with payout cost basis.
  - Seller ID capture + configurable police-hold lock (`hold_until`) blocking sale/export until expiry.
  - Consignment-In & Memo-Out ownership (`ownership_type`) with settlement statements.
  - Customer CRM, resale tax certificates, want-list auto-match on intake.
- **Staff model (v1):** Shop staff are **real invited workspace members** (`OWNER` / `EDITOR` / `VIEWER`) via existing vault sharing. PIN-based POS drawer switching is **out of scope** (v1.5).

## Capabilities

### New Capabilities
- `dealer-buy-desk-and-crm`: Buy-Desk calculator & intake, police-hold lock, consignment/memo ledgers, customer CRM, resale certificates, want-list matching (SHOP workspaces only).

### Modified Capabilities
- `tiered-access-and-billing`: Add `DEALER_PRO`, annual billing interval, and dealer-suite feature gates (`DEALER_PRO`+ / `DEDICATED`).
- `identity-tenancy`: Add `workspace_kind` (`PERSONAL` | `SHOP`) and tier-gated shop workspace creation.

## Out of Scope (later phases)
- **v1.5** (`thermal-label-studio-and-offline-pos`): Thermal labels, offline POS, state bullion tax, staff PIN bound to members, TV board.
- **v2** (`omnichannel-listing-syndication`, `public-api-webhooks-and-accounting-sync`): Channel syndication, public API/webhooks, QuickBooks/Xero.

## Impact

- Backend: `PlanTier` / `AccountSubscription` / Stripe price map; `Workspace.workspace_kind`; `dealer_desk` app models & `/api/v1/dealer/*` routes; hold enforcement on sale/export paths.
- Frontend: Marketing/Settings billing; vault create kind picker; Dealer Desk UI visible only when active workspace is `SHOP`.
- Security: Seller ID media private/encrypted with retention & purge; hold lock enforced server-side; dealer routes require `DEALER_PRO`+ and `workspace_kind=SHOP`.
