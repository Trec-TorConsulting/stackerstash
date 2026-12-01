# Proposal

## Why

Coin clubs, Reddit `r/coins` communities, and local dealers routinely coordinate **Group Grading Submissions** to PCGS, NGC, PMG, CACG, and PSA to share expensive USPS Registered Mail, armored/insured shipping, and membership fees—currently managed via error-prone Google Sheets. Providing a dedicated **Group Grading Submissions Hub** turns group submissions into a viral organic acquisition loop (each group sub onboards 10–50 collectors) while automating proportional shipping/insurance cost splitting, chain-of-custody photos, and batch status broadcasts.

## What Changes

- **Group Submission Vaults & Invite Links:** Enable `PLUS` and `DEALER_PRO` organizers to create a `GroupSubmissionBatch` for any grading service (PCGS, NGC, PMG, CACG, ANACS, PSA, BGS, CGC, SGC) and invite participants via tokenized join links.
- **Participant Coin Intake & Chain-of-Custody Photos:** Participants attach raw items from their own vaults (or scan new ones), declare insured value and service tier, and upload/verify pre-shipment chain-of-custody photos at handoff (`DROPPED_OFF`, `VERIFIED_BY_HOST`, `SHIPPED`, `RETURNED`).
- **Proportional Cost-Splitting Ledger:** Automatically split shared inbound/outbound insured shipping, handling, and group-tier fees across participants proportionally by declared value (or equal/per-coin split) and track per-participant payment status.
- **Batch Status Broadcasts & Automatic Return Sync:** When the organizer advances the batch pipeline (`PREPPING` -> `SHIPPED` -> `RECEIVED` -> `GRADING` -> `QC` -> `ENCAPSULATED` -> `RETURNED`), all participants receive automated notifications, and returned grades/certs sync back to each participant's personal item with allocated fees rolled into cost basis.

## Capabilities

### New Capabilities
- `group-grading-submissions`: Multi-user group grading submission vaults with tokenized invites, proportional shipping/insurance cost splitting, chain-of-custody photos, and batch status broadcasts.

### Modified Capabilities
- None.

## Impact

- Backend: `group_grading` module (`GroupSubmissionBatch`, `GroupSubmissionEntry`, `CustodyCheckpoint`), proportional fee-allocation calculator, and batch status broadcast notifications.
- Frontend: Group Submissions Hub (Host dashboard, Participant join & coin-selection flow, Cost-Split Ledger, Chain-of-Custody photo gallery).
- Tiering: Hosting a group submission requires `PLUS`+; `DEALER_PRO`/`DEDICATED` (canonical tier from `dealer-buy-desk-consignment-and-crm`) unlock unlimited concurrent hosted batches—organizers may host from a `PERSONAL` or `SHOP` workspace. Joining an invited batch is available on all tiers including `FREE`.
