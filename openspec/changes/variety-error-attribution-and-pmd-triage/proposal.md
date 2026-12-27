# Proposal

## Why

Collectors identify high-value die varieties and mint errors using standardized catalogs (`FS`, `VAM`, `Overton`, `Sheldon`, `CONECA`, `Breen`, `Snow`) and physical die markers, while beginners routinely confuse post-mint damage (PMD) and mechanical doubling with true mint errors. Today, `CollectionItem` carries unindexed `variety`, `vam_number`, `fs_number`, `breen_number`, `overton_number`, `snow_number`, and `error_type` columns, cannot filter or sort by them in `list_items`, lacks `sheldon_number`, `coneca_number`, and structured PMD/attribution classification columns, and discards scan spot-check findings instead of persisting confirmed attributions. Meanwhile, `varieties_errors.json` is missing 19 of 36 `us_spot_` varieties, contains Excel float years (`"1878.0"`), omits Overton/Sheldon rows, leaks static USD price ranges (`Estimated_Raw_Value_Range_USD`) that violate the facts-only policy, and provides no visual die-marker overlays, interactive PMD triage tree, or mobile UI parity.

## What Changes

- **Indexed per-item attribution schema (`CollectionItem`):** Add dedicated typed, indexed columns (`sheldon_number`, `coneca_number`, `attribution_status`, `error_classification`, `pmd_type`) with composite `(workspace, <field>)` B-tree indexes across all attribution columns (`fs_number`, `vam_number`, `overton_number`, `sheldon_number`, `coneca_number`, `breen_number`, `snow_number`, `error_classification`, `attribution_status`), canonical uppercase code normalization on write, and full SQL filter/sort/search support in `list_items`.
- **Clean-room schematic die-marker overlays:** Replace text-only variety prompts with lightweight (<50 KB offline) clean-room SVG clock-face/zone overlays paired with an interactive zoom loupe on the user's captured photo—requiring zero copyrighted reference photography.
- **Interactive PMD vs. Mint Error triage decision tree:** Ship a guided offline decision tree (Error-Ref.com clean-room taxonomy covering true doubled dies, broadstrikes, off-center strikes, wrong planchets, cuds vs. dryer coins, vise jobs, plating blisters, machine doubling, die deterioration, spooned edges, and altered dates/mintmarks) inside both Scan & Add and Item Detail, persisting outcomes directly to `attribution_status`, `error_classification`, and `pmd_type`.
- **Corpus hygiene & completeness fixes:** Merge all 19 missing `us_spot_` varieties into the compiled `varieties_errors` table, normalize `"1878.0"` float years to integers, seed Overton (`O-*`) and Sheldon (`S-*`) starter varieties, strip `Estimated_Raw_Value_Range_USD` from static corpus outputs and API responses, and fix `_series_matches()` so `Buffalo Nickel` never matches `Gold Buffalo`.
- **Full Web PWA & Native Mobile parity:** Expose attribution inputs, normalized search/filters/sorting, SVG die-marker overlays, and PMD triage on Web (`ScanDetailsForm`, `ItemDetailPage`, `CollectionFilterModal`) and Mobile (`ScanReviewScreen`, `ItemFormModal`, `ItemDetailScreen`, `FilterModal`).

## Capabilities

### New Capabilities
- `variety-error-triage`: Clean-room schematic die-marker overlays, zoom loupe checkpoints, and interactive PMD vs. Mint Error triage decision tree backed by normalized attribution catalog records.

### Modified Capabilities
- `coin-spotter-guide`: Remove static USD price ranges from compiled variety rows and spot checks, fix missing `us_spot_` rows and float years, add Overton/Sheldon starter rows, and fix series matching false positives.
- `catalog-inventory`: Add indexed attribution columns (`sheldon_number`, `coneca_number`, `attribution_status`, `error_classification`, `pmd_type`), composite `(workspace, <field>)` indexes across all attribution fields, canonical code normalization, and SQL filter/sort/search support.
- `numismatic-specs-enrichment`: Extend structured die-variety and error attribution metadata and provenance preservation to cover Sheldon, CONECA, structured error classification, and PMD triage outcomes.

## Impact

- **Backend:** `backend/apps/catalog/models.py` + migration (additive nullable/defaulted columns + composite indexes), `backend/apps/catalog/api.py`, `backend/apps/catalog/spot_checks.py`, `backend/apps/catalog/hydration.py`, `backend/apps/grading/api.py`, compiled reference corpus rows.
- **Database / Portability:** Standard Postgres/SQLite B-tree indexes and `VARCHAR`/enum-constrained fields compatible with Drizzle/TypeScript (`api-ts/`).
- **Web PWA (`frontend/`):** `ScanDetailsForm.tsx`, `ScanAddPage.tsx`, `ItemDetailPage.tsx`, `NumismaticSpecsCard.tsx`, `CollectionFilterModal.tsx`, new clean-room SVG overlay & PMD triage components.
- **Native Mobile (`mobile/`):** `services/api.ts`, `utils/itemSpecs.ts`, `ScanReviewScreen.tsx`, `ItemFormModal.tsx`, `ItemDetailScreen.tsx`, `FilterModal.tsx`, mobile triage/overlay screens.
- **Non-breaking:** All new columns are additive with safe defaults (`""` / `"UNCHECKED"` / `"NONE"`); existing `USER`-locked fields remain untouched.
