## ADDED Requirements

### Requirement: Complete BEP Star Note and World Banknote Security Matrix
The banknote corpus SHALL contain at least 1,400 BEP Star Note runs covering `$1–$100` (1928–2026, districts A–L) and at least 220 rows in `banknote_rules.csv` covering U.S. classes plus 60+ world countries with security diagnostics and demonetization flags.

#### Scenario: Star note and world banknote rules sync cleanly
- **WHEN** `compile_static_corpus.py` and `seed_static_reference_catalog()` execute
- **THEN** Postgres stores at least 1,400 `STAR_RUN` records and at least 220 banknote rule records
