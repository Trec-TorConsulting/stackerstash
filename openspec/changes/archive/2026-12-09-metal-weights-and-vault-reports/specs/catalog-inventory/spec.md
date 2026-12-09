# Spec Delta

## ADDED Requirements

### Requirement: Fine weight on every priced metal item
The system SHALL store a positive fine troy-ounce weight for every item whose metal is gold, silver, platinum, palladium, or copper. The stored weight SHALL accept 1/2000 troy ounce (0.0005) and SHALL accept 1 kilogram and heavier, in troy ounces, grams, kilograms, or avoirdupois ounces. Quantity multiplies that per-piece weight for lot totals.

#### Scenario: Micro round keeps its stamped fraction
- **WHEN** a user saves a round stamped 1/2000 ozt of gold
- **THEN** the item stores 0.0005 troy ounces of gold and does not round that weight to zero

#### Scenario: Kilogram bar keeps its mass
- **WHEN** a user saves a 1 kilogram copper bar
- **THEN** the item stores 1 kilogram and a fine troy-ounce equivalent used for melt

### Requirement: Vault shows the metal weight
The system SHALL show the fine weight, and the unit the user entered, on the vault list and the item page for every item that has one.

#### Scenario: Collector scans the vault
- **WHEN** a user opens the vault and an item has a fine silver weight
- **THEN** that row shows the silver weight

### Requirement: Ordinary paper and cards do not need a metal weight
The system SHALL NOT require a metal weight for a fiat paper note or a trading card whose metal is none. Saving those items SHALL NOT invent a gold, silver, platinum, palladium, or copper weight.

#### Scenario: Federal Reserve note is saved
- **WHEN** a user saves a paper note with metal none
- **THEN** the item saves without a fine metal weight and is not listed as a missing-weight metal item
