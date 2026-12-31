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

### Requirement: Sovereign bullion series reject fractional U.S. denominations
Canonical identity normalization SHALL NOT classify a coin as American Silver Eagle, American Gold Eagle, or American Gold Buffalo when fractional U.S. coin cues (`25C`, `10C`, `50C`, `5C`, `1C`, `Quarter`, `Dime`, `Half Dollar`, `Nickel`, `Cent`) appear in denomination, notes, or OCR text. When a `25C` quarter (including a 1999–2008 State Quarter Silver Proof) is misclassified as an American Silver Eagle, canonicalization SHALL re-route it to `50 State Quarters` (when a state name is present for 1999–2008) or `Washington Quarter` with `25 Cents` denomination and accurate silver (`6.25 g` at `0.900` for 1992–2018 or pre-1965; `6.343 g` at `0.999` for 2019+) or clad (`5.67 g`) specs.

#### Scenario: 1999-S 25C Silver Proof mislabeled as American Silver Eagle
- **WHEN** a `1999-S` PCGS slab with `25C`, `Silver`, and `Pennsylvania` cues is passed as `American Silver Eagle`
- **THEN** it is re-routed to `1999-S Pennsylvania State Quarter` (`50 State Quarters`, `25 Cents`, `6.25 g`, `0.900` silver)

### Requirement: Sovereign bullion 1 oz weight and unit standardization
When an item or candidate is unambiguously a 1 oz sovereign bullion coin (such as American Silver Eagle, American Gold Eagle, or American Gold Buffalo) and lacks fractional/multi-oz qualifiers, canonicalization SHALL normalize corrupted weights/units (such as `0.01 ozt`, `1 oz AVDP`, or `36 g`) to `1.0 OZ_T` with the canonical series and fineness (`0.999` silver for ASE).

#### Scenario: ASE with avoirdupois or corrupted weight
- **WHEN** an American Silver Eagle has `1 OZ_AVDP` or `0.01 OZ_T` or `36 G`
- **THEN** canonicalization normalizes it to `1.0 OZ_T` at `0.999` silver

### Requirement: U.S. circulating and silver proof coin weight and metal canonicalization
Canonicalization and repair SHALL enforce standard mint weights in grams (`G`) and accurate metal/purity for U.S. circulating coins (Dimes, Nickels, Quarters, Half Dollars, Eisenhower Dollars, Indian Head/Lincoln Cents) so that `oz`/`ozt` unit errors, `0.999` over-purities on clad/40% Eisenhower dollars, and missing silver specs on 1965–1970 40% halves or 1992+ Silver Proof quarters are corrected.

#### Scenario: Clad quarter or nickel with ounce unit error
- **WHEN** a `1983-S Washington Quarter` has `2.5 OZ_T` or a `1980-S Jefferson Nickel` has `2.5 OZ_T`
- **THEN** weight is normalized to `5.67 G` (quarter) or `5.00 G` (nickel) with `NONE` metal and `0` purity

#### Scenario: Eisenhower Dollar clad vs 40% silver
- **WHEN** a `1976 Eisenhower Dollar` has `22.68 g` weight marked as `0.999` silver
- **THEN** it is corrected to clad (`NONE` metal, `0` purity, `22.68 G`), never `0.999` fine silver

### Requirement: PCGS composite cert parsing across server and clients
Across backend, web frontend, and iOS offline/scan pipelines, PCGS composite strings of the form `<spec>.<grade>/<cert>` SHALL extract only the post-slash certification digits (`<cert>`) as `cert_number` and SHALL NOT treat the pre-slash PCGS coin/spec number as the certification number.

#### Scenario: PCGS composite barcode or OCR
- **WHEN** a PCGS slab yields `855030.69/47336502` or `913000.69/54158729`
- **THEN** `cert_number` is `47336502` or `54158729` respectively
