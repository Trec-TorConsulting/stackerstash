# Spec Delta

## ADDED Requirements

### Requirement: Authoritative slab certification hydration on save, appraisal, and backfill
The system SHALL persist slab certification verification status, timestamp, source, verification URL, and non-price authority facts on `CollectionItem`, run confirmation during appraisal and backfill for unverified slabs, roll verified population figures into `StaticGradingReference`, and never overwrite `USER`-locked fields.

#### Scenario: Save persists Stage A or Stage B verification metadata
- **WHEN** a user saves a slab candidate that carries `cert_verification_status`, `cert_verification_source`, `cert_verification_url`, and authority attributes from identification
- **THEN** the saved `CollectionItem` persists those verification fields, sets `cert_verified_at`, and exposes them on item detail responses

#### Scenario: Appraisal confirms unverified manual or CSV-imported slab
- **WHEN** appraisal runs for a slab item that has a valid `grading_service` and `cert_number` and `cert_verification_status` is unset or `UNVERIFIED`
- **THEN** appraisal invokes the grading authority registry, updates verification fields and non-USER attributes on the item, and records any `NOT_FOUND` or `MISMATCH` warning

#### Scenario: Authority facts never overwrite USER-locked fields
- **WHEN** authority verification returns a title, grade, year, or specification whose corresponding item field has `specs_provenance == "USER"`
- **THEN** hydration preserves the user-authored value and records any material conflict as a `MISMATCH` warning instead of overwriting it

#### Scenario: Verified population rolls into StaticGradingReference
- **WHEN** authority verification returns a numeric population or population-higher count for a matching coin/grade reference row
- **THEN** the system updates the corresponding `StaticGradingReference` population data without replacing curated higher-authority data with empty values

#### Scenario: Workspace backfill confirms unverified slabs without blocking
- **WHEN** workspace re-hydration runs on inventory containing slabs with valid `grading_service` and `cert_number` whose verification is missing or expired
- **THEN** backfill confirms them through the authority registry respecting rate limits and `USER` locks, reporting updated item and field counts without failing the batch on individual `UNVERIFIED` or `NOT_FOUND` responses
