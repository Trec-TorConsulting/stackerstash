"""Fee roll-up and batch completion for grading submissions."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from apps.catalog.models import CollectionItem

from .models import GradingSubmissionBatch, GradingSubmissionLine

CENT = Decimal("0.01")


def money(value: Decimal | str | int | float) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def allocate_batch_fees(batch: GradingSubmissionBatch) -> list[GradingSubmissionLine]:
    lines = list(batch.lines.all())
    if not lines:
        return []
    batch_total = money(batch.shipping_fee) + money(batch.insurance_fee) + money(batch.handling_fee)
    declared_sum = sum((money(line.declared_value) for line in lines), Decimal("0.00"))
    n = len(lines)
    for line in lines:
        if declared_sum > 0:
            share = (batch_total * money(line.declared_value) / declared_sum).quantize(CENT, rounding=ROUND_HALF_UP)
        else:
            share = (batch_total / Decimal(n)).quantize(CENT, rounding=ROUND_HALF_UP)
        line.allocated_batch_fee = share
        line.save(update_fields=["allocated_batch_fee"])
    return lines


def complete_returned_line(
    line: GradingSubmissionLine,
    *,
    returned_grade: str,
    returned_cert_number: str,
) -> CollectionItem:
    """Mark line RETURNED, roll fees into cost basis, promote item to SLAB when graded."""
    batch = line.batch
    allocate_batch_fees(batch)
    line.refresh_from_db()
    line.returned_grade = (returned_grade or "").strip()[:32]
    line.returned_cert_number = (returned_cert_number or "").strip()[:64]
    line.status = GradingSubmissionLine.Status.RETURNED
    line.save(update_fields=["returned_grade", "returned_cert_number", "status"])

    add = money(line.grading_fee) + money(line.variety_fee) + money(line.crossover_fee) + money(line.allocated_batch_fee)
    item = line.item
    prior = money(item.purchase_price or 0)
    item.purchase_price = prior + add
    if line.returned_grade:
        item.grade = line.returned_grade
    if line.returned_cert_number:
        item.cert_number = line.returned_cert_number
        item.grading_service = batch.service if batch.service != "OTHER" else item.grading_service
        item.category = CollectionItem.Category.SLAB
    provenance = dict(item.specs_provenance) if isinstance(item.specs_provenance, dict) else {}
    provenance["grading_fees_rolled_up"] = {
        "batch_id": str(batch.id),
        "line_id": str(line.id),
        "added": format(add, "f"),
        "allocated_batch_fee": format(line.allocated_batch_fee, "f"),
        "grading_fee": format(line.grading_fee, "f"),
        "variety_fee": format(line.variety_fee, "f"),
        "crossover_fee": format(line.crossover_fee, "f"),
    }
    item.specs_provenance = provenance
    item.save()
    return item


def set_batch_status(batch: GradingSubmissionBatch, status: str) -> GradingSubmissionBatch:
    if status not in GradingSubmissionBatch.Status.values:
        raise ValueError("Invalid batch status.")
    batch.status = status
    batch.save(update_fields=["status", "updated_at"])
    if status == GradingSubmissionBatch.Status.RETURNED:
        allocate_batch_fees(batch)
    return batch
