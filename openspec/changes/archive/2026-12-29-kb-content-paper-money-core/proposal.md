# Proposal: US star runs, series data, note errors and Goldbacks

## Why

After generated runs are removed there are almost no usable star note runs. Series prefix letters from F onward are wrong, Series 2025 and older signatures are missing, US serial rules run on every note, printing errors are undocumented, and Goldback coverage is out of date.

## What Changes

- Import real star note runs from Bureau of Engraving and Printing reports.
- Add a series, signature and prefix table and connect validation.
- Scope serial analysis by country and note class.
- Add printing errors and paper defects.
- Update Goldback and Silverback issues.

## Capabilities

### New Capabilities

- `paper-money-reference`: US currency production data, note condition and precious metal notes

### Modified Capabilities

- `banknote-specs-and-catalog`: Derive Goldback denominations from the registry
- `vision-identification`: Recognize the 3 Goldback
- `collection-completeness`: Allow the 3 Goldback in sets

## Impact

- `data/corpus/`, `catalog/reference_data/banknote_guru.py`, `catalog/reference_catalog.py`, `catalog/hydration.py`, `catalog/goldback.py`, `catalog/silverback.py`, `valuation/services.py`, `valuation/local_pricing.py`, `vision/services.py`, client serial and Goldback code.

## Dependencies

- Requires `kb-fix-4-strict-reference-matching` and `kb-foundation-2-single-source-corpus`.
