# Spec Delta: Static Reference Completeness

## ADDED Requirements

### Requirement: Coverage thresholds for expanded US Mint, fractional, and world bullion packs
The system SHALL register all new US Mint (1793–present), fractional manufacturer, Silver Proof Set, OGP, and World LMU/Sovereign packs in `manifest.json` and enforce pack schema integrity and minimum row thresholds in completeness tests.

#### Scenario: Validating expanded pack manifest and row counts
- **WHEN** the static reference completeness check or `seed_static_reference` runs
- **THEN** every pack listed in `manifest.json` loads without duplicate `ref_key` collisions and satisfies the updated US Mint, fractional, and world bullion coverage thresholds
