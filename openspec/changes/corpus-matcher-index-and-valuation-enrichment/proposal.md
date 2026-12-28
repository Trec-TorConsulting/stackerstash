# Proposal: Corpus Matcher Inverted Token Index & Valuation Enrichment Parity

## Why
1. Expanding `StaticNumismaticSpec` to `9,271` rows caused pure-Python linear regex scanning inside `match_static_reference()` to take `334.49s` across 309 items in Tobey's Vault. An inverted token/anchor posting index with precompiled keyword regexes and O(1) year pre-filtering cuts cold-cache matching by an order of magnitude+ while preserving exact parity.
2. Live re-appraisals (`valuation/services.py`) and `recalibrate_vault_valuations.py` call `hydrate_from_static_match()` but do not yet call `enrich_item_from_new_corpus_fields()`, leaving CSV imports and re-appraisals waiting for hourly/nightly uplift to populate refiner, bar dimension, physical auth, survival, star-note, and card fields.

## What Changes
- **Inverted Token Index (`backend/apps/catalog/reference_catalog.py`):** Build token and series-anchor posting lists, precompile keyword regexes once inside `_get_numismatic_snapshot()`, iterate only `sorted(cand_idxs)` for deterministic tie-breaking, and pre-filter out-of-range `query_year` rows in O(1).
- **Valuation & Recalibration Parity (`backend/apps/valuation/services.py`, `backend/apps/valuation/management/commands/recalibrate_vault_valuations.py`):** Invoke `enrich_item_from_new_corpus_fields(item, save=False)` after static/cert/Numista spec merging so every valuation/import path receives full static corpus enrichment immediately.

## Impact
- `backend/apps/catalog/reference_catalog.py`
- `backend/apps/valuation/services.py`
- `backend/apps/valuation/management/commands/recalibrate_vault_valuations.py`
- `backend/tests/test_phase0_and_domain10_uplifts.py`
