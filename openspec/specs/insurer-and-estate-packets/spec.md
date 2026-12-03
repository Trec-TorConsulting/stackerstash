# insurer-and-estate-packets Specification

## Purpose
Generates insurer-ready claim packets, carrier scheduling compliance, and spouse/executor estate survival kit reports.

## Requirements

### Requirement: Insurer claim and underwriting ZIP+PDF packet export
The system SHALL generate an authenticated downloadable ZIP+PDF packet (`POST /api/v1/reports/insurance-packet`) containing a timestamped appraisal summary PDF, scheduled-items CSV, and organized per-item obverse, reverse, slab, and receipt photos.

#### Scenario: Downloading a Chubb underwriting packet
- **WHEN** an Unlimited-tier vault Owner triggers **Export Insurance Packet** for the `Chubb` preset
- **THEN** the system returns a `.zip` archive containing `00_Schedule_Summary.pdf`, scheduled-items CSV for items >= `$10,000`, and safe-named item photo/receipt folders

### Requirement: Policy coverage and new-acquisition window alerts
The system SHALL warn the user in-app and via optional notification when total vault replacement value exceeds the configured policy coverage limit or when newly acquired high-value items approach the carrier's 30/60/90-day reporting deadline.

#### Scenario: Spot rally pushes vault value above policy limit
- **WHEN** a gold/silver spot rally increases total vault replacement value to `$54,000` against a `$50,000` policy limit
- **THEN** the Insurance Compliance panel displays a `Coverage Gap (+$4,000)` warning banner

### Requirement: Plain-English Spouse and Executor Liquidation Guide PDF
The system SHALL generate a plain-English **Spouse / Executor Liquidation Guide PDF** (`POST /api/v1/reports/estate-guide`) splitting holdings into *Tier 1: Liquid Bullion* (with minimum % of spot guidance) and *Tier 2: High-Premium Collectibles* (warning against pawn shops), including container locations, spot-check QR links, and vetted dealer/advisor contacts.

#### Scenario: Generating an Estate Liquidation Guide for an executor
- **WHEN** a user saves trusted LCS/CPA contacts and clicks **Generate Estate Survival Guide**
- **THEN** the system outputs a formatted PDF grouping bullion vs. numismatic items by physical container location with plain-English selling instructions

### Requirement: Date-of-Death Step-Up Cost Basis valuation report
The system SHALL generate a **Date-of-Death Step-Up Basis Report** (`POST /api/v1/reports/step-up-basis`) locking spot melt values (from historical `SpotPriceSnapshot` / `VaultValuationSnapshot` when available) and numismatic FMV as of a user-specified valuation date in PDF and CSV formats.

#### Scenario: Computing Step-Up Basis for a specified estate date
- **WHEN** an executor or user specifies `valuation_date = 2026-06-15` and requests the Step-Up Basis report
- **THEN** the system outputs original cost basis vs. stepped-up FMV as of `2026-06-15` for every active item in PDF and CSV
