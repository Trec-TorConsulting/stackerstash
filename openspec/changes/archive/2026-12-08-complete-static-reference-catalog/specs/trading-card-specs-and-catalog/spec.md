# Spec Delta

## ADDED Requirements

### Requirement: Durable local franchise set indexes beyond weekly stubs
The system SHALL persist durable local set-index records for supported franchises (at minimum Pokémon TCG, Magic: The Gathering via Scryfall-compatible set codes, Yu-Gi-Oh, and sports/collectible franchises already in product scope) so set name/code resolution works offline between syncs, and SHALL retain curated high-value individual card seeds for common ID targets.

#### Scenario: Set code resolves offline after sync
- **WHEN** intake provides a known set code such as a Scryfall or Pokémon set code already synced into `StaticCardSpec` (or equivalent index rows)
- **THEN** local matching resolves franchise, set name, and set code without a live upstream call

#### Scenario: Curated iconic card seed matches offline
- **WHEN** OCR or text identifies a curated high-value seed card (for example Base Set Charizard or Black Lotus) present in local fixtures
- **THEN** matching returns card name, set, number, rarity, and external id stubs with zero AI tokens

### Requirement: Card corpus completeness without proprietary price grids
The system SHALL expand card reference coverage via permitted public set/card feeds and curated seeds for identification metadata (name, set, number, rarity, finish, external ids) and SHALL NOT bulk-store proprietary TCG price-guide matrices as static reference tables.

#### Scenario: Weekly card sync upserts set indexes, not price grids
- **WHEN** weekly reference sync runs for trading cards
- **THEN** it upserts set/card identity indexes from permitted sources and does not insert TCGPlayer/PriceCharting price matrices into static reference tables
