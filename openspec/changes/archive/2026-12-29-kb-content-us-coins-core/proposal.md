# Proposal: US coins: valid issues, mintages, finishes and 2026

## Why

Only about 22 percent of US pack rows have a mintage, gold and early series lump mints together, finish is not modeled, and most 2026 issues are missing. US coins are the core of the product and their primary sources are public.

## What Changes

- Add US mint facilities and the authoritative list of valid date, mint, design and finish combinations.
- Load sourced mintages for federal coinage.
- Add 2026 Semiquincentennial issues and record the end of circulating cent production.
- Add structured identification fields for each type.
- Use valid-issue data to check identifications.

## Capabilities

### New Capabilities

- `us-coinage-reference`: Reference data for United States coinage

### Modified Capabilities

None.

## Impact

- `data/corpus/` canonical tables and checklists, `catalog/us_circulating.py`, `catalog/reference_catalog.py`, `catalog/spot_checks.py`, intake feeds.

## Dependencies

- Requires `kb-foundation-1-canonical-corpus` and `kb-foundation-2-single-source-corpus`.
- Scheduled refresh uses `kb-foundation-6-knowledge-browser-and-stewardship` when available.
