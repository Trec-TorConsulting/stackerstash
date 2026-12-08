# Spec Delta

## ADDED Requirements

### Requirement: Persist fancy serial and catalog analysis on the item
The system SHALL write deterministic fancy-serial classifications, Star Note scarcity flags when known, and resolved Friedberg/Pick numbers onto the `PAPER` (or banknote slab) item when those facts are produced during intake, reference analysis, or appraisal—using `fancy_serial_tags`, `friedberg_number`, `pick_number`, and related fields/attributes—rather than only returning them from ephemeral reference API responses.

#### Scenario: Fancy serial classification saved with the note
- **WHEN** a US note with serial `B 77777777 A` is saved or appraised and the analyzer classifies it as Solid (or equivalent)
- **THEN** `fancy_serial_tags` on the item includes that classification for later detail views

#### Scenario: Friedberg from static match saved on the item
- **WHEN** intake matches a local banknote reference row with a Friedberg number and the item field is empty
- **THEN** `friedberg_number` is persisted with static provenance semantics consistent with other specs
