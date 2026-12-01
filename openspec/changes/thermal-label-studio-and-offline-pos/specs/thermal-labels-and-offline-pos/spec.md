# Spec Delta: thermal-labels-and-offline-pos

## Purpose

Defines Dealer Mode v1.5 shop-floor tooling for `SHOP` workspaces on `DEALER_PRO`/`DEDICATED`: thermal labels with cost ciphers, offline POS with split tender and US state bullion tax, membership-bound staff PIN audit, and the Live Shop TV Spot Board. Depends on Dealer Mode v1 hold locks, ownership types, and resale certificates.

## ADDED Requirements

### Requirement: Dealer POS routes require shop workspace and dealer tier
The system SHALL restrict `/api/v1/pos/*` (except public TV-board token reads) to accounts with effective tier `DEALER_PRO` or `DEDICATED` and an active workspace with `workspace_kind = SHOP`, returning HTTP `402` or `403` (`SHOP_WORKSPACE_REQUIRED`) otherwise.

#### Scenario: Personal vault cannot open POS sync
- **WHEN** a `DEALER_PRO` user with active `PERSONAL` workspace calls `POST /api/v1/pos/transactions/sync/`
- **THEN** the system rejects the request with HTTP 403 and code `SHOP_WORKSPACE_REQUIRED`

### Requirement: Thermal label printing and dealer cost cipher
The system SHALL generate printable ZPL and PDF thermal labels in `1.5"x0.5"` slab-edge, `2"x2"` flip-insert, and `2.25"x1.25"` tray-tag formats containing SKU barcode/QR, grade, cert number, asking price, and an encoded cost string using a configurable 10-character dealer cost cipher on the shop workspace.

#### Scenario: Dealer prints 2x2 flip label with BLACKHORSE cost cipher
- **WHEN** a `DEALER_PRO` user on a `SHOP` workspace configures cipher `BLACKHORSE` (`B=1..E=0`) and prints a `2"x2"` label for an item costing `$145.00`
- **THEN** the system outputs a ZPL or PDF label displaying the SKU QR code, asking price, and encoded cost without exposing plaintext `$145.00`

### Requirement: Offline-capable Coin-Show POS with split tender
The system SHALL allow dealers to scan item barcodes/QR codes into a POS cart while online or offline (via IndexedDB), apply trade-in offsets, record split-tender payments (Cash, Card with optional surcharge, Check, Zelle, Wire), and sync queued offline transactions idempotently upon reconnect while enforcing active police-hold locks from Dealer Mode v1.

#### Scenario: Offline coin-show sale queues and syncs on reconnect
- **WHEN** a dealer completes a split-tender sale (`$200` Cash + `$350` Card with `3%` surcharge) while offline and later regains connectivity
- **THEN** the PWA stores the receipt locally, marks the local item `SOLD`, and idempotently syncs the `PosTransaction` using `client_tx_id`

#### Scenario: Sync rejects item still under police hold
- **WHEN** a sync payload includes an item whose `hold_until` is in the future and no owner override is supplied
- **THEN** the system rejects that line with HTTP `409` / conflict code `HOLD_PERIOD_ACTIVE` without marking the item sold

### Requirement: US State Bullion Sales Tax engine
The system SHALL compute sales tax at POS checkout using configurable US state bullion and numismatic tax rules (exempt states, minimum-purchase thresholds such as CA `$2,000`, NY `$1,000`, FL `$500`) and customer resale-certificate exemptions from the shop CRM.

#### Scenario: California threshold exempts qualifying bullion purchase
- **WHEN** a dealer sets shop state to `CA` and checks out `$2,400` of qualifying `.999` silver bullion
- **THEN** the POS tax engine applies `$0.00` sales tax because the bullion subtotal meets the `CA` `$2,000` exemption threshold

#### Scenario: Expired resale certificate blocks exemption
- **WHEN** a dealer attempts to apply a customer resale certificate that is expired
- **THEN** the POS surfaces `EXEMPT_CERT_EXPIRED` and computes tax without the exemption

### Requirement: Membership-bound staff PIN and audit trail
The system SHALL support per-member 4-to-6-digit PIN switch at POS/Buy Desk terminals where each `StaffPinProfile` references an existing `SHOP` `WorkspaceMembership` user, and SHALL record an immutable `StaffAuditLog` entry for every sale, price override, and inventory edit attributed to that member. PIN verification SHALL NOT create staff identities without a linked user account.

#### Scenario: Staff price override logged with membership identity
- **WHEN** a linked staff member enters their PIN to override an item's asking price from `$300` to `$275` at POS
- **THEN** the system records the transaction under that membership's user id and appends an immutable `StaffAuditLog` entry

#### Scenario: Disabled membership cannot verify PIN
- **WHEN** a membership is removed or deactivated and a client submits that member's former PIN
- **THEN** the system rejects PIN verification with HTTP 401/403 and writes no successful audit identity

### Requirement: Live Shop TV Spot Board
The system SHALL provide a fullscreen `/tv-board` route displaying live 5-metal spot prices, Gold/Silver Ratio, and shop-configured Buy/Sell premium spreads auto-refreshing from the spot feed, without exposing private vault balances, cost basis, or customer PII.

#### Scenario: Shop TV board renders live spot and custom spreads
- **WHEN** a `DEALER_PRO` user opens `/tv-board` with a valid public board token on a shop display
- **THEN** the page renders a high-contrast fullscreen ticker with live spot prices and configured Buy/Sell premiums only
