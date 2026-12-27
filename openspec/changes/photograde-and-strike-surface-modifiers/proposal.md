# Proposal

## Why

Collectors need reliable raw-grade estimation and structured strike/surface modifier tracking before paying third-party grading fees. Today, `CollectionItem` stores unindexed string fields (`grade`, `estimated_grade`) that sort alphabetically (`AU-58` before `F-12`, `MS-65` before `MS-7`), lacks dedicated indexed columns for numeric grade, strike designation (`FS`, `FB`, `FSB`, `FBL`, `FH`, `DMPL`, `PL`, `CAM`, `DCAM`, `UCAM`), copper color (`RD`, `RB`, `BN`), Details/Problem flags (`CLEANED`, `SCRATCHED`, `ENVIRONMENTAL_DAMAGE`, etc.), `cac_sticker`, `eye_appeal_tier`, and `slab_generation`, and hides `slab_designation` on raw coins as free text only. Neither Web nor Mobile provides a side-by-side Photograde wear comparison (`AG-3` through `MS-63`) with high-point wear overlays, nor series-eligibility guardrails preventing impossible designations (such as `FB` on a Lincoln Cent).

## What Changes

- **Indexed per-item grading & modifier columns (`CollectionItem`):** Add `numeric_grade` (`DecimalField(4, 1)` covering Sheldon/PMG `1`–`70` and TCG `1.0`–`10.0`), `photograde_user_grade`, `strike_designation`, `color_designation`, `is_details_grade`, `details_reason`, `surface_problems` (`JSONField` list for simultaneous multi-problem flags), `cac_sticker`, `eye_appeal_tier`, and `slab_generation`, with composite workspace-scoped B-tree indexes across `(workspace, numeric_grade)`, `(workspace, strike_designation)`, `(workspace, color_designation)`, `(workspace, is_details_grade, details_reason)`, `(workspace, cac_sticker)`, `(workspace, grade)`, and `(workspace, estimated_grade)`.
- **Side-by-side Photograde comparison (Web & Mobile):** Place the user's captured obverse/reverse photo directly beside clean-room vector wear-progression plates (`AG-3`, `G-4`, `VG-8`, `F-12`, `VF-20`, `XF-40`, `AU-50`, `MS-63`) highlighting ANA-standard high-point wear zones per series, with a pluggable asset slot for verified CC0/public-domain museum photography (Smithsonian NNC / ANS).
- **Series-eligibility designation guardrails:** Validate strike and color modifiers deterministically against coin series (e.g., `FS` for Jefferson Nickels, `FB`/`FSB` for Mercury/Roosevelt Dimes, `FBL` for Franklin Halves, `FH` for Standing Liberty Quarters, `DMPL`/`DPL`/`PL` for Morgan/eligible dollars, `RD`/`RB`/`BN` for copper/bronze coinage) for both raw and slabbed coins.
- **Details/Problem valuation safety:** Support multiple simultaneous surface problems in `surface_problems` alongside the primary indexed `details_reason` column; flagging `is_details_grade = true` automatically suppresses straight-grade MS/PF price-guide premiums in valuation.

## Capabilities

### Modified Capabilities
- `raw-item-grade-estimation`: Add side-by-side Photograde wear-progression comparison with clean-room vector plates and high-point overlays, series-validated strike/color modifier chips, multi-problem Details flags with valuation suppression, and Mobile parity.
- `catalog-inventory`: Add indexed grading, strike, color, Details/problem, CAC sticker, eye-appeal, and slab-generation columns on `CollectionItem`, composite indexes, numeric grade sorting, and SQL filtering.

## Impact

- **Backend:** `backend/apps/catalog/models.py` + migration/backfill (parsing existing `grade`/`estimated_grade` into `numeric_grade`, `strike_designation`, `color_designation`, `is_details_grade`, `details_reason`), `backend/apps/catalog/api.py`, `backend/apps/catalog/reference_data/grading.py`, `backend/apps/valuation/` Details valuation guard.
- **Web PWA (`frontend/`):** New `PhotogradeComparisonModal`/`Panel` & series vector wear plates, structured modifier chips in `ScanDetailsForm.tsx`, `ItemDetailPage.tsx`, `EstimatedGradeCard.tsx`, `CollectionFilterModal.tsx`.
- **Native Mobile (`mobile/`):** New `PhotogradeCompareScreen` / `EstimatedGradeCard` parity, structured modifier/Details controls in `ScanReviewScreen.tsx` and `ItemFormModal.tsx`, numeric grade sorting/filtering in `FilterModal.tsx`.
