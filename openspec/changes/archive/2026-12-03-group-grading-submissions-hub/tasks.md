# Tasks

## 1. Group Batch Models & Privacy Isolation
- [x] 1.1 Implement `GroupSubmissionBatch`, `GroupSubmissionEntry`, and `CustodyCheckpoint` models with strict organizer/participant access rules.
- [x] 1.2 Implement tokenized invite join flow (`POST /api/v1/group-grading/join/{token}/`) allowing `FREE`+ participants to submit items without exposing private vaults.

## 2. Proportional Cost Splitting & Chain of Custody
- [x] 2.1 Implement penny-exact `PROPORTIONAL_VALUE`, `PER_COIN`, and `EQUAL` shared-fee allocator service.
- [x] 2.2 Implement chain-of-custody photo upload endpoints and batch status transition broadcasts (`PREPPING` -> `RETURNED`).
- [x] 2.3 Implement return sync updating participant item grade/cert and rolling allocated fees into cost basis.

## 3. Frontend Group Hub & Verification
- [x] 3.1 Build Group Grading Hub UI (Host batch manager, Participant join & item picker, Cost-Split Ledger, Custody Photo timeline).
- [x] 3.2 Add unit/API tests for privacy isolation, largest-remainder proportional rounding, custody checkpoints, and return cost-basis roll-up.
