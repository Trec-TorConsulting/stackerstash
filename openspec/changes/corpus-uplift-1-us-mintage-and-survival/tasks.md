# Tasks

- [x] 1.1 Expand `data/corpus/coin_master_catalog.csv` to 1,000+ clean-room U.S. date/mint rows including 2025–2026 releases.
- [x] 1.2 Sync `coin_master_catalog.csv` mintages and survival estimates onto `StaticNumismaticSpec` in `reference_sync.py`.
- [x] 1.3 Add cached `coin_master_catalog.json` fallback lookup in `hydration.py` `enrich_item_from_new_corpus_fields()`.
- [x] 1.4 Verify compiled corpus, seed sync, and enrichment via pytest.
