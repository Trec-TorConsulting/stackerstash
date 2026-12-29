# us-coinage-reference Specification

## Purpose

Provides authoritative identity, mintage and identification data for United States coins.

## Requirements

### Requirement: US mint facilities
The corpus SHALL record each US Mint facility with its mint mark, location and periods of coinage, including periods when Philadelphia coins were unmarked.

#### Scenario: Carson City
- **WHEN** the Carson City facility is queried
- **THEN** its coinage periods fall within 1870 to 1893

#### Scenario: Shared letter
- **WHEN** `D` is resolved for 1850 and for 1950
- **THEN** it resolves to Dahlonega and Denver respectively

### Requirement: Valid federal issues
The corpus SHALL contain one issue per valid date, mint, design and finish for regular federal coinage from 1793 to the present, including early copper, Bust, Seated, Barber, minor denominations and gold.

#### Scenario: Branch mint gold
- **WHEN** an 1854-D three dollar gold piece is queried
- **THEN** a distinct issue is returned

#### Scenario: Never struck
- **WHEN** a 1933 Washington quarter is queried
- **THEN** no issue exists

### Requirement: Sourced mintages
Each issue SHALL carry its mintage from a cited government or other permitted source, marked final or preliminary with an as-of date. Where sources give no figure, mintage SHALL be empty with a reason.

#### Scenario: Modern figure
- **WHEN** a 2024-D nickel is queried
- **THEN** the mintage matches the US Mint's published figure

#### Scenario: Preliminary
- **WHEN** a current-year figure is shown
- **THEN** it is labeled preliminary with its as-of date

#### Scenario: Unrecorded
- **WHEN** the 1870-S Seated dollar is queried
- **THEN** mintage is empty and the reason is recorded

### Requirement: Separate finishes
Business, proof, reverse proof, burnished, enhanced uncirculated, satin and Special Mint Set strikes SHALL be separate issues with their own mintage and composition.

#### Scenario: Silver proof
- **WHEN** a 2019-S silver proof quarter and a clad proof quarter are queried
- **THEN** they are distinct issues with different compositions

#### Scenario: Special Mint Set
- **WHEN** a 1966 Special Mint Set half dollar is queried
- **THEN** its finish identifies it as a Special Mint Set strike

### Requirement: 2026 issues
The corpus SHALL include every 2026 circulating and collector issue on the US Mint's 2026 schedule, each as its own issue, including all five quarters, the July 4th privy quarter, the dime, half dollars, nickel, cent and dollars.

#### Scenario: Five quarters
- **WHEN** 2026 quarters are listed
- **THEN** Mayflower Compact, Revolutionary War, Declaration of Independence, U.S. Constitution and Gettysburg Address all appear

#### Scenario: One-year designs
- **WHEN** 2026 circulating dimes are listed
- **THEN** the Emerging Liberty design is offered and superseded designs end in 2025 where the Mint replaced them

### Requirement: End of circulating cents
The corpus SHALL record that cent production for circulation ended in 2025 and that later cents are collector issues.

#### Scenario: 2026 cent
- **WHEN** a 2026 cent is queried
- **THEN** it is identified as a collector issue

### Requirement: Identification fields
Each type and specification period SHALL record obverse, reverse and edge legends, mint mark location, edge type, die alignment, designer and issuing authority. Weight tolerance SHALL be recorded where a source gives it.

#### Scenario: Mint mark moved
- **WHEN** Walking Liberty halves of 1916 and 1921 are queried
- **THEN** the location is obverse for 1916 and reverse for 1921

#### Scenario: Edge
- **WHEN** a 1924 Saint-Gaudens double eagle is queried
- **THEN** the edge is lettered

### Requirement: Validity checking
Identification SHALL warn when an entered date, mint and type combination is not a valid issue, without blocking manual save.

#### Scenario: Invalid combination
- **WHEN** a user enters a 1950-S Jefferson nickel
- **THEN** a warning says no such issue is recorded and saving remains possible

### Requirement: US core coverage checklist
A required checklist derived from the cited mint records SHALL enumerate the expected issues, and the release SHALL satisfy it.

#### Scenario: Checklist
- **WHEN** the corpus is built
- **THEN** every expected issue on the checklist is present
