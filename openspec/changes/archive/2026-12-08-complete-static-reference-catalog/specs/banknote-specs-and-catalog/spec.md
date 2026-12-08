# Spec Delta

## ADDED Requirements

### Requirement: Complete local US paper and Goldback factual corpus
The system SHALL maintain a local banknote reference corpus covering CORE US small-size and widely collected large-size types with Friedberg numbers where applicable, seal/signature combinations when distinct, FRB district metadata, Goldback state/year matrix with exact gold weight, and BEP Star Note print-run scarcity rows sufficient for offline paper identification—without storing commercial note price guides.

#### Scenario: Friedberg match resolves offline
- **WHEN** intake or OCR provides a Friedberg number present in the local corpus (for example FR-1600)
- **THEN** local matching returns denomination, series, seal attributes, and size class without external APIs

#### Scenario: Star Note scarce run flagged locally
- **WHEN** a US note’s series, denomination, district, and serial range match a cataloged scarce Star Note run
- **THEN** the local corpus returns `print_run_size` and `is_scarce_run=true` for that run

#### Scenario: Goldback state series resolves weight offline
- **WHEN** text identifies a Goldback state and denomination
- **THEN** local matching returns the state series metadata and exact 24K gold weight (`denomination / 1000` ozt) with zero AI tokens

### Requirement: Expanded world Pick index for CORE collecting countries
The system SHALL include Pick-number index rows for CORE world paper commonly held by Stacker Stash users (at minimum major modern USD alternatives and widely traded world notes curated into the fixture packs), sufficient to resolve country, denomination, and Pick number offline for those entries.

#### Scenario: Curated world Pick entry matches offline
- **WHEN** a note provides a Pick number present in the curated local world index
- **THEN** matching returns country, denomination, and catalog metadata without calling Numista or other BYOK APIs
