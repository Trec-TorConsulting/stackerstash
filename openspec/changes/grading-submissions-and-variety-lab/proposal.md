# Proposal

## Why

Stackers Stash already estimates raw-to-slab **Grading ROI**, but once a collector decides to submit raw coins, banknotes, or trading cards for encapsulation, there is no workflow to track the submission lifecycle (`PREPPING` → `SHIPPED` → `GRADING` → `RETURNED`), roll grading/shipping/variety fees into true item cost basis, or tap-verify PCGS Gold Shield NFC chips. Meanwhile, specialist numismatists and paper currency collectors need structured die-variety attribution (`VAM #`, `FS #`, `Overton #`, `Error Type`), automated Fancy Serial / Star Note OCR detection during Vision Scan, and Pick/Friedberg catalog fields.

## What Changes

- Add an end-to-end **Grading Submission Batch Tracker** (`PCGS`, `NGC`, `PMG`, `PCGS_BANKNOTE`, `CACG`, `ANACS`, `PSA`, `BGS`, `CGC`, `SGC`) to group raw/crossover items into batches, record service tier, per-item grading/variety fees, and insured shipping, generate printable packing lists, track status transitions (`PREPPING` → `SHIPPED` → `RECEIVED` → `GRADING` → `QC` → `ENCAPSULATED` → `RETURNED`), and **transition returned items to certified slabs while rolling allocated fees into True Cost Basis**.
- Add **PCGS Gold Shield NFC Tap Read** support (Web NFC / native mobile NFC) to read NDEF cert URLs and auto-verify/lookup PCGS slabs in one tap.
- Extend `numismatic-specs-enrichment` with structured die-variety & error attribution fields (`vam_number`, `fs_number`, `breen_number`, `overton_number`, `snow_number`, `error_type`) and optional loupe macro-photo diagnostic pins.
- Extend `banknote-specs-and-catalog` with automated **Fancy Serial & Star Note OCR Detection** during Vision Scan/intake (detecting Star `*`, Radar, Repeater, Solid, Binary, Ladder, Low `<1000` serials) alongside `pick_number` and `friedberg_number` fields.

## Capabilities

### New Capabilities
- `grading-submission-tracker`: Multi-service grading submission batch lifecycle, printable packing slips, fee allocation and cost-basis roll-up on return, turnaround tracking, and PCGS Gold Shield NFC tap verification.

### Modified Capabilities
- `numismatic-specs-enrichment`: Structured die-variety (`VAM`, `FS`, `Breen`, `Overton`, `Snow`) and mint-error attribution fields plus diagnostic reference links.
- `banknote-specs-and-catalog`: Dedicated `pick_number` / `friedberg_number` fields and automated OCR Fancy Serial & Star Note rarity classification during Vision Scan.

## Impact

- **Backend**: `GradingSubmissionBatch` & `GradingSubmissionLine` models; fee roll-up service updating `CollectionItem` (`grading_service`, `grade`, `cert_number`, `purchase_price` / `AcquisitionLot.fees`); `NumismaticSpecs` & `BanknoteSpecs` schema extensions; fancy serial classifier integrated into Vision OCR pipeline.
- **Frontend (PWA) & Native**: **Submissions** page (batch builder, status pipeline, return-grade entry modal), Variety Attribution section on Item Detail, Fancy Serial badges on Banknote intake, and NFC tap reader button.
- **Billing**: Free/Plus (1 active batch); `UNLIMITED`, `DEALER_PRO`, and `DEDICATED` (canonical tiers from `dealer-buy-desk-consignment-and-crm`) get unlimited bulk batches + fee roll-up. Available on `PERSONAL` or `SHOP` workspaces.
