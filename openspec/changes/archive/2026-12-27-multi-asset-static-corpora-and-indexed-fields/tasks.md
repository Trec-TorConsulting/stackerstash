# Tasks

## 1. Backend Schema, Backfill & SQL Filtering

- [x] 1.1 Add dedicated Trading Card (`card_game`, `set_name`, `set_code`, `card_number`, `card_rarity`, `card_finish`, `card_edition`, `card_language`, `raw_condition`), Banknote/Goldback (`frb_district`, `series_year`, `treasurer_signature`, `secretary_signature`, `seal_color`, `is_star_note`, `star_note_rarity_tier`, `paper_quality_designation`, `goldback_state`), and Bullion (`refiner_id`, `refiner_accreditation`, `assay_serial`, `is_sealed_assay`, `bar_dimensions_mm`) columns + composite workspace-scoped indexes on `CollectionItem`.
- [x] 1.2 Write backfill migration copying existing card attributes out of `attributes` JSON into dedicated columns (preserving API `rarity` alias compatibility).
- [x] 1.3 Add SQL filter/sort params across all new card, paper/Goldback, and bullion columns in `list_items` (`backend/apps/catalog/api.py`) and wire `hydration.py`.

## 2. Banknote, Goldback & Refiner Corpus Consolidation

- [x] 2.1 Consolidate `backend/apps/grading/banknote.py` to delegate to `backend/apps/catalog/reference_data/banknote_guru.py`; wire `StaticBanknoteSpec(STAR_RUN)` BEP print-run rarity lookup and add US FRN Series-to-Treasurer/Secretary signature validation matrix.
- [x] 2.2 Unify Goldback states and fractional math from `goldback.py` everywhere (`1/4 = 0.00025`, `1/2 = 0.0005`, `1 = 0.001`, ..., `100 = 0.1` ozt) and fix Part 9 `NOTE-GB-001`.
- [x] 2.3 Normalize `bullion_refiners.csv` with LBMA Good Delivery, sovereign, and boutique refiner specs, assay card dimensions, and purities.

## 3. Opt-In TCG Franchise Packs

- [x] 3.1 Add build scripts compiling factual-only, compact tuple-encoded optional packs for Pokémon (`PokemonTCG/pokemon-tcg-data`), MTG (`MTGJSON`/Scryfall Bulk), and Yu-Gi-Oh! (`YGOPRODeck`) into SHA-256-versioned manifest entries.

## 4. Web PWA (`frontend/`)

- [x] 4.1 Wire `referenceUtils.ts` FRB `A1`–`L12` decoder, Star Note rarity badge, signature mismatch alert, and interactive Goldback denomination picker (`1/4`..`100`) into `BanknoteSpecsCard.tsx` and `ScanDetailsForm.tsx`.
- [x] 4.2 Add opt-in TCG pack download/delete manager in `SettingsPage.tsx`, indexed card/paper/bullion filters in `CollectionFilterModal.tsx`, and LBMA refiner badge/assay inputs.

## 5. Native Mobile (`mobile/`)

- [x] 5.1 Add all 9 card attribute inputs to `ScanReviewScreen.tsx` and banknote/Goldback/bullion edit fields + Goldback fractional picker + FRB decoder to `ItemFormModal.tsx` and `itemSpecs.ts`.
- [x] 5.2 Add opt-in TCG pack manager in `SettingsScreen.tsx` and card/paper/bullion filters in `FilterModal.tsx`.

## 6. Verification

- [x] 6.1 Add backend tests for card JSON backfill, indexed multi-asset filtering/sorting, Star Note BEP print-run rarity tiers, FRN signature mismatch alerts, `1/2 Goldback = 0.0005 ozt`, and LBMA refiner normalization.
- [x] 6.2 Add frontend Vitest and mobile Jest tests for opt-in TCG pack lifecycle, Mobile `ScanReviewScreen` card inputs, Goldback picker, and FRB decoder.
- [x] 6.3 Document Postgres/Drizzle schema mappings for `api-ts/` parity.
