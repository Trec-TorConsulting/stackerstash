"""Dealer Desk business logic: buy-ticket ingestion, consignment/memo ledgers, CRM alerts, want-list matcher."""

from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any
from xml.sax.saxutils import escape

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Workspace, assert_can_add_active_items
from apps.catalog.models import CollectionItem
from apps.valuation.services import get_latest_spot_map, refresh_item_melt_from_latest_spot
from config.csv_safety import csv_safe_cell

from .calculator import money, price_ticket, resolve_payout_pcts
from .models import (
    BuyTicket,
    BuyTicketLine,
    ConsignmentAgreement,
    CustomerProfile,
    CustomerWantListItem,
    DealerDeskSettings,
    MemoOutRecord,
    ResaleCertificate,
)

EXEMPT_CERT_EXPIRING = "EXEMPT_CERT_EXPIRING"
EXEMPT_CERT_EXPIRED = "EXEMPT_CERT_EXPIRED"
OWNERSHIP = CollectionItem.OwnershipType


class DealerConflict(Exception):
    """State conflict (maps to HTTP 409)."""


class DealerValidationError(ValueError):
    """Invalid dealer request (maps to HTTP 400)."""


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------


def get_dealer_settings(workspace: Workspace) -> DealerDeskSettings:
    obj, _ = DealerDeskSettings.objects.get_or_create(workspace=workspace)
    return obj


def effective_payout_pcts(workspace: Workspace) -> dict[str, Decimal]:
    return resolve_payout_pcts(get_dealer_settings(workspace).payout_pcts)


def effective_retention_days(dealer_settings: DealerDeskSettings) -> int:
    if dealer_settings.id_retention_days is not None:
        return int(dealer_settings.id_retention_days)
    return int(getattr(settings, "DEALER_ID_RETENTION_DAYS", 730))


# ---------------------------------------------------------------------------
# Buy desk
# ---------------------------------------------------------------------------


def calculate_ticket(
    workspace: Workspace, lines: list[dict[str, Any]], *, trade_in_offset: Decimal | str | int = 0
) -> dict[str, Any]:
    """Pure preview: price lines at the latest live spot using the workspace's payout percentages."""
    return price_ticket(lines, get_latest_spot_map(), effective_payout_pcts(workspace), trade_in_offset=trade_in_offset)


def serialize_priced_line(priced) -> dict[str, Any]:
    return {
        "kind": priced.kind,
        "description": priced.description,
        "quantity": priced.quantity,
        "base_value": priced.base_value,
        "payout_pct": priced.payout_pct,
        "payout": priced.payout,
        "detail": priced.detail,
    }


def _item_from_priced(
    workspace: Workspace, priced, *, customer: CustomerProfile | None, hold_until: datetime | None, today: date
) -> CollectionItem:
    fields = dict(priced.item_fields)
    cert = str(fields.get("cert_number") or "").strip()
    if cert and CollectionItem.objects.filter(workspace=workspace, cert_number__iexact=cert).exists():
        raise DealerConflict(f"A slab with cert/barcode '{cert}' already exists in this vault.")
    item = CollectionItem(
        workspace=workspace,
        status=CollectionItem.Status.IN_COLLECTION,
        ownership_type=OWNERSHIP.OWNED,
        hold_until=hold_until,
        purchase_price=priced.payout,
        purchase_date=today,
        vendor=(customer.name if customer else "")[:120],
        intake_source=CollectionItem.IntakeSource.MANUAL,
        valuation_source=CollectionItem.ValuationSource.MANUAL,
        valued_at=timezone.now(),
        **fields,
    )
    item.save()
    return item


@transaction.atomic
def create_buy_ticket(
    *,
    workspace: Workspace,
    user,
    lines: list[dict[str, Any]],
    customer: CustomerProfile | None = None,
    trade_in_offset: Decimal | str | int = 0,
    payment_method: str = "",
    hold_days: int | None = None,
    id_metadata: dict[str, Any] | None = None,
    notes: str = "",
) -> tuple[BuyTicket, list[CollectionItem], list[dict[str, Any]]]:
    """Atomically price a ticket, ingest every line as a held vault item and match want lists."""
    dealer_settings = get_dealer_settings(workspace)
    spots = get_latest_spot_map()
    pcts = resolve_payout_pcts(dealer_settings.payout_pcts)
    priced_ticket = price_ticket(lines, spots, pcts, trade_in_offset=trade_in_offset)
    assert_can_add_active_items(workspace.owner, adding=len(priced_ticket["lines"]))

    days = dealer_settings.default_hold_days if hold_days is None else int(hold_days)
    max_days = int(getattr(settings, "DEALER_MAX_HOLD_DAYS", 365))
    if days < 0 or days > max_days:
        raise DealerValidationError(f"hold_days must be between 0 and {max_days}.")
    now = timezone.now()
    hold_until = now + timedelta(days=days) if days else None

    ticket = BuyTicket.objects.create(
        workspace=workspace,
        customer=customer,
        created_by=user,
        subtotal=priced_ticket["subtotal"],
        trade_in_offset=priced_ticket["trade_in_offset"],
        total_payout=priced_ticket["total_payout"],
        payment_method=payment_method.strip()[:40],
        hold_days=days,
        hold_until=hold_until,
        id_metadata=id_metadata or {},
        spot_snapshot={k: str(v) for k, v in spots.items()},
        notes=notes.strip()[:2000],
    )
    items: list[CollectionItem] = []
    today = timezone.localdate()
    for position, priced in enumerate(priced_ticket["lines"]):
        item = _item_from_priced(workspace, priced, customer=customer, hold_until=hold_until, today=today)
        refresh_item_melt_from_latest_spot(item, spots)
        BuyTicketLine.objects.create(
            ticket=ticket,
            item=item,
            position=position,
            kind=priced.kind,
            description=priced.description[:300],
            payout_pct=priced.payout_pct,
            base_value=priced.base_value,
            payout=priced.payout,
            detail=priced.detail,
        )
        items.append(item)

    matches: list[dict[str, Any]] = []
    for item in items:
        matches.extend(WantListMatcherService.match_item(item))
    return ticket, items, matches


# ---------------------------------------------------------------------------
# Consignment-In
# ---------------------------------------------------------------------------


def compute_commission(
    sale_price: Decimal, *, commission_pct: Decimal | None, flat_fee: Decimal | None
) -> tuple[Decimal, Decimal]:
    """Return `(dealer_commission, net_due_consignor)`; a flat fee wins over a percentage."""
    sale = money(sale_price)
    if flat_fee is not None:
        commission = money(min(flat_fee, sale))
    else:
        commission = money(sale * (commission_pct or Decimal("0")) / Decimal("100"))
    return commission, money(sale - commission)


@transaction.atomic
def create_consignment(
    *,
    workspace: Workspace,
    customer: CustomerProfile,
    item: CollectionItem,
    commission_pct: Decimal | None,
    flat_fee: Decimal | None,
    reserve_price: Decimal | None,
    notes: str = "",
) -> ConsignmentAgreement:
    if (commission_pct is None) == (flat_fee is None):
        raise DealerValidationError("Provide exactly one of commission_pct or flat_fee.")
    if commission_pct is not None and not (Decimal("0") <= commission_pct <= Decimal("100")):
        raise DealerValidationError("commission_pct must be between 0 and 100.")
    if flat_fee is not None and flat_fee < 0:
        raise DealerValidationError("flat_fee must be >= 0.")
    if item.status == CollectionItem.Status.SOLD:
        raise DealerConflict("A sold item cannot be consigned.")
    if item.ownership_type != OWNERSHIP.OWNED:
        raise DealerConflict("Item is already consigned or out on memo.")
    if customer.customer_type != CustomerProfile.CustomerType.CONSIGNOR:
        customer.customer_type = CustomerProfile.CustomerType.CONSIGNOR
        customer.save(update_fields=["customer_type", "updated_at"])
    item.ownership_type = OWNERSHIP.CONSIGNED_IN
    item.save(update_fields=["ownership_type", "updated_at"])
    return ConsignmentAgreement.objects.create(
        workspace=workspace,
        customer=customer,
        item=item,
        item_title=item.title[:200],
        commission_pct=commission_pct,
        flat_fee=flat_fee,
        reserve_price=reserve_price,
        notes=notes.strip()[:2000],
    )


@transaction.atomic
def record_consignment_sale(
    agreement: ConsignmentAgreement,
    *,
    sale_price: Decimal,
    sold_date: date | None = None,
    allow_below_reserve: bool = False,
    mark_item_sold: bool = True,
) -> ConsignmentAgreement:
    """Compute commission/net-due, mark `PENDING_SETTLEMENT` and (optionally) flip the item to SOLD."""
    agreement = ConsignmentAgreement.objects.select_for_update().get(pk=agreement.pk)
    if agreement.status != ConsignmentAgreement.Status.ACTIVE:
        raise DealerConflict("Only an ACTIVE consignment can be sold.")
    if sale_price <= 0:
        raise DealerValidationError("sale_price must be greater than 0.")
    if agreement.reserve_price is not None and sale_price < agreement.reserve_price and not allow_below_reserve:
        raise DealerValidationError(
            f"Sale price is below the ${agreement.reserve_price} reserve; set allow_below_reserve to override."
        )
    commission, net_due = compute_commission(
        sale_price, commission_pct=agreement.commission_pct, flat_fee=agreement.flat_fee
    )
    agreement.sale_price = money(sale_price)
    agreement.dealer_commission = commission
    agreement.net_due_consignor = net_due
    agreement.sold_at = timezone.now()
    agreement.status = ConsignmentAgreement.Status.PENDING_SETTLEMENT
    agreement.save()
    item = agreement.item
    if mark_item_sold and item is not None:
        item.status = CollectionItem.Status.SOLD
        item.sold_price = money(sale_price)
        item.sold_date = sold_date or timezone.localdate()
        item.save(update_fields=["status", "sold_price", "sold_date", "updated_at"])
    return agreement


def sync_consignment_on_item_sold(item: CollectionItem) -> ConsignmentAgreement | None:
    """Catalog hook: a CONSIGNED_IN item marked SOLD with a price settles its active agreement."""
    if item.ownership_type != OWNERSHIP.CONSIGNED_IN or item.status != CollectionItem.Status.SOLD:
        return None
    if item.sold_price is None or item.sold_price <= 0:
        return None
    agreement = ConsignmentAgreement.objects.filter(
        item=item, status=ConsignmentAgreement.Status.ACTIVE
    ).first()
    if agreement is None:
        return None
    return record_consignment_sale(
        agreement,
        sale_price=item.sold_price,
        sold_date=item.sold_date,
        allow_below_reserve=True,
        mark_item_sold=False,
    )


@transaction.atomic
def settle_consignments(
    workspace: Workspace, ids: list, *, method: str = "", reference: str = ""
) -> list[ConsignmentAgreement]:
    rows = list(
        ConsignmentAgreement.objects.select_for_update().filter(workspace=workspace, id__in=ids)
    )
    if len(rows) != len(set(ids)):
        raise DealerValidationError("One or more consignments were not found in this vault.")
    for row in rows:
        if row.status != ConsignmentAgreement.Status.PENDING_SETTLEMENT:
            raise DealerConflict(f"Consignment '{row.item_title}' is not pending settlement.")
    now = timezone.now()
    for row in rows:
        row.status = ConsignmentAgreement.Status.SETTLED
        row.settled_at = now
        row.settlement_method = method.strip()[:40]
        row.settlement_reference = reference.strip()[:120]
        row.save()
    return rows


@transaction.atomic
def return_consignment(agreement: ConsignmentAgreement) -> ConsignmentAgreement:
    agreement = ConsignmentAgreement.objects.select_for_update().get(pk=agreement.pk)
    if agreement.status != ConsignmentAgreement.Status.ACTIVE:
        raise DealerConflict("Only an ACTIVE consignment can be returned.")
    agreement.status = ConsignmentAgreement.Status.RETURNED
    agreement.save()
    item = agreement.item
    if item is not None:
        item.status = CollectionItem.Status.SOLD
        item.sold_date = timezone.localdate()
        item.notes = (item.notes + "\nReturned to consignor.").strip()
        item.save(update_fields=["status", "sold_date", "notes", "updated_at"])
    return agreement


STATEMENT_COLUMNS = [
    "Consignor",
    "Item",
    "Sold Date",
    "Sale Price",
    "Commission",
    "Net Due to Consignor",
    "Status",
]


def statement_rows(agreements: list[ConsignmentAgreement]) -> list[list[str]]:
    rows = []
    for a in agreements:
        rows.append(
            [
                a.customer.name,
                a.item_title,
                a.sold_at.date().isoformat() if a.sold_at else "",
                f"{a.sale_price or Decimal('0'):.2f}",
                f"{a.dealer_commission or Decimal('0'):.2f}",
                f"{a.net_due_consignor or Decimal('0'):.2f}",
                a.status,
            ]
        )
    return rows


def statement_totals(agreements: list[ConsignmentAgreement]) -> dict[str, Decimal]:
    return {
        "sales": money(sum((a.sale_price or Decimal("0") for a in agreements), Decimal("0"))),
        "commission": money(sum((a.dealer_commission or Decimal("0") for a in agreements), Decimal("0"))),
        "net_due": money(sum((a.net_due_consignor or Decimal("0") for a in agreements), Decimal("0"))),
    }


def build_statement_csv(agreements: list[ConsignmentAgreement]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(STATEMENT_COLUMNS)
    for row in statement_rows(agreements):
        writer.writerow([csv_safe_cell(cell) for cell in row])
    totals = statement_totals(agreements)
    writer.writerow(["TOTAL", "", "", f"{totals['sales']:.2f}", f"{totals['commission']:.2f}", f"{totals['net_due']:.2f}", ""])
    return buf.getvalue()


def build_statement_pdf(agreements: list[ConsignmentAgreement], *, shop_name: str, consignor_name: str) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=0.6 * inch,
        rightMargin=0.6 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
        title="Consignor Settlement Statement",
        author="Stackers Stash",
    )
    story = [
        Paragraph("Consignor Settlement Statement", styles["Title"]),
        Paragraph(f"Dealer: {escape(shop_name)}", styles["Normal"]),
        Paragraph(f"Consignor: {escape(consignor_name)}", styles["Normal"]),
        Paragraph(f"Generated: {timezone.now().date().isoformat()}", styles["Normal"]),
        Spacer(1, 0.2 * inch),
    ]
    data = [["Item", "Sold", "Sale Price", "Commission", "Net Due"]]
    for a in agreements:
        data.append(
            [
                Paragraph(escape(a.item_title or "-"), styles["BodyText"]),
                a.sold_at.date().isoformat() if a.sold_at else "",
                f"${a.sale_price or Decimal('0'):,.2f}",
                f"${a.dealer_commission or Decimal('0'):,.2f}",
                f"${a.net_due_consignor or Decimal('0'):,.2f}",
            ]
        )
    totals = statement_totals(agreements)
    data.append(["Total", "", f"${totals['sales']:,.2f}", f"${totals['commission']:,.2f}", f"${totals['net_due']:,.2f}"])
    table = Table(data, repeatRows=1, colWidths=[2.8 * inch, 0.9 * inch, 1.1 * inch, 1.1 * inch, 1.1 * inch])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    story.append(table)
    story.append(Spacer(1, 0.3 * inch))
    story.append(
        Paragraph(
            f"Net amount due to consignor: <b>${totals['net_due']:,.2f}</b>. "
            "Commission is retained by the dealer per the consignment agreement.",
            styles["Normal"],
        )
    )
    doc.build(story)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Memo-Out
# ---------------------------------------------------------------------------


@transaction.atomic
def create_memo(
    *,
    workspace: Workspace,
    customer: CustomerProfile,
    item: CollectionItem,
    due_date: date,
    memo_price: Decimal | None,
    notes: str = "",
) -> MemoOutRecord:
    if item.status == CollectionItem.Status.SOLD:
        raise DealerConflict("A sold item cannot go out on memo.")
    if item.ownership_type != OWNERSHIP.OWNED:
        raise DealerConflict("Item is already consigned or out on memo.")
    item.ownership_type = OWNERSHIP.MEMO_OUT
    item.save(update_fields=["ownership_type", "updated_at"])
    return MemoOutRecord.objects.create(
        workspace=workspace,
        customer=customer,
        item=item,
        item_title=item.title[:200],
        memo_price=memo_price,
        due_date=due_date,
        notes=notes.strip()[:2000],
    )


@transaction.atomic
def return_memo(memo: MemoOutRecord) -> MemoOutRecord:
    memo = MemoOutRecord.objects.select_for_update().get(pk=memo.pk)
    if memo.status != MemoOutRecord.Status.OUT:
        raise DealerConflict("Memo is not currently out.")
    memo.status = MemoOutRecord.Status.RETURNED
    memo.returned_at = timezone.now()
    memo.save()
    if memo.item is not None:
        memo.item.ownership_type = OWNERSHIP.OWNED
        memo.item.save(update_fields=["ownership_type", "updated_at"])
    return memo


@transaction.atomic
def invoice_memo(memo: MemoOutRecord, *, sold_price: Decimal, sold_date: date | None = None) -> MemoOutRecord:
    """Convert a memo into a sale (caller has already enforced the police hold)."""
    memo = MemoOutRecord.objects.select_for_update().get(pk=memo.pk)
    if memo.status != MemoOutRecord.Status.OUT:
        raise DealerConflict("Memo is not currently out.")
    if sold_price <= 0:
        raise DealerValidationError("sold_price must be greater than 0.")
    memo.status = MemoOutRecord.Status.INVOICED
    memo.invoiced_at = timezone.now()
    memo.sold_price = money(sold_price)
    memo.save()
    item = memo.item
    if item is not None:
        item.ownership_type = OWNERSHIP.OWNED
        item.status = CollectionItem.Status.SOLD
        item.sold_price = money(sold_price)
        item.sold_date = sold_date or timezone.localdate()
        item.save(update_fields=["ownership_type", "status", "sold_price", "sold_date", "updated_at"])
    return memo


def overdue_memos(workspace: Workspace, *, today: date | None = None):
    today = today or timezone.localdate()
    return MemoOutRecord.objects.filter(
        workspace=workspace, status=MemoOutRecord.Status.OUT, due_date__lt=today
    ).select_related("customer")


# ---------------------------------------------------------------------------
# CRM: resale certificates
# ---------------------------------------------------------------------------


def certificate_alert(cert: ResaleCertificate, *, today: date | None = None) -> str | None:
    """`EXEMPT_CERT_EXPIRED`, `EXEMPT_CERT_EXPIRING` (<= 30 days) or None."""
    if cert.expires_at is None:
        return None
    today = today or timezone.localdate()
    if cert.expires_at < today:
        return EXEMPT_CERT_EXPIRED
    window = int(getattr(settings, "DEALER_CERT_EXPIRY_WARNING_DAYS", 30))
    if (cert.expires_at - today).days <= window:
        return EXEMPT_CERT_EXPIRING
    return None


def customer_exempt_alert(customer: CustomerProfile, *, today: date | None = None) -> dict[str, Any]:
    """Worst certificate alert for a customer; `can_apply_exemption` is False when expired/missing."""
    certs = list(customer.certificates.all())
    alerts = [(c, certificate_alert(c, today=today)) for c in certs]
    valid = [c for c, a in alerts if a != EXEMPT_CERT_EXPIRED]
    code = None
    if any(a == EXEMPT_CERT_EXPIRED for _, a in alerts) and not valid:
        code = EXEMPT_CERT_EXPIRED
    elif any(a == EXEMPT_CERT_EXPIRING for _, a in alerts):
        code = EXEMPT_CERT_EXPIRING
    elif any(a == EXEMPT_CERT_EXPIRED for _, a in alerts):
        code = EXEMPT_CERT_EXPIRED
    return {
        "alert": code,
        "can_apply_exemption": bool(valid),
        "certificate_count": len(certs),
    }


def expiring_certificates(workspace: Workspace, *, today: date | None = None) -> list[tuple[ResaleCertificate, str]]:
    today = today or timezone.localdate()
    window = int(getattr(settings, "DEALER_CERT_EXPIRY_WARNING_DAYS", 30))
    qs = ResaleCertificate.objects.filter(
        workspace=workspace, expires_at__isnull=False, expires_at__lte=today + timedelta(days=window)
    ).select_related("customer")
    # The queryset window mirrors `certificate_alert`, so every row yields an alert code.
    return [(cert, certificate_alert(cert, today=today) or EXEMPT_CERT_EXPIRING) for cert in qs]


# ---------------------------------------------------------------------------
# Want-list matcher
# ---------------------------------------------------------------------------

_GRADE_NUM_RE = re.compile(r"(\d{1,3})")
_YEAR_RE = re.compile(r"\b(\d{4})\b")
_YEAR_MINT_RE = re.compile(r"\b\d{4}\s*[-/ ]?\s*([A-Za-z]{1,2})\b")
CRITERIA_KEYS = {
    "series",
    "title_contains",
    "year_min",
    "year_max",
    "mint",
    "grade_min",
    "grade_max",
    "metal_type",
    "weight_min_oz",
    "weight_max_oz",
}


def grade_numeric(grade: str) -> int | None:
    """Sheldon numeric grade from strings like `MS63`, `PR70DCAM`, `AU-55` or `65`."""
    m = _GRADE_NUM_RE.search(grade or "")
    return int(m.group(1)) if m else None


def _item_year(item: CollectionItem) -> int | None:
    m = _YEAR_RE.search(item.year or "") or _YEAR_RE.search(item.title or "")
    return int(m.group(1)) if m else None


def _item_mints(item: CollectionItem) -> set[str]:
    mints = {str(item.mint_mark or "").strip().lower(), str(item.mint_or_refiner or "").strip().lower()}
    m = _YEAR_MINT_RE.search(item.year or "")
    if m:
        mints.add(m.group(1).lower())
    mints.discard("")
    return mints


def normalize_criteria(raw: dict[str, Any]) -> dict[str, Any]:
    """Validate/clean want-list criteria; raises `DealerValidationError` on bad or empty input."""
    out: dict[str, Any] = {}
    for key, value in (raw or {}).items():
        if key not in CRITERIA_KEYS:
            raise DealerValidationError(f"Unknown want-list criterion '{key}'.")
        if value in (None, ""):
            continue
        if key in {"series", "title_contains", "mint"}:
            out[key] = str(value).strip()[:120]
        elif key == "metal_type":
            metal = str(value).strip().upper()
            if metal not in CollectionItem.MetalType.values:
                raise DealerValidationError(f"Invalid metal_type '{value}'.")
            out[key] = metal
        elif key in {"year_min", "year_max", "grade_min", "grade_max"}:
            try:
                out[key] = int(value)
            except (TypeError, ValueError) as exc:
                raise DealerValidationError(f"'{key}' must be an integer.") from exc
        else:
            try:
                out[key] = str(Decimal(str(value)))
            except Exception as exc:  # noqa: BLE001
                raise DealerValidationError(f"'{key}' must be a number.") from exc
    out = {k: v for k, v in out.items() if v not in ("", None)}
    if not out:
        raise DealerValidationError("A want list needs at least one criterion.")
    if "year_min" in out and "year_max" in out and out["year_min"] > out["year_max"]:
        raise DealerValidationError("year_min cannot exceed year_max.")
    if "grade_min" in out and "grade_max" in out and out["grade_min"] > out["grade_max"]:
        raise DealerValidationError("grade_min cannot exceed grade_max.")
    return out


def criteria_match(criteria: dict[str, Any], item: CollectionItem) -> bool:
    if not criteria:
        return False
    if "series" in criteria:
        wanted = str(criteria["series"]).lower()
        if wanted not in (item.series or "").lower() and wanted not in (item.title or "").lower():
            return False
    if "title_contains" in criteria and str(criteria["title_contains"]).lower() not in (item.title or "").lower():
        return False
    year = _item_year(item)
    if "year_min" in criteria and (year is None or year < int(criteria["year_min"])):
        return False
    if "year_max" in criteria and (year is None or year > int(criteria["year_max"])):
        return False
    if "mint" in criteria and str(criteria["mint"]).strip().lower() not in _item_mints(item):
        return False
    if "grade_min" in criteria or "grade_max" in criteria:
        grade = grade_numeric(item.grade)
        if grade is None:
            return False
        if "grade_min" in criteria and grade < int(criteria["grade_min"]):
            return False
        if "grade_max" in criteria and grade > int(criteria["grade_max"]):
            return False
    if "metal_type" in criteria and item.metal_type != criteria["metal_type"]:
        return False
    if "weight_min_oz" in criteria and item.fine_troy_oz < Decimal(str(criteria["weight_min_oz"])):
        return False
    if "weight_max_oz" in criteria and item.fine_troy_oz > Decimal(str(criteria["weight_max_oz"])):
        return False
    return True


class WantListMatcherService:
    """Evaluates active customer want lists against a newly scanned, bought or imported item."""

    ELIGIBLE_STATUSES = (
        CollectionItem.Status.IN_COLLECTION,
        CollectionItem.Status.FOR_SALE,
        CollectionItem.Status.FOR_TRADE,
    )

    @classmethod
    def match_item(cls, item: CollectionItem) -> list[dict[str, Any]]:
        if item.status not in cls.ELIGIBLE_STATUSES or item.ownership_type == OWNERSHIP.MEMO_OUT:
            return []
        wants = list(
            CustomerWantListItem.objects.filter(
                workspace_id=item.workspace_id, is_active=True, reserved_item__isnull=True
            ).select_related("customer")
        )
        if not wants:
            return []
        matches = []
        matched_ids = []
        for want in wants:
            if not criteria_match(want.criteria_json or {}, item):
                continue
            matched_ids.append(want.id)
            within = want.max_price is None or item.market_value_unit <= 0 or item.market_value_unit <= want.max_price
            matches.append(
                {
                    "want_list_id": str(want.id),
                    "customer_id": str(want.customer_id),
                    "customer_name": want.customer.name,
                    "customer_phone": want.customer.phone,
                    "customer_email": want.customer.email,
                    "max_price": str(want.max_price) if want.max_price is not None else None,
                    "within_budget": bool(within),
                    "item_id": str(item.id),
                    "item_title": item.title,
                    "notes": want.notes,
                }
            )
        if matched_ids:
            CustomerWantListItem.objects.filter(id__in=matched_ids).update(last_matched_at=timezone.now())
        return matches

    @classmethod
    def scan_workspace(cls, workspace: Workspace) -> list[dict[str, Any]]:
        """Re-run matching across the vault's currently available inventory."""
        items = CollectionItem.objects.filter(workspace=workspace, status__in=cls.ELIGIBLE_STATUSES)
        out: list[dict[str, Any]] = []
        for item in items:
            out.extend(cls.match_item(item))
        return out


@transaction.atomic
def reserve_for_want(want: CustomerWantListItem, item: CollectionItem) -> CustomerWantListItem:
    want = CustomerWantListItem.objects.select_for_update().get(pk=want.pk)
    if want.reserved_item_id is not None:
        raise DealerConflict("This want-list entry already has a reserved item.")
    if not criteria_match(want.criteria_json or {}, item):
        raise DealerValidationError("Item does not match this want-list criteria.")
    want.reserved_item = item
    want.reserved_at = timezone.now()
    want.save(update_fields=["reserved_item", "reserved_at"])
    tags = list(item.tags or [])
    tag = f"reserved:{want.customer.name}"[:60]
    if tag not in tags:
        tags.append(tag)
        item.tags = tags
        item.save(update_fields=["tags", "updated_at"])
    return want


# ---------------------------------------------------------------------------
# Alerts digest
# ---------------------------------------------------------------------------


def dealer_alerts(workspace: Workspace, *, today: date | None = None) -> list[dict[str, Any]]:
    today = today or timezone.localdate()
    alerts: list[dict[str, Any]] = []
    for memo in overdue_memos(workspace, today=today):
        alerts.append(
            {
                "code": "MEMO_OVERDUE",
                "severity": "high",
                "message": f"Memo '{memo.item_title}' to {memo.customer.name} was due {memo.due_date.isoformat()}.",
                "ref_id": str(memo.id),
                "days": (today - memo.due_date).days,
            }
        )
    for cert, code in expiring_certificates(workspace, today=today):
        days = (cert.expires_at - today).days if cert.expires_at else 0
        alerts.append(
            {
                "code": code,
                "severity": "high" if code == EXEMPT_CERT_EXPIRED else "medium",
                "message": (
                    f"{cert.customer.name}'s {cert.state_code} resale certificate "
                    f"{'expired' if code == EXEMPT_CERT_EXPIRED else 'expires'} "
                    f"{cert.expires_at.isoformat() if cert.expires_at else ''}."
                ),
                "ref_id": str(cert.id),
                "days": days,
            }
        )
    return alerts
