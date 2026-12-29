# visual-reference-library Specification

## Purpose

Maintains licensed reference images for catalog types and publishes the visual index used during identification.

## Requirements

### Requirement: Licensed image manifest
Each reference image SHALL be listed with its canonical type or issue, side, source, license and attribution. Images whose license does not permit this use SHALL be rejected.

#### Scenario: Missing license
- **WHEN** a manifest entry has no license
- **THEN** the entry is rejected and reported

#### Scenario: Unknown type
- **WHEN** an entry names an unknown type
- **THEN** the entry is rejected

### Requirement: No user photos
The shared index SHALL NOT include photos from user vaults or certification lookups.

#### Scenario: Build inputs
- **WHEN** an index is built
- **THEN** only manifest images are embedded

### Requirement: Initial coverage
The index SHALL include obverse and reverse references for every entry on the visual coverage checklist, which SHALL span circulating and classic US coin types from 1793, major sovereign bullion designs, and small-size US banknote designs.

#### Scenario: Coverage check
- **WHEN** the index is published
- **THEN** the coverage report shows each checklist entry covered or lists the exception with a reason

### Requirement: Versioned index releases
Each built index SHALL be an immutable release tied to one embedding model version and corpus version. Activating a release SHALL be atomic and reversible.

#### Scenario: Model mismatch
- **WHEN** the configured model differs from the release's model
- **THEN** activation is refused

#### Scenario: Rollback
- **WHEN** an operator reactivates the prior release
- **THEN** queries use the prior release

### Requirement: Withdrawal
Removing an image from the manifest SHALL remove its embeddings in the next release.

#### Scenario: License revoked
- **WHEN** an image is withdrawn
- **THEN** the next release contains no embedding from it

### Requirement: Calibrated thresholds
Acceptance thresholds SHALL be set per category from a held-out set of real photos, and a category SHALL be enabled only when precision on that set meets the configured target.

#### Scenario: Below target
- **WHEN** a category misses the precision target
- **THEN** visual short-circuiting stays off for that category

### Requirement: Type-level results
A visual match SHALL identify a type or design. Date, mint and other instance details SHALL come from other evidence.

#### Scenario: Look-alike dates
- **WHEN** a visual match identifies a Washington quarter
- **THEN** the year is left for OCR or AI to supply

### Requirement: Index health
Operators SHALL see the active release, entry counts per category and checklist coverage.

#### Scenario: Status
- **WHEN** an operator requests index status
- **THEN** release, counts and coverage are returned
