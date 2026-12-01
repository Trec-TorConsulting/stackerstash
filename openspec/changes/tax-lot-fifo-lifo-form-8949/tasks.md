# Tasks

## 1. Tax-lot data model & migration

- [ ] 1.1 Add `AcquisitionLot`, `TaxDisposition`, `LotAllocation`, and `AnnualTaxSnapshot` models with migrations
- [ ] 1.2 Write data migration/backfill creating initial `AcquisitionLot` rows from existing `CollectionItem` purchase/quantity fields; verify idempotency

## 2. Lot matching engine & Tax API

- [ ] 2.1 Implement `FIFO`, `LIFO`, and `SPECIFIC_ID` allocation engine with partial-quantity `CollectionItem.quantity` sync and `SOLD` transition on zero remaining
- [ ] 2.2 Implement IRC §408(m) Short-Term vs. Long-Term (28% cap) + optional 3.8% NIIT calculation and `UNKNOWN_TERM` handling; verify unit tests
- [ ] 2.3 Implement `/api/v1/tax/lots`, `/api/v1/tax/dispose`, `/api/v1/tax/summary?year=YYYY`, `/api/v1/tax/form-8949/export` (CSV + ReportLab PDF, formula-safe, `UNLIMITED`+ gated), and Jan 1 Celery Beat snapshot task

## 3. Frontend Tax Center & Partial Sale UX

- [ ] 3.1 Build "Record Sale / Partial Disposition" modal on Item Detail with FIFO/LIFO/Specific-ID selector and 1099-B informational notice
- [ ] 3.2 Build **Tax Center** page with tax-year switcher, Short/Long-Term collectibles summary, Jan 1 snapshot archive, and Form 8949 CSV/PDF downloads
- [ ] 3.3 Run backend pytest and frontend vitest/build checks
