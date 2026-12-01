# Change: Dealer Mode v1.5 — Thermal Labels, Offline POS, Tax & Staff PIN

## Why

After Dealer Mode v1 (billing, shop workspaces, buy desk, CRM), brick-and-mortar and coin-show dealers still need thermal flip/slab labels with cost ciphers, offline-capable POS with split tender and US state bullion tax rules, staff PIN accountability on shared counter devices, and a customer-facing live spot TV board. This change is **phase v1.5** and **depends on** `dealer-buy-desk-consignment-and-crm` (`DEALER_PRO`, `SHOP` workspaces, police-hold locks, customer/resale certs).

## What Changes

- **Thermal Label Studio:** PWA label designer & batch printer (ZPL + PDF/raster) in numismatic sizes with SKU barcode/QR, grade, cert #, asking price, and workspace **Dealer Cost Cipher**.
- **Offline Coin-Show POS:** IndexedDB cart, trade-in offsets, split tender, receipts, idempotent sync; enforces v1 `hold_until` and `ownership_type` rules on sync.
- **US State Bullion Sales Tax Engine:** Seeded/editable state exemption rules + resale-cert overrides from v1 CRM.
- **Staff PIN Audit Trail:** 4–6 digit PIN **bound to an existing `SHOP` workspace membership** (real user). PIN switches drawer accountability; it does not replace login or create ghost staff.
- **Live Shop TV Spot Board (`/tv-board`):** Token-scoped public display of spot + shop buy/sell spreads only (no vault PII).
- **Gating:** `DEALER_PRO` or `DEDICATED`, active workspace `workspace_kind = SHOP`.

## Capabilities

### New Capabilities
- `thermal-labels-and-offline-pos`: Thermal labels + cost cipher, offline POS + sync, state bullion tax, member-bound staff PIN audit, `/tv-board`.

### Modified Capabilities
- None (consumes `tiered-access-and-billing`, `identity-tenancy`, and `dealer-buy-desk-and-crm` from Dealer Mode v1).

## Depends On
- `dealer-buy-desk-consignment-and-crm` (Dealer Mode v1)

## Out of Scope
- EMV/NFC card-reader SDKs (record card tender only).
- Marketplace syndication / public API (v2).
- PIN-only staff without a user account.

## Impact

- Backend: `pos` module (`DealerPosSettings`, `PosTransaction`, `StaffPinProfile` → membership FK, `StaffAuditLog`, `StateBullionTaxRule`, `TvBoardConfig`); label render + sync endpoints under `/api/v1/pos/*`.
- Frontend/PWA: Label Studio, Offline POS, staff PIN switch modal, `/tv-board` (SHOP + dealer tier only).
- Security: Hold locks and consignment rules enforced on sync; TV board token returns non-sensitive spot/spreads only.
