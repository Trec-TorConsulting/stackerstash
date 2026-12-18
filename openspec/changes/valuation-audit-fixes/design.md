# Design

## Context
A 75-item random audit of `Tobey's Vault` exposed four distinct failure modes across weight normalization, `LOCAL_GUIDE` matching, slab/year validation, and `SPOT_MELT` fallback.

## Goals / Non-Goals
- **Goals:**
  - Prevent `SPOT_MELT` from ever being assigned to `metal_type == NONE` or zero-melt items.
  - Fix decimal-gram parsing (e.g., `1.6g`) and prevent `1 oz` copper or `1g` silver card items from falling into `1/500_OZ_T` (`0.001998 ozt` fine) or `1 ozt` defaults.
  - Detect and cap/flag impossible slab grades (`OTHER MS70` on business-strike US coins) and out-of-range series years (`Barber Half Dollar` outside `1892-1915`).
  - Prevent `_is_post_1964_clad_us_coin` in `local_pricing.py` from overriding `is_key_date` or key-date varieties like `1970-S Small Date`.
- **Non-Goals:**
  - Rewriting external price guide APIs or performing bulk live re-appraisal of all 220 production items during migration (that can be triggered separately via the app's re-appraise action).

## Decisions
1. **Non-bullion `SPOT_MELT` guard (`backend/apps/valuation/services.py`):**
   - In `reconcile_valuation` and `refresh_item_melt_from_latest_spot`, only allow `SPOT_MELT` when `item.metal_type != NONE` and `melt_val > 0`.
2. **Fractional & gram weight parsing (`backend/apps/catalog/fractional_metal.py`, `backend/apps/catalog/weight_and_metal.py`):**
   - Add decimal-gram matching (e.g. `1.6g`, `1.5g`, `2g`, etc.) before troy-ounce fraction matching, and guard `1/500` regex so it only matches when `1/500` is actually present and never overrides explicit `1 oz` / `1.6g` weights.
3. **Impossible grade & series-year sanity checks (`backend/apps/catalog/reference_data/value_drivers.py`, `backend/apps/valuation/services.py`):**
   - Add a `SERIES_YEAR_RANGES` map for classic US series (e.g., Barber Half Dollar `1892-1915`, Morgan Dollar `1878-1921`, Peace Dollar `1921-1935`, Capped Bust Half `1807-1839`, etc.) and flag mismatches in `valuation_drivers`.
   - Flag `OTHER` / `TIER_3` `MS70`/`PR70` on modern business-strike US coins so they are capped to raw circulating/uncirculated baselines rather than Tier-1 MS70 multiples.
4. **Key-date bypass in `local_pricing.py` (`backend/apps/valuation/local_pricing.py`):**
   - Skip `_is_post_1964_clad_us_coin` shortcut whenever `item.is_key_date` is True, `item.variety` is non-empty, or title/notes match a known key-date variety (e.g. `small date`, `double die`, `doubled die`, `no s`, `wide am`, `close am`).
