# Proposal: More varieties, overlays, grade guides and alterations

## Why

Gold, Seated, Barber and world varieties are absent, several attribution systems have no support, overlays and grade guides cover few series, and bullion surface issues and altered collectibles are undocumented.

## What Changes

- Extend verified varieties to more US series and selected world series, with additional attribution systems.
- Add measured marker overlays.
- Extend grade guides to more series and add photographs.
- Document bullion surface issues and altered collectibles.

## Capabilities

### New Capabilities

- `coin-attribution-expansion`: Extended attribution, visual guides and surface and alteration references

### Modified Capabilities

- `raw-item-grade-estimation`: Allow licensed photographs in grade comparison
- `variety-error-triage`: Size overlay delivery for measured data

## Impact

- `data/corpus/die_marker_overlays.json`, `photograde_plates.json`, `catalog/attribution.py`, `catalog/reference_data/grading.py`, client attribution and photograde components.

## Dependencies

- Requires `kb-content-varieties-errors-core`. Photographs reuse the licensing manifest from `kb-foundation-4-visual-reference-index`. World varieties need `kb-content-world-coins-core`.
