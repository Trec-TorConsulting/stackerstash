# Proposal: Finish offline corpus delivery

## Why

Offline identification is specified but incomplete. The mobile app never starts corpus sync and has no local database, both clients read a chunk the build does not produce, card packs cannot be installed, and no incremental updates are published.

## What Changes

- Sync the corpus automatically on mobile into an indexed local database.
- Verify integrity and switch versions atomically on both clients.
- Enforce a contract between published chunks and what clients read.
- Publish incremental updates with each release.
- Let users install, update and remove optional packs, and extend that mechanism beyond cards.

## Capabilities

### New Capabilities

- `offline-corpus-delivery`: Reliable delivery of the corpus to devices

### Modified Capabilities

None.

## Impact

- `mobile/src/services/offlineCorpus.ts`, `mobile/src/utils/tcgPacks.ts`, mobile app startup and settings, `frontend/src/lib/offlineReferenceCascade.ts`, `frontend/src/lib/tcgPacks.ts`, `scripts/generate_corpus_delta.py`, `catalog/corpus_views.py`, CI.

## Dependencies

- Requires `kb-foundation-2-single-source-corpus` for the final table layout. The mobile wiring and chunk fix can start earlier.
