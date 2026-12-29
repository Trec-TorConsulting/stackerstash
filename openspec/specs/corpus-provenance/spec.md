# corpus-provenance Specification

## Purpose

Records where each corpus fact came from, whether it may be used, and whether it has been reviewed and validated.

## Requirements

### Requirement: Source registry
Each source SHALL be registered once with publisher, title, locator, license, retrieval date and permitted uses covering storage, redistribution and offline delivery.

#### Scenario: Unknown source
- **WHEN** a record names an unregistered source
- **THEN** the build fails

### Requirement: Per-record provenance
Every record SHALL carry a source, a specific locator, a review status, and, once reviewed, a reviewer and review date. Individual fields SHALL be able to override the record's source.

#### Scenario: Field override
- **WHEN** an issue's mintage comes from a different source than its other fields
- **THEN** the mintage reports its own source

#### Scenario: Incomplete review
- **WHEN** a record is marked reviewed without a reviewer or date
- **THEN** the build fails

### Requirement: Only reviewed records are published
The build SHALL publish only records whose review status is reviewed. Records imported from a registered authoritative feed MAY be marked reviewed by the importer under that feed's registered reviewer.

#### Scenario: Draft record
- **WHEN** a record has draft status
- **THEN** it is excluded from published output and counted in the build report

### Requirement: License enforcement
The build SHALL reject records whose license does not permit storage, and SHALL exclude from public and offline bundles any record whose license forbids redistribution. Share-alike datasets SHALL be kept in separately identified datasets with attribution.

#### Scenario: No redistribution
- **WHEN** a source permits server storage only
- **THEN** its records are served by the server and omitted from downloadable bundles

#### Scenario: Attribution
- **WHEN** an attribution-required dataset is published
- **THEN** the bundle manifest includes the attribution text

### Requirement: Estimates are separate from facts
Estimated values such as survival SHALL be stored apart from facts, with estimator, date and basis, and SHALL be labeled as estimates wherever shown.

#### Scenario: Survival shown
- **WHEN** an item displays a survival estimate
- **THEN** the label identifies it as an estimate and names its source

### Requirement: Unknown values stay empty
Unknown facts SHALL be stored and served as empty. The system SHALL NOT substitute defaults for purity, metal, weight, size class or mintage.

#### Scenario: Unknown purity
- **WHEN** a record without purity is loaded
- **THEN** purity is empty in storage and in API responses

### Requirement: Domain validation at build time
The build SHALL reject issues outside their mint's operating years or type's date range, duplicate identities, survival above mintage, impossible bar volumes for the stated metal and weight, mixed denominations in one issue, and values outside controlled vocabularies.

#### Scenario: Mint not operating
- **WHEN** an 1850 issue is assigned to Carson City
- **THEN** the build fails

#### Scenario: Impossible volume
- **WHEN** a bar's dimensions cannot contain its stated weight of that metal
- **THEN** the build fails

#### Scenario: Unknown vocabulary term
- **WHEN** a record uses an unlisted error class
- **THEN** the build fails

#### Scenario: All errors reported
- **WHEN** several records are invalid
- **THEN** the build lists every error

### Requirement: Provenance is available to consumers
Reference responses SHALL include, or link to, the source and review date of returned facts.

#### Scenario: Lookup
- **WHEN** a lookup returns an issue
- **THEN** the response identifies the source and review date
