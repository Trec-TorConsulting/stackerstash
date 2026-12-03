# tax-lot-accounting Specification

## Purpose
Tracks tax lots with FIFO/LIFO/Specific-ID cost basis, IRC 408(m) estimates, and Form 8949 export for collectors and dealers.

## Requirements

### Requirement: Acquisition lot ledger and partial-quantity dispositions
The system SHALL track `AcquisitionLot` records per item (`quantity_acquired`, `quantity_remaining`, `unit_cost`, `fees`, `acquired_date`) and allow recording partial-quantity sales (`TaxDisposition`) that decrement lot balances and transition an item to `SOLD` only when remaining quantity reaches zero.

#### Scenario: Selling 5 coins from a 20-coin tube bought across two lots
- **WHEN** a user owns a tube of 20 Silver Eagles (Lot 1: 10 @ `$28` on 2024-01-10, Lot 2: 10 @ `$32` on 2025-02-15) and sells 5 coins at `$38` using `FIFO`
- **THEN** Lot 1's `quantity_remaining` decreases to 5, the item remains `IN_COLLECTION` with quantity 15, and realized gain is `$50.00`

### Requirement: FIFO, LIFO, and Specific Identification lot selection
The system SHALL support `FIFO`, `LIFO`, and `SPECIFIC_ID` lot matching during disposition recording and tax-year simulation, persisting the chosen lot allocations and supporting optional receipt/serial evidence on `SPECIFIC_ID` lots.

#### Scenario: Recording a Specific Identification sale
- **WHEN** a user selects `SPECIFIC_ID` and allocates 5 sold coins specifically from Lot 2 (`$32` basis)
- **THEN** the system records `TaxDisposition` linked to Lot 2, preserves Lot 1 intact, and computes realized gain of `$30.00`

### Requirement: IRC §408(m) collectibles and NIIT tax calculator
The system SHALL classify each `TaxDisposition` as Short-Term (`<= 1 year`, ordinary rate) or Long-Term (`> 1 year`, IRC §408(m) `28%` collectibles cap), optionally apply `3.8%` NIIT, and flag undated lots as `UNKNOWN_TERM`.

#### Scenario: Computing long-term collectibles tax with NIIT
- **WHEN** a disposition has a holding period of 400 days, `$1,000.00` net gain, and NIIT enabled
- **THEN** the Tax Center estimates `$280.00` (28% collectibles cap) plus `$38.00` (3.8% NIIT) = `$318.00` with an informational disclaimer

### Requirement: IRS Form 8949 / Schedule D export and Jan 1 snapshots
The system SHALL export tax-year dispositions as CPA/TurboTax-compatible Form 8949 CSV (with formula-injection protection) and Schedule D PDF summary, archive January 1st annual portfolio snapshots, and surface informational 1099-B threshold notices.

#### Scenario: Exporting 2026 Form 8949 CSV and PDF
- **WHEN** an Unlimited-tier user selects tax year `2026` and clicks **Export Form 8949 Packet**
- **THEN** the system returns a sanitized CSV and PDF summarizing Short-Term and Long-Term 28% Collectibles proceeds, basis, and gain/loss
