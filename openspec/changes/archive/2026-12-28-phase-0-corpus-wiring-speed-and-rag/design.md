# Design: Phase 0 — Corpus Wiring, Speedup, Offline Scan & RAG Grounding

## Technical Decisions
1. **Sync Strategy:** Keep existing pack JSONs intact for backward compatibility while syncing all expanded compiled JSON chunks (`world_ancient.json`, `banknotes.json`, `bullion_refiners.json`, `varieties_errors.json`, `coin_master_catalog.json`, `tcg_packs/*.json`) directly into Postgres via idempotent `bulk_create(..., update_conflicts=True)` or keyed upserts inside `seed_static_reference_catalog()`.
2. **Zero-Query Snapshot Matcher:** Cache compact tuple snapshots for `StaticNumismaticSpec`, `StaticBanknoteSpec`, and `StaticCardSpec` in module memory keyed by Django cache `ref:match:version`. Expose `clear_static_reference_snapshot_cache()` for deterministic unit tests.
3. **Pre-tokenized Refiner Scoring:** Pre-compute lowercase brand tokens and gram weights once inside `load_refiner_rows()` so `lookup_refiner_stamp()` runs sub-millisecond per item.
4. **Prompt-Cache Preservation:** RAG grounding context (`_build_corpus_rag_context`) appends strictly to the user prompt text, leaving `IDENTIFICATION_PROMPT` byte-identical.
5. **Graceful Offline Precheck:** Both Web and Mobile precheck helpers fail open when offline storage is empty and never block online identification; when offline (`!navigator.onLine` on Web or offline/fast_local mode on Mobile), local matches populate candidates and spot-checks immediately.
