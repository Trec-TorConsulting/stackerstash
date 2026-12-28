# Spec Delta

## ADDED Requirements

### Requirement: Expanded opt-in TCG and Sports Card packs
The compiled card-pack manifest SHALL expose 6 facts-only opt-in packs (`pokemon`, `mtg`, `yugioh`, `sports_nfl`, `sports_mlb`, `sports_nba`) with verified SHA-256 hashes, where `pokemon` contains at least 200 entries, `mtg` at least 100, `yugioh` at least 75, and each sports pack at least 75 entries.

#### Scenario: API serves all 6 TCG and Sports Card packs
- **WHEN** a client requests `GET /api/v1/catalog/reference/tcg-packs/`
- **THEN** the manifest lists `pokemon`, `mtg`, `yugioh`, `sports_nfl`, `sports_mlb`, and `sports_nba` with SHA-256 hashes and accurate `card_count` values

#### Scenario: Sports card OCR resolves flagship NFL and MLB cards offline
- **WHEN** a user scans a `2024 Topps Jalen Hurts #167` or `2019 Panini Prizm Shohei Ohtani #153`
- **THEN** the compiled sports pack contains a matching entry with `set_code`, `card_number`, `card_name`, and `rarity`
