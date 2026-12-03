"""Portfolio history snapshots, DCA analytics, target-allocation drift, and GSR swap math.

Pure helpers (`downsample_points`, `compute_allocation_drift`, `simulate_gsr_swap`,
`validate_allocation_targets`) take plain values so they are trivially unit-testable; the DB-backed
helpers roll up a workspace ("vault") into an idempotent per-day `VaultValuationSnapshot`.
"""

from __future__ import annotations

import logging
from datetime import UTC, date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import Workspace
from apps.catalog.models import CollectionItem

from .models import VaultAllocationTarget, VaultValuationSnapshot
from .services import get_latest_spot_map
from .valuation_math import is_bullion_item, quantize_money

logger = logging.getLogger(__name__)

HISTORY_RANGES: tuple[str, ...] = ("1M", "3M", "1Y", "ALL")
# Ranges visible on the Free tier; 1Y/ALL require PLUS+ (when billing tiers are enforced).
FREE_HISTORY_RANGES: frozenset[str] = frozenset({"1M", "3M"})
RANGE_DAYS: dict[str, int | None] = {"1M": 30, "3M": 90, "1Y": 365, "ALL": None}

METAL_BUCKETS: tuple[str, ...] = ("GOLD", "SILVER", "PLATINUM", "PALLADIUM", "COPPER")
ALLOCATION_BUCKETS: tuple[str, ...] = (*METAL_BUCKETS, "NUMISMATIC")

# Snapshots refreshed from the Dashboard (first visit seed) are re-computed after this age.
SNAPSHOT_REFRESH_AFTER = timedelta(hours=1)
# Drift magnitudes (percentage points) at or below this are reported as HOLD.
DRIFT_HOLD_THRESHOLD_PCT = Decimal("0.5")

_ZERO = Decimal("0")
_HUNDRED = Decimal("100")
_OZ_Q = Decimal("0.0001")
_PCT_Q = Decimal("0.01")


def utc_today() -> date:
    return timezone.now().astimezone(UTC).date()


def _active_items(workspace: Workspace) -> list[CollectionItem]:
    return list(
        CollectionItem.objects.filter(workspace=workspace)
        .exclude(status=CollectionItem.Status.SOLD)
        .exclude(ownership_type=CollectionItem.OwnershipType.CONSIGNED_IN)
    )


# --------------------------------------------------------------------------- snapshots


def compute_snapshot_values(
    workspace: Workspace, spots: dict[str, Decimal] | None = None
) -> dict[str, Any]:
    """Roll up active (non-SOLD) items into the USD snapshot columns (retail valuation)."""
    spot_map = spots if spots is not None else get_latest_spot_map()
    items = _active_items(workspace)

    total_market = _ZERO
    total_melt = _ZERO
    total_cost = _ZERO
    premium = _ZERO
    metal_oz: dict[str, Decimal] = {}
    metal_cost: dict[str, Decimal] = {}

    for item in items:
        total_market += item.total_market_value
        total_melt += item.total_melt_value
        premium += item.collector_premium_total
        if item.purchase_price is not None:
            total_cost += item.purchase_price
        if item.metal_type == CollectionItem.MetalType.NONE:
            continue
        metal_oz[item.metal_type] = metal_oz.get(item.metal_type, _ZERO) + item.fine_troy_oz * item.quantity
        if item.purchase_price is not None:
            metal_cost[item.metal_type] = metal_cost.get(item.metal_type, _ZERO) + item.purchase_price

    gsr: Decimal | None = None
    gold, silver = spot_map.get("GOLD"), spot_map.get("SILVER")
    if gold and silver and silver > 0:
        gsr = (gold / silver).quantize(_PCT_Q, rounding=ROUND_HALF_UP)

    return {
        "total_market_value": quantize_money(total_market),
        "total_melt_value": quantize_money(total_melt),
        "total_cost_basis": quantize_money(total_cost),
        "numismatic_premium_value": quantize_money(premium),
        "gsr": gsr,
        "metal_oz_json": {k: str(v.quantize(_OZ_Q)) for k, v in sorted(metal_oz.items())},
        "metal_cost_json": {k: str(quantize_money(v)) for k, v in sorted(metal_cost.items())},
    }


def upsert_vault_snapshot(
    workspace: Workspace,
    snapshot_date: date | None = None,
    spots: dict[str, Decimal] | None = None,
) -> VaultValuationSnapshot:
    """Idempotently write the single snapshot row for `(workspace, snapshot_date)`."""
    day = snapshot_date or utc_today()
    values = compute_snapshot_values(workspace, spots)
    snap, _ = VaultValuationSnapshot.objects.update_or_create(
        workspace=workspace, snapshot_date=day, defaults=values
    )
    return snap


def snapshot_all_vaults(snapshot_date: date | None = None) -> dict[str, int]:
    """Snapshot every vault that has items or prior history; one vault failing never aborts the run."""
    day = snapshot_date or utc_today()
    spots = get_latest_spot_map()
    workspaces = Workspace.objects.filter(
        Q(items__isnull=False) | Q(valuation_snapshots__isnull=False)
    ).distinct()
    written = 0
    failed = 0
    for ws in workspaces.iterator():
        try:
            upsert_vault_snapshot(ws, day, spots)
            written += 1
        except Exception:
            logger.exception("Vault valuation snapshot failed for workspace %s", ws.id)
            failed += 1
    return {"snapshots": written, "failed": failed, "date": day.isoformat()}


def ensure_current_snapshot(workspace: Workspace) -> VaultValuationSnapshot:
    """Seed today's snapshot on first visit and refresh it when stale."""
    day = utc_today()
    existing = VaultValuationSnapshot.objects.filter(workspace=workspace, snapshot_date=day).first()
    if existing and timezone.now() - existing.updated_at < SNAPSHOT_REFRESH_AFTER:
        return existing
    return upsert_vault_snapshot(workspace, day)


# --------------------------------------------------------------------------- history


def cutoff_for_range(range_key: str, today: date | None = None) -> date | None:
    days = RANGE_DAYS[range_key]
    if days is None:
        return None
    return (today or utc_today()) - timedelta(days=days)


def downsample_points(points: list[dict[str, Any]], range_key: str) -> list[dict[str, Any]]:
    """Reduce a date-ordered series for mobile-friendly payloads, keeping the last point per bucket.

    `1M`/`3M` stay daily; `1Y` uses 3-day buckets (weekly when that still exceeds 120 points);
    `ALL` uses weekly buckets (monthly when that still exceeds 150 points).
    """
    if range_key in ("1M", "3M") or len(points) <= 2:
        return list(points)

    def bucketed(size: int) -> list[dict[str, Any]]:
        out: dict[int, dict[str, Any]] = {}
        for p in points:
            out[p["date"].toordinal() // size] = p
        return list(out.values())

    if range_key == "1Y":
        result = bucketed(3)
        return bucketed(7) if len(result) > 120 else result
    result = bucketed(7)
    return bucketed(30) if len(result) > 150 else result


def build_cost_basis_baseline(
    workspace: Workspace, before: date | None
) -> list[dict[str, Any]]:
    """Synthetic cumulative cost-basis points from item `purchase_date` prior to snapshot tracking."""
    items = (
        CollectionItem.objects.filter(
            workspace=workspace, purchase_date__isnull=False, purchase_price__isnull=False
        )
        .exclude(status=CollectionItem.Status.SOLD)
        .order_by("purchase_date")
    )
    by_day: dict[date, Decimal] = {}
    for item in items:
        if before is not None and item.purchase_date >= before:
            continue
        by_day[item.purchase_date] = by_day.get(item.purchase_date, _ZERO) + item.purchase_price
    points: list[dict[str, Any]] = []
    running = _ZERO
    for day in sorted(by_day):
        running += by_day[day]
        points.append(
            {
                "date": day,
                "total_market_value": None,
                "total_melt_value": None,
                "total_cost_basis": quantize_money(running),
                "numismatic_premium_value": None,
                "gsr": None,
                "is_baseline": True,
            }
        )
    return points


def snapshot_to_point(snap: VaultValuationSnapshot) -> dict[str, Any]:
    return {
        "date": snap.snapshot_date,
        "total_market_value": snap.total_market_value,
        "total_melt_value": snap.total_melt_value,
        "total_cost_basis": snap.total_cost_basis,
        "numismatic_premium_value": snap.numismatic_premium_value,
        "gsr": snap.gsr,
        "is_baseline": False,
    }


def weighted_avg_cost_by_metal(workspace: Workspace) -> list[dict[str, Any]]:
    """Weighted average cost per troy ounce by metal: `sum(cost) / sum(fine ozt)`.

    Items with no (or zero) cost basis are excluded from the divisor; `coverage_pct` reports the share of
    held ounces that carry a cost basis so the UI can flag partial coverage.
    """
    stats: dict[str, dict[str, Any]] = {}
    for item in _active_items(workspace):
        if item.metal_type == CollectionItem.MetalType.NONE:
            continue
        lot_oz = item.fine_troy_oz * item.quantity
        st = stats.setdefault(
            item.metal_type,
            {"total_oz": _ZERO, "costed_oz": _ZERO, "cost": _ZERO, "uncosted_items": 0},
        )
        st["total_oz"] += lot_oz
        if item.purchase_price is not None and item.purchase_price > 0 and lot_oz > 0:
            st["costed_oz"] += lot_oz
            st["cost"] += item.purchase_price
        else:
            st["uncosted_items"] += 1

    rows = []
    for metal in METAL_BUCKETS:
        st = stats.get(metal)
        if st is None:
            continue
        coverage = (st["costed_oz"] / st["total_oz"] * _HUNDRED) if st["total_oz"] > 0 else _ZERO
        rows.append(
            {
                "metal_type": metal,
                "fine_troy_oz": st["total_oz"].quantize(_OZ_Q),
                "costed_fine_troy_oz": st["costed_oz"].quantize(_OZ_Q),
                "cost_basis": quantize_money(st["cost"]),
                "avg_cost_per_troy_oz": (
                    quantize_money(st["cost"] / st["costed_oz"]) if st["costed_oz"] > 0 else None
                ),
                "coverage_pct": coverage.quantize(_PCT_Q, rounding=ROUND_HALF_UP),
                "partial_coverage": st["costed_oz"] < st["total_oz"],
                "uncosted_items": st["uncosted_items"],
            }
        )
    return rows


def build_history(workspace: Workspace, range_key: str) -> dict[str, Any]:
    """Assemble the `/valuation/history` payload (seeding today's snapshot when needed)."""
    ensure_current_snapshot(workspace)
    cutoff = cutoff_for_range(range_key)
    all_snaps = VaultValuationSnapshot.objects.filter(workspace=workspace).order_by("snapshot_date")
    first_snapshot = all_snaps.first()
    snaps = all_snaps.filter(snapshot_date__gte=cutoff) if cutoff else all_snaps

    points = [
        p
        for p in build_cost_basis_baseline(
            workspace, first_snapshot.snapshot_date if first_snapshot else None
        )
        if cutoff is None or p["date"] >= cutoff
    ]
    points.extend(snapshot_to_point(s) for s in snaps)
    raw_count = len(points)
    points = downsample_points(points, range_key)

    return {
        "range": range_key,
        "points": points,
        "point_count": len(points),
        "raw_point_count": raw_count,
        "tracking_started": first_snapshot.snapshot_date if first_snapshot else None,
        "has_baseline": any(p["is_baseline"] for p in points),
        "weighted_avg_cost": weighted_avg_cost_by_metal(workspace),
    }


# --------------------------------------------------------------------------- allocation


def validate_allocation_targets(raw: dict[str, Any]) -> dict[str, Decimal]:
    """Validate target percentages: known buckets, each 0-100, summing to exactly 100."""
    if not isinstance(raw, dict) or not raw:
        raise ValueError("targets must be an object of bucket -> percent.")
    cleaned: dict[str, Decimal] = {}
    for key, value in raw.items():
        bucket = str(key).strip().upper()
        if bucket not in ALLOCATION_BUCKETS:
            raise ValueError(f"Unknown allocation bucket: {key}")
        try:
            pct = Decimal(str(value)).quantize(_PCT_Q, rounding=ROUND_HALF_UP)
        except Exception as exc:
            raise ValueError(f"Invalid percent for {bucket}.") from exc
        if pct < 0 or pct > 100:
            raise ValueError(f"{bucket} must be between 0 and 100.")
        cleaned[bucket] = pct
    if sum(cleaned.values(), _ZERO) != _HUNDRED:
        raise ValueError("Target percentages must sum to 100.")
    return cleaned


def get_allocation_targets(workspace: Workspace) -> dict[str, Decimal]:
    row = VaultAllocationTarget.objects.filter(workspace=workspace).first()
    if row is None:
        return {}
    return {k: Decimal(str(v)) for k, v in (row.targets or {}).items()}


def save_allocation_targets(workspace: Workspace, targets: dict[str, Decimal]) -> dict[str, Decimal]:
    VaultAllocationTarget.objects.update_or_create(
        workspace=workspace, defaults={"targets": {k: str(v) for k, v in targets.items()}}
    )
    return targets


def current_allocation(
    workspace: Workspace,
) -> tuple[dict[str, Decimal], dict[str, Decimal]]:
    """Return `(value_usd_by_bucket, fine_oz_by_bucket)`; non-bullion items fall in `NUMISMATIC`."""
    values = {b: _ZERO for b in ALLOCATION_BUCKETS}
    oz = {b: _ZERO for b in METAL_BUCKETS}
    for item in _active_items(workspace):
        bucket = (
            item.metal_type
            if item.metal_type in METAL_BUCKETS and is_bullion_item(item)
            else "NUMISMATIC"
        )
        values[bucket] += item.total_market_value
        if bucket in oz:
            oz[bucket] += item.fine_troy_oz * item.quantity
    return values, oz


def compute_allocation_drift(
    values: dict[str, Decimal],
    oz: dict[str, Decimal],
    targets: dict[str, Decimal],
    spots: dict[str, Decimal],
) -> dict[str, Any]:
    """Per-bucket current vs. target share with dollar and ounce drift (positive = overweight)."""
    total = sum(values.values(), _ZERO)
    rows = []
    for bucket in ALLOCATION_BUCKETS:
        value = values.get(bucket, _ZERO)
        current_pct = (value / total * _HUNDRED) if total > 0 else _ZERO
        target_pct = targets.get(bucket, _ZERO)
        target_value = total * target_pct / _HUNDRED
        drift_value = value - target_value
        drift_pct = current_pct - target_pct
        spot = spots.get(bucket)
        drift_oz = (drift_value / spot) if (spot and spot > 0) else None
        if not targets or abs(drift_pct) <= DRIFT_HOLD_THRESHOLD_PCT:
            action = "HOLD"
        else:
            action = "REDUCE" if drift_pct > 0 else "ADD"
        rows.append(
            {
                "bucket": bucket,
                "current_value": quantize_money(value),
                "current_pct": current_pct.quantize(_PCT_Q, rounding=ROUND_HALF_UP),
                "current_fine_troy_oz": (
                    oz[bucket].quantize(_OZ_Q) if bucket in oz else None
                ),
                "target_pct": target_pct,
                "target_value": quantize_money(target_value),
                "drift_pct": drift_pct.quantize(_PCT_Q, rounding=ROUND_HALF_UP),
                "drift_value": quantize_money(drift_value),
                "drift_fine_troy_oz": (
                    drift_oz.quantize(_OZ_Q, rounding=ROUND_HALF_UP) if drift_oz is not None else None
                ),
                "action": action,
            }
        )
    return {"total_value": quantize_money(total), "rows": rows, "has_targets": bool(targets)}


def build_allocation_payload(workspace: Workspace) -> dict[str, Any]:
    targets = get_allocation_targets(workspace)
    values, oz = current_allocation(workspace)
    spots = get_latest_spot_map()
    payload = compute_allocation_drift(values, oz, targets, spots)
    payload["targets"] = {b: targets.get(b, _ZERO) for b in ALLOCATION_BUCKETS}
    payload["buckets"] = list(ALLOCATION_BUCKETS)
    return payload


# --------------------------------------------------------------------------- GSR swap


def simulate_gsr_swap(
    *,
    from_metal: str,
    to_metal: str,
    oz_to_swap: Decimal,
    from_spot: Decimal,
    to_spot: Decimal,
    dealer_buy_spread_pct: Decimal,
    dealer_sell_spread_pct: Decimal,
) -> dict[str, Any]:
    """Simulate selling `oz_to_swap` of one metal to a dealer and buying another.

    The dealer buys `from_metal` at `spot * (1 - buy%)` and sells `to_metal` at `spot * (1 + sell%)`.
    Swapping back later (same spreads) breaks even when the price ratio `to/from` has risen by
    `((1 + sell%) / (1 - buy%))^2`. For a SILVER -> GOLD swap that ratio is the GSR; for GOLD -> SILVER
    the breakeven GSR is the current GSR divided by that factor (GSR must fall).
    """
    buy = dealer_buy_spread_pct / _HUNDRED
    sell = dealer_sell_spread_pct / _HUNDRED
    proceeds = oz_to_swap * from_spot * (Decimal("1") - buy)
    to_ask = to_spot * (Decimal("1") + sell)
    net_to_oz = proceeds / to_ask
    ideal_to_oz = oz_to_swap * from_spot / to_spot
    ratio = to_spot / from_spot
    round_trip_factor = ((Decimal("1") + sell) / (Decimal("1") - buy)) ** 2
    breakeven_ratio = ratio * round_trip_factor

    breakeven_gsr: Decimal | None = None
    gsr_direction: str | None = None
    pair = {from_metal, to_metal}
    if pair == {"GOLD", "SILVER"}:
        if from_metal == "SILVER":
            breakeven_gsr = breakeven_ratio
            gsr_direction = "AT_OR_ABOVE"
        else:
            breakeven_gsr = (Decimal("1") / ratio) / round_trip_factor
            gsr_direction = "AT_OR_BELOW"

    current_gsr: Decimal | None = None
    if pair == {"GOLD", "SILVER"}:
        current_gsr = (to_spot / from_spot) if from_metal == "SILVER" else (from_spot / to_spot)

    return {
        "from_metal": from_metal,
        "to_metal": to_metal,
        "oz_to_swap": oz_to_swap.quantize(_OZ_Q),
        "from_spot": from_spot,
        "to_spot": to_spot,
        "dealer_buy_spread_pct": dealer_buy_spread_pct,
        "dealer_sell_spread_pct": dealer_sell_spread_pct,
        "current_gsr": current_gsr.quantize(_PCT_Q, rounding=ROUND_HALF_UP) if current_gsr else None,
        "proceeds_usd": quantize_money(proceeds),
        "ideal_to_oz": ideal_to_oz.quantize(_OZ_Q, rounding=ROUND_HALF_UP),
        "net_to_oz": net_to_oz.quantize(_OZ_Q, rounding=ROUND_HALF_UP),
        "spread_loss_to_oz": (ideal_to_oz - net_to_oz).quantize(_OZ_Q, rounding=ROUND_HALF_UP),
        "spread_loss_usd": quantize_money((ideal_to_oz - net_to_oz) * to_spot),
        "breakeven_price_ratio": breakeven_ratio.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP),
        "breakeven_gsr": (
            breakeven_gsr.quantize(_PCT_Q, rounding=ROUND_HALF_UP) if breakeven_gsr is not None else None
        ),
        "breakeven_gsr_direction": gsr_direction,
    }