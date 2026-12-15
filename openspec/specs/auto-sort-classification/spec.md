# auto-sort-classification Specification

## Purpose
Provides local-first background classification and normalization of collection items into canonical primary categories and sub-categories (Country/Origin including Ancient for Coins and Paper Currency; Mint/Pourer/Refiner for Bars and Rounds), respecting manual overrides and workspace preferences.

## Requirements

### Requirement: Background primary category normalization
The system SHALL classify each collection item in the background into a canonical primary sort category (`Coins`, `Paper Currency`, `Bars / Ingots`, `Rounds`, `Trading Cards`, or `Other`), mapping graded slabs and holders to their underlying item type.

#### Scenario: Graded coin slab sorted under Coins
- **WHEN** an item with category `SLAB` or `FLIPPER` represents a coin (e.g., PCGS/NGC/ANACS/CACG graded coin or coin title/denomination) and auto-sort runs
- **THEN** the system assigns its primary sort category to `Coins` while preserving its underlying `category` and `grading_service` metadata

#### Scenario: Graded paper banknote sorted under Paper Currency
- **WHEN** an item with category `SLAB` has grading service `PMG` or `PCGS_BANKNOTE` or banknote metadata and auto-sort runs
- **THEN** the system assigns its primary sort category to `Paper Currency`

#### Scenario: Raw or graded trading card sorted under Trading Cards
- **WHEN** an item has category `CARD`, or has category `SLAB` with a card grading service (`PSA`, `BGS`, `CGC`, `SGC`, `TAG`) or card metadata, and auto-sort runs
- **THEN** the system assigns its primary sort category to `Trading Cards`

### Requirement: Sub-category assignment by item type
The system SHALL assign a normalized sub-category for each item based on its primary sort category: Country/Origin (including `Ancient` for ancient coinage/notes) for `Coins` and `Paper Currency`, Mint/Pourer/Refiner for `Bars / Ingots` and `Rounds`, and Franchise/Game/Sport for `Trading Cards`.

#### Scenario: Coins sorted by country and ancient era
- **WHEN** auto-sort processes coins from "USA", "Mexico", and "Roman Empire"
- **THEN** the system normalizes their sub-categories to `United States`, `Mexico`, and `Ancient` respectively

#### Scenario: Silver bars sorted by mint or pourer
- **WHEN** auto-sort processes silver bars from "Geiger Edelmetalle", "Engelhard", and a custom poured bar with no major mint
- **THEN** the system assigns sub-categories `Geiger Edelmetalle`, `Engelhard`, and `Hand-Poured / Generic` (or the detected pourer name) respectively

#### Scenario: Trading cards sorted by franchise, game, or sport
- **WHEN** auto-sort processes trading cards for Pokémon, Magic: The Gathering, Yu-Gi-Oh!, Lorcana, One Piece, or Baseball
- **THEN** the system normalizes their sub-categories to `Pokémon`, `Magic: The Gathering`, `Yu-Gi-Oh!`, `Disney Lorcana`, `One Piece`, and `Sports — Baseball` (or `Other Cards` when franchise is unknown)

#### Scenario: Missing or unidentifiable sub-category
- **WHEN** an item lacks sufficient metadata to determine a country, mint/pourer, or card franchise
- **THEN** the system assigns `Uncategorized` as the sub-category without failing item creation

### Requirement: Local-first background execution without cloud dependency
The system SHALL execute all `auto_sort` item and workspace classification jobs via Celery tasks (eliminating the `threading.Thread(..., daemon=True)` fallback in `_dispatch_background`), configured with `acks_late=True`, `soft_time_limit`, `time_limit`, `autoretry_for` with `retry_backoff=True` and `max_retries=3`, and JSON-only task serialization, while never auto-creating global `TaxonomyNode` rows from untrusted LLM output.

#### Scenario: Auto-sort dispatches via Celery with retry and timeout guarantees
- **WHEN** an item is created or bulk re-sort is triggered in a workspace with Auto-Sort enabled
- **THEN** `_dispatch_background` enqueues the Celery task with `acks_late=True`, explicit `soft_time_limit`/`time_limit`, and exponential retry backoff without spawning a web-worker daemon thread

#### Scenario: Item created via intake or import triggers background sort
- **WHEN** a user creates an item manually, via camera/upload intake, or via CSV import in a workspace with auto-sort enabled
- **THEN** the item is saved immediately and a background task populates `sort_category` and `sort_subcategory`

#### Scenario: Cloud providers are unconfigured or disabled
- **WHEN** auto-sort runs in an environment with no Gemini or external cloud API key configured
- **THEN** the system completes classification using local deterministic rules (and local Ollama if configured)

### Requirement: Manual override preservation
The system SHALL allow users to manually override an item's primary sort category or sub-category and SHALL NOT overwrite manually overridden items during background auto-sort or bulk re-sort runs.

#### Scenario: Pinned manual sub-category is preserved
- **WHEN** a user sets a custom sub-category on an item (marking it manually overridden) and later triggers a collection re-sort or updates unrelated item fields
- **THEN** the background auto-sort task skips updating that item's sort category and sub-category

#### Scenario: User resets item to auto-sort
- **WHEN** a user clears the manual override flag on an item
- **THEN** the system re-enqueues the item for background auto-sort classification

### Requirement: Workspace opt-out and bulk re-sort
The system SHALL skip automatic background classification for workspaces where auto-sort is disabled, while allowing users to trigger an on-demand re-sort of unpinned items.

#### Scenario: Auto-sort disabled in workspace
- **WHEN** a workspace has `auto_sort_enabled` set to false and a new item is created
- **THEN** the system does not enqueue background auto-sort for that item

#### Scenario: On-demand re-sort of unpinned items
- **WHEN** a user triggers a re-sort action for their workspace
- **THEN** the system enqueues background classification for all items in the workspace that do not have manual override enabled

### Requirement: Full-depth taxonomy path classification
Background auto-sort SHALL assign each item a hierarchical taxonomy path consistent with `collectible-taxonomy`, not only a primary sort category and a single subcategory string.

#### Scenario: Goldback maps under Paper Currency / Goldback
- **WHEN** an item is identified as a Goldback
- **THEN** auto-sort assigns a path under `Paper Currency / Goldback` (with further series/year nodes when known)

#### Scenario: Silverback maps under Paper Currency / Silverback
- **WHEN** an item is identified as a Silverback (silver-backed note product)
- **THEN** auto-sort assigns a path under `Paper Currency / Silverback`

#### Scenario: World coin country depth
- **WHEN** a non-US (or non-home) circulating coin has a resolved country of origin
- **THEN** auto-sort assigns a path under `Coins / World / <country>` (and deeper denomination/year nodes when known)

#### Scenario: Flip holder under Coins / Flip-2x2
- **WHEN** an item is classified as a soft flip or 2x2 presentation
- **THEN** auto-sort assigns a path under `Coins / Flip-2x2`

#### Scenario: Frack under Trading Cards / Frack
- **WHEN** an item is a collector card containing fractional precious metal
- **THEN** auto-sort assigns a path under `Trading Cards / Frack` (with metal/brand children when known)

#### Scenario: Trading card sport team year
- **WHEN** a sports trading card has resolved sport, team, and year
- **THEN** auto-sort assigns a path under `Trading Cards / Trading / <sport> / <team> / <year>` (or the seeded equivalent hierarchy)

#### Scenario: Premium bar mint
- **WHEN** a bar is identified as Geiger, Valcambi, or another seeded premium mint/refiner
- **THEN** auto-sort assigns a path under Bars / Ingots (or Rounds) including that mint node

### Requirement: Coin in a 2x2 sorts under Flip-2x2
A circulating coin recorded as housed in a 2x2 SHALL sort under `Coins / Flip-2x2` while its category remains `COIN`.

#### Scenario: 1979 cent filed under the flip path
- **WHEN** auto-sort runs on a `COIN` whose title is a 1979 Lincoln Memorial cent and whose notes or holder record say it is in a 2x2
- **THEN** the taxonomy path is under `Coins / Flip-2x2` and the category stays `COIN`

#### Scenario: Loose cent without a flip stays with its country
- **WHEN** auto-sort runs on a Lincoln cent with no 2x2 holder record
- **THEN** the path is not forced under `Coins / Flip-2x2`
