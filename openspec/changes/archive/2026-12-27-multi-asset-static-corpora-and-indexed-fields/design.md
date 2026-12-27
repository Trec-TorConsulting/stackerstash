# Design

## Context

Coins receive rich indexed fields and local static reference rules, while Trading Cards store all 9 core fields exclusively inside `CollectionItem.attributes` JSON, Banknotes suffer from two diverging serial classifiers and unqueried `STAR_RUN` rows, Goldback states disagree between `goldback.py` (12) and `banknote_guru.py` (8), and Bullion refiners lack indexed assay/accreditation metadata. Meanwhile, bundling full Pokémon (~18k), MTG (~90k), and Yu-Gi-Oh! (~13k) sets into the default app binary would violate the 3–8 MB offline budget.

## Goals / Non-Goals

**Goals:**
- Promote all filterable/sortable Card, Paper/Goldback, and Bullion attributes into dedicated indexed columns directly on `CollectionItem` (avoiding polymorphic JOINs).
- Keep the default core offline corpus under 4 MB (Coins + Banknotes + Bullion) while allowing opt-in downloadable TCG packs synced on demand.
- Eliminate every factual discrepancy across Goldbacks (`1 GB = 0.001 ozt`, `1/2 GB = 0.0005 ozt`, `12` states), Star Notes, and FRN signatures.
- Achieve full Web + Mobile parity for non-coin editing, lookup, and filtering.

**Non-Goals:**
- Storing commercial TCG price grids (PriceCharting/TCGplayer) inside static packs (remains facts-only).
- Breaking existing `attributes` keys during the transition (keep dual-read compatibility while backfilling dedicated columns, then treat columns as authoritative).

## Decisions

### 1. Dedicated Indexed Columns on `CollectionItem`
**Trading Cards (backfilled from `attributes` JSON):**
- `card_game` (`CharField(64)`, default `""`)
- `set_name` (`CharField(160)`, default `""`)
- `set_code` (`CharField(32)`, default `""`)
- `card_number` (`CharField(32)`, default `""`)
- `card_rarity` (`CharField(64)`, default `""`) *(exposed as `rarity` alias in API schema for backwards compatibility)*
- `card_finish` (`CharField(64)`, default `""`)
- `card_edition` (`CharField(64)`, default `""`)
- `card_language` (`CharField(32)`, default `""`)
- `raw_condition` (`CharField(16)`, default `""`)

**Paper Banknotes & Goldbacks:**
- `frb_district` (`CharField(16)`, default `""`) — e.g. `A1`..`L12`
- `series_year` (`CharField(16)`, default `""`) — e.g. `2017A`
- `treasurer_signature` (`CharField(64)`, default `""`)
- `secretary_signature` (`CharField(64)`, default `""`)
- `seal_color` (`CharField(24)`, default `""`)
- `is_star_note` (`BooleanField`, default `False`)
- `star_note_rarity_tier` (`CharField(16)`: `NONE`, `COMMON`, `SEMI_SCARCE`, `SCARCE`, `RARE`, default `NONE`)
- `paper_quality_designation` (`CharField(12)`: `NONE`, `EPQ`, `PPQ`, default `NONE`)
- `goldback_state` (`CharField(32)`, default `""`)

**Bullion Bars / Rounds / Assay:**
- `refiner_id` (`CharField(64)`, default `""`)
- `refiner_accreditation` (`CharField(16)`: `NONE`, `LBMA_GD`, `SOVEREIGN`, `BOUTIQUE`, default `NONE`)
- `assay_serial` (`CharField(64)`, default `""`)
- `is_sealed_assay` (`BooleanField`, default `False`)
- `bar_dimensions_mm` (`CharField(48)`, default `""`)

Composite workspace-scoped B-tree indexes on `CollectionItem`:
- Cards: `(workspace, card_game, set_code, card_number)`, `(workspace, card_game, set_name)`, `(workspace, card_rarity)`
- Paper: `(workspace, friedberg_number)`, `(workspace, pick_number)`, `(workspace, frb_district)`, `(workspace, is_star_note, star_note_rarity_tier)`, `(workspace, goldback_state)`, `(workspace, paper_quality_designation)`
- Bullion: `(workspace, refiner_id)`, `(workspace, refiner_accreditation)`, `(workspace, is_sealed_assay)`

### 2. Banknote Signature Matrix, Consolidated Serial Engine & Goldback Authority
- Consolidate `backend/apps/grading/banknote.py` to delegate directly to `backend/apps/catalog/reference_data/banknote_guru.py` (single canonical implementation).
- Wire `analyze_us_serial()` to query `StaticBanknoteSpec(record_kind="STAR_RUN")` matching `(series, denomination, frb_district, serial_range_start..end)` to compute real BEP print-run rarity tiers (`<=640k` -> `RARE`, `<=1.28M` -> `SCARCE`, `<=3.2M` -> `SEMI_SCARCE`, else `COMMON`).
- Validate `(series_year, treasurer_signature, secretary_signature)` against public-domain BEP records, flagging mismatches (counterfeit/error indicator).
- Import `GOLDBACK_STATES` and `GOLDBACK_DENOM_OZT` from `backend/apps/catalog/goldback.py` everywhere so all 12 states and exact weights (`1/4 = 0.00025`, `1/2 = 0.0005`, `1 = 0.001`, `2 = 0.002`, `5 = 0.005`, `10 = 0.01`, `25 = 0.025`, `50 = 0.05`, `100 = 0.1` ozt) stay identical everywhere.

### 3. Opt-In Downloadable TCG Franchise Packs
- Base bundle (<4 MB) ships core Coins + Banknotes + Bullion + minimal flagship card index.
- Optional manifest entries declare per-franchise packs compiled from openly licensed bulk datasets (`PokemonTCG/pokemon-tcg-data`, `MTGJSON` / Scryfall Bulk, `YGOPRODeck`), versioned with SHA-256 and downloaded into client IndexedDB / `expo-sqlite` only when toggled on in Settings (or auto-suggested on first card scan).
- Compact tuple-encoded schema (`[set_code, card_number, card_name, rarity]`) keeps each franchise pack small and sub-10ms searchable.

### 4. LBMA & Sovereign Bullion Refiner Registry
- Normalize `bullion_refiners.csv` with `refiner_id`, `canonical_name`, `aliases`, `accreditation` (`LBMA_GD` | `SOVEREIGN` | `BOUTIQUE`), `country`, `standard_purities`, `bar_dimensions_mm`, `assay_card_dimensions_mm`, and `security_features`.

## Risks / Trade-offs

- **Wide `CollectionItem` table:** Adding ~23 nullable/defaulted narrow columns increases row width modestly while keeping single-table queries dramatically faster than polymorphic JOINs on Postgres. Keep indexes focused on the composite list above.
- **Third-party TCG bulk data size & licensing:** Only bundle factual identifiers (`set_code`, `card_number`, `name`, `rarity`, `artist`) — no copyrighted card artwork or proprietary prices. Provide clear pack size & delete/clear controls in Settings.
