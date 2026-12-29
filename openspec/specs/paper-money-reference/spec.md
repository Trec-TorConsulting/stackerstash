# paper-money-reference Specification

## Purpose

Provides production, identification and condition data for US paper currency and for Goldback and Silverback notes.

## Requirements

### Requirement: Published star note runs
The corpus SHALL import star note runs from official production reports for every month those reports are available online, storing series, denomination, district, block, range, quantity, facility and report month.

#### Scenario: Import
- **WHEN** a monthly report is imported
- **THEN** each star run in it is stored with its source month

#### Scenario: Reimport
- **WHEN** the same report is imported twice
- **THEN** no duplicates are created

#### Scenario: Split run
- **WHEN** one run spans several reports
- **THEN** the ranges are linked and the combined quantity is available

### Requirement: Series, signature and prefix table
The corpus SHALL record each small-size US series by note class and denomination with its signature pair and, where applicable, serial prefix letter.

#### Scenario: Prefix
- **WHEN** prefix `M` on a 20 dollar note is decoded
- **THEN** the series is 2013

#### Scenario: Denomination specific
- **WHEN** Series 2006 prefixes are queried
- **THEN** the letter depends on the denomination

#### Scenario: Series 2025
- **WHEN** prefix `R` is decoded
- **THEN** the series is 2025 with its published signatures

#### Scenario: Older series
- **WHEN** a 1963A Federal Reserve note is queried
- **THEN** its signature pair is returned

### Requirement: Consistency validation
Identification and save SHALL check series, denomination, prefix, district and signatures against the table and SHALL warn on conflicts.

#### Scenario: Signature conflict
- **WHEN** a note's signatures do not belong to its series
- **THEN** a warning is returned

#### Scenario: All callers
- **WHEN** hydration, identification and appraisal process a note
- **THEN** each supplies series and denomination to the analysis

### Requirement: Scoped serial analysis
US serial rules SHALL apply only to US notes. District decoding SHALL apply only to Federal Reserve notes. Notes of unknown origin SHALL receive only issuer-neutral pattern results.

#### Scenario: Foreign note
- **WHEN** a euro note's serial is analyzed
- **THEN** no Federal Reserve district is assigned and the serial is not truncated

#### Scenario: Silver certificate
- **WHEN** a silver certificate star note is analyzed
- **THEN** no district is assigned

### Requirement: Serial parsing everywhere
Every server and client parser SHALL accept one and two letter prefixes and both prefix and suffix star marks in their common encodings.

#### Scenario: Two letters
- **WHEN** OCR text contains `MB12345678*`
- **THEN** the full serial is extracted on all platforms

#### Scenario: Star glyph
- **WHEN** a serial ends in `★`
- **THEN** it is treated as a star note

### Requirement: Catalog and pricing respect origin
Banknote matching SHALL use the note's own issuer, and local pricing SHALL use the note's actual country, class and denomination.

#### Scenario: Ten dollar certificate
- **WHEN** a 10 dollar silver certificate is priced
- **THEN** the 1 dollar price is not used

#### Scenario: Foreign issuer
- **WHEN** a world note matches
- **THEN** the issuer shown is its own

### Requirement: Printing errors and defects
The corpus SHALL define diagnostics for printing errors, including misalignment, miscuts, gutter folds, insufficient inking, offsets, inverted or missing overprints, mismatched serials and cutting errors, and for defects including tears, stains, holes, writing, tape, washing and pressing.

#### Scenario: Gutter fold
- **WHEN** a user looks up a blank streak across a note
- **THEN** gutter fold is among the results

#### Scenario: Record on item
- **WHEN** a user records a mismatched serial error
- **THEN** it is saved on the note

### Requirement: Goldback issues
Each Goldback issue SHALL be recorded by jurisdiction, year, denomination and design edition, including the 3 denomination, limited early releases, refreshed designs and commemoratives, with published dimensions and mintage where available.

#### Scenario: Three Goldbacks
- **WHEN** a 3 Goldback is saved
- **THEN** fine gold is 0.003 troy ounces on every platform

#### Scenario: Edition
- **WHEN** original and refreshed Utah notes share a denomination
- **THEN** they are distinct issues

#### Scenario: Dimensions
- **WHEN** quarter and 50 Goldback notes are queried
- **THEN** their dimensions differ

### Requirement: Silverback issues
Each Silverback release SHALL be recorded with design, edition, year, published silver content and mintage.

#### Scenario: New release
- **WHEN** a published Silverback design is identified
- **THEN** its edition and silver content are returned
