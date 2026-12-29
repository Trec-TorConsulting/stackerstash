# Spec Delta

## MODIFIED Requirements

### Requirement: Persist all available factual enrichment on the item
The system SHALL write factual identification and specification attributes onto the saved `CollectionItem` whenever they are available from local static reference, transition-year rules, certification/catalog providers, or deterministic paper/serial analyzers (never AI-inferred catalog facts), filling empty or non-USER fields and recording field-level `specs_provenance`.

#### Scenario: Static match facts survive save
- **WHEN** identification matches a local reference entry that includes mintage, composition, diameter, and key-date flag
- **THEN** after the item is created or updated from that candidate, those fields are stored on the item with non-USER provenance (for example `STATIC` or `STATIC_REFERENCE`)

#### Scenario: USER edits are never overwritten by hydration
- **WHEN** a field already has `specs_provenance` of `USER`
- **THEN** hydration and appraisal merge leave that field unchanged
