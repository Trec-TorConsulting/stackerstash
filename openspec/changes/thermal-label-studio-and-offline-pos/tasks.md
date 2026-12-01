# Tasks

## 1. Thermal Label Studio & Cost Cipher
- [ ] 1.1 Implement `DealerPosSettings` (10-char cost cipher) and deterministic encoder in backend & frontend.
- [ ] 1.2 Build ZPL and PDF thermal label renderer (`1.5"x0.5"` slab, `2"x2"` flip, `2.25"x1.25"` tray) with SKU QR/barcode and batch print UI.

## 2. US State Bullion Tax Engine & Staff PIN Audit
- [ ] 2.1 Implement `StateBullionTaxRule` model, seed all 50 US states' bullion/currency exemption rules, and expose shared tax-calculation endpoint/TS module.
- [ ] 2.2 Implement `StaffPinProfile` (hashed PINs) and immutable `StaffAuditLog` middleware/service for POS and Buy Desk actions.

## 3. Offline Coin-Show POS & Sync
- [ ] 3.1 Implement `PosTransaction` / `PosTransactionLine` models and idempotent `POST /api/v1/pos/transactions/sync/` endpoint (respecting police-hold locks).
- [ ] 3.2 Build Offline POS PWA UI (barcode/QR scan-to-cart, trade-in offset, split tender, card surcharge, receipt PDF/print, IndexedDB offline queue).

## 4. Live Shop TV Spot Board & Verification
- [ ] 4.1 Implement `TvBoardConfig` public-token endpoint and fullscreen `/tv-board` route with live 5-metal spot + custom Buy/Sell spread tiles.
- [ ] 4.2 Add unit/integration tests for cost cipher, state tax thresholds, offline sync idempotency, staff PIN logging, and `DEALER_PRO` tier gate.
