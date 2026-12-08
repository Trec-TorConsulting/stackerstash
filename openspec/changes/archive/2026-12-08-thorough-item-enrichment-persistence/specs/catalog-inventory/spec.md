# Spec Delta

## ADDED Requirements

### Requirement: Item API exposes thorough attribution and paper catalog fields
The system SHALL include on item read/write schemas the thoroughness fields collectors need when present on the model—at minimum structured variety/error attributions (`vam_number`, `fs_number`, `breen_number`, `overton_number`, `snow_number`, `error_type`), paper catalog numbers (`friedberg_number`, `pick_number`), `fancy_serial_tags`, and key-date status (`is_key_date` or equivalent documented attribute)—alongside existing numismatic spec fields and `specs_provenance`.

#### Scenario: Item detail API returns variety attributions
- **WHEN** a client fetches an item that has `vam_number` and `fs_number` set
- **THEN** `ItemOut` includes those fields with the stored values

#### Scenario: Client can patch Friedberg and fancy serial tags
- **WHEN** an authorized editor PATCHes `friedberg_number` and `fancy_serial_tags` on a paper item
- **THEN** the values persist and subsequent GET returns them

### Requirement: Item detail UI presents the thorough field set
The system SHALL render hydrated and user-editable thoroughness fields in the appropriate Item Detail specs panel (numismatic, banknote, or card), including key-date indication, variety/error attributions when relevant, mintage/physical specs, paper catalog/serial intelligence, and visible provenance or source hints where the product already surfaces provenance.

#### Scenario: Numismatic panel shows key-date and VAM
- **WHEN** a collector views a Morgan Dollar item with `is_key_date` and `vam_number` populated
- **THEN** the Numismatic Specs panel displays key-date status and the VAM attribution

#### Scenario: Banknote panel shows Friedberg and fancy serial tags
- **WHEN** a collector views a paper item with Friedberg number and fancy serial tags
- **THEN** the Banknote Specs panel displays both
