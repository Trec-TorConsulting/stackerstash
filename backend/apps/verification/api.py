"""Physical verification log endpoints nested under catalog items."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from ninja import Router, Schema
from ninja.errors import HttpError

from apps.accounts.auth import WorkspaceAuth, require_editor
from apps.accounts.models import PlanTier
from apps.catalog.models import CollectionItem, ItemPhoto

from .evaluator import evaluate_physical_verification, resolve_expected_specs
from .models import PhysicalVerificationLog

verification_router = Router(tags=["Verification"], auth=WorkspaceAuth())

# Generous monthly quota for FREE persisted logs (counterfeit safety is never paywalled).
FREE_MONTHLY_LOG_QUOTA = 200
PLUS_MONTHLY_LOG_QUOTA = 200


class VerificationIn(Schema):
    method: str = PhysicalVerificationLog.Method.MANUAL
    passed: bool = True
    notes: str = ""
    measured_weight_g: Decimal | None = None
    measured_diameter_mm: Decimal | None = None
    measured_thickness_mm: Decimal | None = None
    measured_sg: Decimal | None = None
    dry_weight_g: Decimal | None = None
    wet_weight_g: Decimal | None = None
    sg_method: str = PhysicalVerificationLog.SgMethod.TARED_WATER_CUP
    magnetic_response: str = CollectionItem.MagneticResponse.UNKNOWN
    resonance_hz: Decimal | None = None
    f1_hz: Decimal | None = None
    f2_hz: Decimal | None = None
    f3_hz: Decimal | None = None
    reed_count_measured: int | None = None
    sigma_reading: str = ""
    xrf_composition: dict[str, Any] = {}
    evidence_photo_id: UUID | None = None


class VerificationOut(Schema):
    id: UUID
    item_id: UUID
    method: str
    passed: bool
    overall_status: str = "PASSED"
    notes: str
    measured_weight_g: Decimal | None
    measured_diameter_mm: Decimal | None
    measured_thickness_mm: Decimal | None
    measured_sg: Decimal | None
    dry_weight_g: Decimal | None = None
    wet_weight_g: Decimal | None = None
    sg_method: str = PhysicalVerificationLog.SgMethod.TARED_WATER_CUP
    magnetic_response: str = CollectionItem.MagneticResponse.UNKNOWN
    resonance_hz: Decimal | None
    f1_hz: Decimal | None = None
    f2_hz: Decimal | None = None
    f3_hz: Decimal | None = None
    reed_count_measured: int | None = None
    evaluated_tolerance_details: dict[str, Any] = {}
    sigma_reading: str
    xrf_composition: dict[str, Any]
    evidence_photo_id: UUID | None
    created_at: datetime


def _serialize(log: PhysicalVerificationLog) -> VerificationOut:
    details = log.evaluated_tolerance_details or {}
    overall = str(log.outcome or details.get("overall_status") or ("PASSED" if log.passed else "FAILED"))
    return VerificationOut(
        id=log.id,
        item_id=log.item_id,
        method=log.method,
        passed=log.passed,
        overall_status=overall,
        notes=log.notes,
        measured_weight_g=log.measured_weight_g,
        measured_diameter_mm=log.measured_diameter_mm,
        measured_thickness_mm=log.measured_thickness_mm,
        measured_sg=log.measured_sg,
        dry_weight_g=log.dry_weight_g,
        wet_weight_g=log.wet_weight_g,
        sg_method=log.sg_method,
        magnetic_response=log.magnetic_response,
        resonance_hz=log.resonance_hz,
        f1_hz=log.f1_hz,
        f2_hz=log.f2_hz,
        f3_hz=log.f3_hz,
        reed_count_measured=log.reed_count_measured,
        evaluated_tolerance_details=details,
        sigma_reading=log.sigma_reading,
        xrf_composition=log.xrf_composition or {},
        evidence_photo_id=log.evidence_photo_id,
        created_at=log.created_at,
    )


def item_is_physically_verified(item: CollectionItem) -> bool:
    return item.physical_auth_status == CollectionItem.PhysicalAuthStatus.PASSED


@verification_router.get("/items/{item_id}/verification-specs")
def get_verification_specs(request, item_id: UUID):
    item = get_object_or_404(CollectionItem, id=item_id, workspace=request.workspace)
    return resolve_expected_specs(item)


@verification_router.get("/items/{item_id}/verifications", response=list[VerificationOut])
def list_verifications(request, item_id: UUID):
    item = get_object_or_404(CollectionItem, id=item_id, workspace=request.workspace)
    logs = PhysicalVerificationLog.objects.filter(item=item, workspace=request.workspace)[:100]
    return [_serialize(log) for log in logs]


@verification_router.post("/items/{item_id}/verifications", response=VerificationOut)
def create_verification(request, item_id: UUID, payload: VerificationIn):
    with transaction.atomic():
        return _create_verification_inner(request, item_id, payload)


def _create_verification_inner(request, item_id: UUID, payload: VerificationIn) -> VerificationOut:
    require_editor(request)
    item = get_object_or_404(CollectionItem, id=item_id, workspace=request.workspace)
    if payload.method not in PhysicalVerificationLog.Method.values:
        raise HttpError(400, "Invalid method")
    sg_method = (payload.sg_method or PhysicalVerificationLog.SgMethod.TARED_WATER_CUP).strip().upper()
    if sg_method not in PhysicalVerificationLog.SgMethod.values:
        raise HttpError(422, f"Invalid sg_method: {payload.sg_method}")
    mag = (payload.magnetic_response or CollectionItem.MagneticResponse.UNKNOWN).strip().upper()
    if mag not in CollectionItem.MagneticResponse.values:
        raise HttpError(422, f"Invalid magnetic_response: {payload.magnetic_response}")

    from apps.accounts.models import PlanLimitExceeded, get_user_entitlement_status

    ent = get_user_entitlement_status(request.workspace.owner)
    if ent["tier"] == PlanTier.FREE:
        month_start = timezone.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        used = PhysicalVerificationLog.objects.filter(
            workspace=request.workspace, created_at__gte=month_start
        ).count()
        if used >= FREE_MONTHLY_LOG_QUOTA:
            raise PlanLimitExceeded(
                detail="Monthly physical verification log quota reached",
                limit_type="physical_verification_logs",
                current_usage=used,
                limit=FREE_MONTHLY_LOG_QUOTA,
                current_tier=ent["tier"],
                required_tier=PlanTier.PLUS,
            )

    photo = None
    if payload.evidence_photo_id:
        photo = get_object_or_404(
            ItemPhoto, id=payload.evidence_photo_id, item=item, workspace=request.workspace
        )

    eval_input = payload.dict()
    eval_input["sg_method"] = sg_method
    eval_input["magnetic_response"] = mag
    try:
        evaluation = evaluate_physical_verification(item, eval_input)
    except ValueError as exc:
        raise HttpError(422, str(exc)) from exc

    computed_sg = evaluation["computed_sg"]
    expected = evaluation["expected_specs"]
    overall_status = evaluation["overall_status"]
    passed = bool(evaluation["passed"])
    details = {
        "overall_status": overall_status,
        "checks": evaluation["checks"],
        "expected_specs": expected,
    }

    log = PhysicalVerificationLog.objects.create(
        workspace=request.workspace,
        item=item,
        method=payload.method,
        passed=passed,
        outcome=overall_status,
        notes=payload.notes,
        measured_weight_g=payload.measured_weight_g,
        measured_diameter_mm=payload.measured_diameter_mm,
        measured_thickness_mm=payload.measured_thickness_mm,
        measured_sg=computed_sg,
        dry_weight_g=payload.dry_weight_g,
        wet_weight_g=payload.wet_weight_g,
        sg_method=sg_method,
        magnetic_response=mag,
        resonance_hz=payload.resonance_hz or payload.f1_hz,
        f1_hz=payload.f1_hz or payload.resonance_hz,
        f2_hz=payload.f2_hz,
        f3_hz=payload.f3_hz,
        reed_count_measured=payload.reed_count_measured,
        evaluated_tolerance_details=details,
        sigma_reading=payload.sigma_reading,
        xrf_composition=payload.xrf_composition or {},
        evidence_photo=photo,
        created_by=request.auth,
    )

    # Atomically update denormalized summary columns on CollectionItem.
    item.physical_auth_status = (
        CollectionItem.PhysicalAuthStatus.UNVERIFIED
        if overall_status == PhysicalVerificationLog.Outcome.INCONCLUSIVE
        else overall_status
    )
    item.last_verified_at = log.created_at
    if payload.measured_weight_g is not None:
        item.measured_weight_g = payload.measured_weight_g
    if payload.measured_diameter_mm is not None:
        item.measured_diameter_mm = payload.measured_diameter_mm
    if payload.measured_thickness_mm is not None:
        item.measured_thickness_mm = payload.measured_thickness_mm
    if computed_sg is not None:
        item.measured_sg = computed_sg
    if (payload.f1_hz or payload.resonance_hz) is not None:
        item.measured_ping_hz = payload.f1_hz or payload.resonance_hz
    if mag != CollectionItem.MagneticResponse.UNKNOWN:
        item.magnetic_response = mag
    if expected.get("weight_tolerance_g") is not None and item.weight_tolerance_g is None:
        item.weight_tolerance_g = Decimal(expected["weight_tolerance_g"])
    if expected.get("specific_gravity_target") is not None and item.specific_gravity_target is None:
        item.specific_gravity_target = Decimal(expected["specific_gravity_target"])
    if expected.get("acoustic_scoring_available") and expected.get("f1_hz") is not None and item.ping_frequency_hz_target is None:
        item.ping_frequency_hz_target = Decimal(expected["f1_hz"])
    item.save()

    return _serialize(log)
