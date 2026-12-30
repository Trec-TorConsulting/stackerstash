"""Grading submission batches, packing list, variety patch helpers, NFC cert lookup."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from ninja import Router, Schema
from ninja.errors import HttpError

from apps.accounts.auth import WorkspaceAuth, require_editor
from apps.catalog.models import CollectionItem

from .banknote import classify_banknote_serial
from .models import GradingSubmissionBatch, GradingSubmissionLine
from .services import allocate_batch_fees, complete_returned_line, delete_batch, set_batch_status

grading_router = Router(tags=["Grading"], auth=WorkspaceAuth())

PCGS_CERT_RE = re.compile(r"pcgs\.com/cert/(\d+)", re.I)


class VarietyIn(Schema):
    vam_number: str | None = None
    fs_number: str | None = None
    breen_number: str | None = None
    overton_number: str | None = None
    sheldon_number: str | None = None
    coneca_number: str | None = None
    snow_number: str | None = None
    attribution_status: str | None = None
    error_classification: str | None = None
    pmd_type: str | None = None
    error_type: str | None = None
    pick_number: str | None = None
    friedberg_number: str | None = None
    variety: str | None = None


class VarietyOut(Schema):
    item_id: UUID
    vam_number: str
    fs_number: str
    breen_number: str
    overton_number: str
    sheldon_number: str
    coneca_number: str
    snow_number: str
    attribution_status: str
    error_classification: str
    pmd_type: str
    error_type: str
    pick_number: str
    friedberg_number: str
    variety: str
    fancy_serial_tags: list[str]


class LineIn(Schema):
    item_id: UUID
    declared_value: Decimal = Decimal("0")
    grading_fee: Decimal = Decimal("0")
    variety_fee: Decimal = Decimal("0")
    crossover_fee: Decimal = Decimal("0")


class BatchIn(Schema):
    service: str
    submission_number: str = ""
    tier_name: str = ""
    shipping_fee: Decimal = Decimal("0")
    insurance_fee: Decimal = Decimal("0")
    handling_fee: Decimal = Decimal("0")
    notes: str = ""
    lines: list[LineIn]


class BatchPatchIn(Schema):
    service: str | None = None
    submission_number: str | None = None
    tier_name: str | None = None
    shipped_date: date | None = None
    expected_return_date: date | None = None
    shipping_fee: Decimal | None = None
    insurance_fee: Decimal | None = None
    handling_fee: Decimal | None = None
    notes: str | None = None


class LineOut(Schema):
    id: UUID
    item_id: UUID
    item_title: str
    declared_value: Decimal
    grading_fee: Decimal
    variety_fee: Decimal
    crossover_fee: Decimal
    allocated_batch_fee: Decimal
    returned_grade: str
    returned_cert_number: str
    status: str


class BatchOut(Schema):
    id: UUID
    service: str
    submission_number: str
    tier_name: str
    status: str
    shipped_date: date | None
    expected_return_date: date | None
    shipping_fee: Decimal
    insurance_fee: Decimal
    handling_fee: Decimal
    notes: str
    created_at: datetime
    lines: list[LineOut]


class StatusIn(Schema):
    status: str
    shipped_date: date | None = None
    expected_return_date: date | None = None


class ReturnIn(Schema):
    returned_grade: str
    returned_cert_number: str


class SerialIn(Schema):
    serial: str


class NfcIn(Schema):
    uri: str = ""
    raw: str = ""


def _line_out(line: GradingSubmissionLine) -> LineOut:
    return LineOut(
        id=line.id,
        item_id=line.item_id,
        item_title=line.item.title,
        declared_value=line.declared_value,
        grading_fee=line.grading_fee,
        variety_fee=line.variety_fee,
        crossover_fee=line.crossover_fee,
        allocated_batch_fee=line.allocated_batch_fee,
        returned_grade=line.returned_grade,
        returned_cert_number=line.returned_cert_number,
        status=line.status,
    )


def _batch_out(batch: GradingSubmissionBatch) -> BatchOut:
    lines = list(batch.lines.select_related("item").all())
    return BatchOut(
        id=batch.id,
        service=batch.service,
        submission_number=batch.submission_number,
        tier_name=batch.tier_name,
        status=batch.status,
        shipped_date=batch.shipped_date,
        expected_return_date=batch.expected_return_date,
        shipping_fee=batch.shipping_fee,
        insurance_fee=batch.insurance_fee,
        handling_fee=batch.handling_fee,
        notes=batch.notes,
        created_at=batch.created_at,
        lines=[_line_out(line) for line in lines],
    )


@grading_router.post("/classify-serial")
def classify_serial(request, payload: SerialIn):
    require_editor(request)
    return {"serial": payload.serial, "tags": classify_banknote_serial(payload.serial)}


@grading_router.patch("/items/{item_id}/variety", response=VarietyOut)
def patch_variety(request, item_id: UUID, payload: VarietyIn):
    from apps.catalog.attribution import (
        ATTRIBUTION_CODE_FIELDS,
        ATTRIBUTION_TRACKED_FIELDS,
        normalize_attribution_code,
    )

    require_editor(request)
    item = get_object_or_404(CollectionItem, id=item_id, workspace=request.workspace)
    enum_choices = {
        "attribution_status": set(CollectionItem.AttributionStatus.values),
        "error_classification": set(CollectionItem.ErrorClassification.values),
        "pmd_type": set(CollectionItem.PmdType.values),
    }
    provenance = dict(item.specs_provenance or {})
    for field in (
        "vam_number", "fs_number", "breen_number", "overton_number", "sheldon_number",
        "coneca_number", "snow_number", "attribution_status", "error_classification",
        "pmd_type", "error_type", "pick_number", "friedberg_number", "variety",
    ):
        val = getattr(payload, field)
        if val is None:
            continue
        if field in ATTRIBUTION_CODE_FIELDS:
            try:
                coerced = normalize_attribution_code(field, val)
            except ValueError as exc:
                raise HttpError(422, str(exc)) from exc
            setattr(item, field, coerced)
        elif field in enum_choices:
            coerced = str(val).strip().upper()
            if coerced not in enum_choices[field]:
                raise HttpError(422, f"Invalid {field}: {val}")
            setattr(item, field, coerced)
        else:
            setattr(item, field, str(val)[:80])
        if field in ATTRIBUTION_TRACKED_FIELDS:
            provenance[field] = "USER"
    item.specs_provenance = provenance
    item.save()
    return VarietyOut(
        item_id=item.id,
        vam_number=item.vam_number,
        fs_number=item.fs_number,
        breen_number=item.breen_number,
        overton_number=item.overton_number,
        sheldon_number=item.sheldon_number,
        coneca_number=item.coneca_number,
        snow_number=item.snow_number,
        attribution_status=item.attribution_status,
        error_classification=item.error_classification,
        pmd_type=item.pmd_type,
        error_type=item.error_type,
        pick_number=item.pick_number,
        friedberg_number=item.friedberg_number,
        variety=item.variety,
        fancy_serial_tags=list(item.fancy_serial_tags or []),
    )


@grading_router.get("/batches", response=list[BatchOut])
def list_batches(request):
    require_editor(request)
    return [
        _batch_out(b)
        for b in GradingSubmissionBatch.objects.filter(workspace=request.workspace).prefetch_related("lines__item")[:100]
    ]


@grading_router.post("/batches", response={201: BatchOut})
def create_batch(request, payload: BatchIn):
    require_editor(request)
    if payload.service not in GradingSubmissionBatch.Service.values:
        raise HttpError(400, "Unknown grading service.")
    if not payload.lines:
        raise HttpError(400, "Add at least one item line.")
    seen_items: set[UUID] = set()
    for line in payload.lines:
        if line.item_id in seen_items:
            raise HttpError(400, "Duplicate item in submission batch.")
        seen_items.add(line.item_id)
    batch = GradingSubmissionBatch.objects.create(
        workspace=request.workspace,
        service=payload.service,
        submission_number=payload.submission_number[:64],
        tier_name=payload.tier_name[:80],
        shipping_fee=payload.shipping_fee,
        insurance_fee=payload.insurance_fee,
        handling_fee=payload.handling_fee,
        notes=payload.notes[:2000],
        created_by=request.user,
    )
    for line in payload.lines:
        item = get_object_or_404(CollectionItem, id=line.item_id, workspace=request.workspace)
        GradingSubmissionLine.objects.create(
            batch=batch,
            item=item,
            declared_value=line.declared_value,
            grading_fee=line.grading_fee,
            variety_fee=line.variety_fee,
            crossover_fee=line.crossover_fee,
        )
    allocate_batch_fees(batch)
    return 201, _batch_out(batch)


@grading_router.get("/batches/{batch_id}", response=BatchOut)
def get_batch(request, batch_id: UUID):
    require_editor(request)
    batch = get_object_or_404(
        GradingSubmissionBatch.objects.prefetch_related("lines__item"),
        id=batch_id,
        workspace=request.workspace,
    )
    return _batch_out(batch)


@grading_router.patch("/batches/{batch_id}", response=BatchOut)
def update_batch(request, batch_id: UUID, payload: BatchPatchIn):
    require_editor(request)
    batch = get_object_or_404(GradingSubmissionBatch, id=batch_id, workspace=request.workspace)
    if batch.status in (GradingSubmissionBatch.Status.RETURNED, GradingSubmissionBatch.Status.CANCELLED):
        raise HttpError(400, "Cannot edit a returned or cancelled batch.")
    if payload.service is not None:
        if payload.service not in GradingSubmissionBatch.Service.values:
            raise HttpError(400, "Unknown grading service.")
        batch.service = payload.service
    if payload.submission_number is not None:
        batch.submission_number = payload.submission_number[:64]
    if payload.tier_name is not None:
        batch.tier_name = payload.tier_name[:80]
    if payload.shipped_date is not None:
        batch.shipped_date = payload.shipped_date
    if payload.expected_return_date is not None:
        batch.expected_return_date = payload.expected_return_date
    if payload.shipping_fee is not None:
        batch.shipping_fee = payload.shipping_fee
    if payload.insurance_fee is not None:
        batch.insurance_fee = payload.insurance_fee
    if payload.handling_fee is not None:
        batch.handling_fee = payload.handling_fee
    if payload.notes is not None:
        batch.notes = payload.notes[:2000]
    batch.save()
    allocate_batch_fees(batch)
    return _batch_out(batch)


@grading_router.delete("/batches/{batch_id}")
def remove_batch(request, batch_id: UUID):
    require_editor(request)
    batch = get_object_or_404(GradingSubmissionBatch, id=batch_id, workspace=request.workspace)
    return delete_batch(batch)


@grading_router.post("/batches/{batch_id}/lines", response={201: BatchOut})
def add_line(request, batch_id: UUID, payload: LineIn):
    require_editor(request)
    batch = get_object_or_404(GradingSubmissionBatch, id=batch_id, workspace=request.workspace)
    if batch.status not in (GradingSubmissionBatch.Status.DRAFT, GradingSubmissionBatch.Status.READY):
        raise HttpError(400, "Lines can only be added while batch is Draft or Ready.")
    if batch.lines.filter(item_id=payload.item_id).exists():
        raise HttpError(400, "Item is already in this submission batch.")
    item = get_object_or_404(CollectionItem, id=payload.item_id, workspace=request.workspace)
    GradingSubmissionLine.objects.create(
        batch=batch,
        item=item,
        declared_value=payload.declared_value,
        grading_fee=payload.grading_fee,
        variety_fee=payload.variety_fee,
        crossover_fee=payload.crossover_fee,
    )
    allocate_batch_fees(batch)
    return 201, _batch_out(batch)


@grading_router.delete("/batches/{batch_id}/lines/{line_id}", response=BatchOut)
def remove_line(request, batch_id: UUID, line_id: UUID):
    require_editor(request)
    batch = get_object_or_404(GradingSubmissionBatch, id=batch_id, workspace=request.workspace)
    if batch.status in (GradingSubmissionBatch.Status.RETURNED, GradingSubmissionBatch.Status.CANCELLED):
        raise HttpError(400, "Cannot remove lines from a returned or cancelled batch.")
    line = get_object_or_404(GradingSubmissionLine, id=line_id, batch=batch)
    if line.status == GradingSubmissionLine.Status.RETURNED:
        raise HttpError(400, "Cannot remove a line that has already returned.")
    line.delete()
    allocate_batch_fees(batch)
    return _batch_out(batch)


@grading_router.post("/batches/{batch_id}/status", response=BatchOut)
def update_batch_status(request, batch_id: UUID, payload: StatusIn):
    require_editor(request)
    batch = get_object_or_404(GradingSubmissionBatch, id=batch_id, workspace=request.workspace)
    try:
        set_batch_status(batch, payload.status)
    except ValueError as exc:
        raise HttpError(400, str(exc)) from exc
    if payload.shipped_date is not None:
        batch.shipped_date = payload.shipped_date
    if payload.expected_return_date is not None:
        batch.expected_return_date = payload.expected_return_date
    batch.save()
    return _batch_out(batch)


@grading_router.post("/batches/{batch_id}/lines/{line_id}/return", response=BatchOut)
def return_line(request, batch_id: UUID, line_id: UUID, payload: ReturnIn):
    require_editor(request)
    batch = get_object_or_404(GradingSubmissionBatch, id=batch_id, workspace=request.workspace)
    line = get_object_or_404(GradingSubmissionLine, id=line_id, batch=batch)
    try:
        complete_returned_line(
            line,
            returned_grade=payload.returned_grade,
            returned_cert_number=payload.returned_cert_number,
        )
    except ValueError as exc:
        raise HttpError(400, str(exc)) from exc
    if not batch.lines.exclude(status=GradingSubmissionLine.Status.RETURNED).exists():
        batch.status = GradingSubmissionBatch.Status.RETURNED
        batch.save(update_fields=["status", "updated_at"])
    return _batch_out(batch)


@grading_router.get("/batches/{batch_id}/packing-list")
def packing_list(request, batch_id: UUID):
    require_editor(request)
    batch = get_object_or_404(
        GradingSubmissionBatch.objects.prefetch_related("lines__item"),
        id=batch_id,
        workspace=request.workspace,
    )
    lines = [
        f"{idx}. {line.item.title} | declared ${line.declared_value} | grade fee ${line.grading_fee}"
        for idx, line in enumerate(batch.lines.all(), start=1)
    ]
    body = "\n".join(
        [
            "Grading Submission Packing List",
            f"Service: {batch.service}",
            f"Submission #: {batch.submission_number or '(none)'}",
            f"Tier: {batch.tier_name or '(none)'}",
            f"Status: {batch.status}",
            "",
            *lines,
            "",
            f"Shipping ${batch.shipping_fee} | Insurance ${batch.insurance_fee} | Handling ${batch.handling_fee}",
        ]
    )
    return HttpResponse(body, content_type="text/plain; charset=utf-8")


@grading_router.post("/nfc/resolve")
def resolve_nfc(request, payload: NfcIn):
    """Parse PCGS Gold Shield NDEF URI and look up matching vault certs."""
    require_editor(request)
    text = payload.uri or payload.raw or ""
    match = PCGS_CERT_RE.search(text)
    if not match:
        raise HttpError(400, "No PCGS cert URI found in NFC payload.")
    cert = match.group(1)
    items = list(
        CollectionItem.objects.filter(workspace=request.workspace, cert_number=cert).values(
            "id", "title", "grade", "cert_number"
        )[:20]
    )
    return {"cert_number": cert, "lookup_url": f"https://www.pcgs.com/cert/{cert}", "matches": items}
