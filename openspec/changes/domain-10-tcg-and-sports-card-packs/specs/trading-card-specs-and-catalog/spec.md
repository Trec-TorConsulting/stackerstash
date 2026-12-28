## ADDED Requirements

### Requirement: Eight Facts-Only TCG and Sports Card Packs
`scripts/compile_tcg_packs.py` SHALL compile at least 8 facts-only opt-in packs (`pokemon`, `mtg`, `yugioh`, `sports_nfl`, `sports_mlb`, `sports_nba`, `sports_nhl`, `sports_soccer`) totaling at least 2,500 cards, support optional `--ingest-open-bulk` ingestion, and pair with at least 120 `cards_ocr.csv` rules plus `PSA`/`BGS`/`SGC`/`CGC`/`TAG` slab rules.

#### Scenario: Compiled card pack manifest passes facts-only hygiene
- **WHEN** `scripts/compile_tcg_packs.py` runs
- **THEN** `manifest.json` lists 8 packs totaling at least 2,500 entries with zero USD price keys
