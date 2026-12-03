# Proposal

## Why

Coin dealers at brick-and-mortar shops and weekend coin shows rely on thermal barcode/QR flip & slab labels with encoded cost ciphers (so staff see cost at a glance while buyers don't), offline-capable Point-of-Sale checkout supporting split tender and complex US State bullion sales tax exemptions, staff PIN accountability, and customer-facing Live Spot TV Boards. Stackers Stash already has an offline IndexedDB PWA; extending it with Thermal Label Studio, Offline Coin-Show POS, Staff PIN Audit Trail, and `/tv-board` completes the commercial shop floor stack.

## What Changes

- **Thermal Label Studio:** Browser/PWA label designer & batch printer outputting ZPL (Zebra) and PDF/raster (Rollo, DYMO, Brother) in standard numismatic sizes (`1.5"×0.5"` slab edge, `2"×2"` flip insert, `2.25"×1.25"` tray tag) with SKU barcode/QR, grade, cert #, asking price, and a customizable 10-letter **Dealer Cost Cipher** (e.g., `BLACKHORSE`).
- **Offline-Capable Coin-Show POS:** Extend the existing IndexedDB PWA to scan item QR/barcodes into a cart, apply trade-in offsets, process split tender (Cash, Card w/ optional surcharge, Check, Zelle, Wire), issue thermal/PDF receipts, and queue offline sales for automatic sync on reconnect.
- **US State Bullion Sales Tax Engine:** Configurable state-by-state tax engine encoding bullion/currency exemption rules (e.g., CA `$2,000`, NY `$1,000`, FL `$500` thresholds, fully exempt states, and resale certificate overrides).
- **Staff PIN Audit Trail:** Short 4–6 digit Staff PIN switch/sign-in at POS and Buy Desk recording `staff_member_id` on every sale, price override, and inventory edit.
- **Live Shop TV Spot Board (`/tv-board`):** Fullscreen customer-facing display mode powered by the live 5-metal spot feed, GSR, and shop-configured Buy/Sell premiums (e.g., `90% Silver Buy: 21.5x / Sell: 24.0x`).

## Capabilities

### New Capabilities
- `thermal-labels-and-offline-pos`: Thermal label generation (ZPL/PDF + cost cipher), offline-capable POS with split tender & US State Bullion Sales Tax engine, Staff PIN audit trail, and `/tv-board` live spot display.

### Modified Capabilities
- None.

## Impact

- Backend: `pos` module (`CostCipherConfig`, `PosTransaction`, `StaffPinProfile`, `StaffAuditLog`, `StateBullionTaxRule`, `TvBoardConfig`), ZPL/PDF label generator, and idempotent offline POS sync endpoint.
- Frontend/PWA: Thermal Label Studio, Offline POS Cart & Receipt view, Staff PIN lock/switch modal, and fullscreen `/tv-board` route with IndexedDB offline queue.
- Tiering: Gated to `DEALER_PRO` and `DEDICATED` when `BILLING_ENFORCE_TIERS=true`.
