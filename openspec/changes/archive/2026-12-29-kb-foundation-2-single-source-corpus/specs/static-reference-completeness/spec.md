# Spec Delta

## ADDED Requirements

### Requirement: Version-controlled facts-only corpus sources
The repository SHALL keep human-readable corpus sources with no copyrighted prose and no static price columns. The build SHALL run from a clean checkout and SHALL verify references, patterns and unit conversions within 1 percent.

#### Scenario: Clean checkout
- **WHEN** the corpus is built on a clean checkout
- **THEN** the build succeeds without private input files

#### Scenario: Price column
- **WHEN** a source table has a static price column
- **THEN** the build fails

### Requirement: Relational offline build artifact
The build SHALL emit typed relational tables with references and indexes, a compressed database, content-addressed chunks and a hashed manifest. Uncompressed database files SHALL NOT be committed.

#### Scenario: Indexed joins
- **WHEN** the built database is opened
- **THEN** issues, specifications, varieties and certification rules are typed tables with indexed join keys

## REMOVED Requirements

### Requirement: Version-controlled clean-room CSV/YAML corpus source of truth
**Reason**: It is tied to per-table provenance and a fixed set of repaired rows.

**Migration**: Replaced by "Version-controlled facts-only corpus sources" and `corpus-provenance`.

### Requirement: Normalized relational SQLite build artifact (not committed as binary)
**Reason**: It fixes table names that this change merges.

**Migration**: Replaced by "Relational offline build artifact".
