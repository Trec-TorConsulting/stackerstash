"""Read-only vault reports. Nothing here is a sell instruction."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from apps.catalog.models import CollectionItem
from apps.valuation.valuation_math import liquidation_value_unit, quantize_money

COMPARISON_LABEL = "This is a comparison, not a sell instruction."


def build_vault_reports(workspace) -> dict[str, Any]:
    spreads = workspace.buyback_spreads or {}
    items = list(
        CollectionItem.objects.filter(workspace=workspace)
        .exclude(status=CollectionItem.Status.SOLD)
        .exclude(ownership_type=CollectionItem.OwnershipType.CONSIGNED_IN)
        .select_related("container")
    )

    cost_by_metal: dict[str, Decimal] = {}
    oz_by_metal: dict[str, Decimal] = {}
    for item in items:
        if not item.melt_weight_complete():
            continue
        lot_oz = item.fine_troy_oz * item.quantity
        if item.purchase_price is not None and lot_oz > 0:
            cost_by_metal[item.metal_type] = cost_by_metal.get(item.metal_type, Decimal("0")) + item.purchase_price
            oz_by_metal[item.metal_type] = oz_by_metal.get(item.metal_type, Decimal("0")) + lot_oz
    avg_cost = {
        metal: (cost_by_metal[metal] / oz_by_metal[metal])
        for metal in oz_by_metal
        if oz_by_metal[metal] > 0
    }

    sell: list[dict[str, Any]] = []
    missing_weight: list[dict[str, Any]] = []
    cost_basis_gaps: list[dict[str, Any]] = []
    premium_gaps: list[dict[str, Any]] = []
    allocation: dict[str, dict[str, Decimal]] = {}
    containers: dict[str, dict[str, Any]] = {}

    for item in items:
        container_name = item.container.name if item.container else "Unassigned"
        bucket = containers.setdefault(
            container_name,
            {"container": container_name, "count": 0, "market_value": Decimal("0.00")},
        )
        bucket["count"] += item.quantity
        bucket["market_value"] += item.total_market_value

        if item.requires_fine_weight() and not item.melt_weight_complete():
            missing_weight.append({"id": str(item.id), "title": item.title, "metal_type": item.metal_type})
            continue

        if item.purchase_price is None:
            cost_basis_gaps.append({"id": str(item.id), "title": item.title})

        if item.metal_type != CollectionItem.MetalType.NONE and item.melt_weight_complete():
            metal = allocation.setdefault(
                item.metal_type,
                {"metal_type": item.metal_type, "fine_troy_oz": Decimal("0"), "melt_value": Decimal("0.00")},
            )
            metal["fine_troy_oz"] += item.fine_troy_oz * item.quantity
            metal["melt_value"] += item.vault_melt_value
            gap = (item.total_market_value - item.vault_melt_value).quantize(Decimal("0.01"))
            premium_gaps.append(
                {
                    "id": str(item.id),
                    "title": item.title,
                    "gap": str(gap),
                    "kind": "under_melt" if gap < 0 else "premium",
                }
            )

        if item.melt_weight_complete() and item.purchase_price is not None and item.fine_troy_oz > 0:
            liq = quantize_money(liquidation_value_unit(item, spreads) * item.quantity)
            retail = item.total_market_value
            cost = item.purchase_price
            lot_oz = item.fine_troy_oz * item.quantity
            avg = avg_cost.get(item.metal_type)
            liq_vs_cost = (liq - cost).quantize(Decimal("0.01"))
            retail_vs_cost = (retail - cost).quantize(Decimal("0.01"))
            liq_vs_avg = None
            retail_vs_avg = None
            rank = liq_vs_cost + retail_vs_cost
            if avg is not None and lot_oz > 0:
                liq_vs_avg = (liq - (avg * lot_oz)).quantize(Decimal("0.01"))
                retail_vs_avg = (retail - (avg * lot_oz)).quantize(Decimal("0.01"))
                rank += liq_vs_avg + retail_vs_avg
            sell.append(
                {
                    "id": str(item.id),
                    "title": item.title,
                    "metal_type": item.metal_type,
                    "liquidation_vs_cost": str(liq_vs_cost),
                    "retail_vs_cost": str(retail_vs_cost),
                    "liquidation_vs_avg_cost": str(liq_vs_avg) if liq_vs_avg is not None else None,
                    "retail_vs_avg_cost": str(retail_vs_avg) if retail_vs_avg is not None else None,
                    "rank_score": str(rank),
                }
            )

    sell.sort(key=lambda row: Decimal(row["rank_score"]), reverse=True)
    for row in allocation.values():
        row["fine_troy_oz"] = str(row["fine_troy_oz"].quantize(Decimal("0.0001")))
        row["melt_value"] = str(row["melt_value"].quantize(Decimal("0.01")))
    for row in containers.values():
        row["market_value"] = str(row["market_value"].quantize(Decimal("0.01")))

    payload: dict[str, Any] = {
        "comparison_label": COMPARISON_LABEL,
        "sell_comparison": sell,
        "metal_allocation": list(allocation.values()),
        "missing_weight": missing_weight,
        "premium_gaps": premium_gaps,
        "cost_basis_gaps": cost_basis_gaps,
        "containers": sorted(containers.values(), key=lambda row: row["container"]),
        "tax_export_path": "/tax",
        "insurance_packet_path": "/insurance",
    }
    if getattr(workspace, "collection_completeness_report_enabled", True):
        from apps.catalog.collection_byok import workspace_has_vision_byok
        from apps.catalog.collection_completeness import build_collection_completeness

        payload["collection_completeness"] = build_collection_completeness(
            workspace,
            allow_byok_learning=workspace_has_vision_byok(workspace),
        )
    from apps.catalog.models import ItemPhoto, VaultReviewRun

    latest_run = VaultReviewRun.objects.filter(workspace=workspace).first()
    flag_details = {
        "missing_obverse_photo": "Missing front/obverse photo",
        "missing_reverse_photo": "Missing back/reverse photo",
        "glare_or_blur": "Glare, blur, or exposure warning on photo",
        "missing_purchase_price": "Missing purchase price / cost basis",
    }
    actionable_flags: list[dict[str, Any]] = []
    if latest_run and latest_run.flags:
        for f in latest_run.flags[:50]:
            if isinstance(f, dict) and f.get("item_id"):
                ftype = str(f.get("flag") or "")
                actionable_flags.append(
                    {
                        "item_id": str(f["item_id"]),
                        "title": str(f.get("title") or ""),
                        "flag_type": ftype,
                        "detail": flag_details.get(ftype, ftype),
                    }
                )
    else:
        for item in items[:100]:
            labels = {
                str(lbl).upper()
                for lbl in ItemPhoto.objects.filter(item=item).values_list("label", flat=True)
            }
            if item.category in {
                CollectionItem.Category.COIN,
                CollectionItem.Category.SLAB,
                CollectionItem.Category.PAPER,
                CollectionItem.Category.CARD,
            }:
                if "OBVERSE" not in labels and "SLAB_FRONT" not in labels:
                    actionable_flags.append(
                        {
                            "item_id": str(item.id),
                            "title": item.title,
                            "flag_type": "missing_obverse_photo",
                            "detail": flag_details["missing_obverse_photo"],
                        }
                    )
                if "REVERSE" not in labels and "SLAB_BACK" not in labels:
                    actionable_flags.append(
                        {
                            "item_id": str(item.id),
                            "title": item.title,
                            "flag_type": "missing_reverse_photo",
                            "detail": flag_details["missing_reverse_photo"],
                        }
                    )
            if item.purchase_price is None:
                actionable_flags.append(
                    {
                        "item_id": str(item.id),
                        "title": item.title,
                        "flag_type": "missing_purchase_price",
                        "detail": flag_details["missing_purchase_price"],
                    }
                )
            if len(actionable_flags) >= 50:
                break

    payload["vault_review"] = {
        "last_reviewed_at": workspace.last_reviewed_at.isoformat() if getattr(workspace, "last_reviewed_at", None) else None,
        "last_kb_synced_at": workspace.last_kb_synced_at.isoformat() if getattr(workspace, "last_kb_synced_at", None) else None,
        "latest_run": (
            {
                "trigger": latest_run.trigger,
                "completed_at": latest_run.completed_at.isoformat() if latest_run.completed_at else None,
                "items_scanned": latest_run.items_scanned,
                "items_updated": latest_run.items_updated,
                "items_skipped_locked": latest_run.items_skipped_locked,
                "photos_scanned": latest_run.photos_scanned,
                "photos_cleaned": latest_run.photos_cleaned,
                "photos_flagged": latest_run.photos_flagged,
            }
            if latest_run
            else None
        ),
        "actionable_flags": actionable_flags[:50],
    }

    return payload
