# group-grading-submissions Specification

## Purpose

Defines multi-user Group Grading Submission hubs with tokenized participant invites, proportional shipping/insurance cost splitting, chain-of-custody photo checkpoints, and automated batch status broadcasts.

## ADDED Requirements

### Requirement: Group grading submission batch and participant invites
The system SHALL allow `PLUS`+ organizers to create a `GroupSubmissionBatch` for a target grading service (PCGS, NGC, PMG, CACG, ANACS, PSA, BGS, CGC, SGC) and invite participants via tokenized links, allowing any tier including `FREE` to join and submit items without exposing their private vault.

#### Scenario: Organizer creates group batch and participant joins with raw coins
- **WHEN** a `PLUS` organizer creates a PCGS Economy group batch and shares the invite link with a `FREE` collector who submits `3` raw coins
- **THEN** the `3` coins appear as `GroupSubmissionEntry` lines on the batch without exposing the collector's other private vault items to the organizer

### Requirement: Proportional shipping and insurance cost splitting
The system SHALL split shared batch shipping, insurance, and handling fees across participants proportionally by declared value (or configurable per-coin / equal split), recalculating each participant's itemized invoice whenever entries or shared costs change.

#### Scenario: Shared shipping splits proportionally by declared value
- **WHEN** a batch has `$100` in shared Registered Mail & insurance fees and Participant A declares `$3,000` (75%) while Participant B declares `$1,000` (25%)
- **THEN** the ledger allocates `$75.00` to Participant A and `$25.00` to Participant B alongside their individual grading fees

### Requirement: Chain-of-custody photo checkpoints
The system SHALL record timestamped chain-of-custody checkpoints (`SUBMITTED`, `RECEIVED_BY_HOST`, `PACKED_FOR_TPG`, `RETURNED_TO_OWNER`) with uploaded obverse/reverse/packaging photos at each handoff.

#### Scenario: Host logs physical receipt with chain-of-custody photo
- **WHEN** the group organizer marks Participant A's `3` coins as `RECEIVED_BY_HOST` and uploads an intake tray photo
- **THEN** the system timestamps the `CustodyCheckpoint` and makes the verification photo visible to Participant A

### Requirement: Batch status broadcasts and return cost-basis roll-up
When the organizer updates the batch status (`PREPPING` through `RETURNED`) or enters final grades/cert numbers, the system SHALL broadcast notifications to all participants and update each participant's vault item with the new slab metadata and allocated fee roll-up.

#### Scenario: Batch transition broadcasts update and rolls fees into cost basis
- **WHEN** the organizer advances the batch to `ENCAPSULATED` and records `MS65` + cert `#48291012` for Participant A's coin
- **THEN** Participant A receives a status notification and their vault item updates to certified `PCGS MS65` with their allocated grading + shipping share added to `purchase_price`
