# coin-attribution-expansion Specification

## Purpose

Extends attribution coverage and provides visual guides for varieties and grades plus references for bullion surfaces and altered coins.

## Requirements

### Requirement: Additional attribution systems
The corpus and both clients SHALL support Newcomb, Snow, Wexler, repunched mint mark and over mint mark identifiers, each namespaced so equal-looking codes in different systems stay distinct.

#### Scenario: Snow and Sheldon
- **WHEN** a Snow number and a Sheldon number share digits
- **THEN** they are stored and filtered separately

### Requirement: Extended variety coverage
Verified varieties SHALL be added for the checklist covering US gold, Seated Liberty, Barber, Standing Liberty, Eisenhower, Susan B. Anthony, Sacagawea and Presidential dollars, and selected Canadian, British and Mexican series.

#### Scenario: Gold variety
- **WHEN** a gold issue on the checklist is queried
- **THEN** its varieties are returned

### Requirement: Measured overlays
Each overlay SHALL be tied to one variety, placed from measurements on a reference image of that variety, and record who placed and who checked it.

#### Scenario: Placement
- **WHEN** the 1937-D three-legged Buffalo nickel overlay is shown
- **THEN** the marker is on the reverse at the missing leg

#### Scenario: Unchecked overlay
- **WHEN** an overlay lacks a checker
- **THEN** it is not published

### Requirement: Extended grade guides
Grade guides SHALL cover Indian Head cents, Flying Eagle cents, large cents, Barber, Seated Liberty, Capped Bust, Shield and Liberty nickels, two and three cent pieces, Trade dollars and the major classic gold types, using the same grade notation as the rest of the system.

#### Scenario: Barber guide
- **WHEN** a user opens grade comparison for a Barber dime
- **THEN** Barber-specific wear points are shown

#### Scenario: Notation
- **WHEN** guides and grade parsing are compared
- **THEN** they use the same notation

### Requirement: Guides match the right design
A guide SHALL be selected by canonical type and design. Items without a guide SHALL get a generic guide clearly labeled as generic.

#### Scenario: State quarter
- **WHEN** a state quarter is compared
- **THEN** the heraldic eagle reverse guide is not shown

#### Scenario: Foreign coin
- **WHEN** a British penny has no guide
- **THEN** the generic guide is shown

### Requirement: Photographic grade references
Guide milestones SHALL show a licensed or project-owned photograph where one is available, with credit, and fall back to the drawn plate otherwise.

#### Scenario: Photo available
- **WHEN** a milestone has a photograph
- **THEN** the photograph and its credit are displayed

### Requirement: Bullion surface issues
The corpus SHALL describe milk spots, haze, toning, carbon spots and handling marks on bullion, with appearance, known causes and whether mint guidance treats them as normal.

#### Scenario: Milk spots
- **WHEN** a user looks up white spots on a silver bullion coin
- **THEN** the milk spot entry is returned

### Requirement: Altered collectibles
The corpus SHALL describe hobo nickels, love tokens, counterstamps, chop marks and elongated coins, including how to recognize them and how grading services generally treat them.

#### Scenario: Chop mark
- **WHEN** a Trade dollar with chop marks is recorded
- **THEN** the alteration can be stored as a chop mark
