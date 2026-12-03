"""Penny-exact shared-fee allocation with largest-remainder adjustment."""

from __future__ import annotations

from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal

from .models import GroupSubmissionBatch, GroupSubmissionEntry

CENT = Decimal("0.01")


def money(value: Decimal | str | int | float) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def allocate_shared_fees(batch: GroupSubmissionBatch) -> list[Decimal]:
    """Return allocated shared fees per entry (same order as batch.entries), summing exactly to total."""
    entries = list(batch.entries.all())
    total = money(batch.shared_shipping_fee) + money(batch.shared_insurance_fee)
    n = len(entries)
    if n == 0:
        return []
    if total <= 0:
        return [Decimal("0.00")] * n

    if batch.split_mode == GroupSubmissionBatch.SplitMode.EQUAL:
        raw = [total / Decimal(n)] * n
    elif batch.split_mode == GroupSubmissionBatch.SplitMode.PER_COIN:
        raw = [total / Decimal(n)] * n
    else:
        declared = [money(e.declared_value) for e in entries]
        declared_sum = sum(declared, Decimal("0.00"))
        if declared_sum <= 0:
            raw = [total / Decimal(n)] * n
        else:
            raw = [total * (d / declared_sum) for d in declared]

    floors = [r.quantize(CENT, rounding=ROUND_DOWN) for r in raw]
    remainder = int(((total - sum(floors, Decimal("0.00"))) / CENT).to_integral_value())
    # Assign leftover pennies to largest raw shares (stable by index)
    order = sorted(range(n), key=lambda i: (-raw[i], i))
    for i in range(remainder):
        floors[order[i % n]] += CENT
    return floors


def apply_allocations(batch: GroupSubmissionBatch) -> list[GroupSubmissionEntry]:
    if batch.status != GroupSubmissionBatch.Status.PREPPING:
        return list(batch.entries.all())
    shares = allocate_shared_fees(batch)
    entries = list(batch.entries.all())
    for entry, share in zip(entries, shares, strict=True):
        entry.allocated_shared_fee = share
        entry.save(update_fields=["allocated_shared_fee"])
    return entries
