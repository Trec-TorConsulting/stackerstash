# Tasks

## 1. Slab Sticker Knowledge Base & Persistence

- [x] 1.1 Create `backend/apps/catalog/reference_data/slab_stickers.json` (and compile into static corpus chunks if applicable) defining `CAC` (Green/Gold), `CMQ` / `CMQ-X`, `Eagle Eye Photo Seal`, `QA Check` (Standard/Gold), `MAC`, `MBA` (Silver/Gold/Black Diamond), `PWCC` / `Fanatics Collect` Eye Appeal, `Fanatics Authentic`, and `Goldin` seals with market-impact tier, eligible graders, and collector guidance; verify with corpus schema/integrity tests.
- [x] 1.2 Add `slab_stickers` (`JSONField`, default `list`) to `Item` in `backend/apps/catalog/models.py`, create Django migration, expose in serializers/API responses, and keep `cac_sticker` synchronized; verify with model/serializer unit tests.

## 2. Multi-Pass ROI & CLAHE OCR Preprocessing

- [x] 2.1 Update `extract_text_from_images()` and `_preprocess_slab_label_crop()` in `backend/apps/vision/ocr.py` so high-resolution slab-label OCR runs whenever slab cues appear (without skipping when a year is present), within the existing `deadline` budget; verify with unit tests on slab label crops.
- [x] 2.2 Add a bilateral-filtered CLAHE preprocessing pass (`cv2.bilateralFilter` + `cv2.createCLAHE`) in `backend/apps/vision/ocr.py` triggered by bullion/assay/Geiger cues across all uploaded faces, plus targeted corner/footer ROI crops for banknote/COA/card text; verify Geiger back-of-bar serial extraction with unit tests.

## 3. Expanded Structured OCR & Visual Sticker Detection

- [x] 3.1 Extend `parse_ocr_numismatic_hints()` in `backend/apps/vision/ocr.py` to parse `strike_designation` (`FS`, `FB`, `FSB`, `FBL`, `FH`, `PL`, `DMPL`, `DPL`, `CAM`, `DCAM`, `UCAM`), `color_designation` (`RD`, `RB`, `BN`), `is_details_grade`, `details_reason`, `surface_problems`, `variety` (`VAM`, `FS`, `DDO`, `DDR`, `RPM`), `error_type`, and broader `mint_mark` + static-corpus coin/series matching; verify with unit tests.
- [x] 3.2 Extend `parse_ocr_numismatic_hints()` for world/US banknote serials, star notes, `friedberg_number`, and `pick_number`; COA `mintage`, numbered edition ratios (`X/Y`), and authenticators; and alphanumeric trading card numbers (`SWSH039`, `TG15/TG30`), `set_code`, `card_edition`, and `rarity`; verify with unit tests covering coin-vs-card-vs-COA disambiguation.
- [x] 3.3 Implement secondary slab sticker detection in `backend/apps/vision/` combining OCR text cues and bounded OpenCV border HSV/contour heuristics (for CAC Green/Gold beans, QA, MBA) outside the central coin/card region; verify with unit tests on synthetic/fixture slab images.

## 4. End-to-End Field Routing, Comp Enrichment & UI Wiring

- [x] 4.1 Update `_merge_ocr_hints_into_parsed()` in `backend/apps/vision/services.py` and `MERGE_FIELDS` / `LABEL_FIELDS` in `backend/apps/vision/identify_merge.py` so `mint_mark`, `strike_designation`, `color_designation`, `is_details_grade`, `details_reason`, `surface_problems`, `variety`, `error_type`, `mintage`, `friedberg_number`, `pick_number`, `card_number`, `set_code`, `cac_sticker`, and `slab_stickers` flow through without overwriting `USER`-locked fields; verify with backend merge tests.
- [x] 4.2 Update `frontend/src/pages/ScanAddPage.tsx` and `frontend/src/components/valuation/GradingModifiersPanel.tsx` to map all returned OCR/sticker fields (`cac_sticker`, `slab_stickers`, `strike_designation`, `color_designation`, `details_reason`, `surface_problems`, `mint_mark`, `variety`, `error_type`, `mintage`, `friedberg_number`, `pick_number`) and display sticker market-impact guidance; verify with Vitest component tests.
- [x] 4.3 Update marketplace comp query builders in `backend/apps/valuation/` to append high-impact sticker qualifiers (`CAC`, `CAC Gold`, `CMQ`, `Eagle Eye`, `QA`, `MBA`) and `Details`/error/variety qualifiers when present; verify with valuation/comp query unit tests.
