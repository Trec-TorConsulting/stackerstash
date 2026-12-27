# Spec Delta

## ADDED Requirements

### Requirement: Indexed per-item columns for Trading Cards
`CollectionItem` SHALL store dedicated typed columns (`card_game`, `set_name`, `set_code`, `card_number`, `card_rarity`, `card_finish`, `card_edition`, `card_language`, `raw_condition`) backfilled from `attributes` JSON, with workspace-scoped composite indexes on `(workspace, card_game, set_code, card_number)`, `(workspace, card_game, set_name)`, and `(workspace, card_rarity)`.

#### Scenario: Backfill preserves existing card JSON values in indexed columns
- **WHEN** the migration runs against items holding card fields in `attributes` JSON
- **THEN** all 9 card columns are populated deterministically without losing any `attributes` data, and `GET /api/v1/catalog/items?card_game=Pokemon&set_code=base1&card_number=4/102` executes via index

### Requirement: Indexed per-item columns for Banknotes, Goldbacks, and Bullion
`CollectionItem` SHALL store dedicated typed columns and workspace-scoped composite indexes for Banknotes/Goldbacks (`frb_district`, `series_year`, `treasurer_signature`, `secretary_signature`, `seal_color`, `is_star_note`, `star_note_rarity_tier`, `paper_quality_designation`, `goldback_state`, plus `friedberg_number`/`pick_number`) and Bullion (`refiner_id`, `refiner_accreditation`, `assay_serial`, `is_sealed_assay`, `bar_dimensions_mm`).

#### Scenario: Filter vault by Star Note rarity or LBMA bullion refiner
- **WHEN** a user queries `GET /api/v1/catalog/items?is_star_note=true&star_note_rarity_tier=RARE` or `?refiner_accreditation=LBMA_GD&is_sealed_assay=true`
- **THEN** `list_items` executes indexed SQL filters scoped to the workspace
