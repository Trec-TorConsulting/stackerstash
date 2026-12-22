# Tasks

## 1. Fix 1 — Non-Bullion SPOT_MELT Guard
- [x] 1.1 Guard `SPOT_MELT` fallback in `backend/apps/valuation/services.py` (`reconcile_valuation` and `refresh_item_melt_from_latest_spot`) so `metal_type == NONE` or `melt_value_unit <= 0` never gets `SPOT_MELT`.
- [x] 1.2 Add unit test verifying a `NO-METAL` `NGC MS 65` nickel never receives `SPOT_MELT`.

## 2. Fix 2 — Fractional & Gram Weight Normalization
- [x] 2.1 Update `backend/apps/catalog/fractional_metal.py` and `backend/apps/catalog/weight_and_metal.py` to parse explicit decimal gram weights (e.g. `1.6g`) and prevent `1 oz` copper / `1.6g` rounds from being overwritten with `1/500_OZ_T` (`0.002 ozt`).
- [x] 2.2 Add unit tests for `1.6g` silver round, `1 Oz .999 Copper` round, and `1g` silver Finecard weight preservation.

## 3. Fix 3 — Impossible Grade & Series-Year Sanity Checks
- [x] 3.1 Add classic US series year-range validation and impossible `TIER_3`/`OTHER` `MS70` business-strike detection in `backend/apps/catalog/reference_data/value_drivers.py` and wire into `backend/apps/valuation/services.py`.
- [x] 3.2 Add unit tests covering `1991-O Barber Half Dollar` year warning and `2000-P` `OTHER MS70` capping.

## 4. Fix 4 — Key-Date & Variety Protection in Local Pricing
- [x] 4.1 Update `backend/apps/valuation/local_pricing.py` so `is_key_date` or key-date varieties (e.g. `1970-S Small Date`) bypass `_is_post_1964_clad_us_coin`.
- [x] 4.2 Add unit test verifying `1970-S Small Date Lincoln Memorial Cent` is not priced at generic clad cent `$2.50`.

## 5. Verification, GitHub PR & Deploy
- [x] 5.1 Run backend pytest suite for valuation and catalog tests.
- [x] 5.2 Create feature branch, commit, push, open PR, and merge to `main`.
- [x] 5.3 Build, bump chart tag, and deploy to K3s `stackerstash` namespace.
