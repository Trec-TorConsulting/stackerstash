# numismatic-specs-enrichment Specification

## Purpose
Stores and enriches structured numismatic and physical specifications for coins, bullion, and paper currency so collectors have accurate mintage, composition, dimension, variety, and catalog metadata.

## Requirements

### Requirement: Structured numismatic specification fields
The system SHALL persist structured numismatic specification attributes on `CollectionItem` (or an attached JSON/related specification record) including `mint_mark`, `mintage`, `variety`, `composition`, `gross_weight_grams`, `diameter_mm`, `thickness_mm`, `edge_type`, `designer`, and `catalog_numbers`.

#### Scenario: Creating or updating an item with coin specs
- **WHEN** a user submits or edits `mint_mark`, `mintage`, `variety`, `composition`, `diameter_mm`, or `catalog_numbers` on an item
- **THEN** the system validates and persists those fields and returns them in `ItemOut`

### Requirement: Automatic spec enrichment during appraisal
The system SHALL return matched `StaticNumismaticSpec` database records from `match_static_reference` without raising `AttributeError` on `varieties`, preserve `VINTAGE_BAR` as `"BAR"`, and search beyond the first 200 database rows.

#### Scenario: Auto-populating specs for a coin missing mintage and diameter
- **WHEN** an appraisal runs for a coin whose `mintage` and `diameter_mm` are empty and Numista or PCGS returns matching catalog specs
- **THEN** the system populates the empty specification fields and marks their provenance in the item's spec metadata

#### Scenario: Preserving user-entered variety or mintage
- **WHEN** a user has manually entered a `variety` (e.g., `VAM-14A`) or `mintage` on an item and runs an appraisal
- **THEN** the system preserves the user's manually entered value instead of overwriting it with external catalog data

#### Scenario: Seeded Mercury Dime DB record matched
- **WHEN** `match_static_reference` is called for `"1916-D Mercury Dime"`
- **THEN** it reads `varieties` safely from `extra_specs`, returns the `StaticNumismaticSpec` record with `diameter_mm` and `composition`, and does not swallow `AttributeError`

#### Scenario: Vintage bullion bar item kind preserved
- **WHEN** `match_static_reference` matches a `StaticNumismaticSpec` with `item_kind == "VINTAGE_BAR"`
- **THEN** the returned category is `"BAR"` rather than `"COIN"`

### Requirement: Physical verification context for collectors
The system SHALL apply word-boundary country matching, exact fractional-dollar denomination precedence, denomination-gated Canadian silver rules, complete Air-Tite capsule tiers, and all mint security feature mappings.

#### Scenario: Inspecting physical specs on an item detail page
- **WHEN** a collector opens an item with populated physical specifications
- **THEN** the Numismatic Specs section displays gross weight (g), diameter (mm), thickness (mm), edge type, and alloy composition

#### Scenario: Australian coin not misclassified as US
- **WHEN** deterministic enrichment runs for a coin with country `"Australia"` or `"Austria"`
- **THEN** the country matcher does not match `"us"` as a substring and does not apply US composition rules

#### Scenario: 10 Cents coin not misclassified as copper cent
- **WHEN** deterministic enrichment runs for a US coin with denomination `"10 Cents"` or `"25 Cents"`
- **THEN** it matches dime/quarter silver rules rather than falling through to `"cent"` (95% copper)

#### Scenario: Krugerrand capsule and mint security matching
- **WHEN** `recommend_storage_fit` is called for a `32.77 mm` Krugerrand or `MINT_SECURITY_FEATURES` is queried for `ROYAL_MINT_UK`
- **THEN** `H32.7` matches `32.77 mm` and all 5 mint security entries are reachable

### Requirement: Structured die-variety and mint-error attribution fields
The system SHALL persist structured variety and error attribution fields on coin items (`vam_number`, `fs_number`, `breen_number`, `overton_number`, `snow_number`, `error_type`) alongside optional diagnostic notes and reference links, preserving user edits against appraisal overwrites.

#### Scenario: Attributing a Morgan Dollar VAM and Cherrypicker FS number
- **WHEN** a user enters `vam_number = "VAM-14A"` and `fs_number = "FS-101"` on a Morgan Dollar
- **THEN** the system persists both attribution fields, displays them in the Numismatic Specs panel, and preserves them on subsequent appraisals
