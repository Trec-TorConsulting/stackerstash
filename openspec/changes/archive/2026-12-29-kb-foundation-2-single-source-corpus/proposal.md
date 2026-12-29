# Proposal: One source of truth and lossless sync

## Why

The same facts live in CSV files, JSON packs, Python constants, prompts and client code, and they disagree. Six compiled tables have no runtime reader, and the import path drops country, metal, diameter and years from world coins.

## What Changes

- Make the canonical corpus the only authored source and generate packs, client data and prompt facts from it.
- Give each unused table a decided fate: wire it to a consumer, merge it, or drop it.
- Replace the lossy import paths with one lossless sync.
- Fail CI when generated copies drift or a published table has no consumer.

## Capabilities

### New Capabilities

- `corpus-publication`: Single authoring source and distribution to every consumer

### Modified Capabilities

- `coin-spotter-guide`: Replace the workbook-based compiler requirement
- `static-reference-completeness`: Generalize source and sync requirements
- `server-reference-cache`: Generate client certification data from the corpus

## Impact

- `scripts/compile_static_corpus.py`, `data/corpus/manifest.yaml`, `fixtures/reference/`, `catalog/reference_sync.py`, `catalog/reference_catalog.py`, `catalog/reference_data/*`, `catalog/collection_completeness.py`, `frontend/src/data`, `mobile/src/data`, `.github/workflows/ci.yml`.

## Dependencies

- Requires `kb-foundation-1-canonical-corpus`.
- Content changes depend on this.
