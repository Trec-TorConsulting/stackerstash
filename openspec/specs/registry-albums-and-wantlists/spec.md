# registry-albums-and-wantlists Specification

## Purpose
Supports competitively scored registry albums and want-lists that match incoming inventory and dealer desk opportunities.

## Requirements

### Requirement: Canonical and custom album/registry set completion
The system SHALL provide seeded album/registry templates (`Dansco 7070`, `Morgan Dollars`, `Lincoln Cents`, `American Silver Eagles`, `US Type Notes`, `Pokémon Base Set`) plus a Custom Set Builder, rendering a visual grid of Owned vs. Missing slots with Completion % and Average Grade.

#### Scenario: Viewing a Dansco 7070 Type Set album grid
- **WHEN** a user creates a `Dansco 7070` album and runs auto-match against their vault
- **THEN** the visual grid displays owned slots with item thumbnails and grade badges, grays out missing slots, and computes Completion % and Average Grade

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
