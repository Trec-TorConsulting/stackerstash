# reference-match-precision Specification

## Purpose

Ensures a reference lookup returns facts only for the exact item described and returns nothing when the evidence is ambiguous.

## Requirements

### Requirement: Exact coin issue matching
Coin lookups SHALL require the same series, year and mint. A blank mint SHALL equal `P` only for series and years in which Philadelphia coins carried no mint mark. An unrecognized mint SHALL return no match.

#### Scenario: Unknown mint
- **WHEN** a 1921 Morgan dollar lookup has mint mark `X`
- **THEN** no match is returned

#### Scenario: Unmarked Philadelphia
- **WHEN** a 1921 Morgan dollar lookup has a blank mint
- **THEN** the Philadelphia record matches

#### Scenario: Marked Philadelphia era
- **WHEN** a lookup has a blank mint for a series and year in which Philadelphia used `P`
- **THEN** no Philadelphia record is assumed

### Requirement: Conflicting duplicates return no match
When more than one record shares a lookup key and their values differ, the lookup SHALL return no match unless additional evidence selects exactly one. The outcome SHALL NOT depend on record order.

#### Scenario: Two designs in one year
- **WHEN** two records share series, year and mint with different mintages and the query names no design
- **THEN** no match is returned

#### Scenario: Order independence
- **WHEN** the same records are loaded in reverse order
- **THEN** the result is unchanged

### Requirement: Title-based coin lookup is unique
A coin lookup driven by title text SHALL match whole series names and SHALL return a record only when exactly one candidate remains.

#### Scenario: Two series in title
- **WHEN** a title contains two series names valid for that year and mint
- **THEN** no match is returned

### Requirement: Blank variety mint means unmarked
For a dated variety record, a blank mint SHALL match only unmarked coins of that issue. A variety SHALL apply to every mint only when explicitly marked as such.

#### Scenario: Philadelphia-only variety
- **WHEN** a 1983-D cent is checked
- **THEN** the unmarked 1983 doubled die reverse is not suggested

#### Scenario: All mints
- **WHEN** a variety is explicitly marked for all mints
- **THEN** it is suggested for each mint

### Requirement: Card matching needs a unique identity
Card lookups SHALL match within one franchise on set and number. Without both, a match SHALL require the name plus at least two of set, number, year and brand, with no conflicting field and exactly one candidate.

#### Scenario: Name only
- **WHEN** a card query supplies only a player or character name
- **THEN** no card record is applied

#### Scenario: Conflicting brand
- **WHEN** the query "2023 Donruss Patrick Mahomes #1" is compared with a 2024 Topps record
- **THEN** that record does not match

#### Scenario: Set only
- **WHEN** a query supplies a set code and no number
- **THEN** at most set-level information is returned and no individual card is chosen

#### Scenario: Same code in two franchises
- **WHEN** two franchises share a set code and number
- **THEN** the franchise in the query decides the match

### Requirement: Exact star note run matching
Star note lookups SHALL require exact series including suffix, exact denomination, exact district for Federal Reserve notes, and the block when the run records one. A missing series, denomination or serial SHALL return no match, and overlapping candidates SHALL return no match.

#### Scenario: Similar denominations
- **WHEN** a $1 lookup overlaps the range of a $10 run
- **THEN** the $10 run does not match

#### Scenario: Series suffix
- **WHEN** a 2017A lookup is compared with a 2017 run
- **THEN** the 2017 run does not match

#### Scenario: Missing denomination
- **WHEN** a star note has no denomination
- **THEN** no run is looked up

#### Scenario: Formatting
- **WHEN** the series is given as `2017-A` and the denomination as `1`
- **THEN** they match `2017A` and `$1`

### Requirement: Catalog systems stay separate
A banknote catalog lookup SHALL search only the named catalog system. An unmatched Pick number SHALL NOT fall back to a Friedberg number.

#### Scenario: Unknown Pick number
- **WHEN** a lookup for P-122 finds no Pick record
- **THEN** no Friedberg record is returned

### Requirement: Overlays match the exact variety
Clients SHALL show a variety overlay only when series, year, mint and catalog code all agree with the overlay.

#### Scenario: Different code
- **WHEN** an item has the same year as an overlay but a different catalog code
- **THEN** that overlay is not shown

### Requirement: Offline matching follows the same rules
Web and mobile offline lookups SHALL apply the same matching rules and SHALL pass the same shared matching cases as the server.

#### Scenario: Shared cases
- **WHEN** the shared matching cases run on server, web and mobile
- **THEN** all three return the same results
