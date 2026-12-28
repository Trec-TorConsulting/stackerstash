# Tasks: Domain 10 — Varieties, Overlays & Multi-Service Pop Sync

- [x] 1. Expand `data/corpus/varieties_and_errors.csv` to 750+ rows with clean-room FS/VAM/Overton/Sheldon/Snow/Error-Ref entries (`year=""` for generic errors; 766 rows).
- [x] 2. Expand `data/corpus/die_marker_overlays.json` to 150+ SVG coordinate overlays and mirror identically to `frontend/src/data/dieMarkerOverlays.json` and `mobile/src/data/dieMarkerOverlays.json` (160 overlays).
- [x] 3. Refactor `sync_cert_populations.py` to export `sync_slab_cert_populations()` supporting `PCGS`, `NGC`, `CACG`, and `ANACS` with population-higher delta tracking.
