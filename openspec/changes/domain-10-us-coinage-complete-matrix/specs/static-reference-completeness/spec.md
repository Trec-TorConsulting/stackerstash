## ADDED Requirements

### Requirement: Comprehensive U.S. Coinage Date and Survival Matrix
`data/corpus/coin_master_catalog.csv` SHALL contain at least 2,600 clean-room U.S. coinage and modern bullion rows spanning 1793–2026 with `original_mintage`, `survival_estimate_total`, `survival_estimate_ms`, and `key_date_tier` fields and zero USD price columns.

#### Scenario: Complete U.S. series coverage compiles cleanly
- **WHEN** `scripts/compile_static_corpus.py` compiles `coin_master_catalog.csv`
- **THEN** the output chunk contains at least 2,600 rows spanning classic silver/copper, pre-1933 gold, commemoratives, and modern bullion releases
