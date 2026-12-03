# thermal-labels-and-offline-pos Specification

## Purpose

Defines ZPL/DYMO/Brother/Rollo thermal label printing with dealer cost ciphers, offline-capable Coin-Show POS checkout with split tender and US State Bullion Sales Tax rules, Staff PIN audit trails, and the Live Shop TV Spot Board (`/tv-board`).

## ADDED Requirements

### Requirement: Thermal label printing and dealer cost cipher
The system SHALL generate printable ZPL and PDF thermal labels in `1.5"x0.5"` slab-edge, `2"x2"` flip-insert, and `2.25"x1.25"` tray-tag formats containing SKU barcode/QR, grade, cert number, asking price, and an encoded cost string using a configurable 10-character dealer cost cipher.

#### Scenario: Dealer prints 2x2 flip label with BLACKHORSE cost cipher
- **WHEN** a `DEALER_PRO` user configures cipher `BLACKHORSE` (`B=1..E=0`) and prints a `2"x2"` label for an item costing `$145.00`
- **THEN** the system outputs a ZPL or PDF label displaying the SKU QR code, asking price, and encoded cost `BCK` (or `BCK.LK` for $145.25) under the default `BLACKHORSE` cipher without exposing plaintext `$145.00`

### Requirement: Offline-capable Coin-Show POS with split tender
The system SHALL allow dealers to scan item barcodes/QR codes into a POS cart while online or offline (via IndexedDB), apply trade-in offsets, record split-tender payments (Cash, Card with optional surcharge, Check, Zelle, Wire), and sync queued offline transactions idempotently upon reconnect.

#### Scenario: Offline coin-show sale queues and syncs on reconnect
- **WHEN** a dealer completes a split-tender sale (`$200` Cash + `$350` Card with `3%` surcharge) while offline at a coin show and later regains connectivity
- **THEN** the PWA stores the signed receipt locally in IndexedDB, marks the local item `SOLD`, and idempotently syncs the `PosTransaction` to the backend upon reconnect

### Requirement: US State Bullion Sales Tax engine
The system SHALL compute sales tax at POS checkout using configurable US state bullion and numismatic tax rules (exempt states, minimum-purchase thresholds such as CA `$2,000`, NY `$1,000`, FL `$500`, and customer resale-certificate exemptions).

#### Scenario: California threshold exempts qualifying bullion purchase
- **WHEN** a dealer sets shop state to `CA` and checks out `$2,400` of qualifying `.999` silver bullion
- **THEN** the POS tax engine applies `$0.00` sales tax because the bullion subtotal meets the `CA` `$2,000` exemption threshold

#### Scenario: Sub-threshold taxable purchase applies state rate
- **WHEN** a dealer in `CA` checks out a `$450` raw numismatic coin without a valid resale certificate
- **THEN** the POS tax engine applies the configured `CA` local sales tax rate to the `$450` subtotal

### Requirement: Staff PIN authentication and audit trail
The system SHALL support per-staff 4-to-6-digit PIN sign-in at POS and Buy Desk terminals and record an immutable `StaffAuditLog` entry (`staff_id`, `action`, `item_id`, `before_value`, `after_value`, `timestamp`) for every sale, price override, and inventory edit.

#### Scenario: Staff price override logged with PIN identity
- **WHEN** a staff member enters their PIN to override an item's asking price from `$300` to `$275` at POS
- **THEN** the system records the transaction under that staff member's ID and appends an immutable `StaffAuditLog` entry

### Requirement: Live Shop TV Spot Board
The system SHALL provide a fullscreen `/tv-board` route displaying live 5-metal spot prices, Gold/Silver Ratio, and shop-configured Buy/Sell premium spreads (e.g., `90% Silver Buy / Sell`, `ASE`, `Gold Maple`) auto-refreshing from the spot feed.

#### Scenario: Shop TV board renders live spot and custom spreads
- **WHEN** a `DEALER_PRO` user opens `/tv-board?board_id=<id>` on a shop display
- **THEN** the page renders a high-contrast fullscreen ticker with live spot prices and the shop's configured Buy/Sell premiums without exposing private vault balances
