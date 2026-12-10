from __future__ import annotations

from decimal import Decimal

from django.db import transaction
from ninja.errors import HttpError

from apps.accounts.models import Workspace, assert_can_add_active_items

from .models import CollectionItem

SAMPLE_ITEM_SPECS: list[dict] = [
    {
        "category": CollectionItem.Category.COIN,
        "title": "Sample — 1 oz American Silver Eagle",
        "country": "United States",
        "mint_or_refiner": "U.S. Mint",
        "denomination": "$1",
        "metal_type": CollectionItem.MetalType.SILVER,
        "weight_value": Decimal("1.0000"),
        "weight_unit": CollectionItem.WeightUnit.OZ_T,
        "purity": Decimal("0.999000"),
        "quantity": 1,
        "tags": ["sample", "bullion"],
    },
    {
        "category": CollectionItem.Category.BAR,
        "title": "Sample — 10 oz Fine Silver Bar",
        "country": "United States",
        "mint_or_refiner": "Generic Refinery",
        "metal_type": CollectionItem.MetalType.SILVER,
        "weight_value": Decimal("10.0000"),
        "weight_unit": CollectionItem.WeightUnit.OZ_T,
        "purity": Decimal("0.999000"),
        "quantity": 1,
        "tags": ["sample", "bar"],
    },
    {
        "category": CollectionItem.Category.COIN,
        "title": "Sample — $10 Face 90% Constitutional Silver",
        "country": "United States",
        "mint_or_refiner": "U.S. Mint",
        "denomination": "$10 FV",
        "metal_type": CollectionItem.MetalType.SILVER,
        "weight_value": Decimal("7.1500"),
        "weight_unit": CollectionItem.WeightUnit.OZ_T,
        "purity": Decimal("1.000000"),
        "quantity": 1,
        "tags": ["sample", "constitutional"],
    },
    {
        "category": CollectionItem.Category.COIN,
        "title": "Sample — 1/10 oz American Gold Eagle",
        "country": "United States",
        "mint_or_refiner": "U.S. Mint",
        "denomination": "$5",
        "metal_type": CollectionItem.MetalType.GOLD,
        "weight_value": Decimal("0.1000"),
        "weight_unit": CollectionItem.WeightUnit.OZ_T,
        "purity": Decimal("0.916700"),
        "quantity": 1,
        "tags": ["sample", "gold"],
    },
    {
        "category": CollectionItem.Category.PAPER,
        "title": "Sample — 1 Goldback Aurum Note",
        "country": "United States",
        "mint_or_refiner": "Goldback Inc.",
        "denomination": "1 Goldback",
        "metal_type": CollectionItem.MetalType.GOLD,
        "weight_value": Decimal("0.0010"),
        "weight_unit": CollectionItem.WeightUnit.OZ_T,
        "purity": Decimal("0.999900"),
        "quantity": 1,
        "taxonomy_path": "paper-currency/goldbacks",
        "tags": ["sample", "goldback"],
    },
]


@transaction.atomic
def insert_sample_items(workspace: Workspace) -> list[CollectionItem]:
    locked_ws = Workspace.objects.select_for_update().get(id=workspace.id)
    if CollectionItem.objects.filter(workspace=locked_ws).exists():
        raise HttpError(409, "Sample items can only be added to an empty vault.")
    assert_can_add_active_items(locked_ws.owner, adding=len(SAMPLE_ITEM_SPECS))
    created: list[CollectionItem] = []
    for spec in SAMPLE_ITEM_SPECS:
        created.append(
            CollectionItem.objects.create(
                workspace=locked_ws,
                is_sample=True,
                **spec,
            )
        )
    return created


@transaction.atomic
def delete_sample_items(workspace: Workspace) -> int:
    deleted_count, _ = CollectionItem.objects.filter(
        workspace=workspace,
        is_sample=True,
    ).delete()
    return deleted_count
