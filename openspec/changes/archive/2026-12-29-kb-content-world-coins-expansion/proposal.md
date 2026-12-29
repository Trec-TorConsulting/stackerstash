# Proposal: World mints, ancient types, euro issues and other eras

## Why

There is no table of world mints, almost no catalog cross-references, a 17-ruler ancient list with faulty legend matching, no individual 2 euro commemoratives, and little for other historical eras.

## What Changes

- Add world mints and privy marks scoped by issuer and period.
- Store external catalog identifiers.
- Import open Roman and Greek datasets and fix ancient legend matching.
- Add 2 euro commemoratives and common bimetallic coins.
- Add scoped coverage of Chinese cash, Islamic, Byzantine and medieval coinage.

## Capabilities

### New Capabilities

- `world-coinage-expansion`: World mints, cross-references and historical and commemorative coinage

### Modified Capabilities

None.

## Impact

- `data/corpus/`, import scripts, `catalog/reference_data/ancient.py`, `catalog/hydration.py`, `valuation/providers.py` and `vision/cache.py` for cache limits, optional offline packs.

## Dependencies

- Requires `kb-content-world-coins-core` and `kb-foundation-5-offline-corpus-delivery` for large packs.
