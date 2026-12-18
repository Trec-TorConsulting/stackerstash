# Proposal

## Why

A 75-item audit of live vault records against real-world market prices revealed four recurring valuation and parsing defects: (1) non-bullion/no-metal items receiving `SPOT_MELT` valuations, (2) fractional/gram weight parsing bugs (`0.001998 ozt` on 1.6g/1 oz rounds and `1 ozt` defaults on 1g silver cards), (3) impossible slab grades and series years (e.g., `OTHER MS70` on business-strike 2000-P quarters and `1991-O` on Barber Half Dollars) inflating or distorting AI estimates, and (4) `LOCAL_GUIDE` and `KEY_DATE_COLLECTIBLE` items (such as `1970-S Small Date` Lincoln cents and `1901-O` Barber Half Dollars) falling back to generic clad/common baselines.

## What Changes

- Guard `SPOT_MELT` valuation assignment and fallback so items with `metal_type == NONE` or `melt_value_unit <= 0` never receive `SPOT_MELT`.
- Fix fractional and gram weight parsing so explicit gram weights (e.g., `1.6g`, `1g` Finecards) and `1 oz` copper rounds are not overwritten with `1/500 ozt` (`0.001998 ozt`) or `1 ozt` defaults.
- Validate impossible slab grades (e.g., `MS70` on non-Tier-1 / business-strike classic/statehood issues) and impossible series years (e.g., Barber Half Dollars outside `1892-1915`) before valuation and AI estimation.
- Prevent `LOCAL_GUIDE` post-1964 clad shortcuts from overriding `is_key_date` or recognized key-date/semi-key varieties (e.g., `1970-S Small Date`), and add key/better-date guardrails so `KEY_DATE_COLLECTIBLE` items are not clamped to generic common-date prices.

## Capabilities

### New Capabilities

(None)

### Modified Capabilities

- `multi-source-appraisal-engine`: Add non-bullion `SPOT_MELT` guards, fractional/gram weight normalization fixes, impossible grade/year sanity checks, and key-date `LOCAL_GUIDE` bypass/override rules.

## Impact

- `backend/apps/valuation/services.py`
- `backend/apps/valuation/local_pricing.py`
- `backend/apps/catalog/fractional_metal.py`
- `backend/apps/catalog/weight_and_metal.py`
- `backend/apps/catalog/reference_data/value_drivers.py`
- Unit tests under `backend/tests/`
