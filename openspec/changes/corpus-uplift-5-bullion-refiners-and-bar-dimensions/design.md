# Design

## Approach
Keep `data/corpus/bullion_refiners.csv` as the single source of truth (syncing fallback copy in `backend/apps/catalog/reference_data/bullion_refiners.csv` for Docker images that only copy `backend/`). Upgrade `lookup_refiner_stamp()` to build a cached row index scoring `refiner_name` + `ocr_keywords` + `metal` + `weight_value`/`weight_unit` so private mints, element bars, and fractional assay cards all resolve `refiner_id`, `canonical_name`, `refiner_accreditation`, `standard_purity`, and `bar_dimensions_mm` deterministically.
