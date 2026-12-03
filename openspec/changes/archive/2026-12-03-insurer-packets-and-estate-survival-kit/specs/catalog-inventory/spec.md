# Spec Delta

## ADDED Requirements

### Requirement: Carrier-aware insurance scheduling and evidence flags
The system SHALL evaluate active vault items against a configurable `InsurancePolicyProfile` (carrier preset, policy limit, single-item scheduling threshold, and acquisition reporting window) and flag items exceeding the threshold or missing `RECEIPT` / `OBVERSE` / `REVERSE` evidence.

#### Scenario: Flagging an unscheduled $7,500 gold coin under Collect Insure preset
- **WHEN** a vault uses the `Collect Insure ($5,000 threshold)` preset and contains a `$7,500` Double Eagle without a `RECEIPT` photo
- **THEN** the Insurance Compliance view flags the item as `Requires Scheduling` and `Missing Receipt Evidence`
