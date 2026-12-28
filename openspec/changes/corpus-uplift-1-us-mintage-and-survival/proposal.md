# Proposal

## Why
`StaticNumismaticSpec` holds 4,271 rows in production, yet only 784 carry `mintage` and 0 carry `survival_estimate_total` because `data/corpus/coin_master_catalog.csv` only has 67 rows and `seed_static_reference_catalog()` never syncs survival counts into Postgres.

## What Changes
- Expand `data/corpus/coin_master_catalog.csv` from 67 rows to 1,000+ clean-room U.S. Mint date/mint rows (1793–2026, including 2025–2026 Semiquincentennial releases) with `original_mintage`, `survival_estimate_total`, `survival_estimate_ms`, and `key_date_tier`.
- Sync `coin_master_catalog.csv` mintages and survival estimates into `StaticNumismaticSpec` during `seed_static_reference_catalog()`.
- Add a compiled `coin_master_catalog.json` fallback lookup inside `enrich_item_from_new_corpus_fields()` so items missing `StaticNumismaticSpec` links still receive mintage, survival, and key-date tier metadata.

## Capabilities
### Modified Capabilities
- `static-reference-completeness`: Full U.S. date/mint mintage and survival estimate coverage synced into Postgres and vault enrichment.

## Impact
- `data/corpus/coin_master_catalog.csv`
- `scripts/compile_static_corpus.py` (recompiled artifacts)
- `backend/apps/catalog/reference_sync.py`
- `backend/apps/catalog/hydration.py`
