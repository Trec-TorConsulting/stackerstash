# collection-completeness Specification

## Purpose

Helps collectors finish series and sets by discovering started collections from vault holdings and listing missing members, using static knowledge and a shared global learning pool first, with BYOK AI only for unknown gaps that are then cached for everyone.

## Requirements

### Requirement: Discover started collections from vault holdings
The system SHALL scan active (non-sold, non-consigned-in) vault items and group them into started collections whenever at least one owned item matches a known set, series, or run definition from static collection packs or the global learning cache.

#### Scenario: Partial Lincoln cent run is discovered
- **WHEN** the vault contains Lincoln Memorial cents from different years and a local or learned definition lists that series by date and mint
- **THEN** the completeness engine includes that collection with owned slots filled and missing date/mint slots listed

#### Scenario: Partial trading card set is discovered
- **WHEN** the vault contains cards sharing a `set_name` / `set_code` with a checklist in static packs or global learnings
- **THEN** the engine includes that set with owned numbers filled and missing numbers listed

#### Scenario: Frack or fractional metal card series is discovered
- **WHEN** the vault contains Frack or fractional metal cards that share a cataloged or learned series identity
- **THEN** the engine includes that series with owned and missing members listed

#### Scenario: Unmatched one-off items do not invent gaps
- **WHEN** an item matches no static or learned set definition and BYOK learning is unavailable or skipped
- **THEN** that item does not create a false completeness collection

### Requirement: Static and global learnings before AI
Completeness matching SHALL resolve set membership and gaps from static collection packs and the global learning cache before any AI call. The completeness path SHALL NOT call platform (non-BYOK) Vision AI.

#### Scenario: Cache hit skips AI
- **WHEN** a started collection’s set definition or missing-slot list is already in the global learning cache or static packs
- **THEN** the report uses that data and makes no AI provider request for that set

### Requirement: Full static checklists for CORE series
`seed_core_collection_packs` SHALL seed factual set checklists with substantially complete slot lists for CORE identify series (including full Lincoln Wheat and Memorial date/mint slots where present in static packs), not five-row sample stubs. Demo-scale stubs alone SHALL NOT satisfy CORE for actively identified categories.

#### Scenario: Lincoln Wheat completeness uses full date/mint slots
- **WHEN** a vault owns a subset of Lincoln Wheat cents and CORE packs are seeded
- **THEN** missing slots reflect the full static checklist for that series, not a five-slot sample

### Requirement: BYOK AI only for unknown gaps with mandatory cache
On static and cache miss with usable vision BYOK, the system MAY call BYOK AI once to learn factual set slots. Successful learnings SHALL be stored globally without vault, user, photo, price, or holdings data. The same set or item identity SHALL NOT trigger a second AI call.

#### Scenario: First unknown set learns once
- **WHEN** a BYOK workspace opens completeness for a started set with no static or cached checklist
- **THEN** the system may call BYOK AI once, stores privacy-clean set facts globally, and returns gaps from that result

#### Scenario: Second vault reuses the learning
- **WHEN** another vault (BYOK or not) later needs the same set definition
- **THEN** the system serves the global cache/static row and does not call AI again for that set

#### Scenario: No BYOK skips AI
- **WHEN** static and cache miss and the workspace has no usable vision BYOK
- **THEN** the system does not call AI and surfaces unknown/incomplete catalog gaps for that collection

#### Scenario: Retry after BYOK limits clear
- **WHEN** a prior BYOK learning attempt was skipped for quota/limit and limits later clear
- **THEN** the system MAY retry learning for still-unknown sets on a later completeness run without re-calling for sets already cached

### Requirement: Report owned, missing, and completion progress
For each started collection, the system SHALL report title, category/kind, owned count, total defined slots, completion percentage, missing slot labels, and enough owned labels to verify matching.

#### Scenario: Incomplete set shows gaps
- **WHEN** a started American Silver Eagle date run is missing three cataloged years
- **THEN** completion is below 100% and those years appear in the missing list

#### Scenario: Complete defined set shows full completion
- **WHEN** every defined slot has at least one matching owned item and the definition is not catalog-limited
- **THEN** completion is 100% with an empty missing list

### Requirement: Condition or finish filters when implied
When owned members share an identifiable condition or finish cue (for example BU or a card finish) and the definition supports it, gaps SHALL use that cue; otherwise the base series/set list applies.

#### Scenario: BU penny date set
- **WHEN** owned Lincoln cents in a started run are identified as BU and the definition can filter by that cue
- **THEN** missing slots are the BU dates not yet owned

#### Scenario: Mixed condition without a shared cue
- **WHEN** owned members have mixed or unknown condition
- **THEN** the report uses the base series/set slot list

### Requirement: Incomplete or unknown catalog coverage is honest
When a definition is partial, INDEX-tier, or still unknown after static/cache (and AI skipped or failed), the system SHALL mark the collection catalog-limited or unknown-gaps and SHALL NOT claim absolute completeness.

#### Scenario: Partial checklist
- **WHEN** the vault owns every locally known slot but coverage is marked limited
- **THEN** the report states catalog coverage is limited

#### Scenario: Unknown gaps after miss
- **WHEN** static and cache miss and AI is unavailable or fails
- **THEN** the report shows the collection with an unknown-gaps / catalog-incomplete state for retry later

### Requirement: Cross-category coverage
The engine SHALL support coins (date/mint), slabs resolving to the same identity, rounds/bullion series when defined, paper/Goldback series, banknotes when defined, trading card sets, and Frack/fractional metal series, using the same owned/missing/progress shape.

#### Scenario: Mixed vault yields multiple rows
- **WHEN** a vault has a partial Morgan run and a partial Pokémon set
- **THEN** the result includes separate rows for each with their own missing lists

### Requirement: Unified canonical set-template loader with slot tiers
`CollectionPack` and `RegistryTemplate` SHALL be seeded from a single canonical set-template source with no duplicate or conflicting definitions, `CollectionPackSlot` SHALL store `slot_tier` (`KEY_DATE` | `SEMI_KEY` | `COMMON` | `VARIETY`), all repaired collector set definitions (including `2000-P` Cheerios Dollar) SHALL load without column-shifted metadata, and Goldback completeness packs SHALL use official denominations (`1/4`, `1/2`, `1`, `2`, `3`, `5`, `10`, `25`, `50`, `100`) — never `20`.

#### Scenario: Goldback completeness pack uses 25 instead of 20
- **WHEN** the Goldback collection pack is generated or seeded
- **THEN** its denomination slots include `25` and do NOT include `20`

#### Scenario: Collector set metadata is uncorrupted
- **WHEN** `SET-BUL-LUNAR`, `SET-BUL-GEIGER-SQ`, `SET-BUL-VALCAMBI`, `SET-CUR-SIL-CERT`, `SET-CUR-USN-RED`, `SET-CUR-GB-STATE`, `SET-WLD-CAN-1967`, and `SET-TCG-PKM-BASE` are loaded
- **THEN** every row has valid `years_covered`, numeric `total_slots`, and accurate `key_slots`, and Sacagawea Cheerios lists `2000-P` (not `2000-W`)

### Requirement: Completeness gaps surfaced on Mobile Reports
Native Mobile `ReportsScreen` SHALL display `collection_completeness` started-set gaps with missing slot counts and `slot_tier` badges matching Web `ReportsPage`.

#### Scenario: Mobile Reports shows started-set gaps
- **WHEN** a mobile user opens Reports for a vault matching a started coin or Goldback set
- **THEN** `ReportsScreen` renders the started set name, completion percentage, and missing `KEY_DATE` vs `COMMON` slots
