# Proposal: Phase 0 — Corpus Wiring, Speedup, Offline Scan & RAG Grounding

## Why
All rich corpus datasets compiled into `data/corpus/` and `compiled/tcg_packs/` need to be wired end-to-end across Postgres seeding, live scan previews, item save, nightly vault uplift, offline Web/Mobile scan flows, and Vision AI prompt grounding. Currently `_sync_world_ancient_pack()` and `_sync_banknote_pack()` only patch existing rows, `create_item` skips `enrich_item_from_new_corpus_fields()`, `match_static_reference()` scans Postgres rows on every call (~4m 42s for 309 items), `sync_cert_populations` is unscheduled, and Web/Mobile scan screens do not invoke local offline cascades prior to calling `/api/v1/vision/identify`.

## What Changes
- **Full CSV-to-Postgres sync:** Append/upsert all compiled `world_ancient`, `banknotes`, `bullion_refiners`, `varieties_errors`, `coin_master_catalog`, and `tcg_packs` rows into Postgres inside `seed_static_reference_catalog()` and bump `ref:match:version`.
- **In-memory versioned matcher snapshots:** Replace per-call ORM full-table scans in `match_static_reference()` with process-local snapshots keyed by `ref:match:version` so nightly vault uplift runs in seconds instead of minutes.
- **Instant scan & save enrichment:** Run `enrich_item_from_new_corpus_fields()` inside `create_item` before save, lift corpus fields (`survival_estimate_total`, `key_date_tier`, `refiner_id`, `bar_dimensions_mm`, `star_note_rarity_tier`, card specs) into Vision scan previews, and add compiled `tcg_packs` lookup fallback in hydration.
- **Prompt-cache-safe RAG grounding:** Append up to 3 concise local corpus hints to the user message portion of Vision AI prompts without altering the cached `IDENTIFICATION_PROMPT` prefix.
- **Scheduled population sync:** Register `sync-cert-populations-daily` in `CELERY_BEAT_SCHEDULE`.
- **Offline Web & Mobile scan precheck:** Expose `runOfflineScanPrecheck()` (Web) and `runMobileOfflinePrecheck()` (Mobile) combining cached corpus chunks and installed TCG/Sports packs, and wire them into `ScanAddPage.tsx` and `ScanReviewScreen.tsx`.

## Impact
- `scripts/compile_static_corpus.py`, `backend/apps/catalog/reference_sync.py`, `backend/apps/catalog/reference_catalog.py`, `backend/apps/catalog/reference_data/refiners.py`, `backend/apps/catalog/hydration.py`, `backend/apps/catalog/api.py`, `backend/apps/catalog/tasks.py`, `backend/config/settings.py`, `backend/apps/vision/services.py`
- `frontend/src/lib/offlineReferenceCascade.ts`, `frontend/src/lib/tcgPacks.ts`, `frontend/src/pages/ScanAddPage.tsx`
- `mobile/src/services/offlineCorpus.ts`, `mobile/src/utils/tcgPacks.ts`, `mobile/src/screens/scan/ScanReviewScreen.tsx`
