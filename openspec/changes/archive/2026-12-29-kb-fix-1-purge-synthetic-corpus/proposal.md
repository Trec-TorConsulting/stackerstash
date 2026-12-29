# Proposal: Purge synthetic corpus data

## Why

The late-December 2026 corpus expansions filled minimum row counts with formula-generated and templated records: about 4,193 US mintages, 1,423 star note runs, 2,449 trading cards, 392 bullion bars, 328 varieties and 143 die marker overlays. These records reach identification, item enrichment and set checklists, so they must be withdrawn before more content is added.

## What Changes

- **BREAKING** Withdraw every formula-generated or templated record from the corpus tables, fixture packs, overlay bundles and card packs.
- Retire the generator scripts that produced synthetic records.
- Clear ratio-derived survival estimates and threshold-derived key-date tiers.
- Correct or clear the individual factual errors confirmed in the December 2026 audit.
- Prune withdrawn records from the database, caches and offline bundles.
- Repair values already copied onto user items while preserving user edits and locked items.
- Retire the existing spec requirements that mandate the generated expansions.

## Capabilities

### New Capabilities

- `corpus-data-integrity`: Withdrawal of fabricated facts and propagation of retractions

### Modified Capabilities

- `static-reference-completeness`: Retire generated expansion requirements and allow pruning during sync
- `variety-error-triage`: Retire minimum variety and overlay counts
- `banknote-specs-and-catalog`: Retire minimum star note and banknote rule counts
- `trading-card-specs-and-catalog`: Retire fixed card pack counts
- `progressive-disclosure-modes`: Show survival metrics only when sourced

## Impact

- Data: `data/corpus/*`, `backend/apps/catalog/fixtures/reference/packs/`, `compiled/`, and the overlay copies under `frontend/src/data` and `mobile/src/data`.
- Scripts: `scripts/expand_domain_10_corpus.py`, `scripts/expand_corpus_uplifts.py`, `scripts/compile_tcg_packs.py`, `packs/_generate_guru_extension.py`.
- Backend: `catalog/reference_sync.py`, `catalog/hydration.py`, `catalog/collection_completeness.py`, `vision/cache.py`, a new repair command.
- Users see fewer prefilled facts until the `kb-content-*` changes land.

## Dependencies

- Covers audit fix 1.
- Ships in the same release as `kb-fix-2-checklist-coverage-and-citations`, which replaces the row-count floors that would otherwise fail after the purge.
- `kb-fix-3` through `kb-fix-6` can proceed in parallel. Every `kb-foundation-*` change depends on this one.
