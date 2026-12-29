# trading-card-reference Specification

## Purpose

Supplies complete trading card checklists from real sources and the standards each grader applies.

## Requirements

### Requirement: Bulk checklist import
The system SHALL import every set and card from the registered source for each supported game, idempotently and keyed by the source's identifier.

#### Scenario: Full set
- **WHEN** a set is imported
- **THEN** the stored card count equals the source's count

#### Scenario: Repeat
- **WHEN** the import runs again unchanged
- **THEN** nothing is duplicated

#### Scenario: Partial failure
- **WHEN** an import fails midway
- **THEN** previously imported data stays available

### Requirement: Supported core games
Imports SHALL cover Magic: The Gathering, Pokémon and Yu-Gi-Oh! in English, each only while its source's terms permit storage.

#### Scenario: Known card
- **WHEN** Alpha card 84 is queried
- **THEN** Timetwister is returned

#### Scenario: Terms unclear
- **WHEN** a source has no recorded permission decision
- **THEN** its data is not imported

### Requirement: Card attributes
Each imported card SHALL have game, set, number, name, rarity, release year, language and available finishes or editions, plus source identifiers.

#### Scenario: Finishes
- **WHEN** a card printed in foil and nonfoil is queried
- **THEN** both finishes are listed

### Requirement: Identity only
Imported checklists SHALL exclude rules text, artwork and prices.

#### Scenario: Excluded fields
- **WHEN** source data includes text and images
- **THEN** they are not stored in the checklist

### Requirement: Card text recognition
Local text recognition SHALL extract set code, collector number and language markers for supported games.

#### Scenario: Collector line
- **WHEN** text from a modern Magic card includes set code and number
- **THEN** both are extracted and the card resolves locally

### Requirement: Incremental refresh
Scheduled refresh SHALL pick up new and changed sets.

#### Scenario: New set
- **WHEN** the source adds a set
- **THEN** it is available after the next refresh

### Requirement: Completion uses complete checklists
A definitive completion percentage for a card set SHALL be offered only for sets imported in full. Partial sets SHALL be marked catalog-limited.

#### Scenario: Partial set
- **WHEN** only some cards of a set are held in the catalog
- **THEN** the set is marked catalog-limited and no definitive percentage is offered

### Requirement: Standards per grader
For PSA, BGS, CGC, SGC and TAG the corpus SHALL store every grade on the scale with label, front and back centering limits, subgrade rules, qualifiers and the effective date of the standard.

#### Scenario: PSA 9
- **WHEN** PSA 9 centering is queried
- **THEN** the front limit is 60/40 with any discretionary leeway noted separately

#### Scenario: Lower grade
- **WHEN** a mid-scale grade is queried for any supported grader
- **THEN** that grade's published criteria are returned

#### Scenario: TAG score
- **WHEN** a TAG score of 850 is mapped
- **THEN** the grade is 8.5

### Requirement: Estimates use the chosen grader
Raw card grade estimates and grading advice SHALL apply the selected grader's standard.

#### Scenario: Switch grader
- **WHEN** a user changes the target grader
- **THEN** the centering guidance changes to that grader's limits
