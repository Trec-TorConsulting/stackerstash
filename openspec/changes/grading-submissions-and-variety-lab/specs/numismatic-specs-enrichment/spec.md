# Spec Delta

## ADDED Requirements

### Requirement: Structured die-variety and mint-error attribution fields
The system SHALL persist structured variety and error attribution fields on coin items (`vam_number`, `fs_number`, `breen_number`, `overton_number`, `snow_number`, `error_type`) alongside optional diagnostic notes and reference links, preserving user edits against appraisal overwrites.

#### Scenario: Attributing a Morgan Dollar VAM and Cherrypicker FS number
- **WHEN** a user enters `vam_number = "VAM-14A"` and `fs_number = "FS-101"` on a Morgan Dollar
- **THEN** the system persists both attribution fields, displays them in the Numismatic Specs panel, and preserves them on subsequent appraisals
