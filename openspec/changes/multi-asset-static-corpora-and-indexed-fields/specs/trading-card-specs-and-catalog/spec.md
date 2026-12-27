# Spec Delta

## ADDED Requirements

### Requirement: Opt-in downloadable TCG franchise packs
The system SHALL keep the default offline static corpus under 4 MB (Coins + Banknotes + Bullion) and SHALL expose opt-in, SHA-256-versioned downloadable TCG franchise packs (`pokemon`, `mtg`, `yugioh`) built from openly licensed bulk datasets (`PokemonTCG/pokemon-tcg-data`, `MTGJSON`/Scryfall Bulk, `YGOPRODeck`) with zero copyrighted artwork or proprietary price grids, synced into IndexedDB on Web and `expo-sqlite` on Mobile.

#### Scenario: User opts into Pokémon TCG offline pack
- **WHEN** a user enables the Pokémon TCG pack in Settings on Web or Mobile
- **THEN** the client downloads the versioned pack, verifies its SHA-256 hash, stores it locally, and resolves `Base Set 4/102` -> `Charizard` offline in under 10 ms

#### Scenario: Users can remove optional TCG packs to reclaim storage
- **WHEN** a user disables or deletes an installed TCG franchise pack in Settings
- **THEN** local storage for that franchise pack is removed without affecting vault items or core coin/banknote/bullion lookup tables

### Requirement: Mobile scan review exposes card attribute inputs
Native Mobile `ScanReviewScreen` SHALL expose editable `card_game`, `set_name`, `set_code`, `card_number`, `rarity`, `card_finish`, `card_edition`, `language`, and `raw_condition` inputs matching Web `ScanDetailsForm`.

#### Scenario: Mobile user edits card fields before saving scanned card
- **WHEN** a user scans a trading card on iOS or Android and opens review
- **THEN** all 9 card attribute fields are visible and editable before saving to the vault
