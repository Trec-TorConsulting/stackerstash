# Spec Delta

## ADDED Requirements

### Requirement: Global collection learning cache
The system SHALL maintain a deployment-wide learning cache for set checklists and item→set membership, keyed by canonical set identity and item fingerprints. Rows SHALL hold only factual fields plus confidence and provenance timestamps, and SHALL NOT store vault, user, item, photo, price, or holdings data.

#### Scenario: Same set identity hits across vaults
- **WHEN** vault B requests a set checklist already learned and cached from a prior BYOK learning with the same canonical set key
- **THEN** vault B receives the factual checklist from the global cache and no AI call is made

#### Scenario: Cache row has no vault provenance
- **WHEN** a learning row is written after a BYOK completeness learning call
- **THEN** the stored row omits workspace, user, item, photo, price, and holdings fields

### Requirement: Dual-key lookup prefers the fastest hit
Lookups SHALL check both set-level checklist keys and item→set membership keys and SHALL use the first validating hit. A membership hit that names a set SHALL load that set’s checklist from static packs or the set-level cache without a second AI call.

#### Scenario: Item fingerprint resolves set then checklist
- **WHEN** an item fingerprint matches a cached membership linking to set S and S has a cached or static checklist
- **THEN** the system returns membership and checklist without calling AI
