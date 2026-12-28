## ADDED Requirements

### Requirement: Full Compiled Corpus Sync Into Postgres
The static reference seeder SHALL upsert all rows from compiled `coin_master_catalog`, `world_ancient`, `banknotes`, `bullion_refiners`, `varieties_errors`, and `tcg_packs` datasets into Postgres and bump `ref:match:version` without introducing any static USD price fields.

#### Scenario: Expanded corpus rows are persisted on seed
- **WHEN** `seed_static_reference_catalog()` runs after corpus compilation
- **THEN** Postgres contains all rows from world/ancient, banknotes, bullion refiners, varieties, U.S. coin master catalog, and compiled TCG/Sports packs
- **AND** `ref:match:version` is incremented so cached snapshots refresh automatically
