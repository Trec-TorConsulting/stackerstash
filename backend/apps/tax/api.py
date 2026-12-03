from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from ninja import Query, Router, Schema, Status
from ninja.errors import HttpError

from apps.accounts.auth import WorkspaceAuth, require_editor
from apps.catalog.holds import assert_not_on_hold
from apps.catalog.models import CollectionItem

from .calc import DEFAULT_MARGINAL_RATE, TAX_DISCLAIMER
from .entitlements import assert_can_export_form_8949, form_8949_export_allowed
from .exports import build_form_8949_csv, build_schedule_d_pdf
from .models import AcquisitionLot, AnnualTaxSnapshot, LotAllocation, TaxDisposition
from .services import (
    FORM_1099B_NOTICE,
    DispositionPlan,
    TaxValidationError,
    capture_annual_snapshot,
    compute_tax_summary,
    create_lot,
    ensure_lots_for_item,
    form_1099b_flag,
    lot_remaining_basis,
    lot_total_basis,
    plan_disposition,
    record_disposition,
    year_allocations,
)

tax_router = Router(tags=["Tax"], auth=WorkspaceAuth())

MIN_TAX_YEAR = 1990
MAX_ALLOCATIONS = 200


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class LotOut(Schema):
    id: UUID
    item_id: UUID
    item_title: str
    quantity_acquired: int
    quantity_remaining: int
    unit_cost: Decimal
    fees: Decimal
    total_basis: Decimal
    remaining_basis: Decimal
    acquired_date: date | None
    receipt_reference: str
    serial_note: str
    basis_unknown: bool
    created_at: datetime


class LotIn(Schema):
    item_id: UUID
    quantity: int
    unit_cost: Decimal
    fees: Decimal = Decimal("0")
    acquired_date: date | None = None
    receipt_reference: str = ""
    serial_note: str = ""


class LotsQuery(Schema):
    item_id: UUID | None = None
    include_empty: bool = False


class AllocationIn(Schema):
    lot_id: UUID
    quantity: int


class DisposeIn(Schema):
    item_id: UUID
    quantity: int
    unit_price: Decimal
    fees: Decimal = Decimal("0")
    method: str = TaxDisposition.Method.FIFO
    disposed_date: date | None = None
    allocations: list[AllocationIn] = []
    notes: str = ""
    simulate: bool = False
    hold_override_reason: str | None = None


class AllocationOut(Schema):
    lot_id: UUID | None
    quantity: int
    acquired_date: date | None
    proceeds: Decimal
    selling_fees: Decimal
    cost_basis: Decimal
    gain_loss: Decimal
    holding_days: int | None
    term: str
    is_collectible_28: bool = True


class DisposeOut(Schema):
    simulated: bool
    disposition_id: UUID | None
    item_id: UUID
    method: str
    quantity: int
    gross_proceeds: Decimal
    selling_fees: Decimal
    disposed_date: date
    realized_gain: Decimal
    remaining_quantity: int
    item_status: str
    allocations: list[AllocationOut]
    form_1099b_notice: str | None
    disclaimer: str


class SummaryQuery(Schema):
    year: int
    marginal_rate: Decimal = DEFAULT_MARGINAL_RATE
    niit: bool = False


class ExportQuery(Schema):
    year: int
    format: str = "csv"
    marginal_rate: Decimal = DEFAULT_MARGINAL_RATE
    niit: bool = False


class SnapshotOut(Schema):
    id: UUID
    year: int
    snapshot_at: datetime
    item_count: int
    total_quantity: int
    total_cost_basis: Decimal
    total_market_value: Decimal
    total_melt_value: Decimal


class SnapshotDetailOut(SnapshotOut):
    lines: list[dict]


class DispositionRowOut(Schema):
    id: UUID
    description: str
    method: str
    quantity: int
    disposed_date: date
    gross_proceeds: Decimal
    selling_fees: Decimal
    realized_gain: Decimal
    allocations: list[AllocationOut]


class TaxBucketOut(Schema):
    proceeds: Decimal
    cost_basis: Decimal
    gain_loss: Decimal
    count: int


class TaxEstimateOut(Schema):
    taxable_short_gain: Decimal
    taxable_long_gain: Decimal
    short_term_tax: Decimal
    long_term_tax: Decimal
    niit: Decimal
    total: Decimal


class TaxSummaryOut(Schema):
    year: int
    marginal_rate: Decimal
    niit_enabled: bool
    short_term: TaxBucketOut
    long_term: TaxBucketOut
    unknown_term: TaxBucketOut
    total_gain_loss: Decimal
    estimated_tax: TaxEstimateOut
    basis_unknown_rows: int
    disclaimer: str
    dispositions: list[DispositionRowOut]
    snapshots: list[SnapshotOut]
    available_years: list[int]
    export_allowed: bool


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _validate_year(year: int) -> int:
    current = timezone.now().year
    if not (MIN_TAX_YEAR <= year <= current + 1):
        raise HttpError(400, "year is out of range.")
    return year


def _validate_marginal_rate(rate: Decimal) -> Decimal:
    if rate < 0 or rate > 1:
        raise HttpError(400, "marginal_rate must be between 0 and 1.")
    return rate


def _lot_out(lot: AcquisitionLot) -> LotOut:
    return LotOut(
        id=lot.id,
        item_id=lot.item_id,
        item_title=lot.item.title,
        quantity_acquired=lot.quantity_acquired,
        quantity_remaining=lot.quantity_remaining,
        unit_cost=lot.unit_cost,
        fees=lot.fees,
        total_basis=lot_total_basis(lot),
        remaining_basis=lot_remaining_basis(lot),
        acquired_date=lot.acquired_date,
        receipt_reference=lot.receipt_reference,
        serial_note=lot.serial_note,
        basis_unknown=lot.basis_unknown,
        created_at=lot.created_at,
    )


def _alloc_out(alloc: LotAllocation) -> AllocationOut:
    return AllocationOut(
        lot_id=alloc.lot_id,
        quantity=alloc.quantity,
        acquired_date=alloc.acquired_date,
        proceeds=alloc.proceeds,
        selling_fees=alloc.selling_fees,
        cost_basis=alloc.cost_basis,
        gain_loss=alloc.gain_loss,
        holding_days=alloc.holding_days,
        term=alloc.term,
        is_collectible_28=alloc.is_collectible_28,
    )


def _snapshot_out(snap: AnnualTaxSnapshot) -> SnapshotOut:
    return SnapshotOut(
        id=snap.id,
        year=snap.year,
        snapshot_at=snap.snapshot_at,
        item_count=snap.item_count,
        total_quantity=snap.total_quantity,
        total_cost_basis=snap.total_cost_basis,
        total_market_value=snap.total_market_value,
        total_melt_value=snap.total_melt_value,
    )


def _plan_out(
    plan: DispositionPlan,
    *,
    simulated: bool,
    disposition_id: UUID | None,
    remaining_quantity: int,
    item_status: str,
) -> DisposeOut:
    item = plan.item
    return DisposeOut(
        simulated=simulated,
        disposition_id=disposition_id,
        item_id=item.id,
        method=plan.method,
        quantity=plan.quantity,
        gross_proceeds=plan.gross_proceeds,
        selling_fees=plan.selling_fees,
        disposed_date=plan.disposed_date,
        realized_gain=plan.realized_gain,
        remaining_quantity=remaining_quantity,
        item_status=item_status,
        allocations=[
            AllocationOut(
                lot_id=a.lot.id,
                quantity=a.quantity,
                acquired_date=a.lot.acquired_date,
                proceeds=a.proceeds,
                selling_fees=a.selling_fees,
                cost_basis=a.cost_basis,
                gain_loss=a.gain_loss,
                holding_days=a.holding_days,
                term=a.term,
            )
            for a in plan.allocations
        ],
        form_1099b_notice=FORM_1099B_NOTICE if form_1099b_flag(item, plan.quantity) else None,
        disclaimer=TAX_DISCLAIMER,
    )


def _workspace_item(request, item_id: UUID) -> CollectionItem:
    return get_object_or_404(CollectionItem, id=item_id, workspace=request.workspace)


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@tax_router.get("/lots", response=list[LotOut])
def list_lots(request, params: Query[LotsQuery]):
    if params.item_id is not None:
        item = _workspace_item(request, params.item_id)
        # Items created after the backfill get their opening lot lazily.
        with transaction.atomic():
            ensure_lots_for_item(item)
    qs = AcquisitionLot.objects.filter(workspace=request.workspace).select_related("item")
    if params.item_id is not None:
        qs = qs.filter(item_id=params.item_id)
    if not params.include_empty:
        qs = qs.filter(quantity_remaining__gt=0)
    return [_lot_out(lot) for lot in qs]


@tax_router.post("/lots", response={201: LotOut})
def add_lot(request, payload: LotIn):
    require_editor(request)
    item = _workspace_item(request, payload.item_id)
    try:
        lot = create_lot(
            item=item,
            quantity=payload.quantity,
            unit_cost=payload.unit_cost,
            fees=payload.fees,
            acquired_date=payload.acquired_date,
            receipt_reference=payload.receipt_reference,
            serial_note=payload.serial_note,
        )
    except TaxValidationError as exc:
        raise HttpError(400, str(exc)) from exc
    return Status(201, _lot_out(lot))


@tax_router.post("/dispose", response=DisposeOut)
def dispose(request, payload: DisposeIn):
    """Record (or simulate with `simulate=true`) a partial/full sale using FIFO, LIFO or SPECIFIC_ID."""
    require_editor(request)
    if len(payload.allocations) > MAX_ALLOCATIONS:
        raise HttpError(400, f"At most {MAX_ALLOCATIONS} allocations are allowed.")
    with transaction.atomic():
        item = get_object_or_404(
            CollectionItem.objects.select_for_update(), id=payload.item_id, workspace=request.workspace
        )
        if not payload.simulate:
            assert_not_on_hold(
                item, request=request, override_reason=payload.hold_override_reason, action="dispose"
            )
        try:
            plan = plan_disposition(
                item=item,
                method=payload.method,
                quantity=payload.quantity,
                unit_price=payload.unit_price,
                fees=payload.fees,
                disposed_date=payload.disposed_date or timezone.now().date(),
                specific=[(str(a.lot_id), a.quantity) for a in payload.allocations],
            )
            if payload.simulate:
                remaining = sum(lot.quantity_remaining for lot in AcquisitionLot.objects.filter(item=item))
                remaining -= plan.quantity
                status = CollectionItem.Status.SOLD if remaining == 0 else item.status
                return _plan_out(
                    plan, simulated=True, disposition_id=None, remaining_quantity=remaining, item_status=status
                )
            disposition = record_disposition(plan, user=request.user, notes=payload.notes)
        except TaxValidationError as exc:
            raise HttpError(400, str(exc)) from exc
    item.refresh_from_db()
    return _plan_out(
        plan,
        simulated=False,
        disposition_id=disposition.id,
        remaining_quantity=item.quantity,
        item_status=item.status,
    )


@tax_router.get("/summary", response=TaxSummaryOut)
def tax_summary(request, params: Query[SummaryQuery]):
    year = _validate_year(params.year)
    rate = _validate_marginal_rate(params.marginal_rate)
    summary = compute_tax_summary(request.workspace, year, marginal_rate=rate, niit_enabled=params.niit)
    dispositions = (
        TaxDisposition.objects.filter(workspace=request.workspace, disposed_date__year=year)
        .prefetch_related("allocations")
        .order_by("disposed_date", "created_at")
    )
    rows = []
    for d in dispositions:
        allocs = list(d.allocations.all())
        rows.append(
            DispositionRowOut(
                id=d.id,
                description=d.description,
                method=d.method,
                quantity=d.quantity,
                disposed_date=d.disposed_date,
                gross_proceeds=d.gross_proceeds,
                selling_fees=d.selling_fees,
                realized_gain=sum((a.gain_loss for a in allocs), Decimal("0.00")),
                allocations=[_alloc_out(a) for a in allocs],
            )
        )
    years = {d.year for d in TaxDisposition.objects.filter(workspace=request.workspace).dates("disposed_date", "year")}
    years.add(year)
    snapshots = AnnualTaxSnapshot.objects.filter(workspace=request.workspace)
    return TaxSummaryOut(
        **summary,
        dispositions=rows,
        snapshots=[_snapshot_out(s) for s in snapshots],
        available_years=sorted(years, reverse=True),
        export_allowed=form_8949_export_allowed(request.user),
    )


@tax_router.get("/snapshots", response=list[SnapshotOut])
def list_snapshots(request):
    return [_snapshot_out(s) for s in AnnualTaxSnapshot.objects.filter(workspace=request.workspace)]


@tax_router.get("/snapshots/{year}", response=SnapshotDetailOut)
def get_snapshot(request, year: int):
    snap = get_object_or_404(AnnualTaxSnapshot, workspace=request.workspace, year=year)
    return SnapshotDetailOut(**_snapshot_out(snap).dict(), lines=list(snap.payload or []))


@tax_router.post("/snapshots/{year}", response={201: SnapshotOut, 200: SnapshotOut})
def capture_snapshot(request, year: int):
    """Manually archive a year-end snapshot (idempotent; the Jan 1 Celery task does this automatically)."""
    require_editor(request)
    _validate_year(year)
    snap, created = capture_annual_snapshot(request.workspace, year)
    return Status(201 if created else 200, _snapshot_out(snap))


@tax_router.get("/form-8949/export")
def export_form_8949(request, params: Query[ExportQuery]):
    """Form 8949 CSV (default) or Schedule D PDF packet for one tax year. Unlimited+ only."""
    assert_can_export_form_8949(request.user)
    year = _validate_year(params.year)
    fmt = params.format.lower()
    if fmt not in {"csv", "pdf"}:
        raise HttpError(400, "format must be 'csv' or 'pdf'.")
    rate = _validate_marginal_rate(params.marginal_rate)
    allocations = list(year_allocations(request.workspace, year))
    if fmt == "csv":
        resp = HttpResponse(build_form_8949_csv(allocations), content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = f'attachment; filename="stackerstash-form-8949-{year}.csv"'
        return resp
    summary = compute_tax_summary(request.workspace, year, marginal_rate=rate, niit_enabled=params.niit)
    resp = HttpResponse(
        build_schedule_d_pdf(allocations, year=year, summary=summary), content_type="application/pdf"
    )
    resp["Content-Disposition"] = f'attachment; filename="stackerstash-schedule-d-{year}.pdf"'
    return resp

