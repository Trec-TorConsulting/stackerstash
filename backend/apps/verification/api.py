"""Physical verification log endpoints nested under catalog items."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.shortcuts import get_object_or_404
from ninja import Router, Schema
from ninja.errors import HttpError

from apps.accounts.auth import WorkspaceAuth, require_editor
from apps.accounts.models import PlanTier, require_tier
from apps.catalog.models import CollectionItem, ItemPhoto

from .models import PhysicalVerificationLog

verification_router = Router(tags=["Verification"], auth=WorkspaceAuth())

# Soft monthly quota for PLUS+ persisted logs (FREE may still list empty).
PLUS_MONTHLY_LOG_QUOTA = 50


class VerificationIn(Schema):
    method: str = PhysicalVerificationLog.Method.MANUAL
    passed: bool = True
    notes: str = ""
    measured_weight_g: Decimal | None = None
    measured_diameter_mm: Decimal | None = None
    measured_thickness_mm: Decimal | None = None
    measured_sg: Decimal | None = None
    resonance_hz: Decimal | None = None
    sigma_reading: str = ""
    xrf_composition: dict[str, Any] = {}
    evidence_photo_id: UUID | None = None


class VerificationOut(Schema):
    id: UUID
    item_id: UUID
    method: str
    passed: bool
    notes: str
    measured_weight_g: Decimal | None
    measured_diameter_mm: Decimal | None
    measured_thickness_mm: Decimal | None
    measured_sg: Decimal | None
    resonance_hz: Decimal | None
    sigma_reading: str
    xrf_composition: dict[str, Any]
    evidence_photo_id: UUID | None
    created_at: datetime


def _serialize(log: PhysicalVerificationLog) -> VerificationOut:
    return VerificationOut(
        id=log.id,
        item_id=log.item_id,
        method=log.method,
        passed=log.passed,
        notes=log.notes,
        measured_weight_g=log.measured_weight_g,
        measured_diameter_mm=log.measured_diameter_mm,
        measured_thickness_mm=log.measured_thickness_mm,
        measured_sg=log.measured_sg,
        resonance_hz=log.resonance_hz,
        sigma_reading=log.sigma_reading,
        xrf_composition=log.xrf_composition or {},
        evidence_photo_id=log.evidence_photo_id,
        created_at=log.created_at,
    )


def item_is_physically_verified(item: CollectionItem) -> bool:
    return PhysicalVerificationLog.objects.filter(item=item, passed=True).exists()


@verification_router.get("/items/{item_id}/verifications", response=list[VerificationOut])
def list_verifications(request, item_id: UUID):
    item = get_object_or_404(CollectionItem, id=item_id, workspace=request.workspace)
    logs = PhysicalVerificationLog.objects.filter(item=item, workspace=request.workspace)[:100]
    return [_serialize(log) for log in logs]


@verification_router.post("/items/{item_id}/verifications", response=VerificationOut)
def create_verification(request, item_id: UUID, payload: VerificationIn):
    require_editor(request)
    require_tier(request.workspace.owner, PlanTier.PLUS, feature="Physical verification logs")
    item = get_object_or_404(CollectionItem, id=item_id, workspace=request.workspace)
    if payload.method not in PhysicalVerificationLog.Method.values:
        raise HttpError(400, "Invalid method")

    from django.utils import timezone

    month_start = timezone.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    used = PhysicalVerificationLog.objects.filter(
        workspace=request.workspace, created_at__gte=month_start
    ).count()
    if used >= PLUS_MONTHLY_LOG_QUOTA:
        from apps.accounts.models import PlanLimitExceeded, get_user_entitlement_status

        ent = get_user_entitlement_status(request.workspace.owner)
        raise PlanLimitExceeded(
            detail="Monthly physical verification log quota reached",
            limit_type="physical_verification_logs",
            current_usage=used,
            limit=PLUS_MONTHLY_LOG_QUOTA,
            current_tier=ent["tier"],
            required_tier=PlanTier.UNLIMITED,
        )

    photo = None
    if payload.evidence_photo_id:
        photo = get_object_or_404(
            ItemPhoto, id=payload.evidence_photo_id, item=item, workspace=request.workspace
        )

    log = PhysicalVerificationLog.objects.create(
        workspace=request.workspace,
        item=item,
        method=payload.method,
        passed=payload.passed,
        notes=payload.notes,
        measured_weight_g=payload.measured_weight_g,
        measured_diameter_mm=payload.measured_diameter_mm,
        measured_thickness_mm=payload.measured_thickness_mm,
        measured_sg=payload.measured_sg,
        resonance_hz=payload.resonance_hz,
        sigma_reading=payload.sigma_reading,
        xrf_composition=payload.xrf_composition or {},
        evidence_photo=photo,
        created_by=request.auth,
    )
    return _serialize(log)
