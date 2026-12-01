# Spec Delta

## ADDED Requirements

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
