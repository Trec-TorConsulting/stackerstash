# Proposal: Canonical issue model, provenance and validation

## Why

Corpus records have no shared identity: `spec_id` is empty on every coin row, design and finish are not modeled, and provenance is a free-text label. Unknown values are filled with defaults such as 0.999 purity, and the compiler accepts impossible records. New content needs a sound model first.

## What Changes

- Introduce a canonical model of issuers, mints, types, specifications and issues, with one stable identifier per issue.
- Link varieties, sets, diagnostics and items to those identifiers and keep legacy keys as aliases.
- Record source, license, review status, reviewer and review date for every record, with per-field exceptions.
- Separate estimates from facts and store unknowns as empty.
- Enforce license terms and domain validation at build time.

## Capabilities

### New Capabilities

- `canonical-issue-model`: Stable identity for collectible issues and their relationships
- `corpus-provenance`: Source, license, review and validation of corpus facts

### Modified Capabilities

None.

## Impact

- `data/corpus/`, `scripts/compile_static_corpus.py`, `catalog/reference_models.py`, `catalog/models.py`, `catalog/reference_sync.py`, `catalog/hydration.py`, migrations.

## Dependencies

- Requires `kb-fix-1-purge-synthetic-corpus` and `kb-fix-2-checklist-coverage-and-citations`.
- `kb-foundation-2-single-source-corpus` and all `kb-content-*` changes depend on this.
