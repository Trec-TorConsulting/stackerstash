# Tasks

## 0. Prerequisites
- [ ] 0.1 Confirm Dealer Mode v1 (`DEALER_PRO`, `SHOP` workspaces, `hold_until`, customer/resale certs) is available; reuse shared dealer/shop guards on all `/api/v1/pos/*` routes.

## 1. Thermal Label Studio & Cost Cipher
- [ ] 1.1 Implement `DealerPosSettings` (10-char cost cipher) and deterministic encoder in backend & frontend for `SHOP` workspaces.
- [ ] 1.2 Build ZPL and PDF thermal label renderer (`1.5"x0.5"` slab, `2"x2"` flip, `2.25"x1.25"` tray) with SKU QR/barcode and batch print UI.

## 2. US State Bullion Tax Engine & Member-Bound Staff PIN
- [ ] 2.1 Implement `StateBullionTaxRule` seed (50 states), workspace overrides, and shared tax-calculation module honoring valid v1 `ResaleCertificate`s.
- [ ] 2.2 Implement `StaffPinProfile` FK → `WorkspaceMembership`, hashed PINs, rate-limited verify, and immutable `StaffAuditLog` for POS (and Buy Desk when PIN-switched).

## 3. Offline Coin-Show POS & Sync
- [ ] 3.1 Implement `PosTransaction` / `PosTransactionLine` and idempotent `POST /api/v1/pos/transactions/sync/` enforcing police-hold locks and consignment sale hooks.
- [ ] 3.2 Build Offline POS PWA UI (scan-to-cart, trade-in, split tender, surcharge, receipt, IndexedDB queue) visible only on `SHOP` + dealer tier.

## 4. Live Shop TV Spot Board & Verification
- [ ] 4.1 Implement `TvBoardConfig` public-token endpoint and fullscreen `/tv-board` (spot + spreads only; no vault PII).
- [ ] 4.2 Add tests: cost cipher, tax thresholds, sync idempotency/hold conflicts, membership-bound PIN, shop/tier gates.
