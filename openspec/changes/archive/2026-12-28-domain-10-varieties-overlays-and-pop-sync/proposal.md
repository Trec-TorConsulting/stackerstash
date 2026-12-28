# Proposal: Domain 10 — Varieties, 150+ Die Marker Overlays & Multi-Service Pop Sync

## Why
Collectors chasing Cherrypickers' FS, Morgan/Peace VAM Top 100/Hot 50/Hit List 40, Overton Bust Halves, Sheldon/Newcomb Large Cents, and Snow Indian Cents need deep indexed variety data, visual die-marker overlays, and automated multi-service cert population tracking.

## What Changes
- Expand `data/corpus/varieties_and_errors.csv` from `418` to **`750+`** clean-room variety and Error-Ref taxonomy rows (`year=""` for generic era-less errors).
- Expand `data/corpus/die_marker_overlays.json` from `37` to **`150+`** SVG coordinate overlays and mirror identically to Web and Mobile.
- Enhance `sync_cert_populations.py` to support multi-service population tracking (`PCGS`, `NGC`, `CACG`, `ANACS`) and extract a reusable `sync_slab_cert_populations()` helper for Celery Beat.

## Impact
- `scripts/expand_domain_10_corpus.py`, `data/corpus/varieties_and_errors.csv`, `data/corpus/die_marker_overlays.json`, `frontend/src/data/dieMarkerOverlays.json`, `mobile/src/data/dieMarkerOverlays.json`, `backend/apps/catalog/management/commands/sync_cert_populations.py`.
