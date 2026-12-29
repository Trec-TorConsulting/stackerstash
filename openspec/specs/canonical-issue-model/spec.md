# canonical-issue-model Specification

## Purpose

Gives every collectible type and issue in the knowledge base one stable identity that specifications, varieties, sets and items refer to.

## Requirements

### Requirement: Layered identity model
The corpus SHALL model issuers, mint facilities, types, physical specifications and issues as separate linked entities. A type SHALL describe a design family and denomination. A specification SHALL hold composition and dimensions for a dated period.

#### Scenario: Shared specification
- **WHEN** many Morgan dollar issues share one specification
- **THEN** each issue refers to that specification and the values are stored once

#### Scenario: Specification change
- **WHEN** a type changed composition in a given year
- **THEN** issues on each side of the change refer to different specifications

### Requirement: One identifier per issue
Each issue SHALL have one stable, opaque identifier and a unique combination of issuer, type, date, mint, design and finish. Correcting a descriptive field SHALL NOT change the identifier.

#### Scenario: Distinct finishes
- **WHEN** a business strike and a proof share type, date and mint
- **THEN** they are two issues with different identifiers

#### Scenario: Duplicate
- **WHEN** two issues have the same combination
- **THEN** the build fails

#### Scenario: Correction
- **WHEN** an issue's mintage or title is corrected
- **THEN** its identifier is unchanged

### Requirement: Issues for other asset classes
The same identifier scheme SHALL cover bullion products, banknotes and trading cards, using the distinguishing attributes of each class: product, size and era for bullion; issuer, denomination, series and variety for banknotes; franchise, set, number, variant and language for cards.

#### Scenario: Card variants
- **WHEN** a card exists in normal and reverse holo
- **THEN** each variant has its own identifier under one card

### Requirement: Partial dates and ranges
Dates SHALL support a year, a year range, dates before the common era, and undated issues, and SHALL keep the date as inscribed when it differs from the year of striking.

#### Scenario: Ancient range
- **WHEN** a type is dated 211 to 208 BC
- **THEN** the range is stored and is searchable by year

#### Scenario: Restrike
- **WHEN** a coin inscribed 1882 was struck later
- **THEN** both the inscribed date and the striking period are available

### Requirement: Relationships use identifiers
Varieties, set slots, diagnostics and privy marks SHALL refer to issues or types by identifier. The build SHALL reject dangling references.

#### Scenario: Dangling variety
- **WHEN** a variety refers to an unknown issue
- **THEN** the build fails and names the variety

#### Scenario: Set slot
- **WHEN** a set slot refers to an issue
- **THEN** the slot resolves to that issue's facts

### Requirement: Legacy keys remain resolvable
Every retired or legacy reference key SHALL be kept as an alias of its canonical identifier. Merging two issues SHALL leave an alias from the retired identifier.

#### Scenario: Legacy lookup
- **WHEN** a client asks for a legacy `ref_key`
- **THEN** the canonical issue is returned

### Requirement: Items link to canonical issues
Items SHALL store the canonical issue or type identifier when a confident match exists. Existing links SHALL be migrated through aliases without altering locked items' other fields.

#### Scenario: Ambiguous item
- **WHEN** an item matches a type but not a single issue
- **THEN** the type identifier is stored and the issue identifier stays empty

### Requirement: Aggregate records are explicit
A record that covers several issues SHALL be marked as an aggregate and SHALL NOT carry issue-level facts such as a single mintage.

#### Scenario: Aggregate mintage
- **WHEN** an aggregate record has an issue mintage
- **THEN** the build fails
