# collectible-taxonomy Specification

## Purpose
Defines the hierarchical collectible taxonomy tree (Main / Sub / deeper nodes), path assignment on items, seed and grow-on-identify rules, and browse/filter APIs so vaults can search and report by Paper/Goldback, Coin/World/country, Card/Frack, Card/Trading/…, and premium bullion brands.

## Requirements

### Requirement: Hierarchical taxonomy tree
The system SHALL persist a workspace-shared canonical taxonomy of nodes with parent/child relationships forming paths of the form Main / Sub / … where Main aligns to primary sorts Coins, Paper Currency, Bars/Ingots, Rounds, Trading Cards, and Other.

#### Scenario: Paper Goldback and Silverback under Paper
- **WHEN** the taxonomy seed is applied
- **THEN** nodes `Paper Currency / Goldback` and `Paper Currency / Silverback` exist as siblings under Paper Currency

#### Scenario: Coin Flip and World under Coins
- **WHEN** the taxonomy seed is applied
- **THEN** nodes `Coins / Flip-2x2` and `Coins / World` exist under Coins, and World may contain country child nodes

#### Scenario: Card Frack and Trading under Trading Cards
- **WHEN** the taxonomy seed is applied
- **THEN** nodes `Trading Cards / Frack` and `Trading Cards / Trading` exist, and Trading may contain sport/franchise children with further team/year (or equivalent) descendants

#### Scenario: Premium mint under Bars or Rounds
- **WHEN** the taxonomy seed is applied
- **THEN** premium mint/refiner nodes such as Geiger Edelmetalle and Valcambi exist under Bars / Ingots and/or Rounds as appropriate for that brand’s products

### Requirement: Item taxonomy path assignment
The system SHALL store on each collection item a taxonomy path referencing a leaf or deepest assigned node, keep manual override authority when the user sets the path, and migrate legacy `sort_category` / `sort_subcategory` values into equivalent paths without dropping items from browse.

#### Scenario: Legacy sort migrates to path
- **WHEN** an item has `sort_category=Coins` and `sort_subcategory=United States`
- **THEN** migration assigns a path under `Coins / World / United States` (or Coins / United States if that is the seeded equivalent) and the item remains filterable

#### Scenario: User override wins
- **WHEN** a user manually sets an item’s taxonomy path
- **THEN** background auto-sort SHALL NOT overwrite that path while override remains enabled

### Requirement: Grow taxonomy on identification
The system SHALL create missing country, team, year, or mint child nodes when Vision identification resolves a grounded path segment that is not yet present, without inventing ungrounded nodes.

#### Scenario: New country under World
- **WHEN** identification confidently resolves a coin’s country of origin that has no child under `Coins / World`
- **THEN** the system creates that country node under World and assigns the item to a path including it

#### Scenario: Ungrounded segment rejected
- **WHEN** an identify candidate proposes a taxonomy segment not supported by OCR, catalog match, or barcode/cert evidence
- **THEN** the system SHALL NOT create that taxonomy node from that candidate alone

### Requirement: Taxonomy browse and filter API
The system SHALL expose taxonomy tree listing and item list filtering by taxonomy path prefix so clients can render Main → Sub → deeper navigation and reports.

#### Scenario: Filter by path prefix
- **WHEN** a client requests items with taxonomy path prefix `Trading Cards / Trading / Baseball`
- **THEN** the system returns only items whose path equals that prefix or is a descendant of it

#### Scenario: Tree listing for UI
- **WHEN** a client requests the taxonomy tree
- **THEN** the system returns nodes with identifiers, display names, parent references, and child counts sufficient to render nested navigation
