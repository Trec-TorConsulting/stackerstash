# Spec Delta: dealer-buy-desk-and-crm

## Purpose

Defines Dealer Mode v1 commercial operations for `SHOP` workspaces: live-spot Buy Desk intake, seller ID / police-hold compliance, consignment and memo ledgers, customer CRM, resale certificates, and want-list matching.

## ADDED Requirements

### Requirement: Live-spot Buy-Desk calculator and intake ticket
The system SHALL provide a Buy-Desk calculator (SHOP workspace only) using live 5-metal spot prices and configurable dealer payout percentages for scrap karat gold (`10k`–`24k`), `.925` sterling, `90%`/`40%`/`35%` junk silver, bullion, and slabbed coins/notes/cards, creating inventory items with exact payout cost basis upon transactional checkout.

#### Scenario: Dealer calculates and commits mixed scrap and bullion buy ticket
- **WHEN** a `DEALER_PRO` user on a `SHOP` workspace enters `14k` gold scrap (`12.4g` at `82%` of melt) and `$50 FV` 90% silver (at `20.5x` face) on a Buy Ticket and commits payout
- **THEN** the system calculates line-item and total payout, creates a `BuyTicket`, and ingests the items into the shop vault with `purchase_price` set to each line's payout and `ownership_type = OWNED`

### Requirement: Seller ID capture and police holding period lock
The system SHALL capture seller identification metadata (ID photo in private encrypted media, `dl_number_last4`, signature) on Buy Tickets and enforce a configurable **Police Hold Lock** (`hold_until`) preventing mark-sold, POS checkout (when available), or marketplace export until the hold expires, unless a vault `OWNER` supplies an audited override reason.

#### Scenario: Police hold lock blocks premature sale
- **WHEN** a dealer attempts to mark or sell an item with an active `hold_until` date in the future
- **THEN** the system rejects the sale with HTTP `409` (`HOLD_PERIOD_ACTIVE`) and returns the release date

#### Scenario: Owner override is audited
- **WHEN** a shop `OWNER` overrides an active hold with a non-empty reason and completes the sale
- **THEN** the system allows the sale and records an immutable audit event with actor, item id, prior `hold_until`, and reason

### Requirement: Consignment-In and Dealer Memo-Out ledgers
The system SHALL track **Consignment-In** items (consignor link, `%` split or flat fee, reserve price) and **Dealer Memo-Out** records (recipient dealer, due date, status) via item `ownership_type` values `CONSIGNED_IN` and `MEMO_OUT`, exclude consigned inventory from shop-owned equity rollups, and generate itemized **Consignor Settlement Statements** upon sale/settlement.

#### Scenario: Consigned item sells and generates settlement statement
- **WHEN** a consigned item with a `15%` dealer commission sells for `$2,000`
- **THEN** the system computes `$300` dealer commission and `$1,700` net due to consignor, marks the consignment `PENDING_SETTLEMENT`, and exports a printable Settlement Statement PDF/CSV

#### Scenario: Shop equity excludes consigned stock
- **WHEN** a shop vault contains `$10,000` `OWNED` market value and `$3,000` `CONSIGNED_IN` market value
- **THEN** owned-equity portfolio summaries report `$10,000` and surface `$3,000` as consignment liability separately

### Requirement: Customer CRM and resale tax-exempt certificates
The system SHALL maintain shop-workspace-scoped `CustomerProfile` records (buyers, sellers, consignors, wholesale dealers) with transaction history and **State Resale Tax-Exempt Certificate** attachments including expiration date alerts for POS/tax flows.

#### Scenario: Expiring resale certificate triggers warning
- **WHEN** a wholesale buyer's uploaded resale certificate is within `30` days of `expires_at` or already expired
- **THEN** the CRM (and POS when available) surfaces an `EXEMPT_CERT_EXPIRING` or `EXEMPT_CERT_EXPIRED` alert before applying tax exemption

### Requirement: Automated customer Want-List matching
The system SHALL store structured `CustomerWantListItem` criteria (series, year/mint range, grade min/max, metal/weight, max price) scoped to the shop workspace and automatically alert the dealer whenever a newly scanned, bought, or imported item in that shop matches an active customer want list.

#### Scenario: Buy-desk intake triggers instant Want-List match toast
- **WHEN** a dealer on a `SHOP` workspace commits a `1921-D` Morgan Dollar `MS63` that matches an active `CustomerWantListItem`
- **THEN** the system surfaces an instant match notification naming the customer and target price with a 1-click contact/reserve action
