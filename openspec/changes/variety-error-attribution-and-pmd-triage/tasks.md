# Tasks

## 1. Backend Schema, Normalization & Indexes

- [x] 1.1 Add `sheldon_number`, `coneca_number`, `attribution_status`, `error_classification`, and `pmd_type` fields plus composite workspace-scoped B-tree indexes across all attribution columns (`fs_number`, `vam_number`, `overton_number`, `sheldon_number`, `coneca_number`, `breen_number`, `snow_number`, `error_classification`, `attribution_status`) on `CollectionItem` and generate migration.
- [x] 1.2 Implement canonical attribution code normalizer (`FS-101`, `VAM-14`, `O-101`, `S-1`, `DDO-001`) and wire into `ItemIn`, `ItemPatch`, `PATCH /grading/items/{item_id}/variety`, and `hydration.py` with `USER` provenance protection.
- [x] 1.3 Update `list_items` in `backend/apps/catalog/api.py` to support SQL filtering (`fs_number`, `vam_number`, `overton_number`, `sheldon_number`, `coneca_number`, `error_classification`, `attribution_status`, `has_attribution`), sorting, and `q` search across attribution columns.

## 2. Corpus Hygiene, Clean-Room Overlays & Triage Tree Data

- [x] 2.1 Strip `estimated_raw_value_range_usd` from `varieties_errors`, fixture packs, and `spot_checks.py`; normalize float year strings (`"1878.0"` -> `1878`); merge all 19 missing `us_spot_` varieties; add Overton (`O-*`) and Sheldon (`S-*`) starter rows.
- [x] 2.2 Fix `_series_matches()` in `backend/apps/catalog/spot_checks.py` to enforce token-boundary matching so `Buffalo Nickel` never matches `Gold Buffalo`.
- [x] 2.3 Author compact (<50 KB gzipped) clean-room schematic SVG die-marker zone metadata and declarative offline PMD vs. Mint Error triage decision tree JSON (`Error-Ref.com` clean-room taxonomy).

## 3. Web PWA Implementation (`frontend/`)

- [x] 3.1 Update `frontend/src/lib/api.ts` types and list query params for all new attribution/PMD fields.
- [x] 3.2 Build `DieMarkerOverlay` (clean-room SVG schematic + zoom loupe) and `PmdTriageWizard` components; wire into `ScanDetailsForm.tsx`, `ScanAddPage.tsx`, `ItemDetailPage.tsx`, and `NumismaticSpecsCard.tsx`.
- [x] 3.3 Add direct editable attribution code inputs and dedicated attribution/PMD filters & sort options to `CollectionFilterModal.tsx` and `CollectionPage.tsx`.

## 4. Native Mobile Implementation (`mobile/`)

- [x] 4.1 Update `mobile/src/services/api.ts` and `mobile/src/utils/itemSpecs.ts` to expose `spot_checks`, `variety_candidates`, and all attribution/PMD fields.
- [x] 4.2 Add attribution inputs, die-marker schematic overlay, and offline PMD triage wizard to `ScanReviewScreen.tsx`, `ItemFormModal.tsx`, and `ItemDetailScreen.tsx`.
- [x] 4.3 Add attribution/error/PMD filter and sort controls to `FilterModal.tsx` and `VaultHomeScreen.tsx`.

## 5. Verification & Portability

- [x] 5.1 Add backend tests verifying migrations, index presence, code normalization, SQL filter/sort/search, `USER` provenance protection, `_series_matches()` boundary fix, integer years, absence of static USD prices, and presence of all 36 `us_spot_` rows + Overton/Sheldon rows.
- [x] 5.2 Add frontend Vitest and mobile Jest tests for `DieMarkerOverlay`, `PmdTriageWizard`, Confirm Variety persistence, and filter/sort controls.
- [x] 5.3 Document exact Postgres/Drizzle column definitions and index mappings for `api-ts/` parity.
