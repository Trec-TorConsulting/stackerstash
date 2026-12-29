# Proposal: Fix rules that corrupt metal or identity

## Why

Substring and unscoped rules rewrite what an item is. Half cents and quarter eagles can become 90% silver, a 1966 Canadian quarter loses its silver, every FS-901 is labeled Wounded Eagle, and "FS-101" parses as Full Steps. These errors flow into melt value and identification.

## What Changes

- Resolve denominations as whole terms before applying composition rules.
- Scope composition overrides to the right country, denomination, era and finish, and keep precious-metal collector issues.
- Scope variety code rules to their series and year, and accept modern Morgan and Peace years.
- Parse grade modifiers without confusing catalog codes.
- Fix refiner, purity and weight parsing and stop defaulting unknown metal to gold.
- Select physical profiles by metal, size and era, and fix the counterfeit alert key mismatch.
- Repair items already altered by these rules.

## Capabilities

### New Capabilities

- `identity-rule-safety`: Guards on deterministic rules that set metal, weight or attribution

### Modified Capabilities

None.

## Impact

- `catalog/reference_data/constants.py`, `value_drivers.py`, `grading.py`, `refiners.py`, `authentication.py`.
- `catalog/weight_and_metal.py`, `us_circulating.py`, `fractional_metal.py`, `spot_checks.py`, `reference_catalog.py`, `hydration.py`.
- Client designation and attribution helpers in `frontend/src/lib` and `mobile/src/utils`.

## Dependencies

- Covers audit fix 5 and the counterfeit alert key mismatch.
- Reuses the repair log from `kb-fix-1-purge-synthetic-corpus` for item repair. The rule fixes themselves are independent.
