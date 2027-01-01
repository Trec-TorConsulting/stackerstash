## ADDED Requirements

### Requirement: ScanReview title and denomination mismatch guard before Add to Vault
Before `ScanReviewScreen` submits `createItem`, if the user-edited or AI-populated `title` implies a specific US coin denomination (e.g., `Dime` / `10 Cents`, `Quarter` / `25 Cents`, `Half Dollar` / `50 Cents`, `Cent` / `1 Cent`) that contradicts `denomination` or `series`, the UI SHALL warn the user and offer a one-tap sync (or auto-clear mismatched series) so backend hydration does not lock the item to the wrong `static_ref_key`.

#### Scenario: Title containing Dime with ONE DOLLAR denomination triggers mismatch guard
- **WHEN** `ScanReviewScreen` has `title` containing `Dime` while `denomination` is `ONE DOLLAR` or `series` is `American Innovation Dollar`
- **THEN** `ScanReviewScreen` surfaces a clear mismatch warning and allows one-tap normalization to the matching dime denomination/series before saving

### Requirement: Canonical static_ref_key propagation from identify to createItem
When `identify` resolves a verified corpus `static_ref_key` (or `selected_issue_id`), `ScanReviewScreen` SHALL preserve and pass `static_ref_key` into `createItem` unless the user explicitly overrides the item's identity fields.

#### Scenario: Identified 2026 Emerging Liberty Dime preserves static_ref_key on save
- **WHEN** `identify` returns a canonical `static_ref_key` and the user taps Add to Vault without changing the coin's identity
- **THEN** `createItem` receives and persists that `static_ref_key` directly
