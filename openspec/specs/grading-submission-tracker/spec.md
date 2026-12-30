# grading-submission-tracker Specification

## Purpose
Manages third-party grading submissions, batch status tracking, and cert/grade result roll-up onto collection items.

## Requirements

### Requirement: Multi-service grading submission batch lifecycle
The system SHALL allow users to create grading submission batches for `PCGS`, `NGC`, `PMG`, `PCGS_BANKNOTE`, `CACG`, `ANACS`, `PSA`, `BGS`, `CGC`, `SGC`, and `OTHER`, assign one or more vault items with service tiers and fees, export printable packing lists, filter batches by status (`All`, `Active`, `Returned`, `Cancelled`), and track status from `DRAFT` through `READY`, `SHIPPED`, `AT_SERVICE`, `RETURNED`, or `CANCELLED`.

#### Scenario: Creating and advancing a PCGS submission batch
- **WHEN** a user adds 4 raw coins to a `PCGS Economy` batch, enters insured shipping fees, and advances status from `DRAFT` to `READY`, `SHIPPED`, and `AT_SERVICE`
- **THEN** the system persists the batch timeline, records `shipped_date` when transitioning to `SHIPPED`, generates a printable packing list, and displays active submission status on each included item

#### Scenario: Editing a batch and adding or removing lines
- **WHEN** a user edits a non-returned, non-cancelled submission batch to update metadata/fees, adds an item to a `DRAFT` or `READY` batch, or removes a non-returned line
- **THEN** the system persists the changes and immediately re-allocates shared shipping, insurance, and handling fees proportionally across remaining lines

#### Scenario: Cancelling and reopening a submission batch
- **WHEN** a user cancels a batch that has no returned lines
- **THEN** the batch moves to `CANCELLED`, its non-returned lines move to `CANCELLED`, returns are blocked while cancelled, and the user may later reopen it back to `DRAFT` (restoring cancelled lines to `PENDING`)

#### Scenario: Deleting a submission batch preserves vault items
- **WHEN** a user confirms permanent deletion of a submission batch in the in-app confirmation modal
- **THEN** the batch and its submission lines are deleted without deleting any vault `CollectionItem`; if any line was already `RETURNED`, the modal warns that previously rolled-up grades, certs, and cost-basis adjustments remain on those items

### Requirement: Return encapsulation and cost-basis fee roll-up
When a submission line is marked `RETURNED` with a final `returned_grade` and `returned_cert_number`, the system SHALL update the item's `grading_service`, `grade`, and `cert_number` and roll per-item grading, variety, and proportionally allocated shipping/insurance fees into the item's cost basis.

#### Scenario: Completing a returned submission rolls fees into cost basis
- **WHEN** a `$200` raw coin returns from `PCGS` as `MS64` with `$35` grading fee and `$15` allocated shipping/insurance
- **THEN** the item updates to `PCGS MS64` with its new `cert_number` and its recorded cost basis increases by `$50` to `$250`

### Requirement: PCGS Gold Shield NFC tap verification
On NFC-capable browsers and mobile clients, the system SHALL provide a **Tap PCGS NFC** action that reads NDEF cert URLs from PCGS Gold Shield slabs, extracts the `cert_number`, and opens matching vault items or runs an instant cert lookup.

#### Scenario: Tapping a PCGS Gold Shield slab via NFC
- **WHEN** a user taps a PCGS Gold Shield slab containing `https://www.pcgs.com/cert/48291048`
- **THEN** the client parses `cert_number = "48291048"`, checks the active vault for a match, and triggers cert verification lookup
