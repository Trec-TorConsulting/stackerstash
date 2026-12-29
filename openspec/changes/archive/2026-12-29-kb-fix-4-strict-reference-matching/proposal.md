# Proposal: Strict reference matching

## Why

Loose lookups copy facts from the wrong record onto items. Unknown mints fall back to Philadelphia, the last duplicate row wins, cards match on name alone, and a $1 star note lookup can return a $10 or $100 run.

## What Changes

- **BREAKING** Match coin records only on the exact series, year and mint, and return nothing when several records conflict.
- Treat a blank mint on a dated variety as no mint mark.
- Match cards on franchise plus set and number, or on enough agreeing fields to be unique.
- Match star note runs on exact series, denomination, district and block.
- Keep Friedberg and Pick lookups separate.
- Show a die marker overlay only for the exact variety.

## Capabilities

### New Capabilities

- `reference-match-precision`: Rules that prevent reference lookups from returning a different item's facts

### Modified Capabilities

None.

## Impact

- `catalog/hydration.py`, `catalog/reference_catalog.py`, `catalog/spot_checks.py`, `catalog/reference_data/banknote_guru.py`, `vision/services.py`.
- `frontend/src/lib/attribution.ts`, `mobile/src/utils/attribution.ts`, `frontend/src/lib/offlineReferenceCascade.ts`, `mobile/src/services/offlineCorpus.ts`.

## Dependencies

- Covers audit fix 4.
- Independent of `kb-fix-1-purge-synthetic-corpus`, though both are best released together.
