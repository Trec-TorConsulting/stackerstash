# Tasks: Phase 0 — Corpus Wiring, Speedup, Offline Scan & RAG Grounding

- [x] 1. Update `scripts/compile_static_corpus.py` so `_sync_world_ancient_pack` and `_sync_banknote_pack` sync all rows cleanly with deterministic `ref_key`s.
- [x] 2. Add `_sync_expanded_corpus_tables_to_db()` in `backend/apps/catalog/reference_sync.py` to upsert all compiled tables and `tcg_packs` into Postgres and bump `ref:match:version`.
- [x] 3. Add version-keyed in-memory snapshot matching and compiled `tcg_packs` fallback in `backend/apps/catalog/reference_catalog.py`, and pre-tokenize `load_refiner_rows()` in `backend/apps/catalog/reference_data/refiners.py`.
- [x] 4. Wire `enrich_item_from_new_corpus_fields()` into `create_item` (`backend/apps/catalog/api.py`) and add `tcg_packs` lookup fallback in `backend/apps/catalog/hydration.py`.
- [x] 5. Enrich scan preview candidates and add prompt-cache-safe `_build_corpus_rag_context()` in `backend/apps/vision/services.py`.
- [x] 6. Add `sync_cert_populations_task` in `backend/apps/catalog/tasks.py` and register `sync-cert-populations-daily` in `CELERY_BEAT_SCHEDULE` (`backend/config/settings.py`).
- [x] 7. Add and wire `runOfflineScanPrecheck()` in Web (`frontend/src/lib/offlineReferenceCascade.ts`, `frontend/src/pages/ScanAddPage.tsx`) and `runMobileOfflinePrecheck()` in Mobile (`mobile/src/services/offlineCorpus.ts`, `mobile/src/screens/scan/ScanReviewScreen.tsx`).
