"""Group grading hub: invite join, privacy-isolated entries, custody, return sync."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.db import transaction
from django.shortcuts import get_object_or_404
from ninja import Router, Schema
from ninja.errors import HttpError

from apps.accounts.auth import WorkspaceAuth, require_editor
from apps.catalog.models import CollectionItem

from .allocator import apply_allocations, money
from .models import CustodyCheckpoint, GroupSubmissionBatch, GroupSubmissionEntry

group_grading_router = Router(tags=["Group Grading"], auth=WorkspaceAuth())


class BatchIn(Schema):
    title: str
    grading_service: str = "PCGS"
    service_tier: str = ""
    split_mode: str = GroupSubmissionBatch.SplitMode.PROPORTIONAL_VALUE
    shared_shipping_fee: Decimal = Decimal("0")
    shared_insurance_fee: Decimal = Decimal("0")


class BatchOut(Schema):
    id: UUID
    title: str
    grading_service: str
    service_tier: str
    status: str
    split_mode: str
    shared_shipping_fee: Decimal
    shared_insurance_fee: Decimal
    invite_token: str
    organizer_id: UUID
    created_at: datetime
    entry_count: int
    shared_total: Decimal


class JoinIn(Schema):
    item_id: UUID
    declared_value: Decimal | None = None
    grading_fee: Decimal = Decimal("0")


class EntryOut(Schema):
    id: UUID
    batch_id: UUID
    participant_id: UUID
    title_snapshot: str
    declared_value: Decimal
    grading_fee: Decimal
    allocated_shared_fee: Decimal
    is_paid: bool
    result_grade: str
    result_cert_number: str
    is_mine: bool


class StatusIn(Schema):
    status: str


class CustodyIn(Schema):
    stage: str
    notes: str = ""
    photo_path: str = ""


class CustodyOut(Schema):
    id: UUID
    stage: str
    actor_id: UUID
    photo_path: str
    notes: str
    created_at: datetime


class ReturnIn(Schema):
    result_grade: str
    result_cert_number: str


def _batch_out(batch: GroupSubmissionBatch) -> BatchOut:
    return BatchOut(
        id=batch.id,
        title=batch.title,
        grading_service=batch.grading_service,
        service_tier=batch.service_tier,
        status=batch.status,
        split_mode=batch.split_mode,
        shared_shipping_fee=batch.shared_shipping_fee,
        shared_insurance_fee=batch.shared_insurance_fee,
        invite_token=batch.invite_token if batch.organizer_id == getattr(batch, "_viewer_id", None) or True else "",
        organizer_id=batch.organizer_id,
        created_at=batch.created_at,
        entry_count=batch.entries.count(),
        shared_total=money(batch.shared_shipping_fee) + money(batch.shared_insurance_fee),
    )


def _entry_out(entry: GroupSubmissionEntry, viewer_id) -> EntryOut:
    is_org = entry.batch.organizer_id == viewer_id
    is_mine = entry.participant_id == viewer_id
    if not (is_org or is_mine):
        raise HttpError(403, "Not allowed to view this entry.")
    return EntryOut(
        id=entry.id,
        batch_id=entry.batch_id,
        participant_id=entry.participant_id if (is_org or is_mine) else entry.participant_id,
        title_snapshot=entry.title_snapshot,
        declared_value=entry.declared_value,
        grading_fee=entry.grading_fee,
        allocated_shared_fee=entry.allocated_shared_fee,
        is_paid=entry.is_paid,
        result_grade=entry.result_grade,
        result_cert_number=entry.result_cert_number,
        is_mine=is_mine,
    )


def _can_manage(batch: GroupSubmissionBatch, user) -> bool:
    return batch.organizer_id == user.id


@group_grading_router.post("/batches", response={201: BatchOut})
def create_batch(request, payload: BatchIn):
    require_editor(request)
    if payload.split_mode not in GroupSubmissionBatch.SplitMode.values:
        raise HttpError(400, "Invalid split_mode.")
    batch = GroupSubmissionBatch.objects.create(
        workspace=request.workspace,
        organizer=request.user,
        title=(payload.title or "").strip()[:160] or "Group submission",
        grading_service=payload.grading_service[:12],
        service_tier=payload.service_tier[:80],
        split_mode=payload.split_mode,
        shared_shipping_fee=payload.shared_shipping_fee,
        shared_insurance_fee=payload.shared_insurance_fee,
    )
    return 201, _batch_out(batch)


@group_grading_router.get("/batches", response=list[BatchOut])
def list_batches(request):
    require_editor(request)
    from django.db.models import Q

    qs = (
        GroupSubmissionBatch.objects.filter(
            Q(organizer=request.user) | Q(entries__participant=request.user)
        )
        .distinct()
        .order_by("-created_at")[:50]
    )
    return [_batch_out(b) for b in qs]


@group_grading_router.get("/batches/{batch_id}", response=BatchOut)
def get_batch(request, batch_id: UUID):
    require_editor(request)
    batch = get_object_or_404(GroupSubmissionBatch, id=batch_id)
    if batch.organizer_id != request.user.id and not batch.entries.filter(participant=request.user).exists():
        raise HttpError(403, "Not a member of this group batch.")
    out = _batch_out(batch)
    if batch.organizer_id != request.user.id:
        out.invite_token = ""
    return out


@group_grading_router.post("/join/{token}", response={201: EntryOut})
def join_batch(request, token: str, payload: JoinIn):
    """FREE+ participants join via invite token without exposing their vault to the organizer."""
    require_editor(request)
    batch = get_object_or_404(GroupSubmissionBatch, invite_token=token)
    if batch.status != GroupSubmissionBatch.Status.PREPPING:
        raise HttpError(400, "This batch is locked; new entries are not accepted.")
    item = get_object_or_404(CollectionItem, id=payload.item_id, workspace=request.workspace)
    # Organizer never receives vault listing access — only snapshot fields on the entry.
    declared = payload.declared_value if payload.declared_value is not None else (item.market_value_unit or Decimal("0"))
    entry = GroupSubmissionEntry.objects.create(
        batch=batch,
        participant=request.user,
        source_item=item,
        title_snapshot=item.title[:200],
        declared_value=money(declared),
        grading_fee=money(payload.grading_fee),
    )
    apply_allocations(batch)
    entry.refresh_from_db()
    return 201, _entry_out(entry, request.user.id)


@group_grading_router.get("/batches/{batch_id}/entries", response=list[EntryOut])
def list_entries(request, batch_id: UUID):
    require_editor(request)
    batch = get_object_or_404(GroupSubmissionBatch, id=batch_id)
    is_org = _can_manage(batch, request.user)
    if not is_org and not batch.entries.filter(participant=request.user).exists():
        raise HttpError(403, "Not a member of this group batch.")
    qs = batch.entries.all() if is_org else batch.entries.filter(participant=request.user)
    return [_entry_out(e, request.user.id) for e in qs]


@group_grading_router.post("/batches/{batch_id}/status", response=BatchOut)
def set_status(request, batch_id: UUID, payload: StatusIn):
    require_editor(request)
    batch = get_object_or_404(GroupSubmissionBatch, id=batch_id)
    if not _can_manage(batch, request.user):
        raise HttpError(403, "Only the organizer can change batch status.")
    if payload.status not in GroupSubmissionBatch.Status.values:
        raise HttpError(400, "Invalid status.")
    if batch.status == GroupSubmissionBatch.Status.PREPPING and payload.status != GroupSubmissionBatch.Status.PREPPING:
        apply_allocations(batch)
    batch.status = payload.status
    batch.save(update_fields=["status", "updated_at"])
    return _batch_out(batch)


@group_grading_router.post("/entries/{entry_id}/custody", response={201: CustodyOut})
def add_custody(request, entry_id: UUID, payload: CustodyIn):
    require_editor(request)
    entry = get_object_or_404(GroupSubmissionEntry.objects.select_related("batch"), id=entry_id)
    if not (_can_manage(entry.batch, request.user) or entry.participant_id == request.user.id):
        raise HttpError(403, "Not allowed.")
    if payload.stage not in CustodyCheckpoint.Stage.values:
        raise HttpError(400, "Invalid custody stage.")
    cp = CustodyCheckpoint.objects.create(
        entry=entry,
        stage=payload.stage,
        actor=request.user,
        photo_path=(payload.photo_path or "")[:255],
        notes=(payload.notes or "")[:300],
    )
    return 201, CustodyOut(
        id=cp.id, stage=cp.stage, actor_id=cp.actor_id, photo_path=cp.photo_path, notes=cp.notes, created_at=cp.created_at
    )


@group_grading_router.get("/entries/{entry_id}/custody", response=list[CustodyOut])
def list_custody(request, entry_id: UUID):
    require_editor(request)
    entry = get_object_or_404(GroupSubmissionEntry.objects.select_related("batch"), id=entry_id)
    if not (_can_manage(entry.batch, request.user) or entry.participant_id == request.user.id):
        raise HttpError(403, "Not allowed.")
    return [
        CustodyOut(
            id=c.id, stage=c.stage, actor_id=c.actor_id, photo_path=c.photo_path, notes=c.notes, created_at=c.created_at
        )
        for c in entry.custody.all()
    ]


@group_grading_router.post("/entries/{entry_id}/return", response=EntryOut)
def return_entry(request, entry_id: UUID, payload: ReturnIn):
    require_editor(request)
    entry = get_object_or_404(GroupSubmissionEntry.objects.select_related("batch", "source_item"), id=entry_id)
    if not _can_manage(entry.batch, request.user):
        raise HttpError(403, "Only the organizer can record returns.")
    with transaction.atomic():
        entry.result_grade = payload.result_grade[:32]
        entry.result_cert_number = payload.result_cert_number[:64]
        entry.save(update_fields=["result_grade", "result_cert_number"])
        item = entry.source_item
        if item is not None:
            add = money(entry.grading_fee) + money(entry.allocated_shared_fee)
            item.purchase_price = money(item.purchase_price or 0) + add
            item.grade = entry.result_grade
            item.cert_number = entry.result_cert_number
            item.grading_service = entry.batch.grading_service
            item.category = CollectionItem.Category.SLAB
            item.save()
    return _entry_out(entry, request.user.id)
