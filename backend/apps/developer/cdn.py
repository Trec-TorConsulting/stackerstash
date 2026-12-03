"""Greysheet / CDN Exchange BYOK wholesale Bid/CPG sync helpers."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.utils import timezone

from apps.catalog.models import CollectionItem

from .models import CdnExchangeCredential


def sync_wholesale_benchmarks(
    cred: CdnExchangeCredential,
    *,
    quotes: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Apply Bid/CPG quotes onto matching graded slabs; flag ask-below-bid.

    `quotes` is injectable for tests. Production would call Greysheet/CDN with BYOK creds.
    Each quote: `{cert_number|title, bid, cpg}` (USD).
    """
    credentials = cred.get_credentials()
    if not credentials.get("api_key") and not credentials.get("username"):
        raise ValueError("CDN/Greysheet credentials are incomplete.")

    feed = quotes or []
    updated = 0
    below_bid: list[dict[str, Any]] = []
    items = list(
        CollectionItem.objects.filter(workspace=cred.workspace).exclude(cert_number="")
    )
    by_cert = {i.cert_number: i for i in items if i.cert_number}
    for quote in feed:
        cert = str(quote.get("cert_number") or "").strip()
        item = by_cert.get(cert)
        if item is None:
            title = str(quote.get("title") or "").strip().lower()
            item = next((i for i in items if i.title.lower() == title), None)
        if item is None:
            continue
        bid = Decimal(str(quote.get("bid") or "0"))
        cpg = Decimal(str(quote.get("cpg") or "0"))
        attrs = dict(item.attributes) if isinstance(item.attributes, dict) else {}
        attrs["wholesale_bid"] = format(bid, "f")
        attrs["wholesale_cpg"] = format(cpg, "f")
        ask = item.market_value_unit or Decimal("0")
        below = bool(ask > 0 and bid > 0 and ask < bid)
        attrs["below_wholesale_bid"] = below
        item.attributes = attrs
        item.save(update_fields=["attributes", "updated_at"])
        updated += 1
        if below:
            below_bid.append({"item_id": str(item.id), "title": item.title, "ask": format(ask, "f"), "bid": format(bid, "f")})

    cred.last_sync_at = timezone.now()
    cred.last_error = ""
    cred.save(update_fields=["last_sync_at", "last_error", "updated_at"])
    return {"updated": updated, "below_bid": below_bid, "exported": _export_rows(cred.workspace_id)}


def _export_rows(workspace_id) -> list[dict[str, str]]:
    rows = []
    for item in CollectionItem.objects.filter(workspace_id=workspace_id)[:500]:
        attrs = item.attributes if isinstance(item.attributes, dict) else {}
        if "wholesale_bid" not in attrs:
            continue
        rows.append(
            {
                "item_id": str(item.id),
                "title": item.title,
                "cert_number": item.cert_number or "",
                "bid": str(attrs.get("wholesale_bid") or ""),
                "cpg": str(attrs.get("wholesale_cpg") or ""),
                "ask": format(item.market_value_unit or Decimal("0"), "f"),
            }
        )
    return rows
