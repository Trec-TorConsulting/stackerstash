# Spec Delta

## ADDED Requirements

### Requirement: Collection and set definition packs as CORE coverage
The system SHALL maintain factual collection/set definition packs (set key, slots, match criteria, coverage tier) as a first-class reference domain for every vault category the product scans and houses. Demo-scale stubs alone SHALL NOT satisfy CORE for actively identified categories.

#### Scenario: Operator coverage includes collection packs
- **WHEN** an authenticated operator requests reference coverage status
- **THEN** the response includes collection/set-definition domain counts and completeness tier alongside existing domains

#### Scenario: Lincoln date/mint pack is queryable offline
- **WHEN** completeness or identify resolves a Lincoln Memorial Cent series against local packs
- **THEN** date/mint slots are available without an AI call

### Requirement: Auto-promote trusted global learnings into static packs
When a global learning cache entry for a set checklist or item→set membership meets configured confidence and reuse thresholds, the system SHALL upsert those factual slots into the static collection corpus with provenance marking the learning source name (not any vault or user). Failed or low-confidence AI payloads SHALL NOT promote.

#### Scenario: High-reuse learning becomes static
- **WHEN** a cached set checklist has been successfully reused across multiple vaults above the promote threshold and passes validation
- **THEN** the slots are upserted into the static collection pack domain with non-vault provenance

#### Scenario: Low-confidence learning is not promoted
- **WHEN** a learning entry is below the confidence floor or failed validation
- **THEN** it remains cache-only or is discarded and is not written into static CORE packs
