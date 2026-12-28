# Tasks: Corpus Matcher Inverted Token Index & Valuation Enrichment Parity

- [x] 1. Add module-scope `_SERIES_ANCHORS`, `_compile_kw_regex()`, `_extract_index_tokens()`, and inverted token/anchor posting lists inside `_get_numismatic_snapshot()` and `_match_from_database()` in `backend/apps/catalog/reference_catalog.py`.
- [x] 2. Wire `enrich_item_from_new_corpus_fields(item, save=False)` into `backend/apps/valuation/services.py` and `backend/apps/valuation/management/commands/recalibrate_vault_valuations.py`.
- [x] 3. Add speed/parity and recalibration hydration tests to `backend/tests/test_phase0_and_domain10_uplifts.py` and verify ruff + targeted pytest suites pass.
