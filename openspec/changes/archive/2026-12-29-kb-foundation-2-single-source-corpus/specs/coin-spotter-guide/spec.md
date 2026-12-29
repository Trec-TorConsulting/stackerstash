# Spec Delta

## ADDED Requirements

### Requirement: Reproducible corpus build
The corpus build SHALL compile the authored corpus sources into versioned outputs with content hashes, SHALL produce identical output from identical input, and SHALL reject duplicate keys.

#### Scenario: Rebuild
- **WHEN** the build runs twice on the same sources
- **THEN** output hashes are identical and match the manifest

## REMOVED Requirements

### Requirement: Reproducible 15-sheet corpus build compiler
**Reason**: The compiler reads `data/corpus/`, and the fixed sheet and chunk counts no longer apply.

**Migration**: Replaced by "Reproducible corpus build".
