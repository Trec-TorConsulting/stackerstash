# Proposal: Real TCG checklists and per-grader standards

## Why

The bulk import hook for cards is a stub, so checklists were hand-typed or generated. Grading rules cover a few grades and several are out of date.

## What Changes

- Import full checklists for Magic, Pokémon and Yu-Gi-Oh! with variants, language and release year.
- Extract set and number from card text so imports are usable in scans.
- Store complete grading standards per grader.
- Base set completion only on complete imported checklists.

## Capabilities

### New Capabilities

- `trading-card-reference`: Imported card checklists and grading standards

### Modified Capabilities

- `trading-card-specs-and-catalog`: Correct centering guidance

## Impact

- `scripts/compile_tcg_packs.py`, `catalog/reference_sync.py`, `catalog/collection_completeness.py`, `vision/ocr.py`, `catalog/reference_data/grading.py`, `valuation/pricing_sync.py`, card grading UI.

## Dependencies

- Requires `kb-fix-6-replace-pokemon-tcg-api`, `kb-foundation-2-single-source-corpus` and `kb-foundation-5-offline-corpus-delivery`.
