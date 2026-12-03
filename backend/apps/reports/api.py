"""Insurance profile, estate contacts, and packet download APIs."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from django.http import HttpResponse
from ninja import Router, Schema
from ninja.errors import HttpError

from apps.accounts.auth import WorkspaceAuth, require_editor, require_owner
from apps.accounts.models import PlanTier, require_tier

from .models import EstateContactSheet, InsurancePolicyProfile
from .pdf import build_executor_guide_pdf
from .services import (
    build_insurance_packet_zip,
    build_step_up_basis_report,
    compute_compliance,
    get_or_create_estate_contacts,
    get_or_create_insurance_profile,
)

reports_router = Router(tags=["Reports"], auth=WorkspaceAuth())


class InsuranceProfileIn(Schema):
    carrier_preset: str | None = None
    policy_limit: Decimal | None = None
    itemization_threshold: Decimal | None = None
    policy_number: str | None = None
    carrier_name: str | None = None
    notes: str | None = None
    acquisition_alert_days: int | None = None
    apply_carrier_defaults: bool = False


class EstateContactsIn(Schema):
    spouse_name: str | None = None
    spouse_phone: str | None = None
    spouse_email: str | None = None
    executor_name: str | None = None
    executor_phone: str | None = None
    executor_email: str | None = None
    attorney_name: str | None = None
    attorney_phone: str | None = None
    attorney_email: str | None = None
    cpa_name: str | None = None
    cpa_phone: str | None = None
    cpa_email: str | None = None
    trusted_lcs_name: str | None = None
    trusted_lcs_phone: str | None = None
    trusted_lcs_notes: str | None = None
    bullion_floor_pct_of_spot: Decimal | None = None
    additional_instructions: str | None = None


class StepUpIn(Schema):
    valuation_date: date


def _estate_out(sheet: EstateContactSheet) -> dict[str, Any]:
    return {
        "spouse_name": sheet.spouse_name,
        "spouse_phone": sheet.spouse_phone,
        "spouse_email": sheet.spouse_email,
        "executor_name": sheet.executor_name,
        "executor_phone": sheet.executor_phone,
        "executor_email": sheet.executor_email,
        "attorney_name": sheet.attorney_name,
        "attorney_phone": sheet.attorney_phone,
        "attorney_email": sheet.attorney_email,
        "cpa_name": sheet.cpa_name,
        "cpa_phone": sheet.cpa_phone,
        "cpa_email": sheet.cpa_email,
        "trusted_lcs_name": sheet.trusted_lcs_name,
        "trusted_lcs_phone": sheet.trusted_lcs_phone,
        "trusted_lcs_notes": sheet.trusted_lcs_notes,
        "bullion_floor_pct_of_spot": str(sheet.bullion_floor_pct_of_spot),
        "additional_instructions": sheet.additional_instructions,
    }


@reports_router.get("/insurance-profile")
def get_insurance_profile(request):
    profile = get_or_create_insurance_profile(request.workspace)
    return compute_compliance(request.workspace, profile)


@reports_router.put("/insurance-profile")
def put_insurance_profile(request, payload: InsuranceProfileIn):
    require_editor(request)
    profile = get_or_create_insurance_profile(request.workspace)
    if payload.carrier_preset is not None:
        if payload.carrier_preset not in InsurancePolicyProfile.CarrierPreset.values:
            raise HttpError(400, "Invalid carrier_preset")
        profile.carrier_preset = payload.carrier_preset
        if payload.apply_carrier_defaults or payload.itemization_threshold is None:
            profile.apply_carrier_defaults()
    if payload.policy_limit is not None:
        profile.policy_limit = payload.policy_limit
    if payload.itemization_threshold is not None and not (
        payload.apply_carrier_defaults and payload.carrier_preset
    ):
        profile.itemization_threshold = payload.itemization_threshold
    if payload.policy_number is not None:
        profile.policy_number = payload.policy_number
    if payload.carrier_name is not None:
        profile.carrier_name = payload.carrier_name
    if payload.notes is not None:
        profile.notes = payload.notes
    if payload.acquisition_alert_days is not None:
        profile.acquisition_alert_days = payload.acquisition_alert_days
    profile.save()
    return compute_compliance(request.workspace, profile)


@reports_router.get("/estate-contacts")
def get_estate_contacts(request):
    return _estate_out(get_or_create_estate_contacts(request.workspace))


@reports_router.put("/estate-contacts")
def put_estate_contacts(request, payload: EstateContactsIn):
    require_editor(request)
    sheet = get_or_create_estate_contacts(request.workspace)
    data = payload.dict(exclude_unset=True)
    for key, value in data.items():
        setattr(sheet, key, value)
    sheet.save()
    return _estate_out(sheet)


@reports_router.post("/insurance-packet")
def post_insurance_packet(request):
    require_owner(request)
    require_tier(request.workspace.owner, PlanTier.UNLIMITED, feature="Insurance packet export")
    blob = build_insurance_packet_zip(request.workspace)
    resp = HttpResponse(blob, content_type="application/zip")
    resp["Content-Disposition"] = 'attachment; filename="insurance_packet.zip"'
    return resp


@reports_router.post("/executor-guide")
def post_executor_guide(request):
    require_owner(request)
    require_tier(request.workspace.owner, PlanTier.UNLIMITED, feature="Executor guide")
    from .services import _tier_split

    contacts = get_or_create_estate_contacts(request.workspace)
    tier1, tier2 = _tier_split(request.workspace)
    pdf = build_executor_guide_pdf(
        contacts=_estate_out(contacts),
        bullion_floor_pct=contacts.bullion_floor_pct_of_spot,
        tier1=tier1,
        tier2=tier2,
    )
    resp = HttpResponse(pdf, content_type="application/pdf")
    resp["Content-Disposition"] = 'attachment; filename="Spouse_Executor_Liquidation_Guide.pdf"'
    return resp


@reports_router.post("/step-up-basis")
def post_step_up_basis(request, payload: StepUpIn):
    require_owner(request)
    require_tier(request.workspace.owner, PlanTier.UNLIMITED, feature="Step-up basis report")
    pdf, csv_bytes = build_step_up_basis_report(request.workspace, payload.valuation_date)
    # Multipart-ish ZIP of both
    import zipfile
    import io

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("step_up_basis.pdf", pdf)
        zf.writestr("step_up_basis.csv", csv_bytes)
    resp = HttpResponse(buf.getvalue(), content_type="application/zip")
    resp["Content-Disposition"] = 'attachment; filename="step_up_basis.zip"'
    return resp
