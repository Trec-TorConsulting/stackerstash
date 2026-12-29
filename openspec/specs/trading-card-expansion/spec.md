# trading-card-expansion Specification

## Purpose

Extends trading card knowledge to sports and non-sport cards, more games and languages, condition problems and sealed product.

## Requirements

### Requirement: Licensed sports checklists
Sports checklists SHALL be imported from a provider whose license covers storage and display, for the sports and years in the licensed scope.

#### Scenario: Licensed import
- **WHEN** a licensed set is imported
- **THEN** its cards are searchable

#### Scenario: License ends
- **WHEN** a license expires
- **THEN** its data is withdrawn as the license requires

### Requirement: Sports card features
Sports cards SHALL record parallel, print run, and rookie, autograph and relic flags, and items SHALL store the same features.

#### Scenario: Numbered parallel
- **WHEN** an item's serial exceeds the parallel's print run
- **THEN** a warning is shown

#### Scenario: Rookie filter
- **WHEN** a user filters for rookie cards
- **THEN** matching items are returned

### Requirement: Card errors and variations
The corpus SHALL record known errors and variations for covered sets, linked to the card, with how to tell them apart.

#### Scenario: Variation
- **WHEN** a card with a known variation is opened
- **THEN** the distinguishing feature is shown

### Requirement: Card defects and alterations
The corpus SHALL define defects such as creases, dents, edge wear, surface scratches and print lines, and signs of trimming, recoloring and pressing.

#### Scenario: Trimming
- **WHEN** a user looks up signs of trimming
- **THEN** the diagnostic entry is returned

### Requirement: Card counterfeit checks
The corpus SHALL hold counterfeit checks per supported game and for frequently faked cards on the checklist, using non-destructive checks.

#### Scenario: Game check
- **WHEN** a Pokémon card is examined
- **THEN** Pokémon-specific checks are offered

### Requirement: More games and languages
Checklists SHALL extend to Disney Lorcana, One Piece and other games on the checklist as permitted sources allow, and to Japanese printings for games whose source provides them.

#### Scenario: Japanese printing
- **WHEN** a Japanese Pokémon card is queried
- **THEN** the Japanese printing is returned distinct from the English one

#### Scenario: No source
- **WHEN** a listed game has no permitted source
- **THEN** coverage status reports it as unavailable

### Requirement: Verified certification formats
Certification formats for each card grader SHALL be validated against a recorded sample of real numbers.

#### Scenario: Long number
- **WHEN** a genuine 13-digit CGC number is entered
- **THEN** it is accepted

### Requirement: True card dimensions
Dimensions SHALL be stored per game or set where they differ from standard, and storage advice SHALL use them.

#### Scenario: Smaller card
- **WHEN** a Yu-Gi-Oh! card is queried
- **THEN** its smaller dimensions are used

### Requirement: Non-sport cards
Non-sport cards SHALL be supported with franchise, manufacturer, set and year, populated from permitted sources.

#### Scenario: Non-sport item
- **WHEN** a user saves a non-sport card
- **THEN** it is categorized as non-sport

### Requirement: Sealed product
Sealed products SHALL be recorded with game or brand, set, product type, configuration and language, and tracked as items distinct from single cards.

#### Scenario: Booster box
- **WHEN** a booster box is saved
- **THEN** it is stored as sealed product with its configuration
