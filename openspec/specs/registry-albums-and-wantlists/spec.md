# registry-albums-and-wantlists Specification

## Purpose
Supports competitively scored registry albums and want-lists that match incoming inventory and dealer desk opportunities.

## Requirements

### Requirement: Canonical and custom album/registry set completion
The system SHALL provide an expanded catalog of **59 official seeded album/registry templates** organized across 11 subcategories (`US_TYPE`, `US_CENTS`, `US_NICKELS`, `US_DIMES`, `US_QUARTERS`, `US_HALVES`, `US_DOLLARS`, `BULLION`, `CURRENCY`, `WORLD`, `CARDS`) plus a Custom Set Builder, rendering a visual grid of Owned vs. Missing slots with Completion % and Average Grade.

The official catalog SHALL cover:
- **U.S. Type Sets (`US_TYPE`)**: `Dansco 7070 US Type Set` (76 slots), `Dansco 7070 Gold Type Page (1849–1933)`, and `Constitutional 90% Silver Type Set`.
- **U.S. Cents & Copper (`US_CENTS`)**: Early U.S. Copper & Minor Type Set, Flying Eagle & Indian Head Cents (1856–1909), Lincoln Wheat Cents (1909–1958), Whitman Folders #1 (1909–1940) & #2 (1941–1974), Lincoln Memorial & 2009 Bicentennial Cents (1959–2009), and Lincoln Union Shield Cents (2010–2026).
- **U.S. Nickels (`US_NICKELS`)**: Shield Nickels, Liberty Head (V) Nickels, Buffalo Nickels (1913–1938), Jefferson Wartime Silver Nickels (1942–1945), Jefferson Nickels Classic (1938–1964), and Jefferson Nickels Modern (1965–2026).
- **U.S. Dimes (`US_DIMES`)**: Barber Dimes, Mercury Dimes (1916–1945), Roosevelt Dimes 90% Silver (1946–1964), and Roosevelt Dimes Clad (1965–2026).
- **U.S. Quarters (`US_QUARTERS`)**: Barber Quarters, Standing Liberty Quarters (1916–1930), Washington Quarters 90% Silver (1932–1964), Washington Quarters Clad (1965–1998), 50 State & Territories Quarters, America the Beautiful National Parks Quarters (incl. 2019-W/2020-W), and American Women & 2026 Semiquincentennial Quarters.
- **U.S. Half Dollars (`US_HALVES`)**: Barber Half Dollars, Walking Liberty Half Dollars Complete (1916–1947) & Short Set (1941–1947), Franklin Half Dollars (1948–1963), Kennedy Half Dollars Silver Era (1964–1970) & Complete (1964–2026), and Classic U.S. Commemorative Half Dollars (50-coin type set).
- **U.S. Dollars (`US_DOLLARS`)**: Trade Dollars (1873–1878), Morgan Dollars Complete (96 slots) & Carson City (CC) Set (13 slots), Peace Dollars (1921–1935), Eisenhower Dollars (1971–1978), Susan B. Anthony & Sacagawea / Native American Dollars (1979–2026), and Presidential Dollars.
- **Sovereign Bullion (`BULLION`)**: American Silver Eagles (1986–2026), American Gold Eagles (1986–2026), Canadian Silver Maple Leafs (1988–2026), Mexican Silver Libertads (1982–2026), Royal Mint Queen's Beasts, and Perth Mint Lunar Zodiac.
- **Paper Currency & Goldbacks (`CURRENCY`)**: US Small-Size Type Notes, Federal Reserve 12-District Set, Small-Size Silver Certificates & WWII Emergency Notes, Legal Tender Red Seal Type Set, Large-Size Horseblanket Type Notes, and Goldbacks Complete State & Denomination Set.
- **World Coins (`WORLD`)**: World LMU & Sovereign Gold Type Set and Canadian 1967 Centennial Wildlife Set.
- **Trading Cards (`CARDS`)**: Pokémon Base Set (102 cards), Pokémon Jungle Holos, Magic: The Gathering Power Nine, and Baseball Hall of Fame Rookie Cards.

`GET /api/v1/registry/templates` SHALL return `subcategory` and `key_date_count` alongside `slot_count`, and SHALL automatically seed missing official templates whenever any slug in `TEMPLATES` is absent or lacks a `subcategory`.

#### Scenario: Viewing a Dansco 7070 Type Set album grid
- **WHEN** a user creates a `Dansco 7070` album and runs auto-match against their vault
- **THEN** the visual grid displays owned slots with item thumbnails and grade badges, grays out missing slots, and computes Completion % and Average Grade

#### Scenario: Browsing templates by high-level type section and denomination
- **WHEN** a user opens Albums & Registry on the web app
- **THEN** they can filter official templates by high-level type section (`U.S. Coins`, `Sovereign Bullion`, `U.S. Paper & Goldbacks`, `World Coins`, `Trading Cards`), drill down by denomination when `U.S. Coins` is active, search templates by keyword, pick from `<optgroup>`-sectioned options, and preview the selected template's description, slot count, and key-date count

#### Scenario: Auto-matching specialized denominations and Goldbacks
- **WHEN** a user runs auto-match on a vault containing Half Cents, Twenty-Cent pieces, Pre-1933 gold (`$2.50`, `$3`, `$5`, `$10`, `$20`), or Goldbacks (`1/2` through `100`)
- **THEN** `denomination_key()` normalizes each denomination cleanly (`half_cent`, `twenty_cent`, `gold_2_50`, `gold_3`, `gold_5`, `gold_10`, `gold_20`, `<denom>_goldback`) so items fill their exact matching slots

### Requirement: Cross-slab unified registry scoring
The system SHALL compute a unified set score across `PCGS`, `NGC`, `CACG`, `ANACS`, `PMG`, `PSA`, `BGS`, `CGC`, and `RAW` items within the same album without excluding competing grading services.

#### Scenario: Scoring a mixed PCGS, NGC, and CACG Morgan Dollar set
- **WHEN** a Morgan Dollar album contains an `1881-S` in `PCGS MS65`, an `1893-S` in `NGC VF30`, and an `1885-CC` in `CACG MS64`
- **THEN** the unified registry engine includes all three slabs in the set's total score and weighted average grade

### Requirement: "What If?" upgrade and acquisition simulator
The system SHALL provide a **"What If?" Simulator** (`POST /api/v1/registry/sets/{set_id}/what-if`) that previews the exact set score, completion %, average grade, and cost delta of adding a missing coin or upgrading an existing slot without modifying vault data.

#### Scenario: Simulating an MS63-to-MS65 upgrade at a coin show
- **WHEN** a user enters a candidate `1895-O Morgan MS65` at `$1,800` into the "What If?" Simulator for their Morgan set
- **THEN** the simulator displays the projected new set score, grade gain, and net cost delta without persisting any change

### Requirement: Want-List, Trade-List, and target-price alerts
The system SHALL let users manage a **Want-List** (auto-populatable from missing album slots) with `max_price` and `min_grade` targets, mark vault items `FOR_SALE` / `FOR_TRADE` as a shareable **Trade-List**, and notify users when monitored marketplace listings meet target prices.

#### Scenario: Auto-populating Want-List from missing album slots
- **WHEN** a user clicks **Add Missing Slots to Want-List** on an incomplete album
- **THEN** the system creates `WantListItem` entries for each empty slot and monitors configured marketplace feeds for listings below `max_price`

### Requirement: Full Dansco 7070, Whitman folders, and Key vs Common slot badges
The seeded album templates SHALL include a complete 76-slot `Dansco 7070 U.S. Type Set`, Whitman Lincoln Cent folders (`1909–1940`, `1941–1974`), and Morgan/Peace/Mercury/Walking Liberty/Jefferson sets with `slot_tier` (`KEY_DATE` | `SEMI_KEY` | `COMMON` | `VARIETY`) on every `RegistrySlot`, and both Web and Mobile album slot grids SHALL badge empty slots clearly as `Key Date`, `Semi-Key`, or `Common`.

#### Scenario: Dansco 7070 exposes all 76 core type slots
- **WHEN** a user selects the `Dansco 7070 U.S. Type Set` template on Web or Mobile
- **THEN** the album creates 76 canonical slots covering Half Cents through Modern Dollars with accurate `slot_tier` tags

#### Scenario: Mobile AlbumsScreen reaches full parity with Web
- **WHEN** a collector opens Albums on iOS or Android
- **THEN** they can browse and instantiate official templates, view the slot grid with Key Date vs. Common badges, auto-match vault items, run the What-If upgrade simulator, and push missing slots to their Want List

### Requirement: Suggest official album templates from current vault inventory
The system SHALL evaluate active items in the user's workspace against official `RegistryTemplate`s not yet started by that workspace and expose `GET /api/v1/registry/templates/suggestions` returning ranked suggestions with `template_id`, `slug`, `name`, `category`, `subcategory`, `matched_count`, `slot_count`, and `completion_pct`. Both Web (`AlbumsPage`) and Mobile (`AlbumsScreen`) SHALL display these suggestions with a one-click action to create the album with `auto_match: true` so matched items are slotted immediately and missing slots are visible.

#### Scenario: User with Morgan Dollars receives a Morgan Dollars album suggestion
- **WHEN** a workspace owns multiple active Morgan Dollars and does not yet have a Morgan Dollars album
- **THEN** `GET /api/v1/registry/templates/suggestions` returns the Morgan Dollars template with `matched_count > 0` and Web/Mobile display a one-click button to start and auto-match that album

#### Scenario: Already-started templates are excluded from suggestions
- **WHEN** a workspace already has an album created from a `RegistryTemplate`
- **THEN** that template is omitted from `GET /api/v1/registry/templates/suggestions`
