# Proposal

## Why

Stacker Stash tracks paper banknotes, Goldbacks, bullion bars/rounds/slabs, and trading cards alongside coins, yet non-coin asset classes lag behind in indexed storage, static corpus accuracy, and Mobile parity:
- **All 9 trading-card fields** (`card_game`, `set_name`, `set_code`, `card_number`, `rarity`, `card_finish`, `card_edition`, `language`, `raw_condition`) sit inside unindexed `CollectionItem.attributes` JSON, forcing substring scans for vault filtering/sorting.
- **Paper Banknotes & Goldbacks** lack dedicated indexed columns (`frb_district`, `series_year`, `treasurer_signature`, `secretary_signature`, `seal_color`, `is_star_note`, `star_note_rarity_tier`, `paper_quality_designation`, `goldback_state`, plus indexes on `friedberg_number`/`pick_number`), duplicate serial analyzers (`grading/banknote.py` vs. `banknote_guru.py`) diverge, `analyze_us_serial()` never queries `StaticBanknoteSpec(STAR_RUN)` for BEP print-run rarity tiers, no complete US FRN Series-to-Treasurer/Secretary signature validator exists, `goldback.py` (12 states) disagrees with `banknote_guru.py` (8 states), and Part 9 `NOTE-GB-001` has the wrong gold weight (`0.00025 ozt` for `1/2 Goldback` instead of `0.0005 ozt`; `1 Goldback = 1/1000 = 0.001 ozt`).
- **Bullion bars/rounds** lack dedicated indexed columns (`refiner_id`, `refiner_accreditation`, `assay_serial`, `is_sealed_assay`, `bar_dimensions_mm`) and bury refiner accreditation/security features in JSON.
- **Trading Card static coverage** is only ~127 rows total with zero local static set/card index on Web or Mobile (while bundling all Pokémon + MTG + Yu-Gi-Oh! unconditionally would bloat the base app past 4 MB), and Mobile `ScanReviewScreen` omits card inputs.

## What Changes

- **Indexed multi-asset columns on `CollectionItem` (zero JOIN overhead):**
  - **Cards (promoted & backfilled from `attributes` JSON):** `card_game`, `set_name`, `set_code`, `card_number`, `card_rarity`, `card_finish`, `card_edition`, `card_language`, `raw_condition`.
  - **Paper / Goldbacks:** `frb_district` (`A1`–`L12`), `series_year`, `treasurer_signature`, `secretary_signature`, `seal_color`, `is_star_note`, `star_note_rarity_tier` (`COMMON` | `SEMI_SCARCE` | `SCARCE` | `RARE`), `paper_quality_designation` (`NONE` | `EPQ` | `PPQ`), `goldback_state`, plus indexes on existing `friedberg_number` and `pick_number`.
  - **Bullion:** `refiner_id`, `refiner_accreditation` (`NONE` | `LBMA_GD` | `SOVEREIGN` | `BOUTIQUE`), `assay_serial`, `is_sealed_assay`, `bar_dimensions_mm`.
  - Workspace-scoped composite B-tree indexes across all filterable/sortable asset-class columns + SQL filtering/sorting in `list_items`.
- **Banknotes & Goldbacks consolidation & fixes:** Consolidate `grading/banknote.py` into `reference_data/banknote_guru.py` as single source of truth; wire BEP `StaticBanknoteSpec(STAR_RUN)` lookup for true Star Note print-run rarity tiers; add full US FRN Series-to-Treasurer/Secretary signature validation matrix; unify Goldback state list across all modules (`12` active states) and enforce exact fractional math (`1/4 = 0.00025`, `1/2 = 0.0005`, `1 = 0.001`, ..., `100 = 0.1` ozt); wire Web `referenceUtils.ts` FRB decoder and build Mobile banknote/Goldback editing & fractional picker.
- **Bullion Refiner & Assay Registry:** Normalize LBMA Good Delivery + sovereign/boutique refiners (PAMP Suisse, Valcambi, Perth Mint, Argor-Heraeus, Metalor, Engelhard, Johnson Matthey, Geiger, Sunshine Minting) with standard bar/assay card dimensions and purity normalization (`995.0`–`999.9`).
- **Opt-in downloadable TCG franchise packs:** Keep the default offline bundle lean (<4 MB: Coins + Banknotes + Bullion) and offer opt-in chunked static packs for **Pokémon** (`PokemonTCG/pokemon-tcg-data`), **MTG** (`MTGJSON` / Scryfall Bulk), and **Yu-Gi-Oh!** (`YGOPRODeck`) cached on demand into IndexedDB / `expo-sqlite`. Add card inputs to Mobile `ScanReviewScreen`.

## Capabilities

### Modified Capabilities
- `banknote-specs-and-catalog`: Consolidate serial analyzers, wire BEP Star Note print-run rarity tiers, add US FRN signature matrix validator, unify Goldback states and exact fractional weights (`1 Goldback = 0.001 ozt`), and deliver Web FRB decoder + Mobile banknote/Goldback editing parity.
- `trading-card-specs-and-catalog`: Promote all 9 card fields from `attributes` JSON to indexed `CollectionItem` columns, support opt-in downloadable TCG franchise packs (Pokémon, MTG, Yu-Gi-Oh!), and add Mobile `ScanReviewScreen` card attribute inputs.
- `catalog-inventory`: Add dedicated indexed Paper/Goldback, Bullion, and Trading Card columns on `CollectionItem` with backfill migration, composite indexes, and SQL filtering/sorting.
- `static-reference-completeness`: Register LBMA Good Delivery + sovereign/boutique refiner registry and optional downloadable TCG franchise pack architecture keeping core bundle <4 MB.

## Impact

- **Backend:** `backend/apps/catalog/models.py` + migration/backfill, `backend/apps/catalog/api.py`, `backend/apps/catalog/hydration.py`, `backend/apps/catalog/reference_data/banknote_guru.py`, `backend/apps/grading/banknote.py` (delegates to `banknote_guru.py`), `backend/apps/catalog/goldback.py`, `data/corpus/` banknote/refiner/optional TCG pack builders.
- **Web PWA (`frontend/`):** `BanknoteSpecsCard.tsx` (wire `referenceUtils.ts` FRB decoder + signature check + Goldback denomination picker), `CardSpecsCard.tsx`, `ScanDetailsForm.tsx`, `CollectionFilterModal.tsx`, opt-in TCG pack manager in Settings.
- **Native Mobile (`mobile/`):** `ScanReviewScreen.tsx` (card inputs), `ItemFormModal.tsx` (banknote/Goldback/bullion fields), `itemSpecs.ts`, `FilterModal.tsx`, opt-in TCG pack manager in `SettingsScreen.tsx`.
