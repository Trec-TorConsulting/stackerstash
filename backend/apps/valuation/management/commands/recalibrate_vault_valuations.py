from __future__ import annotations

import json
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Workspace
from apps.catalog.fractional_metal import apply_fractional_specs_to_item
from apps.catalog.models import CollectionItem
from apps.catalog.weight_and_metal import (
    apply_stamped_weight_and_metal_to_item,
    normalize_item_physical_specs,
)
from apps.valuation.local_pricing import lookup_local_price
from apps.valuation.models import ValuationHistory
from apps.valuation.providers import (
    lookup_bullion_dealer_benchmark,
    lookup_fractional_metal_benchmark,
    lookup_goldback_exchange_benchmark,
)
from apps.valuation.services import get_latest_spot_map, reconcile_item_valuation


def _resolve_workspace(selector: str | None) -> Workspace | None:
    if not selector:
        return None
    raw = str(selector).strip()
    if raw.isdigit():
        ws = Workspace.objects.filter(id=int(raw)).first()
        if ws is not None:
            return ws
    ws = Workspace.objects.filter(slug=raw).first()
    if ws is None:
        raise CommandError(f"Workspace not found: {selector}")
    return ws


def _compute_melt_unit(item: CollectionItem, spots: dict[str, Decimal]) -> Decimal:
    if item.metal_type == CollectionItem.MetalType.NONE:
        return Decimal("0.00")
    spot = spots.get(item.metal_type)
    if spot is None:
        return Decimal("0.00")
    fine = item.fine_troy_oz or Decimal("0")
    if fine <= Decimal("0"):
        return Decimal("0.00")
    return (fine * spot).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _norm_specs(item: CollectionItem) -> bool:
    """Apply physical-spec normalization and stamped overrides, tracking any field change."""
    before = (
        item.metal_type,
        item.weight_value,
        item.weight_unit,
        item.purity,
        item.gross_weight_grams,
        item.category,
    )
    apply_fractional_specs_to_item(item)
    apply_stamped_weight_and_metal_to_item(item)
    normalize_item_physical_specs(item)
    after = (
        item.metal_type,
        item.weight_value,
        item.weight_unit,
        item.purity,
        item.gross_weight_grams,
        item.category,
    )
    return before != after


def _recalibrate_item(
    item: CollectionItem,
    spots: dict[str, Decimal],
    *,
    apply_changes: bool,
) -> tuple[str, dict[str, Any] | None]:
    prov = dict(item.specs_provenance) if isinstance(item.specs_provenance, dict) else {}
    old_market = item.market_value_unit
    old_low = item.market_value_low
    old_high = item.market_value_high
    old_source = item.valuation_source
    old_melt = item.melt_value_unit

    spec_changed = _norm_specs(item)
    new_melt = _compute_melt_unit(item, spots)
    if new_melt != old_melt:
        item.melt_value_unit = new_melt
        spec_changed = True

    if prov.get("market_value_unit") == "USER":
        if apply_changes and spec_changed:
            item.save(
                update_fields=[
                    "metal_type",
                    "weight_value",
                    "weight_unit",
                    "purity",
                    "gross_weight_grams",
                    "category",
                    "melt_value_unit",
                    "specs_provenance",
                    "updated_at",
                ]
            )
        return (
            "SKIPPED_USER_LOCKED",
            {
                "id": item.id,
                "title": item.title,
                "old_market": str(old_market),
                "new_market": str(old_market),
                "old_source": old_source,
                "new_source": old_source,
                "spec_changed": spec_changed,
            },
        )

    is_card = bool(item.category == CollectionItem.Category.CARD or item.is_card_item)
    local_price_res = lookup_local_price(item, spots)
    bullion_bench = (
        None
        if is_card
        else lookup_bullion_dealer_benchmark(
            item.title,
            item.metal_type,
            item.melt_value_unit,
        )
    )
    goldback_bench = (
        None
        if is_card
        else lookup_goldback_exchange_benchmark(
            item.title,
            item.series,
            item.denomination,
            item.melt_value_unit,
        )
    )
    fractional_bench = (
        None
        if is_card
        else lookup_fractional_metal_benchmark(
            item.title,
            item.series,
            item.denomination,
            item.notes,
            item.metal_type,
            item.fine_troy_oz or Decimal("0"),
            item.melt_value_unit,
            attributes=dict(item.attributes or {}),
        )
    )
    existing_ai_val = (
        old_market
        if old_source == CollectionItem.ValuationSource.AI_ESTIMATE and old_market > Decimal("0")
        else None
    )

    reconciled = reconcile_item_valuation(
        item,
        local_price_res=local_price_res,
        bullion_bench=bullion_bench,
        goldback_bench=goldback_bench,
        fractional_bench=fractional_bench,
        ai_val=existing_ai_val,
        is_card=is_card,
    )

    new_market = reconciled["market_value_unit"]
    new_low = reconciled["market_value_low"]
    new_high = reconciled["market_value_high"]
    new_source = reconciled["valuation_source"]
    new_conf = reconciled["valuation_confidence"]
    new_est = bool(reconciled["is_estimate"])

    if new_market is not None and new_source is not None:
        if new_melt > Decimal("0") and new_market < new_melt:
            new_market = new_melt
        if new_low is None:
            new_low = new_market
        if new_high is None:
            new_high = new_market
        if new_melt > Decimal("0") and new_low < new_melt:
            new_low = new_melt
        new_low = min(new_low, new_market)
        new_high = max(new_high, new_market)

    market_changed = (
        new_market is not None
        and new_source is not None
        and (
            new_market != old_market
            or new_low != old_low
            or new_high != old_high
            or new_source != old_source
        )
    )
    if not spec_changed and not market_changed:
        return "UNCHANGED", None

    if market_changed and new_market is not None and new_source is not None:
        item.market_value_unit = new_market
        item.market_value_low = new_low
        item.market_value_high = new_high
        item.valuation_source = new_source
        item.valuation_confidence = new_conf
        item.is_estimate = new_est
        item.valued_at = timezone.now()

    if apply_changes:
        item.save()
        if market_changed and new_source is not None:
            ValuationHistory.objects.create(
                item=item,
                melt_value_unit=item.melt_value_unit,
                market_value_unit=item.market_value_unit,
                source=new_source,
                is_estimate=item.is_estimate,
                raw_payload={
                    "recalibrated": True,
                    "old_market": str(old_market),
                    "old_source": old_source,
                    "spec_changed": spec_changed,
                    "local_price": json.loads(json.dumps(local_price_res, default=str)) if local_price_res else None,
                },
            )

    return (
        "UPDATED",
        {
            "id": item.id,
            "title": item.title,
            "old_market": str(old_market),
            "new_market": str(item.market_value_unit),
            "old_source": old_source,
            "new_source": item.valuation_source,
            "old_melt": str(old_melt),
            "new_melt": str(item.melt_value_unit),
            "spec_changed": spec_changed,
        },
    )


class Command(BaseCommand):
    help = "Recalibrate vault item physical specs and deterministic valuations without touching USER overrides."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--workspace",
            default=None,
            help="Optional workspace slug or numeric ID to scope recalibration.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Preview spec and valuation adjustments without modifying the database (default).",
        )
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Persist normalized specs, recalculated melt, and recalibrated valuations to the database.",
        )

    def handle(self, *args, **options) -> None:
        workspace = _resolve_workspace(options.get("workspace"))
        dry_run = bool(options.get("dry_run")) or not bool(options.get("apply"))
        apply_changes = bool(options.get("apply")) and not bool(options.get("dry_run"))

        qs = CollectionItem.objects.exclude(status=CollectionItem.Status.SOLD).order_by("id")
        if workspace is not None:
            qs = qs.filter(workspace=workspace)

        spots = get_latest_spot_map()
        scanned = 0
        updated = 0
        skipped_user_locked = 0
        unchanged = 0
        changes: list[dict[str, Any]] = []

        if apply_changes:
            with transaction.atomic():
                for item in qs.iterator(chunk_size=100):
                    scanned += 1
                    status_flag, detail = _recalibrate_item(item, spots, apply_changes=True)
                    if status_flag == "UPDATED":
                        updated += 1
                        if detail:
                            changes.append(detail)
                    elif status_flag == "SKIPPED_USER_LOCKED":
                        skipped_user_locked += 1
                        if detail and detail.get("spec_changed"):
                            changes.append(detail)
                    else:
                        unchanged += 1
        else:
            for item in qs.iterator(chunk_size=100):
                scanned += 1
                status_flag, detail = _recalibrate_item(item, spots, apply_changes=False)
                if status_flag == "UPDATED":
                    updated += 1
                    if detail:
                        changes.append(detail)
                elif status_flag == "SKIPPED_USER_LOCKED":
                    skipped_user_locked += 1
                    if detail and detail.get("spec_changed"):
                        changes.append(detail)
                else:
                    unchanged += 1

        summary = {
            "workspace": workspace.slug if workspace is not None else "ALL",
            "mode": "dry-run" if dry_run else "apply",
            "scanned": scanned,
            "updated": updated,
            "skipped_user_locked": skipped_user_locked,
            "unchanged": unchanged,
            "changes": changes[:50],
        }
        self.stdout.write(json.dumps(summary, indent=2, default=str))
