# Design: Finish offline corpus delivery

## Context

`syncCorpusWithDeltaOrFallback` is only called by tests, stores chunks as JSON, and saves the manifest even when a chunk failed. Both cascades read `pmd_and_slab_rules`. `saveInstalledTcgPack` has no caller. `generate_corpus_delta.py` writes to `build/corpus/deltas/`, which is not deployed.

## Goals / Non-Goals

**Goals:**

- Make the existing offline requirements true in shipped builds.

**Non-Goals:**

- On-device image embedding.

## Decisions

### 1. expo-sqlite on mobile

The existing spec requires it and full checklists outgrow JSON blobs. This needs a new native build.

### 2. IndexedDB on web

Keep the current store and add the missing checks.

### 3. Retain recent releases

Keep the last five releases' deltas in object storage, produced by the release job.

### 4. Compatibility window

Serve legacy chunk shapes for two mobile release cycles.

### 5. Generalize packs

Extend the card pack manifest to any optional dataset.

## Risks / Trade-offs

- **Cellular data use** → Download optional packs on Wi-Fi by default with an override.
- **Database corruption** → Keep the previous file until the new one opens cleanly.

## Migration Plan

1. Publish compatible chunks and deltas first, then release clients. Rollback of a client leaves server compatibility in place.
