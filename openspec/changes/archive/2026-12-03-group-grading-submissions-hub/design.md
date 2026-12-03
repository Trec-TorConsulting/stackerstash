# Design

## Context

Group grading submissions are a major social and economic activity for coin clubs, Discord/Reddit communities, and local coin shops. Unlike single-user grading trackers, a group hub requires strict multi-tenant privacy (participants only see their own items and batch-level totals, while the organizer sees all batch entries) plus accurate pro-rata fee math.

## Goals / Non-Goals

- **Goals:**
  - Zero-leakage participant privacy: joining a group batch does not grant the organizer access to the participant's personal vault.
  - Exact penny-accurate proportional fee allocation (`Decimal` rounding with largest-remainder adjustment so participant shares sum to 100% of shared shipping/insurance).
  - Immutable chain-of-custody photo trail to prevent disputes over raw coin swaps or transit damage.
- **Non-Goals:**
  - Built-in Stripe Connect escrow/payment processing between organizer and participants (organizers mark participant invoices `PAID` manually via Venmo/Zelle/Cash/Invoice).

## Decisions

1. **Snapshot Entry Isolation:** `GroupSubmissionEntry` stores a reference to the participant's `item_id` plus a snapshot of declared value, title, and custody photos. Only the `GroupSubmissionBatch` organizer and the owning participant can view an entry's details.
2. **Largest-Remainder Fee Rounding:** Allocate shared `shipping_and_insurance_total` proportionally by `entry.declared_value / batch_total_declared_value` using `Decimal` arithmetic, assigning any 1-cent rounding remainder to the largest-value entry so the sum always equals the exact invoice total.
3. **Return Sync:** When `status == RETURNED` (or `ENCAPSULATED`), updating `cert_number` and `grade` on a `GroupSubmissionEntry` triggers an atomic update on the participant's linked catalog item (updating `grading_service`, `cert_number`, `grade`, and incrementing `purchase_price` by `allocated_total_fee`).

## Data Model & API Surface

- `GroupSubmissionBatch`: `id`, `organizer`, `title`, `grading_service`, `service_tier`, `status`, `split_mode` (`PROPORTIONAL_VALUE`, `PER_COIN`, `EQUAL`), `shared_shipping_fee`, `shared_insurance_fee`, `invite_token`.
- `GroupSubmissionEntry`: `id`, `batch`, `participant`, `source_item_id`, `declared_value`, `grading_fee`, `allocated_shared_fee`, `is_paid`, `result_grade`, `result_cert_number`.
- `CustodyCheckpoint`: `id`, `entry`, `stage`, `actor`, `photo_path`, `notes`, `created_at`.
- Endpoints: `/api/v1/group-grading/batches/`, `/api/v1/group-grading/join/{token}/`, `/api/v1/group-grading/batches/{id}/entries/`, `/api/v1/group-grading/entries/{id}/custody/`.

## Risks / Trade-offs

- **Participant Drops Out After Cost Split:** Mitigated by locking entries once the batch transitions from `PREPPING` to `SHIPPED` and recalculating splits dynamically only while `status == PREPPING`.
