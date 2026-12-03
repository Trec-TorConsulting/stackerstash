"""Idempotent seeding of `AcquisitionLot` rows from legacy `CollectionItem` purchase fields."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

LOT_UNIT_COST_QUANT = Decimal("0.000001")
_WISHLIST = "WISHLIST"
_SOLD = "SOLD"


def lot_defaults_for_item(item) -> dict:
    """Return `AcquisitionLot` field values describing the item's current holding."""
    quantity = int(item.quantity or 0)
    sold = item.status == _SOLD
    total_cost = item.purchase_price
    unit_cost = Decimal("0")
    if total_cost is not None and quantity > 0:
        unit_cost = (Decimal(total_cost) / quantity).quantize(LOT_UNIT_COST_QUANT, rounding=ROUND_HALF_UP)
    return {
        "workspace_id": item.workspace_id,
        "quantity_acquired": quantity,
        "quantity_remaining": 0 if sold else quantity,
        "unit_cost": unit_cost,
        "fees": Decimal("0"),
        "acquired_date": item.purchase_date,
        "basis_unknown": total_cost is None,
    }


def backfill_acquisition_lots(collection_item_model, acquisition_lot_model) -> int:
    """Create one lot per item that has none. Safe to run repeatedly. Returns lots created."""
    created = 0
    items = (
        collection_item_model.objects.exclude(status=_WISHLIST)
        .filter(quantity__gt=0)
        .exclude(acquisition_lots__isnull=False)
    )
    for item in items.iterator(chunk_size=500):
        acquisition_lot_model.objects.create(item_id=item.pk, **lot_defaults_for_item(item))
        created += 1
    return created
