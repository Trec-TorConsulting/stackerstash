# dealer-buy-desk-and-crm Specification

## Purpose

Defines the commercial Dealer Buy Desk (live-spot scrap/junk/slab calculator, seller ID capture, police hold lock), Consignment-In & Memo-Out ledgers with settlement statements, and Customer CRM with resale tax certificates and automated Want-List matching.

## ADDED Requirements

### Requirement: Live-spot Buy-Desk calculator and intake ticket
The system SHALL provide a Buy-Desk calculator using live 5-metal spot prices and configurable dealer payout percentages for scrap karat gold (`10k`–`24k`), `.925` sterling, `90%`/`40%`/`35%` junk silver, bullion, and slabbed coins, creating inventory items with exact payout cost basis upon checkout.

#### Scenario: Dealer calculates and commits mixed scrap and bullion buy ticket
- **WHEN** a `DEALER_PRO` user enters `14k` gold scrap (`12.4g` at `82%` of melt) and `$50 FV` 90% silver (at `20.5x` face) on a Buy Ticket and commits payout
- **THEN** the system calculates line-item and total payout, creates a `BuyTicket`, and ingests the items into the vault with `purchase_price` set to each line's payout

### Requirement: Seller ID capture and police holding period lock
The system SHALL capture seller identification metadata (ID photo, parsed 2D driver's license fields, signature) on Buy Tickets and enforce a configurable **Police Hold Lock** (`hold_until`) preventing sale, POS checkout, or marketplace export until the hold expires.

#### Scenario: Police hold lock blocks premature sale
- **WHEN** a dealer attempts to mark or sell an item with an active `hold_until` date in the future
- **THEN** the system rejects the sale with HTTP `409` (`HOLD_PERIOD_ACTIVE`) and displays the release date unless overridden by a vault `OWNER` with an audit reason

### Requirement: Consignment-In and Dealer Memo-Out ledgers
The system SHALL track **Consignment-In** items (consignor link, `%` split or flat fee, reserve price) and **Dealer Memo-Out** records (recipient dealer, due date, sight-seen status), and generate itemized **Consignor Settlement Statements** upon sale.

#### Scenario: Consigned item sells and generates settlement statement
- **WHEN** a consigned item with a `15%` dealer commission sells for `$2,000`
- **THEN** the system computes `$300` dealer commission and `$1,700` net due to consignor, marks the consignment `PENDING_SETTLEMENT`, and exports a printable Settlement Statement PDF/CSV

### Requirement: Customer CRM and resale tax-exempt certificates
The system SHALL maintain workspace-scoped `CustomerProfile` records (buyers, sellers, consignors, wholesale dealers) with transaction history and **State Resale Tax-Exempt Certificate** attachments including expiration date alerts.

#### Scenario: Expiring resale certificate triggers warning
- **WHEN** a wholesale buyer's uploaded resale certificate is within `30` days of `expires_at` or already expired
- **THEN** the CRM and POS surface an `EXEMPT_CERT_EXPIRING` or `EXEMPT_CERT_EXPIRED` alert before applying tax exemption

### Requirement: Automated customer Want-List matching
The system SHALL store structured `CustomerWantListItem` criteria (series, year/mint range, grade min/max, metal/weight, max price) and automatically alert the dealer whenever a newly scanned, bought, or imported item matches an active customer want list.

#### Scenario: Buy-desk intake triggers instant Want-List match toast
- **WHEN** a dealer scans or commits a `1921-D` Morgan Dollar `MS63` that matches an active `CustomerWantListItem`
- **THEN** the system surfaces an instant match notification naming the customer and target price with a 1-click contact/reserve action
