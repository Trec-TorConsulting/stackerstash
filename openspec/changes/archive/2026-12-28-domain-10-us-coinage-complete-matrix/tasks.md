# Tasks: Domain 10 — Complete U.S. Coinage & Survival Matrix

- [x] 1. Expand `data/corpus/coin_master_catalog.csv` to 2,600+ rows via `scripts/expand_domain_10_corpus.py` with full 1793–2026 series coverage, mintages, survival estimates, and key-date tiers (5,277 rows).
- [x] 2. Verify zero forbidden USD price columns and clean compilation via `scripts/compile_static_corpus.py`.
- [x] 3. Verify Postgres sync populates expanded U.S. entries and survival fields in `StaticNumismaticSpec`.
