# Proposal

## Why

Stackers Stash currently tracks a single `purchase_price` and marks an entire catalog entry `SOLD` with one `sold_price` and `sold_date`. If a stacker owns a tube of 20 American Silver Eagles bought across 4 dates and sells 5 coins, there is no partial-quantity disposition or tax-lot accounting. Because the IRS classifies physical bullion and numismatic coins as collectibles under IRC §408(m) (max 28% long-term capital gains + 3.8% NIIT; short-term taxed as ordinary income), stackers and flippers are forced to pay `$39/mo` for standalone tools like GoldSilverLedger just to generate Form 8949 / Schedule D CSVs.

## What Changes

- Add an **Acquisition & Disposition Tax-Lot Ledger** (`AcquisitionLot`, `TaxDisposition`) supporting **partial-quantity sales** from multi-unit holdings (e.g., selling 5 of 20 ASEs without losing remaining 15-coin cost basis).
- Support **FIFO**, **LIFO**, and **Specific Identification** lot-selection methods (with receipt/serial attachment support per IRS Specific-ID substantiation rules).
- Add automatic **Short-Term (≤ 1 yr) vs. Long-Term (> 1 yr, IRC §408(m) 28% Collectibles Cap + configurable 3.8% NIIT)** estimated tax liability calculation.
- Add one-click **IRS Form 8949 & Schedule D Tax Packet** export (TurboTax/CPA-ready CSV + PDF summary) and **January 1st Annual Portfolio Snapshot** archive.
- Add informational **IRS Form 1099-B Reporting Awareness** notices when selling bulk reportable bullion formats.
- Gate full Form 8949 / Schedule D tax exports on `Unlimited` (`$19.99/mo`) and `Dedicated` tiers (or `BILLING_ENFORCE_TIERS=false`).

## Capabilities

### New Capabilities
- `tax-lot-accounting`: Lot-level acquisition & partial-quantity disposition ledger, FIFO/LIFO/Specific-ID matching, IRC §408(m) 28% collectibles & NIIT tax calculation, IRS Form 8949 / Schedule D CSV+PDF exports, Jan 1 annual snapshots, and 1099-B informational notices.

## Impact

- **Backend**: `AcquisitionLot`, `TaxDisposition`, and `AnnualTaxSnapshot` models; data migration seeding initial `AcquisitionLot` rows from existing `CollectionItem` purchase records; `/api/v1/tax/` endpoints; Celery Beat Jan 1 UTC snapshot task; CSV/PDF Form 8949 generator with CSV formula-injection protection.
- **Frontend (PWA)**: "Record Partial/Full Sale" modal on Item Detail, Lot Ledger tab, and **Tax Center** page (tax-year selector, method switcher, estimated collectibles tax breakdown, Form 8949 export, Jan 1 archive).
- **Billing**: Form 8949 / Schedule D export gated to `UNLIMITED`+.
