# Proposal

## Why

Stackers Stash currently offers only a generic "Print Report" for inventory. Specialty collectibles insurers (`Collectibles Insurance Services`, `Hugh Wood / ANA Plan`, `Chubb Valuable Articles`) enforce `$5,000–$10,000` single-item scheduling thresholds requiring cert numbers, purchase invoices, and obverse/reverse photos, plus 30-to-90-day reporting windows on new acquisitions. Simultaneously, surviving spouses and estate executors routinely lose 20–50% of estate value at pawn shops because no competitor generates a plain-English liquidation playbook or Date-of-Death Step-Up Basis valuation report.

## What Changes

- Add an **Insurance Compliance Center** with carrier presets (`Collect Insure`, `Hugh Wood / ANA`, `Chubb`, `Homeowners Rider`), configurable policy limit and itemization threshold (`$5,000` / `$10,000` / custom), automatic **Scheduled Items Appendix** flagging items exceeding the threshold, and **30/90-day Acquisition & Coverage Limit Alerts**.
- Add a one-click **Insurer-Ready Claim & Underwriting Packet** export generating a timestamped PDF summary + organized ZIP archive containing high-res obverse/reverse/slab/receipt photos and cert verification URLs.
- Add an **Estate & Heir Survival Kit** generating:
  - A plain-English **"Spouse / Executor Liquidation Guide" PDF** automatically splitting the vault into *Tier 1: Liquid Bullion (never sell below X% of spot)* vs. *Tier 2: High-Premium Numismatics / Slabs / Cards (do not take to pawn shops — obtain 3 bids)*, listing exact Container/Safe locations, live spot QR links, and the owner's trusted LCS/attorney/CPA contacts.
  - A **Date-of-Death Step-Up Cost Basis Report** (PDF + CSV) computing Fair Market Value as of a specified valuation date for estate executors and CPAs.
- Gate full ZIP/PDF Insurance & Estate Packets on `Unlimited` (`$19.99/mo`) and `Dedicated` tiers (keeping basic Print Report on all tiers).

## Capabilities

### New Capabilities
- `insurer-and-estate-packets`: Carrier-preset insurance scheduling compliance, bundled photo/receipt ZIP+PDF claim packets, acquisition coverage alerts, plain-English Spouse/Executor Liquidation Guide PDF, and Date-of-Death Step-Up Basis valuation reports.

### Modified Capabilities
- `catalog-inventory`: Extend export/report capabilities to support carrier-specific insurance scheduling metadata and receipt/photo packet bundling without altering core item CRUD.

## Impact

- **Backend**: `InsurancePolicyProfile` & `EstateContactSheet` models; WeasyPrint/ReportLab PDF + streaming `zipfile` packet builder; Celery/async export job for large vaults; `/api/v1/reports/insurance-packet` and `/api/v1/reports/estate-kit` endpoints.
- **Frontend (PWA)**: New **Insurance & Estate** tab/page under Collection/Reports with carrier preset selector, threshold flags, trusted contact editor, and packet download triggers.
- **Billing**: Gated to `UNLIMITED`+ (or `BILLING_ENFORCE_TIERS=false`).
