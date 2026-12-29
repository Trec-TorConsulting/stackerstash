# Spec Delta

## ADDED Requirements

### Requirement: Legacy Pokémon identifiers keep resolving
The system SHALL maintain a mapping from legacy Pokémon set and card identifiers to current ones. Lookups, stored records and saved items that use a legacy identifier SHALL resolve to the same card without creating duplicates.

#### Scenario: Legacy set code
- **WHEN** a lookup uses the legacy code `sv1` and number 25
- **THEN** it resolves to the same card as `sv01` number 25

#### Scenario: Resync
- **WHEN** weekly sync runs over records created from the old provider
- **THEN** matching records are updated in place

#### Scenario: Unmapped identifier
- **WHEN** a legacy identifier has no mapping
- **THEN** the record is kept, flagged for review, and not guessed

### Requirement: Retired provider is unused
The system SHALL make no requests to pokemontcg.io and SHALL NOT show links to it. Historical valuation records that name the old provider SHALL remain readable.

#### Scenario: Card detail
- **WHEN** a user opens a Pokémon card saved with only a legacy identifier
- **THEN** no pokemontcg.io link is shown

#### Scenario: History
- **WHEN** a past valuation names the old provider
- **THEN** it still displays

## MODIFIED Requirements

### Requirement: External TCG and card catalog enrichment
The system SHALL enrich `CARD` items with authoritative set, numbering, rarity, and external catalog identifiers (`tcgdex_id`, `tcgplayer_id`, `scryfall_id`, `pricecharting_id`) from zero-key public APIs (such as TCGdex and Scryfall) or local reference data during appraisal, recording field-level provenance.

#### Scenario: Enriching a Pokémon card via Pokémon TCG API
- **WHEN** a `CARD` item has `card_game="Pokémon"` and a recognizable card name and number or set
- **THEN** the enrichment step queries the TCGdex reference/API, populates missing set code, rarity, artist, and `tcgdex_id`, and records provenance without overwriting user-entered values

#### Scenario: Enriching a Magic: The Gathering card via Scryfall
- **WHEN** a `CARD` item has `card_game="Magic: The Gathering"` and a recognizable card name and set
- **THEN** the enrichment step queries Scryfall, populates missing set code, rarity, artist, and `scryfall_id`, and records provenance

### Requirement: Tiered trading card catalog synchronization
The system SHALL synchronize all available sets from Scryfall, TCGdex, and YGOProDeck without an arbitrary `[:15]` slice, enforce `resp.raise_for_status()`, send required `User-Agent`/`Accept` headers, and bound outbound response sizes.

#### Scenario: Weekly multi-franchise TCG set and checklist sync
- **WHEN** the weekly catalog sync task runs
- **THEN** the system fetches updated set indexes from configured public endpoints, validates records via Pydantic schemas, upserts into `StaticCardSpec` idempotently, and falls back cleanly to bundled fixtures on network failure

#### Scenario: Daily card population and new-release sync
- **WHEN** the daily sync task runs
- **THEN** the system updates `StaticGradingReference` card population baselines (PSA, BGS, CGC, SGC, TAG) and indexes newly launched card sets without interrupting offline lookup availability

#### Scenario: Full set catalog ingested during weekly sync
- **WHEN** `run_weekly_static_sync` fetches sets from Scryfall, TCGdex, or YGOProDeck
- **THEN** it iterates over all returned sets without truncating to `[:15]` and records non-2xx HTTP responses in `ReferenceSyncLog.errors`

#### Scenario: Upstream rate limit or 5xx error surfaced
- **WHEN** an upstream card catalog API returns HTTP `429` or `503` after retries are exhausted
- **THEN** `resp.raise_for_status()` records the failure in `ReferenceSyncLog` and marks the sync `PARTIAL` or `FAILED` rather than `SUCCESS`

### Requirement: Opt-in downloadable TCG franchise packs
The system SHALL keep the default offline static corpus under 4 MB (Coins + Banknotes + Bullion) and SHALL expose opt-in, SHA-256-versioned downloadable TCG franchise packs (`pokemon`, `mtg`, `yugioh`) built from openly licensed bulk datasets (`tcgdex/cards-database`, `MTGJSON`/Scryfall Bulk, `YGOPRODeck`) with zero copyrighted artwork or proprietary price grids, synced into IndexedDB on Web and `expo-sqlite` on Mobile.

#### Scenario: User opts into Pokémon TCG offline pack
- **WHEN** a user enables the Pokémon TCG pack in Settings on Web or Mobile
- **THEN** the client downloads the versioned pack, verifies its SHA-256 hash, stores it locally, and resolves `Base Set 4/102` -> `Charizard` offline in under 10 ms

#### Scenario: Users can remove optional TCG packs to reclaim storage
- **WHEN** a user disables or deletes an installed TCG franchise pack in Settings
- **THEN** local storage for that franchise pack is removed without affecting vault items or core coin/banknote/bullion lookup tables
