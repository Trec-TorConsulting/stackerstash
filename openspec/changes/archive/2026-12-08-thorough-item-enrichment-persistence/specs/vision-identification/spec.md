# Spec Delta

## ADDED Requirements

### Requirement: Identify candidates retain static-enriched specification fields
The system SHALL include enrichable specification fields from a confident local static reference match on the identification candidate returned to clients—including mintage, mint mark, composition, diameter, thickness, edge, designer, catalog numbers, key-date flag, and variety/error candidates when present—so scan review and save can persist them.

#### Scenario: Static match specs appear on identify response
- **WHEN** identify resolves a local static match that includes diameter and composition
- **THEN** the candidate payload includes those specification fields (not only title/category identity)

#### Scenario: Variety candidates included for review
- **WHEN** the static match includes major variety candidates for the date/mint
- **THEN** the identify candidate exposes those candidates for user confirmation without requiring a second reference lookup

### Requirement: Saved intake writes enriched candidate specs to the item
The system SHALL, when creating an item from an identification candidate, copy non-empty enrichable specification fields from the candidate onto the new item and set `specs_provenance` for those fields, skipping any values the user cleared or overrode as USER during review.

#### Scenario: Scan save persists mintage from enriched candidate
- **WHEN** a user confirms a scan candidate that includes mintage from static enrichment and does not clear it
- **THEN** the created item stores that mintage with static (non-USER) provenance
