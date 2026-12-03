"""Lot allocation engine (FIFO / LIFO / Specific-ID), item sync, summaries and annual snapshots."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum

from apps.accounts.models import Workspace
from apps.catalog.models import CollectionItem

from .backfill import lot_defaults_for_item
from .calc import (
    DEFAULT_MARGINAL_RATE,
    TAX_DISCLAIMER,
    TERM_LONG,
    TERM_SHORT,
    TERM_UNKNOWN,
    classify_term,
    estimate_year_tax,
    holding_days,
    money,
)
from .models import AcquisitionLot, AnnualTaxSnapshot, LotAllocation, TaxDisposition

ZERO = Decimal("0.00")
_KILO_OZT = Decimal("32.1507")
_FORM_1099B_BULK_RE = re.compile(r"krugerrand|maple", re.IGNORECASE)

FORM_1099B_NOTICE = (
    "Informational: dealers may file IRS Form 1099-B for certain bullion sales (for example 1 kg or "
    "100 oz gold bars, 1,000 oz silver bars, or 25+ one-ounce Krugerrands / Gold Maple Leafs). "
    "Reportable or not, you must report every taxable sale yourself."
)


class TaxValidationError(Exception):
    """Invalid disposition / lot request (maps to HTTP 400)."""


@dataclass
class PlannedAllocation:
    lot: AcquisitionLot
    quantity: int
    proceeds: Decimal = ZERO
    selling_fees: Decimal = ZERO
    cost_basis: Decimal = ZERO
    gain_loss: Decimal = ZERO
    holding_days: int | None = None
    term: str = TERM_UNKNOWN


@dataclass
class DispositionPlan:
    item: CollectionItem
    method: str
    quantity: int
    gross_proceeds: Decimal
    selling_fees: Decimal
    disposed_date: date
    allocations: list[PlannedAllocation] = field(default_factory=list)

    @property
    def realized_gain(self) -> Decimal:
        return sum((a.gain_loss for a in self.allocations), ZERO)


# ---------------------------------------------------------------------------
# Lots
# ---------------------------------------------------------------------------


def lot_total_basis(lot: AcquisitionLot) -> Decimal:
    return money(lot.unit_cost * lot.quantity_acquired) + money(lot.fees)


def _lot_allocated_basis(lot: AcquisitionLot) -> Decimal:
    total = lot.allocations.aggregate(s=Sum("cost_basis"))["s"]
    return Decimal(total or 0)


def _basis_for_quantity(lot: AcquisitionLot, quantity: int) -> Decimal:
    """Cost basis for `quantity` units; the final units of a lot absorb any rounding remainder."""
    total = lot_total_basis(lot)
    if quantity >= lot.quantity_remaining:
        return money(total - _lot_allocated_basis(lot))
    return money(total * quantity / lot.quantity_acquired)


def lot_remaining_basis(lot: AcquisitionLot) -> Decimal:
    return money(lot_total_basis(lot) - _lot_allocated_basis(lot))


def ensure_lots_for_item(item: CollectionItem) -> None:
    """Create the opening lot for items that predate the ledger and reconcile manual quantity bumps.

    If the item's quantity was raised outside the ledger (e.g. the +/- quantity buttons), the surplus
    becomes an undated, unknown-basis lot so it can be sold and is flagged for review on exports.
    """
    if item.status in {CollectionItem.Status.WISHLIST, CollectionItem.Status.SOLD} or item.quantity <= 0:
        return
    held = AcquisitionLot.objects.filter(item=item).aggregate(s=Sum("quantity_remaining"))["s"]
    if held is None:
        AcquisitionLot.objects.create(item=item, **lot_defaults_for_item(item))
    elif item.quantity > held:
        AcquisitionLot.objects.create(
            workspace_id=item.workspace_id,
            item=item,
            quantity_acquired=item.quantity - held,
            quantity_remaining=item.quantity - held,
            unit_cost=Decimal("0"),
            fees=ZERO,
            acquired_date=None,
            basis_unknown=True,
            serial_note="Auto-created: quantity increased outside the tax ledger.",
        )


def open_lots(item: CollectionItem) -> list[AcquisitionLot]:
    return list(AcquisitionLot.objects.filter(item=item, quantity_remaining__gt=0))


def _lot_sort_key(lot: AcquisitionLot):
    return (lot.acquired_date or date.min, lot.created_at, str(lot.id))


def create_lot(
    *,
    item: CollectionItem,
    quantity: int,
    unit_cost: Decimal,
    fees: Decimal,
    acquired_date: date | None,
    receipt_reference: str = "",
    serial_note: str = "",
) -> AcquisitionLot:
    """Add a purchase lot to an item and grow `CollectionItem.quantity` accordingly."""
    if quantity <= 0:
        raise TaxValidationError("quantity must be greater than zero.")
    if unit_cost < 0 or fees < 0:
        raise TaxValidationError("unit_cost and fees must be >= 0.")
    if item.status in {CollectionItem.Status.SOLD, CollectionItem.Status.WISHLIST}:
        raise TaxValidationError("Lots can only be added to items you currently hold.")
    with transaction.atomic():
        ensure_lots_for_item(item)
        lot = AcquisitionLot.objects.create(
            workspace_id=item.workspace_id,
            item=item,
            quantity_acquired=quantity,
            quantity_remaining=quantity,
            unit_cost=unit_cost,
            fees=money(fees),
            acquired_date=acquired_date,
            receipt_reference=receipt_reference.strip()[:500],
            serial_note=serial_note.strip()[:500],
        )
        sync_item_from_lots(item)
    return lot


# ---------------------------------------------------------------------------
# Allocation engine
# ---------------------------------------------------------------------------


def select_lots(
    lots: list[AcquisitionLot],
    *,
    method: str,
    quantity: int,
    specific: list[tuple[str, int]] | None = None,
) -> list[tuple[AcquisitionLot, int]]:
    """Return `(lot, quantity)` pairs per FIFO, LIFO or SPECIFIC_ID rules."""
    if method not in TaxDisposition.Method.values:
        raise TaxValidationError(f"Invalid method: {method}")
    available = sum(lot.quantity_remaining for lot in lots)
    if quantity <= 0:
        raise TaxValidationError("quantity must be greater than zero.")
    if quantity > available:
        raise TaxValidationError(f"Cannot dispose {quantity}; only {available} remaining in open lots.")

    if method == TaxDisposition.Method.SPECIFIC_ID:
        if not specific:
            raise TaxValidationError("SPECIFIC_ID requires explicit lot allocations.")
        by_id = {str(lot.id): lot for lot in lots}
        picked: list[tuple[AcquisitionLot, int]] = []
        seen: set[str] = set()
        for lot_id, qty in specific:
            key = str(lot_id)
            if key in seen:
                raise TaxValidationError("Each lot may appear only once in allocations.")
            seen.add(key)
            lot = by_id.get(key)
            if lot is None:
                raise TaxValidationError("Allocation references a lot that is unavailable for this item.")
            if qty <= 0:
                raise TaxValidationError("Allocation quantities must be greater than zero.")
            if qty > lot.quantity_remaining:
                raise TaxValidationError(
                    f"Allocation of {qty} exceeds the {lot.quantity_remaining} remaining in the lot."
                )
            picked.append((lot, qty))
        if sum(q for _, q in picked) != quantity:
            raise TaxValidationError("Specific-ID allocations must sum to the disposed quantity.")
        return picked

    ordered = sorted(lots, key=_lot_sort_key, reverse=method == TaxDisposition.Method.LIFO)
    picked = []
    need = quantity
    for lot in ordered:
        if need <= 0:
            break
        take = min(lot.quantity_remaining, need)
        picked.append((lot, take))
        need -= take
    return picked


def plan_disposition(
    *,
    item: CollectionItem,
    method: str,
    quantity: int,
    unit_price: Decimal,
    fees: Decimal,
    disposed_date: date,
    specific: list[tuple[str, int]] | None = None,
) -> DispositionPlan:
    """Compute (without persisting) the allocations, gain/loss and term for a sale."""
    if item.status in {CollectionItem.Status.SOLD, CollectionItem.Status.WISHLIST}:
        raise TaxValidationError("Only items you currently hold can be sold.")
    if unit_price < 0 or fees < 0:
        raise TaxValidationError("unit_price and fees must be >= 0.")
    ensure_lots_for_item(item)
    pairs = select_lots(open_lots(item), method=method, quantity=quantity, specific=specific)
    gross_total = money(unit_price * quantity)
    fees_total = money(fees)
    plan = DispositionPlan(
        item=item,
        method=method,
        quantity=quantity,
        gross_proceeds=gross_total,
        selling_fees=fees_total,
        disposed_date=disposed_date,
    )
    proceeds_left, fees_left = gross_total, fees_total
    for idx, (lot, qty) in enumerate(pairs):
        if lot.acquired_date and disposed_date < lot.acquired_date:
            raise TaxValidationError("Disposed date cannot be before a matched lot's acquired date.")
        last = idx == len(pairs) - 1
        proceeds = proceeds_left if last else money(gross_total * qty / quantity)
        alloc_fees = fees_left if last else money(fees_total * qty / quantity)
        proceeds_left -= proceeds
        fees_left -= alloc_fees
        basis = _basis_for_quantity(lot, qty)
        plan.allocations.append(
            PlannedAllocation(
                lot=lot,
                quantity=qty,
                proceeds=proceeds,
                selling_fees=alloc_fees,
                cost_basis=basis,
                gain_loss=money(proceeds - alloc_fees - basis),
                holding_days=holding_days(lot.acquired_date, disposed_date),
                term=classify_term(lot.acquired_date, disposed_date),
            )
        )
    return plan


@transaction.atomic
def record_disposition(plan: DispositionPlan, *, user=None, notes: str = "") -> TaxDisposition:
    """Persist a planned disposition, decrement lots and sync the parent item."""
    item = plan.item
    disposition = TaxDisposition.objects.create(
        workspace_id=item.workspace_id,
        item=item,
        created_by=user,
        description=item.title[:300],
        method=plan.method,
        quantity=plan.quantity,
        gross_proceeds=plan.gross_proceeds,
        selling_fees=plan.selling_fees,
        disposed_date=plan.disposed_date,
        notes=notes.strip()[:500],
    )
    for alloc in plan.allocations:
        lot = AcquisitionLot.objects.select_for_update().get(pk=alloc.lot.pk)
        if alloc.quantity > lot.quantity_remaining:
            raise TaxValidationError("Lot balance changed; please retry the sale.")
        LotAllocation.objects.create(
            disposition=disposition,
            lot=lot,
            quantity=alloc.quantity,
            acquired_date=lot.acquired_date,
            proceeds=alloc.proceeds,
            cost_basis=alloc.cost_basis,
            selling_fees=alloc.selling_fees,
            gain_loss=alloc.gain_loss,
            holding_days=alloc.holding_days,
            term=alloc.term,
            is_collectible_28=True,
            basis_unknown=lot.basis_unknown,
        )
        lot.quantity_remaining -= alloc.quantity
        lot.save(update_fields=["quantity_remaining"])
    sync_item_from_lots(item, last_disposed_date=plan.disposed_date)
    return disposition


def sync_item_from_lots(item: CollectionItem, *, last_disposed_date: date | None = None) -> None:
    """Keep `CollectionItem` quantity/status/cost in step with its lots."""
    lots = list(AcquisitionLot.objects.filter(item=item))
    remaining = sum(lot.quantity_remaining for lot in lots)
    item.quantity = remaining
    fields = ["quantity", "updated_at"]
    basis_known = any(not lot.basis_unknown for lot in lots)
    if remaining == 0:
        item.status = CollectionItem.Status.SOLD
        proceeds = TaxDisposition.objects.filter(item=item).aggregate(
            g=Sum("gross_proceeds"), f=Sum("selling_fees")
        )
        item.sold_price = money(Decimal(proceeds["g"] or 0) - Decimal(proceeds["f"] or 0))
        item.sold_date = last_disposed_date or item.sold_date
        if basis_known:
            item.purchase_price = money(sum((lot_total_basis(lot) for lot in lots), ZERO))
        fields += ["status", "sold_price", "sold_date", "purchase_price"]
    elif basis_known:
        item.purchase_price = money(sum((lot_remaining_basis(lot) for lot in lots if lot.quantity_remaining), ZERO))
        fields.append("purchase_price")
    item.save(update_fields=fields)


# ---------------------------------------------------------------------------
# 1099-B awareness
# ---------------------------------------------------------------------------


def form_1099b_flag(item: CollectionItem, quantity: int) -> bool:
    """Heuristic: does this sale resemble a dealer-reportable bulk bullion format?"""
    fine_oz = Decimal(item.fine_troy_oz or 0)
    if item.metal_type == CollectionItem.MetalType.GOLD:
        if item.category == CollectionItem.Category.BAR and fine_oz >= _KILO_OZT - Decimal("0.1"):
            return True
        if quantity >= 25 and _FORM_1099B_BULK_RE.search(item.title or "") and fine_oz >= Decimal("0.99"):
            return True
    if item.metal_type == CollectionItem.MetalType.SILVER:
        if item.category == CollectionItem.Category.BAR and fine_oz * quantity >= Decimal("999"):
            return True
    return False


# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------


def year_allocations(workspace: Workspace, year: int):
    return (
        LotAllocation.objects.filter(
            disposition__workspace=workspace, disposition__disposed_date__year=year
        )
        .select_related("disposition")
        .order_by("disposition__disposed_date", "disposition__created_at", "acquired_date", "id")
    )


def compute_tax_summary(
    workspace: Workspace,
    year: int,
    *,
    marginal_rate: Decimal = DEFAULT_MARGINAL_RATE,
    niit_enabled: bool = False,
) -> dict:
    buckets = {
        key: {"proceeds": ZERO, "cost_basis": ZERO, "gain_loss": ZERO, "count": 0}
        for key in (TERM_SHORT, TERM_LONG, TERM_UNKNOWN)
    }
    basis_unknown_rows = 0
    for alloc in year_allocations(workspace, year):
        bucket = buckets[alloc.term]
        bucket["proceeds"] += alloc.proceeds
        bucket["cost_basis"] += alloc.cost_basis
        bucket["gain_loss"] += alloc.gain_loss
        bucket["count"] += 1
        basis_unknown_rows += 1 if alloc.basis_unknown else 0
    # Unknown-term rows are estimated conservatively as short-term (ordinary income).
    est = estimate_year_tax(
        short_gain=buckets[TERM_SHORT]["gain_loss"] + buckets[TERM_UNKNOWN]["gain_loss"],
        long_gain=buckets[TERM_LONG]["gain_loss"],
        marginal_rate=marginal_rate,
        niit_enabled=niit_enabled,
    )
    total_gain = sum((b["gain_loss"] for b in buckets.values()), ZERO)
    return {
        "year": year,
        "marginal_rate": marginal_rate,
        "niit_enabled": niit_enabled,
        "short_term": buckets[TERM_SHORT],
        "long_term": buckets[TERM_LONG],
        "unknown_term": buckets[TERM_UNKNOWN],
        "total_gain_loss": money(total_gain),
        "estimated_tax": est,
        "basis_unknown_rows": basis_unknown_rows,
        "disclaimer": TAX_DISCLAIMER,
    }


# ---------------------------------------------------------------------------
# Jan 1 snapshots
# ---------------------------------------------------------------------------


def capture_annual_snapshot(workspace: Workspace, year: int) -> tuple[AnnualTaxSnapshot, bool]:
    """Archive holdings as of Jan 1 00:00 UTC for `year`. Idempotent per (workspace, year)."""
    existing = AnnualTaxSnapshot.objects.filter(workspace=workspace, year=year).first()
    if existing is not None:
        return existing, False
    items = CollectionItem.objects.filter(workspace=workspace).exclude(
        status__in=[CollectionItem.Status.SOLD, CollectionItem.Status.WISHLIST]
    )
    lines: list[dict] = []
    total_qty = 0
    total_basis = ZERO
    total_market = ZERO
    total_melt = ZERO
    for item in items.iterator(chunk_size=500):
        basis = item.purchase_price if item.purchase_price is not None else None
        lines.append(
            {
                "item_id": str(item.id),
                "title": item.title,
                "category": item.category,
                "metal_type": item.metal_type,
                "quantity": item.quantity,
                "cost_basis": str(basis) if basis is not None else None,
                "market_value": str(item.total_market_value),
                "melt_value": str(item.total_melt_value),
            }
        )
        total_qty += item.quantity
        total_basis += basis or ZERO
        total_market += item.total_market_value
        total_melt += item.total_melt_value
    snapshot = AnnualTaxSnapshot.objects.create(
        workspace=workspace,
        year=year,
        snapshot_at=datetime(year, 1, 1, tzinfo=UTC),
        item_count=len(lines),
        total_quantity=total_qty,
        total_cost_basis=money(total_basis),
        total_market_value=money(total_market),
        total_melt_value=money(total_melt),
        payload=lines,
    )
    return snapshot, True


def capture_all_annual_snapshots(year: int) -> dict[str, int]:
    created = skipped = 0
    for workspace in Workspace.objects.all().iterator(chunk_size=200):
        _, was_created = capture_annual_snapshot(workspace, year)
        created += 1 if was_created else 0
        skipped += 0 if was_created else 1
    return {"year": year, "created": created, "skipped": skipped}
