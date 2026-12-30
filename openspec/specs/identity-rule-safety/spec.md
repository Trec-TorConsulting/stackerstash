# identity-rule-safety Specification

## Purpose

Ensures deterministic enrichment rules change an item's metal, weight or attribution only when the item is unambiguously in scope.

## Requirements

### Requirement: Denominations resolve as whole terms
Composition rules SHALL resolve the full denomination before matching, so that half cent, half dime, quarter eagle, half eagle and double eagle are never read as cent, dime, quarter or half dollar.

#### Scenario: Half cent
- **WHEN** a 1850 half cent is enriched
- **THEN** no silver composition is assigned

#### Scenario: Quarter eagle
- **WHEN** a 1900 quarter eagle is enriched
- **THEN** no silver composition is assigned

#### Scenario: Half dime
- **WHEN** a 1850 half dime is enriched
- **THEN** half dollar rules are not applied

### Requirement: Composition rules respect country and era
Composition overrides and weight checks SHALL apply only to the country, denomination and year range they describe. An item with an unknown country SHALL NOT receive a country-specific override unless other evidence establishes the country.

#### Scenario: Canadian quarter
- **WHEN** a 1966 Canadian silver quarter is normalized
- **THEN** its silver content is kept

#### Scenario: Early Canadian silver
- **WHEN** a 1910 Canadian dime is enriched
- **THEN** fineness is 0.925

#### Scenario: 1968 Canadian dollar
- **WHEN** a 1968 Canadian dollar is enriched
- **THEN** no silver content is assigned

#### Scenario: Mexican ten pesos
- **WHEN** a 1960 Mexico 10 pesos is normalized
- **THEN** the 1 peso specification is not applied

#### Scenario: Early cent
- **WHEN** an 1859 cent is checked
- **THEN** the 3.11 g bronze check is not shown

### Requirement: Collector precious-metal issues keep their metal
Clad overrides SHALL NOT replace the metal of proof, commemorative or bullion issues identified as precious metal, including 2026 silver proof dimes and half dollars.

#### Scenario: 2026 silver proof
- **WHEN** a 2026-S silver proof dime is normalized
- **THEN** it remains silver

#### Scenario: Ordinary clad
- **WHEN** a 2014-P clad quarter tagged as silver is normalized
- **THEN** the erroneous silver is still cleared

### Requirement: Variety codes are scoped to their issue
A rule keyed on a variety catalog code SHALL also require the series and year of that variety.

#### Scenario: Shared FS code
- **WHEN** a 1937-D Buffalo nickel carries FS-901
- **THEN** it is not labeled Wounded Eagle

#### Scenario: Intended issue
- **WHEN** the issue the Wounded Eagle rule describes carries its code
- **THEN** the label is applied

### Requirement: Modern restrike years are valid
Series year checks SHALL accept every period in which a series was issued, including Morgan and Peace dollars from 2021 onward.

#### Scenario: 2021 Morgan
- **WHEN** a 2021 Morgan dollar is checked
- **THEN** no year mismatch is reported

#### Scenario: Gap year
- **WHEN** a 1990 Morgan dollar is checked
- **THEN** a year mismatch is reported

### Requirement: Grade modifiers parse as whole tokens
Modifier parsing SHALL ignore catalog codes such as `FS-101`, SHALL prefer the longest matching term, and SHALL match series eligibility on whole words on server and clients.

#### Scenario: Catalog code
- **WHEN** text contains `FS-101`
- **THEN** Full Steps is not assigned

#### Scenario: Longest term
- **WHEN** text is `PF65 Deep Cameo`
- **THEN** Deep Cameo is assigned

#### Scenario: Embedded letters
- **WHEN** the title is "Base metal coin"
- **THEN** it is not treated as an American Silver Eagle

### Requirement: Refiner and stamp parsing is exact
Stamp parsing SHALL read fractional weights, four-digit fineness and grain weights correctly, SHALL prefer the most specific refiner name, SHALL honor every keyword separator in the data, and SHALL keep former accreditation distinct from current.

#### Scenario: Fraction
- **WHEN** the stamp reads `1/10 oz`
- **THEN** the weight is 0.1 oz

#### Scenario: Fineness
- **WHEN** the stamp reads `999.9`
- **THEN** purity is 0.9999

#### Scenario: Distinct refiner
- **WHEN** the stamp reads `Heraeus`
- **THEN** it does not resolve to Argor-Heraeus

#### Scenario: Former listing
- **WHEN** a refiner is recorded as a former LBMA member
- **THEN** it is not reported as currently accredited

### Requirement: Unknown metal stays unknown
When the metal of a fractional product cannot be determined, the system SHALL leave metal unset.

#### Scenario: No metal cue
- **WHEN** a fractional product has no metal in its text or record
- **THEN** metal is not set to gold

### Requirement: Physical profiles match metal, size and era
Physical and security profiles SHALL be chosen by product, metal, size and year. If no profile fits, none SHALL be returned.

#### Scenario: Fractional size
- **WHEN** a 1/10 oz Krugerrand is profiled
- **THEN** the 1 oz profile is not used

#### Scenario: Earlier era
- **WHEN** a 2010 gold Britannia is profiled
- **THEN** the 24 karat profile is not used

#### Scenario: Classic gold
- **WHEN** a 1908 double eagle is profiled
- **THEN** modern security features are not attached

### Requirement: Mint names respect country
A mint mark SHALL map to a mint name only together with the issuing country.

#### Scenario: German mint mark
- **WHEN** a German coin has mint mark `D`
- **THEN** it is not assigned to the U.S. Mint

### Requirement: Counterfeit alerts reach consumers
Every consumer of counterfeit alerts SHALL read the same alert field that the provider emits.

#### Scenario: Alert propagates
- **WHEN** a matched item has a counterfeit alert
- **THEN** both the match payload and spot checks include it

### Requirement: Previously altered items are repaired
The system SHALL provide a dry-run-capable repair that recomputes automatically assigned metal, weight and attribution fields affected by these rules, preserving user-authored fields and locked items.

#### Scenario: Repair
- **WHEN** an unlocked item lost its silver through the unscoped clad rule
- **THEN** the repair restores the correct metal and records the prior value

### Requirement: Sovereign bullion series respect minimum issue years
Canonical identity normalization SHALL NOT classify a coin as American Silver Eagle or American Gold Eagle for years prior to 1986, nor as American Gold Buffalo for years prior to 2006. When a U.S. $1 coin dated 1878–1904 is misclassified as an American Silver Eagle, canonicalization SHALL re-route it to Morgan Dollar (`90% Silver`, `26.73 g`, `38.1 mm`).

#### Scenario: 1889 U.S. dollar misclassified as American Silver Eagle
- **WHEN** an 1889 U.S. $1 coin is passed to canonicalization as an American Silver Eagle
- **THEN** it is re-routed to `1889 Morgan Silver Dollar` with `Morgan Dollar` series and 90% silver 26.73 g specs

#### Scenario: Pre-1986 year on American Silver Eagle
- **WHEN** a 1983 coin is passed to canonicalization as an American Silver Eagle
- **THEN** the impossible `American Silver Eagle` series is cleared and 1 oz `.999` ASE standardization is not applied
