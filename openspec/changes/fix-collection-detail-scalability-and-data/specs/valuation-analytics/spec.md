## ADDED Requirements

### Requirement: End-to-end Market Value lock, dirty-field PATCH, and accurate lot-total cost basis
The system SHALL persist market-value locks via `ItemPatch.lock_market_value`, send dirty-field diffs on item edit saves, and label `purchase_price` as total lot cost basis with per-unit helper text when `quantity > 1`.

#### Scenario: Locking market value persists and protects against re-appraisal
- **WHEN** an authorized user toggles "Lock Market Value" on `ItemDetailPage`
- **THEN** the client sends `{ lock_market_value: true }`, the backend sets `specs_provenance.market_value_unit = "USER"`, and scheduled re-appraisal skips overwriting it

#### Scenario: Unrelated metadata edits preserve valued_at and AI provenance
- **WHEN** a user edits only `notes` or `container_id` on an item and saves
- **THEN** `handleSaveEdit` sends only modified fields so `valued_at` and AI `title`/`estimated_grade` provenance remain intact

#### Scenario: Lot-total cost basis label and appraisal polling backoff
- **WHEN** a user edits cost basis on a multi-unit lot or polls an active appraisal job
- **THEN** the form displays `"Purchase Price / Total Cost Basis ($)"` with per-unit math, and appraisal polling uses exponential backoff, pauses in background/offline states, validates `job.item_id === id`, and invalidates `["items"]` on completion
