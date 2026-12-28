# Proposal

## Why
`lookup_refiner_stamp()` currently checks only 14 hardcoded aliases instead of all rows in `data/corpus/bullion_refiners.csv` (86 rows), causing `bar_dimensions_mm` to match `0/15` bars and `refiner_id` to match only `5/39` bars/rounds in Tobey's Vault.

## What Changes
- Expand `data/corpus/bullion_refiners.csv` from 86 to 220+ rows covering LBMA Good Delivery, sovereign mints, boutique/private mints, Geiger squares/bars (1g–1kg), Valcambi CombiBars, Element Bars (CP Grade 1 Titanium 1kg/1oz & Copper), Mount Everest Mint, and Liberia fractional gold assay cards with exact `dimensions_mm`.
- Upgrade `lookup_refiner_stamp()` in `backend/apps/catalog/reference_data/refiners.py` to dynamically index and match ALL rows in `bullion_refiners.csv` by refiner name, OCR keywords, metal, and weight.

## Capabilities
### Modified Capabilities
- `static-reference-completeness`: Full LBMA/boutique bullion refiner & bar dimension registry matched dynamically.

## Impact
- `data/corpus/bullion_refiners.csv`
- `backend/apps/catalog/reference_data/refiners.py`
- `backend/apps/catalog/reference_data/bullion_refiners.csv` (copy if bundled)
