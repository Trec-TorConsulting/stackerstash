"""QuickBooks Online / Xero journal builders with idempotent COGS + revenue sync."""

from __future__ import annotations

import hashlib
import json
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.utils import timezone

from .models import AccountingConnection, AccountingSyncEntry, AccountingSyncJob

CENT = Decimal("0.01")


def money(value: Decimal | str | int | float) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def build_sale_journal(
    *,
    sale_amount: Decimal,
    cost_basis: Decimal,
    sales_tax: Decimal,
    mapping: dict[str, str],
) -> dict[str, Any]:
    """Balanced journal for a POS/catalog sale.

    Credits Sales Revenue + Sales Tax Payable; debits Cash/Undeposited Funds for
    proceeds+tax; debits COGS and credits Inventory Asset for cost basis.
    """
    revenue = money(sale_amount)
    cogs = money(cost_basis)
    tax = money(sales_tax)
    cash = revenue + tax
    lines = [
        {"account": mapping.get("undeposited_funds", "UndepositedFunds"), "debit": cash, "credit": Decimal("0.00")},
        {"account": mapping.get("sales_revenue", "SalesRevenue"), "debit": Decimal("0.00"), "credit": revenue},
        {"account": mapping.get("sales_tax_payable", "SalesTaxPayable"), "debit": Decimal("0.00"), "credit": tax},
        {"account": mapping.get("cogs", "COGS"), "debit": cogs, "credit": Decimal("0.00")},
        {"account": mapping.get("inventory_asset", "InventoryAsset"), "debit": Decimal("0.00"), "credit": cogs},
    ]
    debits = sum((line["debit"] for line in lines), Decimal("0.00"))
    credits = sum((line["credit"] for line in lines), Decimal("0.00"))
    if debits != credits:
        raise ValueError(f"Unbalanced journal: debits={debits} credits={credits}")
    return {
        "type": "sale",
        "lines": [
            {
                "account": line["account"],
                "debit": format(line["debit"], "f"),
                "credit": format(line["credit"], "f"),
            }
            for line in lines
        ],
        "totals": {"debits": format(debits, "f"), "credits": format(credits, "f")},
    }


def sync_hash_for(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def post_sale_sync(
    connection: AccountingConnection,
    *,
    external_tx_id: str,
    sale_amount: Decimal,
    cost_basis: Decimal,
    sales_tax: Decimal,
) -> tuple[AccountingSyncEntry, bool]:
    """Idempotently record a sale journal. Returns (entry, created)."""
    journal = build_sale_journal(
        sale_amount=sale_amount,
        cost_basis=cost_basis,
        sales_tax=sales_tax,
        mapping=connection.account_mapping or {},
    )
    digest = sync_hash_for(journal)
    existing = AccountingSyncEntry.objects.filter(
        connection=connection, external_tx_id=external_tx_id
    ).first()
    if existing is not None:
        if existing.sync_hash != digest:
            raise ValueError("external_tx_id already synced with a different payload.")
        return existing, False
    # Simulated provider post — real QBO/Xero clients would use encrypted tokens here.
    provider_ref = f"{connection.provider}-{external_tx_id}"
    entry = AccountingSyncEntry.objects.create(
        workspace=connection.workspace,
        connection=connection,
        external_tx_id=external_tx_id,
        sync_hash=digest,
        payload=journal,
        provider_ref=provider_ref,
    )
    return entry, True


def run_accounting_sync(
    connection: AccountingConnection,
    sales: list[dict[str, Any]],
) -> AccountingSyncJob:
    job = AccountingSyncJob.objects.create(
        workspace=connection.workspace, connection=connection
    )
    synced = 0
    results: list[dict[str, Any]] = []
    try:
        for sale in sales:
            entry, created = post_sale_sync(
                connection,
                external_tx_id=str(sale["external_tx_id"]),
                sale_amount=money(sale["sale_amount"]),
                cost_basis=money(sale.get("cost_basis") or "0"),
                sales_tax=money(sale.get("sales_tax") or "0"),
            )
            synced += 1 if created else 0
            results.append(
                {
                    "external_tx_id": entry.external_tx_id,
                    "created": created,
                    "provider_ref": entry.provider_ref,
                    "journal": entry.payload,
                }
            )
        job.status = AccountingSyncJob.Status.COMPLETED
        job.entries_synced = synced
        job.result = {"results": results}
        connection.last_synced_at = timezone.now()
        connection.last_error = ""
        connection.save(update_fields=["last_synced_at", "last_error", "updated_at"])
    except Exception as exc:  # noqa: BLE001 - persist failure on the job
        job.status = AccountingSyncJob.Status.FAILED
        job.error = str(exc)[:300]
        connection.last_error = job.error
        connection.save(update_fields=["last_error", "updated_at"])
    job.save()
    return job
