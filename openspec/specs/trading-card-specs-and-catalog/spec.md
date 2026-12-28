# trading-card-specs-and-catalog Specification

## Purpose

Defines structured card-specific metadata, reference catalog matching, external TCG/card enrichment, and card specification UI presentation for trading cards, Pokémon cards, and sports/collectible cards.

## Requirements

### Requirement: Structured trading card metadata schema
The system SHALL store and expose structured card attributes on `CARD` items (and card-graded `SLAB` items), including franchise/game (`card_game`), set name (`set_name`), set code (`set_code`), card number (`card_number`), rarity (`rarity`), finish/variant (`card_finish`), edition (`card_edition`), language (`language`), and raw condition (`raw_condition`: `NM`, `LP`, `MP`, `HP`, `DMG`).

#### Scenario: Creating or updating a Pokémon card with structured attributes
- **WHEN** a user saves a `CARD` item with `card_game="Pokémon"`, `set_name="Base Set"`, `card_number="4/102"`, `rarity="Holo Rare"`, `card_finish="Holo"`, `card_edition="1st Edition"`, and `language="English"`
- **THEN** the API persists and returns those structured card attributes alongside standard item fields

#### Scenario: Tracking raw card condition separately from slabbed grade
- **WHEN** a user logs an ungraded `CARD` item with `raw_condition="LP"` and `grading_service="NONE"`
- **THEN** the item displays `LP (Lightly Played)` as its raw condition without requiring a third-party slab grade

### Requirement: External TCG and card catalog enrichment
The system SHALL enrich `CARD` items with authoritative set, numbering, rarity, and external catalog identifiers (`pokemon_tcg_id`, `tcgplayer_id`, `scryfall_id`, `pricecharting_id`) from zero-key public APIs (such as Pokémon TCG API and Scryfall) or local reference data during appraisal, recording field-level provenance.

#### Scenario: Enriching a Pokémon card via Pokémon TCG API
- **WHEN** a `CARD` item has `card_game="Pokémon"` and a recognizable card name and number or set
- **THEN** the enrichment step queries the Pokémon TCG reference/API, populates missing set code, rarity, artist, and `pokemon_tcg_id`, and records provenance without overwriting user-entered values

#### Scenario: Enriching a Magic: The Gathering card via Scryfall
- **WHEN** a `CARD` item has `card_game="Magic: The Gathering"` and a recognizable card name and set
- **THEN** the enrichment step queries Scryfall, populates missing set code, rarity, artist, and `scryfall_id`, and records provenance

### Requirement: Card Specifications UI panel
The system SHALL render a dedicated `Card Specifications` card on `ItemDetailPage` for `CARD` items (and slabs whose underlying item is a card), displaying franchise, set, card number, rarity, finish/parallel, edition, language, raw condition, subgrades, and clickable external catalog links, while strictly omitting numismatic specifications, denomination, and bullion metal/melt metrics.

#### Scenario: Viewing a Pokémon card detail page
- **WHEN** a user opens `ItemDetailPage` for a `CARD` item
- **THEN** the page displays `Card Specifications` with set, number, rarity, finish, edition, and condition, and completely hides numismatic fields (mintage, edge type, diameter, thickness), denomination, and metal weight / melt floor

#### Scenario: Viewing a PSA-graded Pokémon slab detail page
- **WHEN** a user opens `ItemDetailPage` for a `SLAB` item with `grading_service="PSA"` and card attributes
- **THEN** the page displays `Card Specifications` rather than `Numismatic Specifications`, and hides metal weight, melt value, and coin dimensions

### Requirement: Structured grading sub-grades and TAG 1000-point score
The system SHALL support storing and displaying structured grading sub-grades in card `attributes`/`specs` for BGS (Centering, Corners, Edges, Surface on 1–10 scale) and TAG Grading (1000-point TAG Score plus front/back Centering, Corners, Edges, Surface metrics).

#### Scenario: TAG-graded card displays 1000-point score and DIG link
- **WHEN** a user views a card with `grading_service = "TAG"` and a valid 8-character cert number
- **THEN** the card specs UI displays the TAG Score (if recorded), sub-grades (if recorded), and a direct link to the TAG DIG Report (`https://my.taggrading.com/card/{cert}`)

#### Scenario: BGS-graded card displays sub-grades
- **WHEN** a user views a card with `grading_service = "BGS"` and recorded sub-grades
- **THEN** the card specs UI displays Centering, Corners, Edges, and Surface sub-grades alongside the overall grade

### Requirement: PSA population and SpecID in card specs
The system SHALL store and display `psa_spec_id`, `total_population`, and `population_higher` in card specs when returned by PSA cert lookup.

#### Scenario: PSA population displayed on card detail
- **WHEN** a PSA-graded card has cached or fetched population data
- **THEN** the card specs UI displays Total Population and Population Higher

### Requirement: Static multi-franchise TCG and sports card checklists
The system SHALL maintain a server-side static reference dataset covering Pokémon, Magic: The Gathering, Yu-Gi-Oh!, Disney Lorcana, One Piece, and flagship Sports Cards (Topps, Bowman, Panini, Upper Deck) with set codes, card numbers, rarities, parallels/finishes, and external catalog IDs.

#### Scenario: Offline matching of TCG set code and card number
- **WHEN** user input or OCR text provides a recognized card set code and number across any supported franchise (such as Pokémon `SV01 025/198`, MTG `LEA 232`, Yu-Gi-Oh! `LOB-001`, Lorcana `TFC 1/204`, or One Piece `OP01-001`)
- **THEN** the system resolves the card name, franchise, set name, rarity, finish, release year, and external catalog IDs locally from `StaticCardSpec` with zero external API or AI calls

#### Scenario: Normalize sports card parallel and insert shorthand
- **WHEN** a sports card title or OCR text contains flagship brand and parallel terminology (such as `Panini Prizm Silver`, `Topps Chrome Refractor`, `Superfractor 1/1`, `RPA`, `SSP`, `Kaboom`, or `Downtown`)
- **THEN** the system resolves canonical manufacturer, parallel/finish tier, and rookie/case-hit metadata from the static sports card taxonomy

### Requirement: Trading card physical dimensions, protection sizing, and print-run markers
The system SHALL maintain static reference constants for standard and vintage trading card dimensions, point-thickness (`35pt`–`360pt`) sleeve/toploader/One-Touch compatibility, graded slab outer dimensions, and vintage print-run identifiers (e.g., Pokémon Shadowless/1st Edition, MTG Alpha/Beta/Unlimited).

#### Scenario: Recommend protection sizing for thick patch or standard TCG card
- **WHEN** a collector queries storage fit for a standard Pokémon/MTG card (`35pt`), a Chrome/Prizm card (`55pt`), or a thick memorabilia patch card (`130pt`–`180pt`)
- **THEN** the system returns exact card dimensions (width/height in mm and inches) and the matching sleeve, toploader, magnetic One-Touch, and graded slab holder dimensions

#### Scenario: Identify vintage print-run variant markers
- **WHEN** a collector inspects a 1999 Pokémon Base Set card or 1993 Magic: The Gathering card
- **THEN** the static catalog provides diagnostic print-run markers (such as copyright year `1999` vs. `1999-2000` and Shadowless border traits, or Alpha rounded corners vs. Beta/Unlimited borders)

### Requirement: Official trading card grading centering and subgrade rubrics
The system SHALL store static grading centering tolerances and subgrade rubrics for PSA, BGS (including Black Label 10), CGC, SGC, and TAG (1000-point scale) to ground raw card grade estimation and grading ROI analysis.

#### Scenario: Ground raw card grade estimate with official centering rubric
- **WHEN** a user views `EstimatedGradeCard` or runs grading ROI analysis for a raw `CARD` item
- **THEN** the system surfaces the target service's centering threshold (such as PSA 10 `55/45`–`60/40` front / `75/25` back or BGS Black Label `50/50`) alongside fee-backed `grading_upside_usd`

### Requirement: Tiered trading card catalog synchronization
The system SHALL synchronize all available sets from Scryfall, Pokémon TCG, and YGOProDeck without an arbitrary `[:15]` slice, enforce `resp.raise_for_status()`, send required `User-Agent`/`Accept` headers, and bound outbound response sizes.

#### Scenario: Weekly multi-franchise TCG set and checklist sync
- **WHEN** the weekly catalog sync task runs
- **THEN** the system fetches updated set indexes from configured public endpoints, validates records via Pydantic schemas, upserts into `StaticCardSpec` idempotently, and falls back cleanly to bundled fixtures on network failure

#### Scenario: Daily card population and new-release sync
- **WHEN** the daily sync task runs
- **THEN** the system updates `StaticGradingReference` card population baselines (PSA, BGS, CGC, SGC, TAG) and indexes newly launched card sets without interrupting offline lookup availability

#### Scenario: Full set catalog ingested during weekly sync
- **WHEN** `run_weekly_static_sync` fetches sets from Scryfall, Pokémon TCG, or YGOProDeck
- **THEN** it iterates over all returned sets without truncating to `[:15]` and records non-2xx HTTP responses in `ReferenceSyncLog.errors`

#### Scenario: Upstream rate limit or 5xx error surfaced
- **WHEN** an upstream card catalog API returns HTTP `429` or `503` after retries are exhausted
- **THEN** `resp.raise_for_status()` records the failure in `ReferenceSyncLog` and marks the sync `PARTIAL` or `FAILED` rather than `SUCCESS`

### Requirement: Camera auto-detection intake and OCR pattern enrichment
The intake pipeline SHALL map detected card camera scans (`detectedShape === 'card'`) directly into `category = "CARD"`, initialize card framing in intake, and expand local OCR pattern heuristics to recognize card game stats (HP, ATK, DEF, Energy, Trainer, 1st Edition, Rookie/RC) and card copyright markers even when prominent franchise keywords are absent on the front artwork.

#### Scenario: Guided camera completes card capture
- **WHEN** a user captures obverse or reverse photos in guided camera with `detectedShape === 'card'`
- **THEN** the intake staging form automatically assigns `category = "CARD"`, applies card crop presets, and renders trading card specification fields

#### Scenario: Raw card OCR extraction without explicit franchise title
- **WHEN** OCR text from a raw card front contains card identifiers (such as "120 HP", "Stage 1", "Rookie Card", "RC", "1st Edition", or copyright notices like "Nintendo", "Wizards of the Coast", "Panini", "Topps", "Upper Deck", or "Bowman")
- **THEN** the local OCR parsing heuristic identifies the item as a card (`is_card = True`), assigns `category = "CARD"`, and preserves zero bullion weight/metal values

### Requirement: Frack card as Trading Cards taxonomy branch
The system SHALL treat Frack cards (collector cards embedding fractional precious metal such as a grain of gold or silver, often as a small round or bar insert) as a first-class branch under Trading Cards / Frack, distinct from standard trading-card franchises, while retaining metal weight/purity attributes when known.

#### Scenario: Frack identified separately from TCG
- **WHEN** Vision or intake classifies an item as a Frack card
- **THEN** the suggested taxonomy path is under `Trading Cards / Frack` and metal attributes may be populated without requiring a sports/TCG franchise path

#### Scenario: Frack cutout uses card shape
- **WHEN** a Frack card photo is uploaded with clean cutout
- **THEN** processing uses rectangular card isolation (full outer face including metal window), not circular coin-only dual-split

### Requirement: Trading hierarchy depth for sports and TCG
Trading card taxonomy under `Trading Cards / Trading` SHALL support sport or franchise children and further logical descendants (team/set/year as applicable) for search and reporting.

#### Scenario: Baseball card deep path
- **WHEN** a baseball card is identified with team and year
- **THEN** the suggested path includes Trading → Baseball (or Sport) → team → year segments consistent with the seeded tree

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

### Requirement: Expanded opt-in TCG and Sports Card packs
The compiled card-pack manifest SHALL expose 6 facts-only opt-in packs (`pokemon`, `mtg`, `yugioh`, `sports_nfl`, `sports_mlb`, `sports_nba`) with verified SHA-256 hashes, where `pokemon` contains at least 200 entries, `mtg` at least 100, `yugioh` at least 75, and each sports pack at least 75 entries.

#### Scenario: API serves all 6 TCG and Sports Card packs
- **WHEN** a client requests `GET /api/v1/catalog/reference/tcg-packs/`
- **THEN** the manifest lists `pokemon`, `mtg`, `yugioh`, `sports_nfl`, `sports_mlb`, and `sports_nba` with SHA-256 hashes and accurate `card_count` values

#### Scenario: Sports card OCR resolves flagship NFL and MLB cards offline
- **WHEN** a user scans a `2024 Topps Jalen Hurts #167` or `2019 Panini Prizm Shohei Ohtani #153`
- **THEN** the compiled sports pack contains a matching entry with `set_code`, `card_number`, `card_name`, and `rarity`

### Requirement: Eight Facts-Only TCG and Sports Card Packs
`scripts/compile_tcg_packs.py` SHALL compile at least 8 facts-only opt-in packs (`pokemon`, `mtg`, `yugioh`, `sports_nfl`, `sports_mlb`, `sports_nba`, `sports_nhl`, `sports_soccer`) totaling at least 2,500 cards, support optional `--ingest-open-bulk` ingestion, and pair with at least 120 `cards_ocr.csv` rules plus `PSA`/`BGS`/`SGC`/`CGC`/`TAG` slab rules.

#### Scenario: Compiled card pack manifest passes facts-only hygiene
- **WHEN** `scripts/compile_tcg_packs.py` runs
- **THEN** `manifest.json` lists 8 packs totaling at least 2,500 entries with zero USD price keys
