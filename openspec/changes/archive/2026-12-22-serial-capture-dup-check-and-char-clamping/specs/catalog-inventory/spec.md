## ADDED Requirements

### Requirement: CollectionItem CharField length clamping
The catalog model SHALL clamp all non-choice `CharField` values to their configured `max_length` before persisting to the database so oversized AI-extracted or hydrated metadata cannot trigger `DataError` 500 responses.

#### Scenario: Paper bill with oversized Friedberg number and grade saves cleanly
- **WHEN** a user creates or updates a `PAPER` item with `friedberg_number`, `estimated_grade`, or `year` exceeding 32 characters
- **THEN** `CollectionItem.save()` truncates each non-choice `CharField` to `field.max_length` and persists the item with HTTP 201/200

### Requirement: Duplicate serial number detection
The catalog API and Scan & Add UI SHALL detect duplicate `serial_number` values within a workspace so users do not accidentally add the same serialized item twice.

#### Scenario: Duplicate paper bill serial number is rejected on save
- **WHEN** a user attempts to create or update a non-`CARD` item with a non-empty `serial_number` that already exists (case-insensitively) on another non-`CARD` item in the same workspace
- **THEN** the API responds with HTTP 409 Conflict identifying the existing item

#### Scenario: Different trading cards with matching parallel numbers are allowed
- **WHEN** a user adds two different `CARD` items with different titles and the same `serial_number` (e.g., `15/99`)
- **THEN** both items are created, while a duplicate `CARD` with the same `title` and `serial_number` is rejected with HTTP 409 Conflict

#### Scenario: Scan & Add displays live duplicate warning
- **WHEN** `cert_number` or `serial_number` on Scan & Add matches an existing item in the active workspace
- **THEN** Scan & Add renders a warning banner naming the existing item and linking to its detail page
