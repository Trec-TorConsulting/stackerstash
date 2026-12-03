"""Emergency access, container tags, and vault encryption APIs."""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from uuid import UUID

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from ninja import Router, Schema
from ninja.errors import HttpError

from apps.accounts.auth import WorkspaceAuth, require_editor, require_owner
from apps.accounts.models import PlanTier, require_tier
from apps.catalog.models import Container

from .models import (
    ContainerTag,
    EmergencyAccessRequest,
    EmergencyBeneficiary,
    VaultEncryptionConfig,
)
from .stickers import build_container_tag_pdf, build_container_tag_svg

emergency_router = Router(tags=["Emergency"], auth=WorkspaceAuth())
# Public beneficiary portal (token-gated, no workspace auth)
emergency_public_router = Router(tags=["Emergency Public"], auth=None)


class BeneficiaryIn(Schema):
    name: str
    email: str
    waiting_period_days: int = 14


class BeneficiaryOut(Schema):
    id: UUID
    name: str
    email: str
    waiting_period_days: int
    is_active: bool
    invite_token: str


class AccessRequestOut(Schema):
    id: UUID
    beneficiary_id: UUID
    beneficiary_name: str
    status: str
    requested_at: Any
    expires_at: Any
    notes: str


class TagIn(Schema):
    container_id: UUID
    label: str = ""


class TagOut(Schema):
    id: UUID
    container_id: UUID
    label: str
    deep_link: str
    nfc_payload: str
    offline_snapshot: dict


class VaultEncIn(Schema):
    enabled: bool | None = None
    salt_b64: str | None = None
    wrapped_dek_b64: str | None = None
    decoy_wrapped_dek_b64: str | None = None
    webauthn_credential_ids: list[str] | None = None


def _require_unlimited(request):
    require_tier(request.workspace.owner, PlanTier.UNLIMITED, feature="Emergency access & ZK vault")


@emergency_router.get("/beneficiaries", response=list[BeneficiaryOut])
def list_beneficiaries(request):
    _require_unlimited(request)
    return list(EmergencyBeneficiary.objects.filter(workspace=request.workspace, is_active=True))


@emergency_router.post("/beneficiaries", response=BeneficiaryOut)
def create_beneficiary(request, payload: BeneficiaryIn):
    require_owner(request)
    _require_unlimited(request)
    if payload.waiting_period_days not in {7, 14, 30}:
        raise HttpError(400, "waiting_period_days must be 7, 14, or 30")
    ben = EmergencyBeneficiary.objects.create(
        workspace=request.workspace,
        name=payload.name.strip(),
        email=payload.email.strip().lower(),
        waiting_period_days=payload.waiting_period_days,
    )
    return ben


@emergency_router.delete("/beneficiaries/{beneficiary_id}")
def delete_beneficiary(request, beneficiary_id: UUID):
    require_owner(request)
    _require_unlimited(request)
    ben = get_object_or_404(EmergencyBeneficiary, id=beneficiary_id, workspace=request.workspace)
    ben.is_active = False
    ben.save(update_fields=["is_active", "updated_at"])
    return {"ok": True}


@emergency_router.get("/access-requests", response=list[AccessRequestOut])
def list_access_requests(request):
    _require_unlimited(request)
    rows = []
    for req in EmergencyAccessRequest.objects.filter(workspace=request.workspace).select_related(
        "beneficiary"
    )[:50]:
        rows.append(
            AccessRequestOut(
                id=req.id,
                beneficiary_id=req.beneficiary_id,
                beneficiary_name=req.beneficiary.name,
                status=req.status,
                requested_at=req.requested_at,
                expires_at=req.expires_at,
                notes=req.notes,
            )
        )
    return rows


@emergency_router.post("/access-requests/{request_id}/reject")
def reject_access_request(request, request_id: UUID):
    require_owner(request)
    _require_unlimited(request)
    req = get_object_or_404(EmergencyAccessRequest, id=request_id, workspace=request.workspace)
    if req.status in {EmergencyAccessRequest.Status.GRANTED, EmergencyAccessRequest.Status.REJECTED}:
        raise HttpError(409, "Request already resolved")
    req.status = EmergencyAccessRequest.Status.REJECTED
    req.resolved_at = timezone.now()
    req.save(update_fields=["status", "resolved_at"])
    return {"ok": True, "status": req.status}


@emergency_public_router.post("/request/{invite_token}")
def beneficiary_request_access(request, invite_token: str):
    ben = get_object_or_404(EmergencyBeneficiary, invite_token=invite_token, is_active=True)
    active = EmergencyAccessRequest.objects.filter(
        beneficiary=ben,
        status__in=[
            EmergencyAccessRequest.Status.PENDING,
            EmergencyAccessRequest.Status.MIDPOINT_REMINDED,
        ],
    ).exists()
    if active:
        raise HttpError(409, "An access request is already pending")
    now = timezone.now()
    req = EmergencyAccessRequest.objects.create(
        beneficiary=ben,
        workspace=ben.workspace,
        expires_at=now + timedelta(days=ben.waiting_period_days),
        owner_notified_at=now,
    )
    from .tasks import _notify_owner

    _notify_owner(
        req,
        "Emergency vault access requested",
        (
            f"{ben.name} ({ben.email}) requested emergency access. "
            f"Reject in Settings → Emergency Access before {req.expires_at.isoformat()} "
            f"or VIEWER access will be granted automatically."
        ),
    )
    return {
        "id": str(req.id),
        "status": req.status,
        "expires_at": req.expires_at.isoformat(),
        "waiting_period_days": ben.waiting_period_days,
    }


@emergency_router.get("/tags", response=list[TagOut])
def list_tags(request):
    _require_unlimited(request)
    out = []
    for tag in ContainerTag.objects.filter(workspace=request.workspace).select_related("container"):
        out.append(
            TagOut(
                id=tag.id,
                container_id=tag.container_id,
                label=tag.label or tag.container.name,
                deep_link=tag.deep_link,
                nfc_payload=tag.nfc_payload or tag.deep_link,
                offline_snapshot=tag.offline_snapshot,
            )
        )
    return out


@emergency_router.post("/tags", response=TagOut)
def create_tag(request, payload: TagIn):
    require_editor(request)
    _require_unlimited(request)
    container = get_object_or_404(Container, id=payload.container_id, workspace=request.workspace)
    from apps.catalog.models import CollectionItem

    item_count = CollectionItem.objects.filter(container=container).count()
    tag = ContainerTag.objects.create(
        workspace=request.workspace,
        container=container,
        label=payload.label or container.name,
        offline_snapshot={
            "container_id": str(container.id),
            "name": container.name,
            "container_type": container.container_type,
            "location_notes": container.location_notes,
            "item_count": item_count,
        },
    )
    tag.nfc_payload = tag.deep_link
    tag.save(update_fields=["nfc_payload"])
    return TagOut(
        id=tag.id,
        container_id=tag.container_id,
        label=tag.label,
        deep_link=tag.deep_link,
        nfc_payload=tag.nfc_payload,
        offline_snapshot=tag.offline_snapshot,
    )


@emergency_router.get("/tags/{tag_id}")
def get_tag(request, tag_id: UUID):
    """Authenticated + offline-friendly container tag lookup."""
    tag = get_object_or_404(ContainerTag, id=tag_id, workspace=request.workspace)
    return {
        "id": str(tag.id),
        "container_id": str(tag.container_id),
        "label": tag.label,
        "deep_link": tag.deep_link,
        "nfc_payload": tag.nfc_payload or tag.deep_link,
        "offline_snapshot": tag.offline_snapshot,
    }


@emergency_router.get("/tags/{tag_id}/sticker.pdf")
def tag_sticker_pdf(request, tag_id: UUID):
    _require_unlimited(request)
    tag = get_object_or_404(ContainerTag, id=tag_id, workspace=request.workspace)
    pdf = build_container_tag_pdf(tag_id=str(tag.id), deep_link=tag.deep_link, label=tag.label)
    resp = HttpResponse(pdf, content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="container_tag_{tag.id}.pdf"'
    return resp


@emergency_router.get("/tags/{tag_id}/sticker.svg")
def tag_sticker_svg(request, tag_id: UUID):
    _require_unlimited(request)
    tag = get_object_or_404(ContainerTag, id=tag_id, workspace=request.workspace)
    svg = build_container_tag_svg(deep_link=tag.deep_link, label=tag.label)
    return HttpResponse(svg, content_type="image/svg+xml")


@emergency_router.get("/vault-encryption")
def get_vault_encryption(request):
    _require_unlimited(request)
    cfg, _ = VaultEncryptionConfig.objects.get_or_create(workspace=request.workspace)
    return {
        "enabled": cfg.enabled,
        "salt_b64": cfg.salt_b64,
        "wrapped_dek_b64": cfg.wrapped_dek_b64,
        "decoy_wrapped_dek_b64": cfg.decoy_wrapped_dek_b64,
        "webauthn_credential_ids": cfg.webauthn_credential_ids,
    }


@emergency_router.put("/vault-encryption")
def put_vault_encryption(request, payload: VaultEncIn):
    require_owner(request)
    _require_unlimited(request)
    cfg, _ = VaultEncryptionConfig.objects.get_or_create(workspace=request.workspace)
    data = payload.dict(exclude_unset=True)
    for key, value in data.items():
        setattr(cfg, key, value)
    cfg.save()
    return {
        "enabled": cfg.enabled,
        "salt_b64": cfg.salt_b64,
        "wrapped_dek_b64": cfg.wrapped_dek_b64,
        "decoy_wrapped_dek_b64": cfg.decoy_wrapped_dek_b64,
        "webauthn_credential_ids": cfg.webauthn_credential_ids,
    }
