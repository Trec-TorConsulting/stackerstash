"""Dealer Buy Desk, Consignment/Memo ledgers, Customer CRM and Want Lists (DEALER_PRO / DEDICATED)."""

import base64
import binascii
import io
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.db import transaction
from django.db.models import ProtectedError, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from ninja import File, Form, Query, Router, Schema, Status, UploadedFile
from ninja.errors import HttpError
from PIL import Image

from apps.accounts.auth import WorkspaceAuth, require_editor, require_owner
from apps.accounts.models import record_audit_event, require_dealer_pro
from apps.catalog.holds import assert_not_on_hold
from apps.catalog.models import CollectionItem

from . import services as svc
from .calculator import DEFAULT_PAYOUT_PCTS, LINE_KINDS, BuyDeskError
from .models import (
    BuyTicket,
    ConsignmentAgreement,
    CustomerProfile,
    CustomerWantListItem,
    MemoOutRecord,
    ResaleCertificate,
)
from .privacy import (
    MAX_PRIVATE_BLOB_BYTES,
    content_type_for,
    parse_aamva_barcode,
    read_private_blob,
    store_private_blob,
)

dealer_router = Router(tags=["Dealer"], auth=WorkspaceAuth())

MAX_LIST = 500


# ---------------------------------------------------------------------------
# Gating helpers
# ---------------------------------------------------------------------------


def _gate(request, feature: str) -> None:
    """OWNER/EDITOR in the vault AND the vault owner's plan includes the Dealer Suite (HTTP 402 otherwise)."""
    require_editor(request)
    require_dealer_pro(request.workspace.owner, feature=feature)


def _wrap(fn, *args, **kwargs):
    """Translate service-layer errors to HTTP errors."""
    try:
        return fn(*args, **kwargs)
    except svc.DealerConflict as exc:
        raise HttpError(409, str(exc)) from exc
    except (svc.DealerValidationError, BuyDeskError) as exc:
        raise HttpError(400, str(exc)) from exc


def _customer_or_404(request, customer_id: UUID) -> CustomerProfile:
    return get_object_or_404(CustomerProfile, id=customer_id, workspace=request.workspace)


def _item_or_404(request, item_id: UUID) -> CollectionItem:
    return get_object_or_404(CollectionItem, id=item_id, workspace=request.workspace)


def _decode_data_url(data_url: str) -> tuple[bytes, str]:
    """Decode `data:image/png;base64,...` (or raw base64) into `(bytes, ext)`, validating the image."""
    ext = "png"
    payload = data_url.strip()
    if payload.startswith("data:"):
        header, _, payload = payload.partition(",")
        mime = header[5:].split(";")[0].lower()
        ext = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "application/pdf": "pdf"}.get(
            mime, ""
        )
        if not ext:
            raise HttpError(400, "Unsupported attachment type.")
    try:
        raw = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HttpError(400, "Attachment is not valid base64.") from exc
    return _validate_blob(raw, ext)


def _validate_blob(raw: bytes, ext: str) -> tuple[bytes, str]:
    if not raw:
        raise HttpError(400, "Attachment is empty.")
    if len(raw) > MAX_PRIVATE_BLOB_BYTES:
        raise HttpError(400, "Attachment exceeds 10 MB size limit.")
    if ext != "pdf":
        try:
            with Image.open(io.BytesIO(raw)) as img:
                img.verify()
        except Exception as exc:  # noqa: BLE001
            raise HttpError(400, f"Invalid or unsupported image file: {exc}") from exc
    elif not raw.startswith(b"%PDF"):
        raise HttpError(400, "Invalid PDF file.")
    return raw, ext


def _read_upload(file: UploadedFile) -> tuple[bytes, str]:
    if getattr(file, "size", None) is not None and file.size > MAX_PRIVATE_BLOB_BYTES:
        raise HttpError(400, "Uploaded file exceeds 10 MB size limit.")
    file.seek(0)
    raw = file.read(MAX_PRIVATE_BLOB_BYTES + 1)
    name = (getattr(file, "name", "") or "").lower()
    ext = name.rsplit(".", 1)[-1] if "." in name else ""
    if ext not in {"jpg", "jpeg", "png", "webp", "pdf"}:
        ext = "pdf" if raw.startswith(b"%PDF") else "jpg"
    return _validate_blob(raw, ext)


def _stream_private(request, path: str, *, action: str, target_model: str, target_id) -> HttpResponse:
    """Decrypt and stream a private blob to an authorized caller with an audit-log entry."""
    if not path:
        raise HttpError(404, "No file on record.")
    try:
        raw = read_private_blob(path)
    except Exception as exc:  # noqa: BLE001
        raise HttpError(404, "File is no longer available.") from exc
    record_audit_event(
        action=action,
        actor=request.user,
        target_model=target_model,
        target_id=str(target_id),
        workspace_id=request.workspace.id,
        request=request,
    )
    resp = HttpResponse(raw, content_type=content_type_for(path))
    resp["Cache-Control"] = "private, no-store"
    resp["Content-Disposition"] = "inline"
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class SettingsOut(Schema):
    payout_pcts: dict[str, Decimal]
    default_payout_pcts: dict[str, Decimal]
    default_hold_days: int
    id_retention_days: int
    line_kinds: list[str]


class SettingsIn(Schema):
    payout_pcts: dict[str, Decimal] | None = None
    default_hold_days: int | None = None
    id_retention_days: int | None = None


class BuyLineIn(Schema):
    kind: str
    title: str = ""
    quantity: int = 1
    payout_pct: Decimal | None = None
    karat: int | None = None
    weight_g: Decimal | None = None
    silver_type: str | None = None
    face_value: Decimal | None = None
    x_face: Decimal | None = None
    metal_type: str | None = None
    fine_troy_oz: Decimal | None = None
    weight_value: Decimal | None = None
    weight_unit: str | None = None
    purity: Decimal | None = None
    category: str | None = None
    bid_value: Decimal | None = None
    series: str | None = None
    year: str | None = None
    mint_mark: str | None = None
    grade: str | None = None
    grading_service: str | None = None
    cert_number: str | None = None


class CalculateIn(Schema):
    lines: list[BuyLineIn]
    trade_in_offset: Decimal = Decimal("0")


class PricedLineOut(Schema):
    kind: str
    description: str
    quantity: int
    base_value: Decimal
    payout_pct: Decimal | None
    payout: Decimal
    detail: dict[str, Any]


class CalculateOut(Schema):
    lines: list[PricedLineOut]
    subtotal: Decimal
    trade_in_offset: Decimal
    total_payout: Decimal
    spot_prices: dict[str, Decimal]


class CustomerInlineIn(Schema):
    name: str
    phone: str = ""
    email: str = ""
    customer_type: str = CustomerProfile.CustomerType.SELLER


class BuyTicketIn(Schema):
    lines: list[BuyLineIn]
    customer_id: UUID | None = None
    customer: CustomerInlineIn | None = None
    trade_in_offset: Decimal = Decimal("0")
    payment_method: str = ""
    hold_days: int | None = None
    id_barcode_raw: str = ""
    dl_number_last4: str = ""
    id_photo_data_url: str = ""
    signature_data_url: str = ""
    notes: str = ""


class WantMatchOut(Schema):
    want_list_id: UUID
    customer_id: UUID
    customer_name: str
    customer_phone: str
    customer_email: str
    max_price: Decimal | None
    within_budget: bool
    item_id: UUID
    item_title: str
    notes: str


class BuyTicketLineOut(Schema):
    id: UUID
    item_id: UUID | None
    kind: str
    description: str
    payout_pct: Decimal | None
    base_value: Decimal
    payout: Decimal
    detail: dict[str, Any]


class BuyTicketOut(Schema):
    id: UUID
    customer_id: UUID | None
    customer_name: str
    subtotal: Decimal
    trade_in_offset: Decimal
    total_payout: Decimal
    payment_method: str
    hold_days: int
    hold_until: datetime | None
    has_id_photo: bool
    has_signature: bool
    compliance_complete: bool
    id_metadata: dict[str, Any]
    id_purged_at: datetime | None
    notes: str
    created_at: datetime
    lines: list[BuyTicketLineOut]
    want_list_matches: list[WantMatchOut] = []


class BarcodeIn(Schema):
    barcode_raw: str


class CertificateOut(Schema):
    id: UUID
    customer_id: UUID
    state_code: str
    cert_number: str
    expires_at: date | None
    has_document: bool
    alert: str | None
    created_at: datetime


class CertificateIn(Schema):
    state_code: str
    cert_number: str
    expires_at: date | None = None


class CustomerIn(Schema):
    name: str
    phone: str = ""
    email: str = ""
    customer_type: str = CustomerProfile.CustomerType.BUYER
    dl_number_last4: str = ""
    notes: str = ""


class CustomerPatch(Schema):
    name: str | None = None
    phone: str | None = None
    email: str | None = None
    customer_type: str | None = None
    dl_number_last4: str | None = None
    notes: str | None = None


class CustomerOut(Schema):
    id: UUID
    name: str
    phone: str
    email: str
    customer_type: str
    dl_number_last4: str
    has_id_photo: bool
    notes: str
    exempt_alert: str | None
    can_apply_exemption: bool
    certificate_count: int
    created_at: datetime


class HistoryRowOut(Schema):
    kind: str
    id: UUID
    label: str
    amount: Decimal | None
    status: str
    at: datetime


class CustomerDetailOut(CustomerOut):
    certificates: list[CertificateOut]
    history: list[HistoryRowOut]
    want_list_count: int


class ExemptionCheckOut(Schema):
    alert: str | None
    can_apply_exemption: bool
    certificate_count: int


class ConsignmentIn(Schema):
    customer_id: UUID
    item_id: UUID
    commission_pct: Decimal | None = None
    flat_fee: Decimal | None = None
    reserve_price: Decimal | None = None
    notes: str = ""


class ConsignmentSellIn(Schema):
    sale_price: Decimal
    sold_date: date | None = None
    allow_below_reserve: bool = False
    hold_override_reason: str | None = None


class ConsignmentOut(Schema):
    id: UUID
    customer_id: UUID
    customer_name: str
    item_id: UUID | None
    item_title: str
    commission_pct: Decimal | None
    flat_fee: Decimal | None
    reserve_price: Decimal | None
    status: str
    sale_price: Decimal | None
    sold_at: datetime | None
    dealer_commission: Decimal | None
    net_due_consignor: Decimal | None
    settled_at: datetime | None
    settlement_method: str
    settlement_reference: str
    created_at: datetime


class ConsignmentQuery(Schema):
    status: str | None = None
    customer_id: UUID | None = None


class StatementQuery(Schema):
    customer_id: UUID | None = None
    consignment_id: UUID | None = None
    format: str = "csv"
    include_settled: bool = False


class SettleIn(Schema):
    consignment_ids: list[UUID]
    payment_method: str = ""
    reference: str = ""


class MemoIn(Schema):
    customer_id: UUID
    item_id: UUID
    due_date: date
    memo_price: Decimal | None = None
    notes: str = ""


class MemoInvoiceIn(Schema):
    sold_price: Decimal
    sold_date: date | None = None
    hold_override_reason: str | None = None


class MemoOut(Schema):
    id: UUID
    customer_id: UUID
    customer_name: str
    item_id: UUID | None
    item_title: str
    memo_price: Decimal | None
    due_date: date
    sight_seen: bool
    status: str
    is_overdue: bool
    days_overdue: int
    returned_at: datetime | None
    invoiced_at: datetime | None
    sold_price: Decimal | None
    created_at: datetime


class WantListIn(Schema):
    customer_id: UUID
    criteria: dict[str, Any]
    max_price: Decimal | None = None
    notes: str = ""


class WantListPatch(Schema):
    criteria: dict[str, Any] | None = None
    max_price: Decimal | None = None
    is_active: bool | None = None
    notes: str | None = None


class WantListOut(Schema):
    id: UUID
    customer_id: UUID
    customer_name: str
    criteria: dict[str, Any]
    max_price: Decimal | None
    is_active: bool
    notes: str
    reserved_item_id: UUID | None
    reserved_at: datetime | None
    last_matched_at: datetime | None
    created_at: datetime


class ReserveIn(Schema):
    item_id: UUID


class AlertOut(Schema):
    code: str
    severity: str
    message: str
    ref_id: str
    days: int


class ReleaseHoldIn(Schema):
    reason: str


class ReleaseHoldOut(Schema):
    item_id: UUID
    hold_until: datetime | None


# ---------------------------------------------------------------------------
# Serializers
# ---------------------------------------------------------------------------


def _cert_out(cert: ResaleCertificate) -> CertificateOut:
    return CertificateOut(
        id=cert.id,
        customer_id=cert.customer_id,
        state_code=cert.state_code,
        cert_number=cert.cert_number,
        expires_at=cert.expires_at,
        has_document=bool(cert.document_path),
        alert=svc.certificate_alert(cert),
        created_at=cert.created_at,
    )


def _customer_out(customer: CustomerProfile) -> CustomerOut:
    exempt = svc.customer_exempt_alert(customer)
    return CustomerOut(
        id=customer.id,
        name=customer.name,
        phone=customer.phone,
        email=customer.email,
        customer_type=customer.customer_type,
        dl_number_last4=customer.dl_number_last4,
        has_id_photo=bool(customer.id_photo_path),
        notes=customer.notes,
        exempt_alert=exempt["alert"],
        can_apply_exemption=exempt["can_apply_exemption"],
        certificate_count=exempt["certificate_count"],
        created_at=customer.created_at,
    )


def _ticket_out(ticket: BuyTicket, matches: list[dict[str, Any]] | None = None) -> BuyTicketOut:
    lines = list(ticket.lines.all())
    return BuyTicketOut(
        id=ticket.id,
        customer_id=ticket.customer_id,
        customer_name=ticket.customer.name if ticket.customer else "",
        subtotal=ticket.subtotal,
        trade_in_offset=ticket.trade_in_offset,
        total_payout=ticket.total_payout,
        payment_method=ticket.payment_method,
        hold_days=ticket.hold_days,
        hold_until=ticket.hold_until,
        has_id_photo=bool(ticket.id_photo_path),
        has_signature=bool(ticket.signature_path),
        compliance_complete=bool(ticket.id_photo_path or ticket.id_metadata) and bool(ticket.signature_path),
        id_metadata=ticket.id_metadata or {},
        id_purged_at=ticket.id_purged_at,
        notes=ticket.notes,
        created_at=ticket.created_at,
        lines=[
            BuyTicketLineOut(
                id=ln.id,
                item_id=ln.item_id,
                kind=ln.kind,
                description=ln.description,
                payout_pct=ln.payout_pct,
                base_value=ln.base_value,
                payout=ln.payout,
                detail=ln.detail,
            )
            for ln in lines
        ],
        want_list_matches=[WantMatchOut(**m) for m in (matches or [])],
    )


def _consignment_out(a: ConsignmentAgreement) -> ConsignmentOut:
    return ConsignmentOut(
        id=a.id,
        customer_id=a.customer_id,
        customer_name=a.customer.name,
        item_id=a.item_id,
        item_title=a.item_title,
        commission_pct=a.commission_pct,
        flat_fee=a.flat_fee,
        reserve_price=a.reserve_price,
        status=a.status,
        sale_price=a.sale_price,
        sold_at=a.sold_at,
        dealer_commission=a.dealer_commission,
        net_due_consignor=a.net_due_consignor,
        settled_at=a.settled_at,
        settlement_method=a.settlement_method,
        settlement_reference=a.settlement_reference,
        created_at=a.created_at,
    )


def _memo_out(m: MemoOutRecord, today: date | None = None) -> MemoOut:
    today = today or timezone.localdate()
    overdue = m.status == MemoOutRecord.Status.OUT and m.due_date < today
    return MemoOut(
        id=m.id,
        customer_id=m.customer_id,
        customer_name=m.customer.name,
        item_id=m.item_id,
        item_title=m.item_title,
        memo_price=m.memo_price,
        due_date=m.due_date,
        sight_seen=m.sight_seen,
        status=m.status,
        is_overdue=overdue,
        days_overdue=(today - m.due_date).days if overdue else 0,
        returned_at=m.returned_at,
        invoiced_at=m.invoiced_at,
        sold_price=m.sold_price,
        created_at=m.created_at,
    )


def _want_out(w: CustomerWantListItem) -> WantListOut:
    return WantListOut(
        id=w.id,
        customer_id=w.customer_id,
        customer_name=w.customer.name,
        criteria=w.criteria_json or {},
        max_price=w.max_price,
        is_active=w.is_active,
        notes=w.notes,
        reserved_item_id=w.reserved_item_id,
        reserved_at=w.reserved_at,
        last_matched_at=w.last_matched_at,
        created_at=w.created_at,
    )


# ---------------------------------------------------------------------------
# Settings & calculator
# ---------------------------------------------------------------------------


def _settings_out(workspace) -> SettingsOut:
    row = svc.get_dealer_settings(workspace)
    return SettingsOut(
        payout_pcts=svc.effective_payout_pcts(workspace),
        default_payout_pcts=DEFAULT_PAYOUT_PCTS,
        default_hold_days=row.default_hold_days,
        id_retention_days=svc.effective_retention_days(row),
        line_kinds=list(LINE_KINDS),
    )


@dealer_router.get("/settings", response=SettingsOut)
def get_settings(request):
    _gate(request, "The Dealer Buy Desk")
    return _settings_out(request.workspace)


@dealer_router.put("/settings", response=SettingsOut)
def update_settings(request, payload: SettingsIn):
    _gate(request, "The Dealer Buy Desk")
    require_owner(request)
    row = svc.get_dealer_settings(request.workspace)
    if payload.payout_pcts is not None:
        cleaned: dict[str, str] = {}
        for key, pct in payload.payout_pcts.items():
            if key.upper() not in DEFAULT_PAYOUT_PCTS:
                raise HttpError(400, f"Unknown payout key '{key}'.")
            if pct < 0 or pct > 200:
                raise HttpError(400, "Payout percentages must be between 0 and 200.")
            cleaned[key.upper()] = str(pct)
        row.payout_pcts = cleaned
    if payload.default_hold_days is not None:
        if not 0 <= payload.default_hold_days <= 365:
            raise HttpError(400, "default_hold_days must be between 0 and 365.")
        row.default_hold_days = payload.default_hold_days
    if payload.id_retention_days is not None:
        if not 0 <= payload.id_retention_days <= 3650:
            raise HttpError(400, "id_retention_days must be between 0 and 3650.")
        row.id_retention_days = payload.id_retention_days
    row.save()
    return _settings_out(request.workspace)


@dealer_router.post("/buy-desk/calculate", response=CalculateOut)
def calculate(request, payload: CalculateIn):
    """Preview a ticket at live spot without creating anything."""
    _gate(request, "The Dealer Buy Desk")
    result = _wrap(
        svc.calculate_ticket,
        request.workspace,
        [ln.dict(exclude_none=True) for ln in payload.lines],
        trade_in_offset=payload.trade_in_offset,
    )
    from apps.valuation.services import get_latest_spot_map

    return CalculateOut(
        lines=[PricedLineOut(**svc.serialize_priced_line(p)) for p in result["lines"]],
        subtotal=result["subtotal"],
        trade_in_offset=result["trade_in_offset"],
        total_payout=result["total_payout"],
        spot_prices=get_latest_spot_map(),
    )


# ---------------------------------------------------------------------------
# Buy tickets
# ---------------------------------------------------------------------------


@dealer_router.get("/buy-tickets", response=list[BuyTicketOut])
def list_buy_tickets(request, customer_id: UUID | None = None, limit: int = Query(100, ge=1, le=MAX_LIST)):
    _gate(request, "The Dealer Buy Desk")
    qs = BuyTicket.objects.filter(workspace=request.workspace).select_related("customer").prefetch_related("lines")
    if customer_id:
        qs = qs.filter(customer_id=customer_id)
    return [_ticket_out(t) for t in qs[:limit]]


@dealer_router.post("/buy-tickets", response={201: BuyTicketOut})
@transaction.atomic
def create_buy_ticket(request, payload: BuyTicketIn):
    _gate(request, "The Dealer Buy Desk")
    workspace = request.workspace

    customer: CustomerProfile | None = None
    if payload.customer_id is not None:
        customer = _customer_or_404(request, payload.customer_id)
    elif payload.customer is not None:
        name = payload.customer.name.strip()
        if not name:
            raise HttpError(400, "Seller name is required.")
        ctype = payload.customer.customer_type
        if ctype not in CustomerProfile.CustomerType.values:
            raise HttpError(400, f"Invalid customer_type: {ctype}")
        customer = CustomerProfile.objects.create(
            workspace=workspace,
            name=name[:200],
            phone=payload.customer.phone.strip()[:40],
            email=payload.customer.email.strip()[:254],
            customer_type=ctype,
        )

    id_metadata: dict[str, Any] = {}
    if payload.id_barcode_raw:
        id_metadata = parse_aamva_barcode(payload.id_barcode_raw)
        if not id_metadata:
            raise HttpError(400, "Driver's license barcode could not be parsed.")
    last4 = (payload.dl_number_last4 or id_metadata.get("dl_number_last4", ""))[-4:]
    if last4:
        id_metadata["dl_number_last4"] = last4

    ticket, _items, matches = _wrap(
        svc.create_buy_ticket,
        workspace=workspace,
        user=request.user,
        lines=[ln.dict(exclude_none=True) for ln in payload.lines],
        customer=customer,
        trade_in_offset=payload.trade_in_offset,
        payment_method=payload.payment_method,
        hold_days=payload.hold_days,
        id_metadata=id_metadata,
        notes=payload.notes,
    )

    updates: list[str] = []
    if payload.id_photo_data_url:
        raw, ext = _decode_data_url(payload.id_photo_data_url)
        ticket.id_photo_path = store_private_blob(workspace.id, raw, ext, kind="id")
        updates.append("id_photo_path")
    if payload.signature_data_url:
        raw, ext = _decode_data_url(payload.signature_data_url)
        ticket.signature_path = store_private_blob(workspace.id, raw, ext, kind="signature")
        updates.append("signature_path")
    if updates:
        ticket.save(update_fields=updates)
    if customer is not None and (last4 or ticket.id_photo_path):
        if last4:
            customer.dl_number_last4 = last4
        if ticket.id_photo_path:
            customer.id_photo_path = ticket.id_photo_path
        if id_metadata:
            customer.id_metadata = id_metadata
        customer.save()

    record_audit_event(
        action="dealer.buy_ticket.created",
        actor=request.user,
        target_model="BuyTicket",
        target_id=str(ticket.id),
        workspace_id=workspace.id,
        diff={"total_payout": str(ticket.total_payout), "lines": len(payload.lines), "hold_days": ticket.hold_days},
        request=request,
    )
    if request.headers.get("X-Staff-Token"):
        from apps.pos.staff import log_staff_action, staff_from_request

        log_staff_action(
            workspace,
            staff_from_request(request),
            action="buy_desk.ticket_created",
            target_id=ticket.id,
            before=None,
            after={"total_payout": str(ticket.total_payout), "lines": len(payload.lines)},
        )
    ticket = BuyTicket.objects.select_related("customer").prefetch_related("lines").get(pk=ticket.pk)
    return Status(201, _ticket_out(ticket, matches))


@dealer_router.post("/buy-tickets/parse-barcode", response=dict[str, str])
def parse_barcode(request, payload: BarcodeIn):
    """Parse a scanned PDF417 driver's-license payload (keeps only the license's last four)."""
    _gate(request, "The Dealer Buy Desk")
    meta = parse_aamva_barcode(payload.barcode_raw)
    if not meta:
        raise HttpError(400, "Driver's license barcode could not be parsed.")
    return meta


@dealer_router.get("/buy-tickets/{ticket_id}", response=BuyTicketOut)
def get_buy_ticket(request, ticket_id: UUID):
    _gate(request, "The Dealer Buy Desk")
    ticket = get_object_or_404(
        BuyTicket.objects.select_related("customer").prefetch_related("lines"),
        id=ticket_id,
        workspace=request.workspace,
    )
    return _ticket_out(ticket)


def _attach_blob(request, ticket_id: UUID, file: UploadedFile, *, field: str, kind: str) -> BuyTicketOut:
    _gate(request, "The Dealer Buy Desk")
    ticket = get_object_or_404(BuyTicket, id=ticket_id, workspace=request.workspace)
    if ticket.id_purged_at is not None:
        raise HttpError(409, "ID records for this ticket were purged after the retention period.")
    raw, ext = _read_upload(file)
    old = getattr(ticket, field)
    setattr(ticket, field, store_private_blob(request.workspace.id, raw, ext, kind=kind))
    ticket.save(update_fields=[field])
    if old:
        from .privacy import delete_private_blob

        delete_private_blob(old)
    if field == "id_photo_path" and ticket.customer_id:
        CustomerProfile.objects.filter(id=ticket.customer_id).update(id_photo_path=ticket.id_photo_path)
    record_audit_event(
        action=f"dealer.buy_ticket.{kind}_uploaded",
        actor=request.user,
        target_model="BuyTicket",
        target_id=str(ticket.id),
        workspace_id=request.workspace.id,
        request=request,
    )
    ticket = BuyTicket.objects.select_related("customer").prefetch_related("lines").get(pk=ticket.pk)
    return _ticket_out(ticket)


@dealer_router.post("/buy-tickets/{ticket_id}/id-photo", response=BuyTicketOut)
def upload_id_photo(request, ticket_id: UUID, file: UploadedFile = File(...), barcode_raw: str = Form("")):
    meta: dict[str, str] = {}
    if barcode_raw:
        meta = parse_aamva_barcode(barcode_raw)
        if not meta:
            raise HttpError(400, "Driver's license barcode could not be parsed.")
    out = _attach_blob(request, ticket_id, file, field="id_photo_path", kind="id")
    if meta:
        BuyTicket.objects.filter(id=ticket_id, workspace=request.workspace).update(id_metadata=meta)
        out = _ticket_out(
            BuyTicket.objects.select_related("customer").prefetch_related("lines").get(id=ticket_id)
        )
    return out


@dealer_router.post("/buy-tickets/{ticket_id}/signature", response=BuyTicketOut)
def upload_signature(request, ticket_id: UUID, file: UploadedFile = File(...)):
    return _attach_blob(request, ticket_id, file, field="signature_path", kind="signature")


@dealer_router.get("/buy-tickets/{ticket_id}/id-photo")
def download_id_photo(request, ticket_id: UUID):
    _gate(request, "The Dealer Buy Desk")
    ticket = get_object_or_404(BuyTicket, id=ticket_id, workspace=request.workspace)
    return _stream_private(
        request,
        ticket.id_photo_path,
        action="dealer.seller_id.viewed",
        target_model="BuyTicket",
        target_id=ticket.id,
    )


@dealer_router.get("/buy-tickets/{ticket_id}/signature")
def download_signature(request, ticket_id: UUID):
    _gate(request, "The Dealer Buy Desk")
    ticket = get_object_or_404(BuyTicket, id=ticket_id, workspace=request.workspace)
    return _stream_private(
        request,
        ticket.signature_path,
        action="dealer.signature.viewed",
        target_model="BuyTicket",
        target_id=ticket.id,
    )


@dealer_router.post("/items/{item_id}/release-hold", response=ReleaseHoldOut)
@transaction.atomic
def release_hold(request, item_id: UUID, payload: ReleaseHoldIn):
    """Vault OWNER clears a police hold early; requires an audit reason."""
    _gate(request, "The Dealer Buy Desk")
    require_owner(request)
    reason = payload.reason.strip()
    if not reason:
        raise HttpError(400, "An audit reason is required to release a police hold.")
    item = _item_or_404(request, item_id)
    previous = item.hold_until
    item.hold_until = None
    item.save(update_fields=["hold_until", "updated_at"])
    record_audit_event(
        action="dealer.hold_released",
        actor=request.user,
        target_model="CollectionItem",
        target_id=str(item.id),
        workspace_id=request.workspace.id,
        diff={"reason": reason[:500], "previous_hold_until": previous.isoformat() if previous else None},
        request=request,
    )
    return ReleaseHoldOut(item_id=item.id, hold_until=None)


# ---------------------------------------------------------------------------
# Customers & certificates
# ---------------------------------------------------------------------------


@dealer_router.get("/customers", response=list[CustomerOut])
def list_customers(
    request,
    q: str | None = None,
    customer_type: str | None = None,
    limit: int = Query(200, ge=1, le=MAX_LIST),
):
    _gate(request, "The Customer CRM")
    qs = CustomerProfile.objects.filter(workspace=request.workspace).prefetch_related("certificates")
    if customer_type:
        qs = qs.filter(customer_type=customer_type)
    if q:
        term = q.strip()
        qs = qs.filter(Q(name__icontains=term) | Q(email__icontains=term) | Q(phone__icontains=term))
    return [_customer_out(c) for c in qs[:limit]]


def _validate_customer_fields(data: dict[str, Any]) -> None:
    if "customer_type" in data and data["customer_type"] not in CustomerProfile.CustomerType.values:
        raise HttpError(400, f"Invalid customer_type: {data['customer_type']}")
    if "name" in data and not (data["name"] or "").strip():
        raise HttpError(400, "name is required.")
    if data.get("dl_number_last4") and len(data["dl_number_last4"]) > 4:
        raise HttpError(400, "Only the last 4 characters of an ID number may be stored.")


@dealer_router.post("/customers", response={201: CustomerOut})
def create_customer(request, payload: CustomerIn):
    _gate(request, "The Customer CRM")
    data = payload.dict()
    _validate_customer_fields(data)
    customer = CustomerProfile.objects.create(workspace=request.workspace, **{**data, "name": data["name"].strip()})
    return Status(201, _customer_out(customer))


def _history(customer: CustomerProfile) -> list[HistoryRowOut]:
    rows: list[HistoryRowOut] = []
    for t in BuyTicket.objects.filter(customer=customer)[:50]:
        rows.append(
            HistoryRowOut(kind="BUY_TICKET", id=t.id, label="Buy ticket", amount=t.total_payout, status="PAID", at=t.created_at)
        )
    for c in ConsignmentAgreement.objects.filter(customer=customer)[:50]:
        rows.append(
            HistoryRowOut(
                kind="CONSIGNMENT", id=c.id, label=c.item_title, amount=c.sale_price, status=c.status, at=c.created_at
            )
        )
    for m in MemoOutRecord.objects.filter(customer=customer)[:50]:
        rows.append(
            HistoryRowOut(kind="MEMO", id=m.id, label=m.item_title, amount=m.memo_price, status=m.status, at=m.created_at)
        )
    rows.sort(key=lambda r: r.at, reverse=True)
    return rows


@dealer_router.get("/customers/{customer_id}", response=CustomerDetailOut)
def get_customer(request, customer_id: UUID):
    _gate(request, "The Customer CRM")
    customer = get_object_or_404(
        CustomerProfile.objects.prefetch_related("certificates"), id=customer_id, workspace=request.workspace
    )
    base = _customer_out(customer)
    return CustomerDetailOut(
        **base.dict(),
        certificates=[_cert_out(c) for c in customer.certificates.all()],
        history=_history(customer),
        want_list_count=customer.want_list_items.filter(is_active=True).count(),
    )


@dealer_router.patch("/customers/{customer_id}", response=CustomerOut)
def update_customer(request, customer_id: UUID, payload: CustomerPatch):
    _gate(request, "The Customer CRM")
    customer = _customer_or_404(request, customer_id)
    data = payload.dict(exclude_unset=True)
    _validate_customer_fields(data)
    for key, value in data.items():
        if value is not None:
            setattr(customer, key, value.strip() if isinstance(value, str) and key == "name" else value)
    customer.save()
    return _customer_out(customer)


@dealer_router.delete("/customers/{customer_id}", response={204: None})
def delete_customer(request, customer_id: UUID):
    _gate(request, "The Customer CRM")
    customer = _customer_or_404(request, customer_id)
    try:
        with transaction.atomic():
            customer.delete()
    except ProtectedError as exc:
        raise HttpError(409, "Customer has consignment or memo records and cannot be deleted.") from exc
    return Status(204, None)


@dealer_router.get("/customers/{customer_id}/exemption-check", response=ExemptionCheckOut)
def exemption_check(request, customer_id: UUID):
    """POS hook: surface EXEMPT_CERT_EXPIRING / EXEMPT_CERT_EXPIRED before applying tax exemption."""
    _gate(request, "The Customer CRM")
    customer = _customer_or_404(request, customer_id)
    return ExemptionCheckOut(**svc.customer_exempt_alert(customer))


@dealer_router.post("/customers/{customer_id}/certificates", response={201: CertificateOut})
def create_certificate(request, customer_id: UUID, payload: CertificateIn):
    _gate(request, "The Customer CRM")
    customer = _customer_or_404(request, customer_id)
    state = payload.state_code.strip().upper()
    if len(state) != 2 or not state.isalpha():
        raise HttpError(400, "state_code must be a 2-letter state code.")
    number = payload.cert_number.strip()
    if not number:
        raise HttpError(400, "cert_number is required.")
    cert = ResaleCertificate.objects.create(
        workspace=request.workspace,
        customer=customer,
        state_code=state,
        cert_number=number[:64],
        expires_at=payload.expires_at,
    )
    return Status(201, _cert_out(cert))


@dealer_router.get("/certificates", response=list[CertificateOut])
def list_certificates(request, expiring: bool = False):
    _gate(request, "The Customer CRM")
    if expiring:
        return [_cert_out(c) for c, _ in svc.expiring_certificates(request.workspace)]
    return [_cert_out(c) for c in ResaleCertificate.objects.filter(workspace=request.workspace)[:MAX_LIST]]


@dealer_router.post("/certificates/{cert_id}/document", response=CertificateOut)
def upload_certificate_document(request, cert_id: UUID, file: UploadedFile = File(...)):
    _gate(request, "The Customer CRM")
    cert = get_object_or_404(ResaleCertificate, id=cert_id, workspace=request.workspace)
    raw, ext = _read_upload(file)
    from .privacy import delete_private_blob

    old = cert.document_path
    cert.document_path = store_private_blob(request.workspace.id, raw, ext, kind="resale-cert")
    cert.save(update_fields=["document_path"])
    delete_private_blob(old)
    return _cert_out(cert)


@dealer_router.get("/certificates/{cert_id}/document")
def download_certificate_document(request, cert_id: UUID):
    _gate(request, "The Customer CRM")
    cert = get_object_or_404(ResaleCertificate, id=cert_id, workspace=request.workspace)
    return _stream_private(
        request,
        cert.document_path,
        action="dealer.resale_cert.viewed",
        target_model="ResaleCertificate",
        target_id=cert.id,
    )


@dealer_router.delete("/certificates/{cert_id}", response={204: None})
def delete_certificate(request, cert_id: UUID):
    _gate(request, "The Customer CRM")
    cert = get_object_or_404(ResaleCertificate, id=cert_id, workspace=request.workspace)
    from .privacy import delete_private_blob

    delete_private_blob(cert.document_path)
    cert.delete()
    return Status(204, None)


# ---------------------------------------------------------------------------
# Consignment-In
# ---------------------------------------------------------------------------


@dealer_router.get("/consignments", response=list[ConsignmentOut])
def list_consignments(request, params: Query[ConsignmentQuery], limit: int = Query(200, ge=1, le=MAX_LIST)):
    _gate(request, "Consignment ledgers")
    qs = ConsignmentAgreement.objects.filter(workspace=request.workspace).select_related("customer")
    if params.status:
        qs = qs.filter(status=params.status)
    if params.customer_id:
        qs = qs.filter(customer_id=params.customer_id)
    return [_consignment_out(a) for a in qs[:limit]]


@dealer_router.post("/consignments", response={201: ConsignmentOut})
def create_consignment(request, payload: ConsignmentIn):
    _gate(request, "Consignment ledgers")
    customer = _customer_or_404(request, payload.customer_id)
    item = _item_or_404(request, payload.item_id)
    agreement = _wrap(
        svc.create_consignment,
        workspace=request.workspace,
        customer=customer,
        item=item,
        commission_pct=payload.commission_pct,
        flat_fee=payload.flat_fee,
        reserve_price=payload.reserve_price,
        notes=payload.notes,
    )
    return Status(201, _consignment_out(agreement))


# NOTE: static paths (/consignments/statement, /consignments/settle) precede /consignments/{id}.
@dealer_router.get("/consignments/statement")
def consignor_statement(request, params: Query[StatementQuery]):
    """Itemized Consignor Settlement Statement (CSV or PDF) for one agreement or one consignor."""
    _gate(request, "Consignment ledgers")
    fmt = (params.format or "csv").lower()
    if fmt not in {"csv", "pdf"}:
        raise HttpError(400, "format must be 'csv' or 'pdf'.")
    qs = ConsignmentAgreement.objects.filter(workspace=request.workspace).select_related("customer")
    if params.consignment_id:
        qs = qs.filter(id=params.consignment_id)
    elif params.customer_id:
        statuses = [ConsignmentAgreement.Status.PENDING_SETTLEMENT]
        if params.include_settled:
            statuses.append(ConsignmentAgreement.Status.SETTLED)
        qs = qs.filter(customer_id=params.customer_id, status__in=statuses)
    else:
        raise HttpError(400, "Provide consignment_id or customer_id.")
    rows = [a for a in qs.order_by("sold_at") if a.status in {
        ConsignmentAgreement.Status.PENDING_SETTLEMENT,
        ConsignmentAgreement.Status.SETTLED,
    }]
    if not rows:
        raise HttpError(404, "No sold consignments found for this statement.")
    consignor = rows[0].customer.name
    if fmt == "csv":
        resp = HttpResponse(svc.build_statement_csv(rows), content_type="text/csv")
        resp["Content-Disposition"] = 'attachment; filename="consignor-settlement-statement.csv"'
        return resp
    pdf = svc.build_statement_pdf(rows, shop_name=request.workspace.name, consignor_name=consignor)
    resp = HttpResponse(pdf, content_type="application/pdf")
    resp["Content-Disposition"] = 'attachment; filename="consignor-settlement-statement.pdf"'
    return resp


@dealer_router.post("/consignments/settle", response=list[ConsignmentOut])
def settle(request, payload: SettleIn):
    """Mark sold consignments as paid out to the consignor."""
    _gate(request, "Consignment ledgers")
    rows = _wrap(
        svc.settle_consignments,
        request.workspace,
        list(payload.consignment_ids),
        method=payload.payment_method,
        reference=payload.reference,
    )
    for row in rows:
        record_audit_event(
            action="dealer.consignment.settled",
            actor=request.user,
            target_model="ConsignmentAgreement",
            target_id=str(row.id),
            workspace_id=request.workspace.id,
            diff={"net_due": str(row.net_due_consignor), "method": row.settlement_method},
            request=request,
        )
    return [_consignment_out(ConsignmentAgreement.objects.select_related("customer").get(pk=r.pk)) for r in rows]


@dealer_router.get("/consignments/{consignment_id}", response=ConsignmentOut)
def get_consignment(request, consignment_id: UUID):
    _gate(request, "Consignment ledgers")
    agreement = get_object_or_404(
        ConsignmentAgreement.objects.select_related("customer"), id=consignment_id, workspace=request.workspace
    )
    return _consignment_out(agreement)


@dealer_router.post("/consignments/{consignment_id}/sell", response=ConsignmentOut)
@transaction.atomic
def sell_consignment(request, consignment_id: UUID, payload: ConsignmentSellIn):
    _gate(request, "Consignment ledgers")
    agreement = get_object_or_404(
        ConsignmentAgreement.objects.select_related("customer", "item"),
        id=consignment_id,
        workspace=request.workspace,
    )
    if agreement.item is not None:
        assert_not_on_hold(
            agreement.item, request=request, override_reason=payload.hold_override_reason, action="consignment_sale"
        )
    agreement = _wrap(
        svc.record_consignment_sale,
        agreement,
        sale_price=payload.sale_price,
        sold_date=payload.sold_date,
        allow_below_reserve=payload.allow_below_reserve,
    )
    return _consignment_out(ConsignmentAgreement.objects.select_related("customer").get(pk=agreement.pk))


@dealer_router.post("/consignments/{consignment_id}/return", response=ConsignmentOut)
def return_consignment(request, consignment_id: UUID):
    _gate(request, "Consignment ledgers")
    agreement = get_object_or_404(
        ConsignmentAgreement.objects.select_related("customer", "item"),
        id=consignment_id,
        workspace=request.workspace,
    )
    agreement = _wrap(svc.return_consignment, agreement)
    return _consignment_out(ConsignmentAgreement.objects.select_related("customer").get(pk=agreement.pk))


# ---------------------------------------------------------------------------
# Memo-Out
# ---------------------------------------------------------------------------


@dealer_router.get("/memos", response=list[MemoOut])
def list_memos(
    request,
    status: str | None = None,
    overdue: bool = False,
    limit: int = Query(200, ge=1, le=MAX_LIST),
):
    _gate(request, "Memo ledgers")
    qs = MemoOutRecord.objects.filter(workspace=request.workspace).select_related("customer")
    if status:
        qs = qs.filter(status=status)
    if overdue:
        qs = svc.overdue_memos(request.workspace)
    today = timezone.localdate()
    return [_memo_out(m, today) for m in qs[:limit]]


@dealer_router.post("/memos", response={201: MemoOut})
def create_memo(request, payload: MemoIn):
    _gate(request, "Memo ledgers")
    customer = _customer_or_404(request, payload.customer_id)
    item = _item_or_404(request, payload.item_id)
    memo = _wrap(
        svc.create_memo,
        workspace=request.workspace,
        customer=customer,
        item=item,
        due_date=payload.due_date,
        memo_price=payload.memo_price,
        notes=payload.notes,
    )
    return Status(201, _memo_out(memo))


@dealer_router.post("/memos/{memo_id}/sight-seen", response=MemoOut)
def mark_sight_seen(request, memo_id: UUID):
    _gate(request, "Memo ledgers")
    memo = get_object_or_404(
        MemoOutRecord.objects.select_related("customer"), id=memo_id, workspace=request.workspace
    )
    memo.sight_seen = True
    memo.sight_seen_at = timezone.now()
    memo.save(update_fields=["sight_seen", "sight_seen_at"])
    return _memo_out(memo)


@dealer_router.post("/memos/{memo_id}/return", response=MemoOut)
def return_memo(request, memo_id: UUID):
    _gate(request, "Memo ledgers")
    memo = get_object_or_404(
        MemoOutRecord.objects.select_related("customer", "item"), id=memo_id, workspace=request.workspace
    )
    memo = _wrap(svc.return_memo, memo)
    return _memo_out(MemoOutRecord.objects.select_related("customer").get(pk=memo.pk))


@dealer_router.post("/memos/{memo_id}/invoice", response=MemoOut)
@transaction.atomic
def invoice_memo(request, memo_id: UUID, payload: MemoInvoiceIn):
    _gate(request, "Memo ledgers")
    memo = get_object_or_404(
        MemoOutRecord.objects.select_related("customer", "item"), id=memo_id, workspace=request.workspace
    )
    if memo.item is not None:
        assert_not_on_hold(
            memo.item, request=request, override_reason=payload.hold_override_reason, action="memo_invoice"
        )
    memo = _wrap(svc.invoice_memo, memo, sold_price=payload.sold_price, sold_date=payload.sold_date)
    return _memo_out(MemoOutRecord.objects.select_related("customer").get(pk=memo.pk))


# ---------------------------------------------------------------------------
# Want lists
# ---------------------------------------------------------------------------


def _parse_max_price(value: Decimal | None) -> Decimal | None:
    if value is not None and value < 0:
        raise HttpError(400, "max_price must be >= 0.")
    return value


@dealer_router.get("/want-lists", response=list[WantListOut])
def list_want_lists(
    request, customer_id: UUID | None = None, active: bool | None = None, limit: int = Query(200, ge=1, le=MAX_LIST)
):
    _gate(request, "Customer want lists")
    qs = CustomerWantListItem.objects.filter(workspace=request.workspace).select_related("customer")
    if customer_id:
        qs = qs.filter(customer_id=customer_id)
    if active is not None:
        qs = qs.filter(is_active=active)
    return [_want_out(w) for w in qs[:limit]]


@dealer_router.post("/want-lists", response={201: WantListOut})
def create_want_list(request, payload: WantListIn):
    _gate(request, "Customer want lists")
    customer = _customer_or_404(request, payload.customer_id)
    criteria = _wrap(svc.normalize_criteria, payload.criteria)
    want = CustomerWantListItem.objects.create(
        workspace=request.workspace,
        customer=customer,
        criteria_json=criteria,
        max_price=_parse_max_price(payload.max_price),
        notes=payload.notes.strip()[:300],
    )
    return Status(201, _want_out(want))


@dealer_router.get("/want-lists/matches", response=list[WantMatchOut])
def scan_want_list_matches(request):
    """Re-run matching of every active want list against current inventory."""
    _gate(request, "Customer want lists")
    return [WantMatchOut(**m) for m in svc.WantListMatcherService.scan_workspace(request.workspace)]


@dealer_router.patch("/want-lists/{want_id}", response=WantListOut)
def update_want_list(request, want_id: UUID, payload: WantListPatch):
    _gate(request, "Customer want lists")
    want = get_object_or_404(
        CustomerWantListItem.objects.select_related("customer"), id=want_id, workspace=request.workspace
    )
    data = payload.dict(exclude_unset=True)
    if "criteria" in data and data["criteria"] is not None:
        want.criteria_json = _wrap(svc.normalize_criteria, data["criteria"])
    if "max_price" in data:
        want.max_price = _parse_max_price(data["max_price"])
    if data.get("is_active") is not None:
        want.is_active = data["is_active"]
    if data.get("notes") is not None:
        want.notes = data["notes"].strip()[:300]
    want.save()
    return _want_out(want)


@dealer_router.delete("/want-lists/{want_id}", response={204: None})
def delete_want_list(request, want_id: UUID):
    _gate(request, "Customer want lists")
    want = get_object_or_404(CustomerWantListItem, id=want_id, workspace=request.workspace)
    want.delete()
    return Status(204, None)


@dealer_router.post("/want-lists/{want_id}/reserve", response=WantListOut)
def reserve_want_list(request, want_id: UUID, payload: ReserveIn):
    """1-click reserve: tags the matched item for the customer and removes the want from active matching."""
    _gate(request, "Customer want lists")
    want = get_object_or_404(
        CustomerWantListItem.objects.select_related("customer"), id=want_id, workspace=request.workspace
    )
    item = _item_or_404(request, payload.item_id)
    want = _wrap(svc.reserve_for_want, want, item)
    return _want_out(CustomerWantListItem.objects.select_related("customer").get(pk=want.pk))


# ---------------------------------------------------------------------------
# Alerts
# ---------------------------------------------------------------------------


@dealer_router.get("/alerts", response=list[AlertOut])
def list_alerts(request):
    """Overdue memos plus expiring/expired resale certificates."""
    _gate(request, "The Dealer Desk")
    return [AlertOut(**a) for a in svc.dealer_alerts(request.workspace)]

