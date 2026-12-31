# Proposal

## Why

Local OCR currently leaves high-value metadata on the table: full images are downscaled to 1280px, the top-45% slab-label crop is skipped whenever a year or hyphenated cert appears, stamped metallic serials (e.g., Geiger silver bar backs) fail without adaptive contrast, and COAs/banknotes/cards/slabs miss key fields (`mint_mark`, `strike_designation`, `color_designation`, `details_reason`, `surface_problems`, `variety`, `error_type`, `mintage`, `friedberg_number`, `pick_number`, and slab stickers). Even when `parse_ocr_numismatic_hints()` extracts fields like `mint_mark` or `variety`, `_merge_ocr_hints_into_parsed()` drops them and `ScanAddPage.tsx` never wires `cac_sticker` from identification results.

## What Changes

- **Multi-pass ROI & Adaptive OCR Preprocessing**:
  - Always run a high-resolution slab-label crop pass when slab cues are detected (do not skip just because a year was found).
  - Add a CLAHE + bilateral-filter preprocessing pass for stamped metallic serials (Geiger Edelmetalle, PAMP, Valcambi, assay bars) across all uploaded faces so back-of-bar serials are reliably captured.
  - Add targeted high-resolution ROI passes for banknote corners/seals, COA/edition blocks, and trading card footer/number regions.
- **Expanded Structured OCR Extraction**:
  - **Slabs**: Parse coin/card names against the static corpus, `mint_mark` across all label layouts, `strike_designation` (`FS`, `FB`, `FSB`, `FBL`, `FH`, `PL`, `DMPL`, `DPL`, `CAM`, `DCAM`, `UCAM`), `color_designation` (`RD`, `RB`, `BN`), `is_details_grade` + `details_reason` + `surface_problems` (`Cleaned`, `Whizzed`, `Questionable Color`, `Environmental Damage`, `Scratched`, `Holed`, `Genuine`, etc.), `variety` (`VAM`, `FS`, `DDO`, `DDR`, `RPM`), and `error_type` (`Off-Center`, `Broadstrike`, `Clipped Planchet`, `Die Crack`, `Cud`, etc.).
  - **Paper Bills**: Expand beyond US `[A-L]\d{8}[A-Z*]` to parse world banknote serials, star notes (`★`/`*`), `friedberg_number` (`Fr.`), `pick_number` (`Pick#` / `P-`), and series letters.
  - **COAs, Mintage & Cards**: Parse COA/packaging mintage (`Mintage: 2,500`, `Edition Limit: 5,000`, `142/500` numbered editions), COA authenticators (`PSA/DNA`, `JSA`, `UDA`, `Fanatics Authentic`, `U.S. Mint`), and alphanumeric trading card numbers/set codes/editions (`SWSH039`, `TG15/TG30`, `1st Edition`, `Refractor`).
- **Full Slab Sticker Understanding (`slab-sticker-verification`)**:
  - Add a reference knowledge base, OCR + OpenCV color/shape sticker detection, and market-impact/comp-query enrichment for secondary slab stickers: **CAC** (Green/Gold), **CMQ / CMQ-X**, **Eagle Eye Photo Seal (EEPS)**, **QA Check** (Standard/Gold), **MAC**, **MBA** (Silver/Gold/Black Diamond), **PWCC / Fanatics Collect Eye Appeal**, and **Fanatics Authentic / Goldin** seals.
- **End-to-End Field Routing & Merge Fixes**:
  - Update `_merge_ocr_hints_into_parsed()`, `identify_merge.py`, and `ScanAddPage.tsx` so every OCR-extracted field (including `mint_mark`, `strike_designation`, `color_designation`, `details_reason`, `surface_problems`, `variety`, `error_type`, `mintage`, `cac_sticker`, `slab_stickers`, `friedberg_number`, `pick_number`, `card_number`) flows cleanly into the review form and appraisal/comp searches without overwriting `USER`-locked values.

## Capabilities

### New Capabilities
- `slab-sticker-verification`: Reference taxonomy, OCR/CV sticker detection, market-value premium guidance, and comp-search enrichment for secondary coin and card slab stickers (CAC, CMQ, Eagle Eye Photo Seal, QA Check, MAC, MBA, PWCC/Fanatics Collect Eye Appeal, Fanatics Authentic).

### Modified Capabilities
- `vision-identification`: Multi-pass ROI/CLAHE OCR preprocessing, expanded structured extraction for slabs, banknotes, stamped bullion serials, COAs/mintage, cards, grade/surface modifiers, and complete OCR-to-form field routing.

## Impact

- **Backend**: `backend/apps/vision/ocr.py`, `backend/apps/vision/services.py`, `backend/apps/vision/identify_merge.py`, `backend/apps/catalog/models.py` (optional `slab_stickers` JSONField + migration), `backend/apps/catalog/reference_data/` (slab sticker rules/knowledge base), `backend/apps/valuation/` (comp query modifiers).
- **Frontend & Mobile**: `frontend/src/pages/ScanAddPage.tsx`, `frontend/src/components/valuation/GradingModifiersPanel.tsx`, `frontend/src/lib/onboardOcr.ts`, `mobile/src/services/nativeVision.ts`, `mobile/src/utils/barSerial.ts`.
- **Tests**: Unit and integration tests in `backend/tests/` and `frontend/src/__tests__/`.
