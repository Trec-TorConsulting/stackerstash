"""POS domain services: SKUs, catalog snapshot, tax resolution, idempotent offline sync, TV board math."""

from __future__ import annotations

import logging
import uuid
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import CharField
from django.db.models.functions import Cast
from django.utils import timezone

from apps.accounts.models import Workspace, record_audit_event
from apps.catalog.holds import HoldPeriodActive, assert_not_on_hold
from apps.catalog.models import CollectionItem
from apps.dealer_desk.models import ResaleCertificate
from apps.tax import services as tax_services
from apps.valuation.services import get_latest_spot_map

from . import staff as staff_svc
from .cipher import CipherError, encode_cost
from .models import (
    DealerPosSettings,
    PosTransaction,
    PosTransactionLine,
    StaffPinProfile,
    StateBullionTaxRule,
)
from .tax import TAX_CLASSES, classify_item, compute_tax, effective_rule

logger = logging.getLogger(__name__)

TENDER_METHODS = ("CASH", "CARD", "CHECK", "ZELLE", "WIRE")
SELLABLE_STATUSES = (
    CollectionItem.Status.IN_COLLECTION,
    CollectionItem.Status.FOR_SALE,
    CollectionItem.Status.FOR_TRADE,
)
CONFLICT_ALREADY_SOLD = "CONFLICT_ALREADY_SOLD"
ONE_CENT = Decimal("0.01")
TV_METALS = ("GOLD", "SILVER", "PLATINUM", "PALLADIUM", "COPPER")
MAX_SYNC_BATCH = 100
MAX_CATALOG = 3000


class PosValidationError(Exception):
    """Malformed POS payload (HTTP 400, or `REJECTED` result inside a sync batch)."""


def money(value: Any) -> Decimal:
    try:
        return Decimal(str(value)).quantize(ONE_CENT)
    except (InvalidOperation, ValueError) as exc:
        raise PosValidationError("Invalid money amount.") from exc


# ---------------------------------------------------------------------------
# SKUs, asking prices and catalog snapshot
# ---------------------------------------------------------------------------


def item_sku(item: CollectionItem) -> str:
    """Short scannable SKU: `SS-` + first 8 hex chars of the item UUID."""
    return "SS-" + item.id.hex[:8].upper()


def asking_price(item: CollectionItem) -> Decimal:
    raw = (item.attributes or {}).get("asking_price")
    if raw not in (None, ""):
        try:
            return money(raw)
        except PosValidationError:
            pass
    return item.market_value_unit or Decimal("0.00")


def find_items_by_code(workspace: Workspace, code: str) -> list[CollectionItem]:
    """Resolve a scanned SKU / item UUID / cert number / serial number to items in this vault."""
    code = (code or "").strip()
    if not code:
        return []
    base = CollectionItem.objects.filter(workspace=workspace)
    upper = code.upper()
    if upper.startswith("SS-") and len(upper) == 11:
        prefix = upper[3:].lower()
        return list(
            base.annotate(id_text=Cast("id", CharField()))
            .filter(id_text__istartswith=prefix)
            .exclude(status=CollectionItem.Status.WISHLIST)[:5]
        )
    try:
        by_id = base.filter(id=uuid.UUID(code))
    except ValueError:
        by_id = base.none()
    if by_id.exists():
        return list(by_id)
    return list(
        base.filter(cert_number__iexact=code).exclude(status=CollectionItem.Status.WISHLIST)[:5]
    ) or list(base.filter(serial_number__iexact=code).exclude(status=CollectionItem.Status.WISHLIST)[:5])


def item_pos_payload(item: CollectionItem) -> dict[str, Any]:
    return {
        "id": str(item.id),
        "sku": item_sku(item),
        "title": item.title,
        "category": item.category,
        "metal_type": item.metal_type,
        "tax_class": classify_item(item),
        "grading_service": item.grading_service,
        "grade": item.grade,
        "cert_number": item.cert_number,
        "serial_number": item.serial_number,
        "quantity": item.quantity,
        "status": item.status,
        "ownership_type": item.ownership_type,
        "price": str(asking_price(item)),
        "hold_until": item.hold_until.isoformat() if item.hold_until else None,
    }


def catalog_snapshot(workspace: Workspace) -> list[dict[str, Any]]:
    """Sellable inventory; `cost_code` is the cipher-encoded cost (plaintext cost is never sent)."""
    cipher = get_pos_settings(workspace).cost_cipher
    qs = CollectionItem.objects.filter(
        workspace=workspace,
        status__in=SELLABLE_STATUSES,
        quantity__gt=0,
    ).exclude(ownership_type=CollectionItem.OwnershipType.MEMO_OUT)
    rows = []
    for item in qs.order_by("title")[:MAX_CATALOG]:
        row = item_pos_payload(item)
        try:
            row["cost_code"] = encode_cost(item.purchase_price, cipher)
        except CipherError:
            row["cost_code"] = ""
        rows.append(row)
    return rows


def label_item_data(item: CollectionItem, *, asking: Any = None, include_cost: bool = True) -> dict[str, Any]:
    return {
        "sku": item_sku(item),
        "title": item.title,
        "grading_service": item.grading_service,
        "grade": item.grade,
        "cert_number": item.cert_number,
        "asking_price": asking if asking not in (None, "") else str(asking_price(item)),
        "cost": item.purchase_price if include_cost else None,
    }


# ---------------------------------------------------------------------------
# Settings & tax rules
# ---------------------------------------------------------------------------


def get_pos_settings(workspace: Workspace) -> DealerPosSettings:
    obj, _ = DealerPosSettings.objects.get_or_create(workspace=workspace)
    return obj


def rule_payload(rule: StateBullionTaxRule, overrides: dict | None = None) -> dict[str, Any]:
    eff = effective_rule(rule, (overrides or {}).get(rule.state_code))
    return {
        "state_code": rule.state_code,
        "state_name": rule.state_name,
        "is_fully_exempt": eff["is_fully_exempt"],
        "min_threshold_usd": str(eff["min_threshold_usd"]),
        "applies_to_bullion": eff["applies_to_bullion"],
        "applies_to_numismatics": eff["applies_to_numismatics"],
        "applies_to_currency": eff["applies_to_currency"],
        "notes": rule.notes,
        "overridden": bool((overrides or {}).get(rule.state_code)),
    }


def resolve_rule(settings_obj: DealerPosSettings, state_code: str) -> dict[str, Any] | None:
    state = (state_code or "").upper()
    rule = StateBullionTaxRule.objects.filter(state_code=state).first()
    if rule is None:
        return None
    return effective_rule(rule, (settings_obj.tax_rule_overrides or {}).get(state))


def valid_resale_certificate(workspace: Workspace, customer_id, state_code: str) -> bool:
    if not customer_id:
        return False
    today = timezone.localdate()
    return (
        ResaleCertificate.objects.filter(
            workspace=workspace, customer_id=customer_id, state_code=(state_code or "").upper()
        )
        .exclude(expires_at__lt=today)
        .exists()
    )


def calculate_sale(
    workspace: Workspace,
    *,
    lines: list[dict[str, Any]],
    state_code: str | None,
    trade_in_credit: Any = 0,
    card_amount: Any = 0,
    customer_id=None,
    resale_exempt: bool = False,
    local_rate_pct: Any = None,
    surcharge_pct: Any = None,
) -> dict[str, Any]:
    """Server-side totals using the same rules the offline TS module applies."""
    cfg = get_pos_settings(workspace)
    state = (state_code or cfg.default_state_code or "").upper()
    rule = resolve_rule(cfg, state) if state else None
    resale_ok = bool(resale_exempt) and valid_resale_certificate(workspace, customer_id, state)
    rate = Decimal(str(local_rate_pct)) if local_rate_pct is not None else cfg.local_tax_rate
    sur_pct = Decimal(str(surcharge_pct)) if surcharge_pct is not None else cfg.card_surcharge_pct
    credit = money(trade_in_credit)
    result = compute_tax(
        [{"tax_class": ln.get("tax_class", "NUMISMATIC"), "amount": ln["amount"]} for ln in lines],
        rule=rule,
        local_rate_pct=rate,
        trade_in_credit=credit,
        resale_exempt=resale_ok,
    )
    subtotal = sum((money(ln["amount"]) for ln in lines), Decimal("0.00"))
    tax = Decimal(result.tax_cents) / 100
    surcharge = (money(card_amount) * sur_pct / 100).quantize(ONE_CENT)
    total = (subtotal - credit + tax + surcharge).quantize(ONE_CENT)
    out = result.as_dict()
    out.update(
        {
            "state_code": state,
            "subtotal": str(subtotal),
            "trade_in_credit": str(credit),
            "tax_amount": str(tax.quantize(ONE_CENT)),
            "surcharge_amount": str(surcharge),
            "total": str(total),
            "resale_exempt_applied": resale_ok,
        }
    )
    return out


# ---------------------------------------------------------------------------
# Offline sync
# ---------------------------------------------------------------------------


def _parse_dt(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return timezone.make_aware(dt) if timezone.is_naive(dt) else dt


def validate_tenders(raw: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for t in raw or []:
        method = str(t.get("method", "")).upper()
        if method not in TENDER_METHODS:
            raise PosValidationError(f"Unknown tender method: {method or '?'}")
        amount = money(t.get("amount", 0))
        if amount < 0:
            raise PosValidationError("Tender amounts must be >= 0.")
        entry = {"method": method, "amount": str(amount)}
        if t.get("reference"):
            entry["reference"] = str(t["reference"])[:80]
        out.append(entry)
    return out


def _tx_result(tx: PosTransaction, status: str, *, flags=None, conflicts=None) -> dict[str, Any]:
    return {
        "client_tx_id": str(tx.client_tx_id),
        "status": status,
        "transaction_id": str(tx.id),
        "transaction_status": tx.status,
        "flags": list(flags if flags is not None else tx.flags),
        "conflicts": conflicts
        if conflicts is not None
        else [
            {"item_id": str(ln.item_id) if ln.item_id else None, "code": ln.conflict}
            for ln in tx.lines.all()
            if ln.conflict
        ],
        "detail": "",
    }


def _apply_item_sale(item: CollectionItem, *, quantity: int, unit_price: Decimal, user, sold_on: date) -> None:
    """Decrement stock through the tax-lot engine (FIFO); falls back to a plain status change."""
    try:
        plan = tax_services.plan_disposition(
            item=item,
            method="FIFO",
            quantity=quantity,
            unit_price=unit_price,
            fees=Decimal("0"),
            disposed_date=sold_on,
        )
        tax_services.record_disposition(plan, user=user, notes="POS sale")
    except tax_services.TaxValidationError as exc:
        logger.info("POS tax-lot fallback for item %s: %s", item.id, exc)
        remaining = item.quantity - quantity
        item.quantity = max(remaining, 0)
        fields = ["quantity", "updated_at"]
        if remaining <= 0:
            item.status = CollectionItem.Status.SOLD
            item.sold_price = unit_price
            item.sold_date = sold_on
            fields += ["status", "sold_price", "sold_date"]
        item.save(update_fields=fields)
    item.refresh_from_db()
    if item.status == CollectionItem.Status.SOLD and item.ownership_type == CollectionItem.OwnershipType.CONSIGNED_IN:
        from apps.dealer_desk.services import sync_consignment_on_item_sold

        sync_consignment_on_item_sold(item)


def process_sync_transaction(
    request, payload: dict[str, Any], *, override_reason: str | None = None
) -> dict[str, Any]:
    """Create one POS transaction idempotently. Never raises for business conflicts."""
    workspace: Workspace = request.workspace
    try:
        client_tx_id = uuid.UUID(str(payload.get("client_tx_id")))
    except ValueError:
        return {
            "client_tx_id": str(payload.get("client_tx_id")),
            "status": "REJECTED",
            "transaction_id": None,
            "transaction_status": "",
            "flags": [],
            "conflicts": [],
            "detail": "client_tx_id must be a UUID.",
        }

    def rejected(detail: str) -> dict[str, Any]:
        return {
            "client_tx_id": str(client_tx_id),
            "status": "REJECTED",
            "transaction_id": None,
            "transaction_status": "",
            "flags": [],
            "conflicts": [],
            "detail": detail,
        }

    existing = PosTransaction.objects.filter(workspace=workspace, client_tx_id=client_tx_id).first()
    if existing is not None:
        return _tx_result(existing, "DUPLICATE")

    try:
        with transaction.atomic():
            return _create_transaction(request, workspace, client_tx_id, payload, override_reason)
    except PosValidationError as exc:
        return rejected(str(exc))
    except HoldPeriodActive as exc:
        res = rejected(exc.detail)
        res.update(
            {
                "status": "HELD",
                "code": "HOLD_PERIOD_ACTIVE",
                "hold_until": exc.hold_until.isoformat(),
                "conflicts": [{"item_id": i, "code": "HOLD_PERIOD_ACTIVE"} for i in exc.item_ids],
            }
        )
        return res
    except IntegrityError:
        # Concurrent duplicate sync of the same client_tx_id: the winner already committed.
        existing = PosTransaction.objects.filter(workspace=workspace, client_tx_id=client_tx_id).first()
        if existing is None:  # pragma: no cover - defensive
            return rejected("Could not store transaction.")
        return _tx_result(existing, "DUPLICATE")


def _create_transaction(
    request, workspace: Workspace, client_tx_id: uuid.UUID, payload: dict[str, Any], override_reason
) -> dict[str, Any]:
    raw_lines = payload.get("lines") or []
    if not raw_lines:
        raise PosValidationError("A transaction needs at least one line.")
    if len(raw_lines) > 200:
        raise PosValidationError("Too many lines in one transaction.")
    tenders = validate_tenders(payload.get("tenders") or [])
    flags: list[str] = []

    # --- staff identity -----------------------------------------------------------------------
    staff = staff_svc.resolve_staff_token(workspace, payload.get("staff_token"))
    if staff is None and (
        payload.get("staff_token")
        or StaffPinProfile.objects.filter(workspace=workspace, is_active=True).exists()
    ):
        # Vaults that never configured staff PINs are not flagged; once PINs exist every sale must be attributed.
        flags.append("STAFF_UNVERIFIED")

    # --- items & holds ------------------------------------------------------------------------
    item_ids = []
    for ln in raw_lines:
        if ln.get("item_id"):
            try:
                item_ids.append(uuid.UUID(str(ln["item_id"])))
            except ValueError as exc:
                raise PosValidationError("Invalid item_id.") from exc
    items = {
        i.id: i
        for i in CollectionItem.objects.select_for_update().filter(workspace=workspace, id__in=item_ids)
    }
    assert_not_on_hold(
        [items[i] for i in item_ids if i in items], request=request, override_reason=override_reason, action="pos_sale"
    )

    # --- lines --------------------------------------------------------------------------------
    built: list[dict[str, Any]] = []
    for ln in raw_lines:
        try:
            qty = int(ln["quantity"]) if ln.get("quantity") is not None else 1
        except (TypeError, ValueError) as exc:
            raise PosValidationError("Line quantity must be a whole number.") from exc
        if qty < 1:
            raise PosValidationError("Line quantity must be at least 1.")
        unit = money(ln.get("unit_price", 0))
        if unit < 0:
            raise PosValidationError("Line price must be >= 0.")
        item = None
        conflict = ""
        if ln.get("item_id"):
            item = items.get(uuid.UUID(str(ln["item_id"])))
            if item is None:
                conflict = "ITEM_NOT_FOUND"
            elif item.status not in SELLABLE_STATUSES or item.quantity < qty:
                conflict = CONFLICT_ALREADY_SOLD
            elif item.ownership_type == CollectionItem.OwnershipType.MEMO_OUT:
                conflict = "ITEM_ON_MEMO"
        tax_class = ln.get("tax_class") if ln.get("tax_class") in TAX_CLASSES else (
            classify_item(item) if item is not None else "NUMISMATIC"
        )
        built.append(
            {
                "item": item,
                "qty": qty,
                "unit": unit,
                "list_price": money(ln.get("list_price", unit)),
                "tax_class": tax_class,
                "description": str(ln.get("description") or (item.title if item else "Item"))[:300],
                "sku": str(ln.get("sku") or (item_sku(item) if item else ""))[:32],
                "conflict": conflict,
            }
        )

    # --- totals -------------------------------------------------------------------------------
    credit = money(payload.get("trade_in_credit", 0))
    if credit < 0:
        raise PosValidationError("Trade-in credit must be >= 0.")
    card_amount = sum((Decimal(t["amount"]) for t in tenders if t["method"] == "CARD"), Decimal("0.00"))
    customer = None
    customer_id = payload.get("customer_id")
    if customer_id:
        from apps.dealer_desk.models import CustomerProfile

        customer = CustomerProfile.objects.filter(workspace=workspace, id=customer_id).first()
    server = calculate_sale(
        workspace,
        lines=[{"tax_class": b["tax_class"], "amount": b["unit"] * b["qty"]} for b in built],
        state_code=payload.get("state_code"),
        trade_in_credit=credit,
        card_amount=card_amount,
        customer_id=customer.id if customer else None,
        resale_exempt=bool(payload.get("resale_exempt")),
        local_rate_pct=payload.get("local_tax_rate"),
        surcharge_pct=payload.get("card_surcharge_pct"),
    )
    subtotal = Decimal(server["subtotal"])
    if credit > subtotal:
        raise PosValidationError("Trade-in credit cannot exceed the sale subtotal.")
    if payload.get("resale_exempt") and not server["resale_exempt_applied"]:
        flags.append("RESALE_UNVERIFIED")

    def _client(key: str, fallback: str) -> Decimal:
        return money(payload[key]) if payload.get(key) not in (None, "") else Decimal(fallback)

    tax_amount = _client("tax_amount", server["tax_amount"])
    surcharge = _client("surcharge_amount", server["surcharge_amount"])
    total = _client("total", server["total"])
    if abs(tax_amount - Decimal(server["tax_amount"])) > ONE_CENT:
        flags.append("TAX_MISMATCH")
    if abs(surcharge - Decimal(server["surcharge_amount"])) > ONE_CENT:
        flags.append("SURCHARGE_MISMATCH")
    expected_total = (subtotal - credit + tax_amount + surcharge).quantize(ONE_CENT)
    if abs(total - expected_total) > ONE_CENT:
        flags.append("TOTAL_MISMATCH")
    tendered = sum((Decimal(t["amount"]) for t in tenders), Decimal("0.00"))
    if abs(tendered - (total - surcharge)) > ONE_CENT:
        flags.append("TENDER_MISMATCH")
    conflicts = [b for b in built if b["conflict"]]

    status = (
        PosTransaction.Status.NEEDS_REVIEW if (conflicts or flags) else PosTransaction.Status.COMPLETED
    )
    tx = PosTransaction.objects.create(
        workspace=workspace,
        client_tx_id=client_tx_id,
        staff=staff,
        customer=customer,
        created_by=request.user,
        status=status,
        state_code=server["state_code"],
        subtotal=subtotal,
        tax_amount=tax_amount,
        surcharge_amount=surcharge,
        trade_in_credit=credit,
        total=total,
        tenders_json=tenders,
        tax_breakdown={"server": server, "client_tax_amount": str(tax_amount)},
        flags=flags,
        offline=bool(payload.get("offline")),
        occurred_at=_parse_dt(payload.get("occurred_at")),
    )
    sold_on = (tx.occurred_at or timezone.now()).date()
    for b in built:
        PosTransactionLine.objects.create(
            transaction=tx,
            item=b["item"],
            sku=b["sku"],
            description=b["description"],
            tax_class=b["tax_class"],
            quantity=b["qty"],
            list_price=b["list_price"],
            unit_price=b["unit"],
            line_total=(b["unit"] * b["qty"]).quantize(ONE_CENT),
            conflict=b["conflict"],
        )
        if b["item"] is not None and not b["conflict"]:
            _apply_item_sale(b["item"], quantity=b["qty"], unit_price=b["unit"], user=request.user, sold_on=sold_on)
        if b["unit"] != b["list_price"]:
            staff_svc.log_staff_action(
                workspace,
                staff,
                action="pos.price_override",
                target_id=b["item"].id if b["item"] else tx.id,
                before=str(b["list_price"]),
                after=str(b["unit"]),
                extra={"transaction_id": str(tx.id), "sku": b["sku"]},
            )
    staff_svc.log_staff_action(
        workspace,
        staff,
        action="pos.sale",
        target_id=tx.id,
        before=None,
        after={"total": str(total), "lines": len(built), "status": status},
        extra={"client_tx_id": str(client_tx_id), "flags": flags, "offline": tx.offline},
    )
    record_audit_event(
        action="pos.sale.synced",
        actor=request.user,
        target_model="PosTransaction",
        target_id=str(tx.id),
        workspace_id=workspace.id,
        diff={"total": str(total), "flags": flags, "conflicts": [b["conflict"] for b in conflicts]},
        request=request,
    )
    result = _tx_result(
        tx,
        "CONFLICT" if conflicts else "CREATED",
        flags=flags,
        conflicts=[
            {"item_id": str(b["item"].id) if b["item"] else None, "code": b["conflict"]} for b in conflicts
        ],
    )
    return result


def log_inventory_edit(request, item: CollectionItem, before: dict[str, Any]) -> None:
    """Record a staff-attributed inventory edit (called by the catalog API when `X-Staff-Token` is sent)."""
    staff = staff_svc.staff_from_request(request)
    after = {k: getattr(item, k, None) for k in before}
    changed = {k for k in before if str(before[k]) != str(after[k])}
    if not changed:
        return
    staff_svc.log_staff_action(
        request.workspace,
        staff,
        action="inventory.edit",
        target_id=item.id,
        before={k: str(before[k]) for k in sorted(changed)},
        after={k: str(after[k]) for k in sorted(changed)},
    )


# ---------------------------------------------------------------------------
# TV board
# ---------------------------------------------------------------------------

SPREAD_DISPLAYS = ("USD", "X_FACE")


def validate_spread_rules(rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if len(rules) > 24:
        raise PosValidationError("A board supports at most 24 spread tiles.")
    out = []
    for r in rules:
        label = str(r.get("label", "")).strip()[:60]
        if not label:
            raise PosValidationError("Each tile needs a label.")
        metal = str(r.get("metal", "")).upper()
        if metal not in TV_METALS:
            raise PosValidationError(f"Tile metal must be one of {', '.join(TV_METALS)}.")
        display = str(r.get("display", "USD")).upper()
        if display not in SPREAD_DISPLAYS:
            raise PosValidationError("Tile display must be USD or X_FACE.")
        try:
            ozt = Decimal(str(r.get("ozt_per_unit", "1")))
            buy_pct = Decimal(str(r.get("buy_pct", "100")))
            sell_pct = Decimal(str(r.get("sell_pct", "100")))
            buy_prem = Decimal(str(r.get("buy_premium", "0")))
            sell_prem = Decimal(str(r.get("sell_premium", "0")))
        except InvalidOperation as exc:
            raise PosValidationError("Tile numbers must be numeric.") from exc
        if ozt <= 0 or not (Decimal("0") <= buy_pct <= Decimal("500")) or not (Decimal("0") <= sell_pct <= Decimal("500")):
            raise PosValidationError("Tile ozt_per_unit must be > 0 and percentages between 0 and 500.")
        out.append(
            {
                "label": label,
                "metal": metal,
                "display": display,
                "ozt_per_unit": str(ozt),
                "buy_pct": str(buy_pct),
                "sell_pct": str(sell_pct),
                "buy_premium": str(buy_prem),
                "sell_premium": str(sell_prem),
            }
        )
    return out


def tv_board_payload(title: str, theme: str, rules: list[dict[str, Any]]) -> dict[str, Any]:
    """Public-safe board data: spot prices, GSR and shop spreads only (never any vault data)."""
    from apps.valuation.models import SpotPriceSnapshot

    spot_map = get_latest_spot_map()
    latest = SpotPriceSnapshot.objects.order_by("-fetched_at").first()
    spot = {m: str(spot_map[m]) for m in TV_METALS if m in spot_map}
    gsr = None
    if "GOLD" in spot_map and "SILVER" in spot_map and spot_map["SILVER"] > 0:
        gsr = str((spot_map["GOLD"] / spot_map["SILVER"]).quantize(ONE_CENT))
    tiles = []
    for r in rules:
        base_spot = spot_map.get(r["metal"])
        if base_spot is None:
            continue
        base = base_spot * Decimal(r["ozt_per_unit"])
        buy = base * Decimal(r["buy_pct"]) / 100 + Decimal(r["buy_premium"])
        sell = base * Decimal(r["sell_pct"]) / 100 + Decimal(r["sell_premium"])
        tiles.append(
            {
                "label": r["label"],
                "metal": r["metal"],
                "display": r["display"],
                "buy": str(buy.quantize(ONE_CENT)),
                "sell": str(sell.quantize(ONE_CENT)),
            }
        )
    return {
        "title": title,
        "theme": theme,
        "spot": spot,
        "gsr": gsr,
        "tiles": tiles,
        "updated_at": latest.fetched_at.isoformat() if latest else None,
    }
