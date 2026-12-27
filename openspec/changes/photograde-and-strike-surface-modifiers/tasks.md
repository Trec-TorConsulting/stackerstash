# Tasks

## 1. Backend Schema, Backfill & Guardrails

- [x] 1.1 Add `numeric_grade`, `photograde_user_grade`, `strike_designation`, `color_designation`, `is_details_grade`, `details_reason`, `surface_problems`, `cac_sticker`, `eye_appeal_tier`, and `slab_generation` columns + composite workspace-scoped indexes on `CollectionItem`.
- [x] 1.2 Write deterministic backfill migration parsing existing `grade`/`estimated_grade` strings into `numeric_grade`, `is_details_grade`, `details_reason`, `strike_designation`, `color_designation`, and `slab_generation` without modifying original text.
- [x] 1.3 Implement `DESIGNATION_ELIGIBILITY` series validation map in `grading.py` and expose it via reference API; enforce in `ItemIn`/`ItemPatch` and suppress straight-grade premiums in valuation when `is_details_grade` is true.
- [x] 1.4 Add SQL filter & sort support for `numeric_grade`, `strike_designation`, `color_designation`, `is_details_grade`, `details_reason`, `cac_sticker`, `eye_appeal_tier`, and `slab_generation` in `list_items`.

## 2. Clean-Room Photograde Vector Plates

- [x] 2.1 Author clean-room SVG wear-progression plates (`AG-3`..`MS-63`) and ANA-aligned high-point wear checklists for major U.S. coin series with optional `cc0_photo_url` + attribution slot.

## 3. Web PWA (`frontend/`)

- [x] 3.1 Build `PhotogradeComparisonModal` / inline panel pairing user obverse/reverse photos with interactive wear-progression plates and high-point toggles.
- [x] 3.2 Add series-filtered strike/color/CAC/eye-appeal/Details multi-problem chips to `ScanDetailsForm.tsx`, `ItemDetailPage.tsx`, and `EstimatedGradeCard.tsx`.
- [x] 3.3 Add numeric grade sort and modifier/Details/CAC filters to `CollectionFilterModal.tsx` and `CollectionPage.tsx`.

## 4. Native Mobile (`mobile/`)

- [x] 4.1 Build Mobile `PhotogradeCompareScreen` and `EstimatedGradeCard` parity inside `ItemDetailScreen.tsx`.
- [x] 4.2 Add structured modifier/Details chips (with series guardrails) to `ScanReviewScreen.tsx` and `ItemFormModal.tsx`, plus numeric grade sort and filters in `FilterModal.tsx`.

## 5. Verification

- [x] 5.1 Add backend tests for migration/backfill parsing, numeric sorting, series-eligibility HTTP 400 validation, multi-problem Details valuation suppression, and composite index presence.
- [x] 5.2 Add frontend Vitest and mobile Jest tests for Photograde milestone selection, series chip filtering, and Details flag persistence.
- [x] 5.3 Document Postgres/Drizzle schema mappings for `api-ts/` parity.
