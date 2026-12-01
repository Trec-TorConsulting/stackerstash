# Design: Tax-Lot Ledger (FIFO/LIFO/Specific-ID) & Form 8949

## Context

`CollectionItem` currently has `quantity`, `purchase_price`, `purchase_date`, `sold_price`, `sold_date`, and `status`. When `quantity > 1` (e.g., a tube of 20 rounds), users buy or sell partial quantities over time. Modifying `CollectionItem` in-place would break historical cost basis; instead, we introduce `AcquisitionLot` and `TaxDisposition` linked to `CollectionItem` while keeping `CollectionItem.quantity` synchronized with remaining open lot quantities.

## Goals / Non-Goals

- **Goals:**
  - Support multiple `AcquisitionLot` records per `CollectionItem` (or standalone lot creation) with `quantity_acquired`, `quantity_remaining`, `unit_cost`, `fees_allocated`, `acquired_date`, and optional `receipt_photo` / `serial_note`.
  - Compute exact realized gain/loss, holding period (`> 365 days` = Long-Term Collectibles under IRC §408(m), `<= 365 days` = Short-Term), and estimated tax (`min(marginal_rate, 28%)` + optional `3.8%` NIIT) per disposition.
  - Ensure Form 8949 CSV output applies existing CSV formula-injection neutralization (`'`, `=`, `+`, `-`, `@`).
- **Non-Goals:**
  - Filing taxes electronically with the IRS or providing formal legal/CPA tax advice (include clear informational disclaimer).
  - Wash-sale rules (not applicable to physical precious metals under current IRC, though we keep lot dates explicit).

## Decisions

- **Lot Allocation Engine:**
  - `FIFO`: Sort open lots by `acquired_date ASC, id ASC`.
  - `LIFO`: Sort open lots by `acquired_date DESC, id DESC`.
  - `SPECIFIC_ID`: Accept explicit `[{lot_id, quantity}]` allocations validated against `lot.quantity_remaining`.
- **Partial Sale Synchronization:** Recording a disposition decrements `lot.quantity_remaining` and updates `CollectionItem.quantity`. When `sum(quantity_remaining) == 0`, `CollectionItem.status` transitions to `SOLD`; otherwise it stays `IN_COLLECTION` with reduced quantity.
- **Form 8949 Columns:** Export standard columns: `Description of Property`, `Date Acquired`, `Date Sold or Disposed`, `Proceeds (Sales Price)`, `Cost or Other Basis`, `Adjustment Code`, `Amount of Adjustment`, `Gain or (Loss)`, `Term (Short/Long)`, `Collectible 28% Flag`.
- **Jan 1 Snapshot:** Reuse `VaultValuationSnapshot` or store dedicated `AnnualTaxSnapshot` on Jan 1 00:00 UTC per vault for year-end CPA records.

## Risks / Trade-offs

- **Existing Items Without Purchase Date:** Items imported without `purchase_date` cannot be deterministically classified as Short- vs. Long-Term. Mitigated by flagging dispositions from undated lots as `UNKNOWN_TERM (Verify Date)` in Form 8949 exports.
