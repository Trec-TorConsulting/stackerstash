# Design: Insurer Packets & Estate Survival Kit

## Context

`catalog-inventory` already stores labeled photos (`OBVERSE`, `REVERSE`, `SLAB_LABEL`, `ASSAY`, `RECEIPT`), `cert_number`, hierarchical `Container` (`location_notes`), and `valuation-analytics` stores market/melt values. Generating rich ZIP+PDF packets for hundreds of items can exceed standard HTTP request timeouts, so large exports need streaming or background job support.

## Goals / Non-Goals

- **Goals:**
  - Flag every active item whose `market_value` meets or exceeds the selected carrier's scheduling threshold (`$5,000` Collect Insure / `$10,000` Chubb / custom) and highlight missing `RECEIPT` or `OBVERSE`/`REVERSE` photos.
  - Produce a clean, human-readable **Spouse / Executor Liquidation Guide PDF** that a non-collector spouse can follow under stress.
  - Support **Date-of-Death Step-Up Basis** calculation using the specified date's `SpotPriceSnapshot` / `VaultValuationSnapshot` (or current FMV if historical date is unavailable, clearly marked).
- **Non-Goals:**
  - Automated insurance policy purchase or API submission to carriers.
  - Beneficiary "Dead Man's Switch" timed vault unlock (covered in P2 `emergency-access-nfc-tags-and-zk-vault`).

## Decisions

- **Carrier Presets:** Store built-in presets in code (`COLLECT_INSURE`: threshold `$5,000`, 60-day new-acquisition window; `HUGH_WOOD_ANA`: `$10,000`, 30-day window; `CHUBB`: `$10,000`, 90-day window; `HOMEOWNERS_RIDER`: `$2,500`, 30-day window), editable per vault via `InsurancePolicyProfile`.
- **ZIP Packet Layout:** `vault-insurance-packet-YYYYMMDD.zip` containing `00_Schedule_Summary.pdf`, `01_Scheduled_Items_Over_Threshold.csv`, `02_Full_Inventory.csv`, and `items/<item_id>_<slug>/{obverse,reverse,slab_label,receipt}.webp` (resolving filenames safely with slugification to prevent path traversal).
- **Estate Tiering Logic:** Classify items into *Tier 1 (Liquid Bullion)* when `collectibility_tier == 'BULLION'` or premium over melt `<= 15%`, and *Tier 2 (High-Premium Numismatics / Slabs / Cards)* otherwise, with clear red-flag warnings against pawn shops or melt-only buyers.
- **Memory-Safe Streaming:** Build ZIP archives using a temporary `SpooledTemporaryFile` / `FileResponse` so large photo bundles do not exhaust worker RAM.

## Risks / Trade-offs

- **PDF Generation Dependencies:** Server-side PDF rendering requires a lightweight library (e.g., `reportlab` or `weasyprint`). Prefer pure-Python `reportlab` to avoid heavy headless-Chromium/GTK system dependencies in Docker/K3s images.
