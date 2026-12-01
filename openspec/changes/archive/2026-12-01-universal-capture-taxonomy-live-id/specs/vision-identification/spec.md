# Spec Delta

## ADDED Requirements

### Requirement: On-green piece identification
The system SHALL accept downscaled viewfinder stills from soft-assist on-green triggers and return piece-level identification candidates (title, year/issuer/set/brand when known, category hints, and a suggested taxonomy path) using the existing local-first identify cascade.

#### Scenario: Grounded candidate with taxonomy path
- **WHEN** a green/steady still is identified with sufficient grounded confidence
- **THEN** the response includes editable intake fields and a suggested taxonomy path under the hierarchical taxonomy

#### Scenario: Low confidence yields no auto path create
- **WHEN** identify confidence is below the grounded threshold
- **THEN** the system returns candidates without forcing taxonomy node creation or mandatory intake overwrite

### Requirement: Best-of-both face merge for intake prefill
When Obverse/Front and Reverse/Back identifies both exist for the same capture session, the system SHALL merge field-level results by confidence (best-of-both), prefer cert/barcode/OCR-backed slab or card label data from the face that carries them, and surface conflicts on intake for user resolution. The system SHALL prefill intake from the merge and SHALL NOT auto-create a vault item from identify alone.

#### Scenario: Slab label face wins cert fields
- **WHEN** Front identify extracts an NGC cert and Back identify resolves the coin design
- **THEN** merged prefill includes the cert from Front and design/title contributions from Back

#### Scenario: Conflicting year surfaced
- **WHEN** Front and Back identifies disagree on year with similar confidence and neither is OCR-grounded uniquely
- **THEN** intake shows both values as a conflict for the user to choose

#### Scenario: Prefill without auto-create
- **WHEN** merge completes successfully
- **THEN** intake fields are populated for review and save, and no collection item is created until the user confirms save
