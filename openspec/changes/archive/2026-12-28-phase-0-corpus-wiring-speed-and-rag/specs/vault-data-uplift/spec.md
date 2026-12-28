## ADDED Requirements

### Requirement: In-Memory Reference Snapshots and Scheduled Pop Sync
`match_static_reference()` SHALL serve database matches from a version-keyed in-memory snapshot, `create_item` SHALL run deterministic corpus enrichment immediately before save, and `sync_cert_populations_task` SHALL run daily via Celery Beat.

#### Scenario: Warm matcher avoids full-table scans
- **WHEN** `match_static_reference()` runs repeatedly at the same `ref:match:version`
- **THEN** numismatic, banknote, and card candidates are scored from memory without full-table ORM iteration

#### Scenario: Newly saved item receives corpus fields immediately
- **WHEN** a user creates an item via `create_item`
- **THEN** `enrich_item_from_new_corpus_fields()` populates applicable survival, refiner, physical auth, star-note, and card fields prior to save
