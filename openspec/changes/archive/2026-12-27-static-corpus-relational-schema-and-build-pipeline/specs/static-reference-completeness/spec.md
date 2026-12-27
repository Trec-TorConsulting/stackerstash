# Spec Delta

## ADDED Requirements

### Requirement: Version-controlled clean-room CSV/YAML corpus source of truth
The repository SHALL maintain human-readable, facts-only CSV/YAML source files under `data/corpus/` with per-table `source_name` and `license` provenance, zero copyrighted prose, zero static USD price columns, and all previously corrupted Part 7, 8, 9, 14, 15, and Extended rows repaired.

#### Scenario: CI builds corpus reproducibly without private Excel files
- **WHEN** `make compile-corpus` runs on a clean checkout containing `data/corpus/` (without `Inputs/`)
- **THEN** it compiles with zero errors, verifies all foreign keys, regexes, integer years, and troy-ounce/gram/grain math (`<= 1%`), and emits deterministic SHA-256 hashes

#### Scenario: Part 8 world/ancient rows retain keywords and diagnostics
- **WHEN** `world_ancient_taxonomy.csv` is compiled
- **THEN** all 21 repaired Part 8 rows contain non-empty OCR keywords and diagnostic attribution rules

### Requirement: Normalized relational SQLite build artifact (not committed as binary)
The build compiler SHALL output typed relational SQLite tables (`coin_master_catalog`, `metallurgy_specs`, `varieties_and_errors`, `slab_and_barcode_rules`, and asset-class tables) with foreign keys, B-tree indexes, derived `asw_ozt`/`agw_ozt` columns, gzip compression, content-addressed JSON chunks, and a SHA-256 `manifest.json` as a build/release artifact rather than committing binary `.sqlite` files to git.

#### Scenario: SQLite bundle supports indexed relational joins
- **WHEN** `stackerstash_corpus.sqlite` is opened by a client or test
- **THEN** `coin_master_catalog`, `metallurgy_specs`, `varieties_and_errors`, and `slab_and_barcode_rules` exist as typed relational tables with indexed join keys (not generic `payload_json` blobs)
