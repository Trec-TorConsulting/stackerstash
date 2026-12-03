"""Dead man's switch, container tags, and vault encryption."""

from __future__ import annotations

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.accounts.models import AccountSubscription, PlanTier, WorkspaceMembership
from apps.catalog.models import Container
from apps.emergency.models import EmergencyAccessRequest, EmergencyBeneficiary, VaultEncryptionConfig
from apps.emergency.tasks import process_emergency_access_requests

BASE = "/api/v1/emergency"


def _h(token, ws=None):
    h = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if ws is not None:
        h["HTTP_X_WORKSPACE_ID"] = str(ws)
    return h


def _tier(user, tier):
    AccountSubscription.objects.update_or_create(
        user=user,
        defaults={
            "tier": tier,
            "source": AccountSubscription.Source.ADMIN_OVERRIDE,
            "status": AccountSubscription.Status.ACTIVE,
        },
    )


@pytest.fixture
def unlimited(user_a):
    user, ws, token = user_a
    _tier(user, PlanTier.UNLIMITED)
    return user, ws, token


def test_beneficiary_and_request_state_machine(api_client, unlimited, user_b):
    _, ws, token = unlimited
    heir_user, _, _ = user_b
    r = api_client.post(
        f"{BASE}/beneficiaries",
        data={"name": "Heir", "email": heir_user.email, "waiting_period_days": 7},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert r.status_code == 200
    ben = EmergencyBeneficiary.objects.get(id=r.json()["id"])

    pub = api_client.post(f"/api/v1/public/emergency/request/{ben.invite_token}")
    assert pub.status_code == 200
    req = EmergencyAccessRequest.objects.get(id=pub.json()["id"])
    assert req.status == EmergencyAccessRequest.Status.PENDING

    # Midpoint
    mid = req.requested_at + timedelta(days=4)
    stats = process_emergency_access_requests(now=mid)
    assert stats["midpoints"] == 1
    req.refresh_from_db()
    assert req.status == EmergencyAccessRequest.Status.MIDPOINT_REMINDED

    # Expiry auto-grant VIEWER
    stats2 = process_emergency_access_requests(now=req.expires_at + timedelta(seconds=1))
    assert stats2["grants"] == 1
    req.refresh_from_db()
    assert req.status == EmergencyAccessRequest.Status.GRANTED
    assert WorkspaceMembership.objects.filter(
        workspace=ws, user=heir_user, role=WorkspaceMembership.Role.VIEWER
    ).exists()


def test_reject_access_request(api_client, unlimited, user_b):
    _, ws, token = unlimited
    heir_user, _, _ = user_b
    ben = EmergencyBeneficiary.objects.create(
        workspace=ws, name="Heir", email=heir_user.email, waiting_period_days=14
    )
    req = EmergencyAccessRequest.objects.create(
        beneficiary=ben,
        workspace=ws,
        expires_at=timezone.now() + timedelta(days=14),
    )
    r = api_client.post(f"{BASE}/access-requests/{req.id}/reject", **_h(token, ws.id))
    assert r.status_code == 200
    req.refresh_from_db()
    assert req.status == EmergencyAccessRequest.Status.REJECTED


def test_container_tag_and_offline_snapshot(api_client, unlimited):
    _, ws, token = unlimited
    container = Container.objects.create(workspace=ws, name="Safe A", container_type=Container.ContainerType.SAFE)
    r = api_client.post(
        f"{BASE}/tags",
        data={"container_id": str(container.id), "label": "Safe sticker"},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert r.status_code == 200
    body = r.json()
    assert body["deep_link"].startswith("stackerstash://container/")
    assert body["offline_snapshot"]["name"] == "Safe A"

    pdf = api_client.get(f"{BASE}/tags/{body['id']}/sticker.pdf", **_h(token, ws.id))
    assert pdf.status_code == 200
    assert pdf.content[:4] == b"%PDF"


def test_vault_encryption_ciphertext_storage(api_client, unlimited):
    _, ws, token = unlimited
    r = api_client.put(
        f"{BASE}/vault-encryption",
        data={
            "enabled": True,
            "salt_b64": "c2FsdA==",
            "wrapped_dek_b64": "d3JhcHBlZA==",
            "decoy_wrapped_dek_b64": "ZGVjb3k=",
            "webauthn_credential_ids": ["cred-1"],
        },
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert r.status_code == 200
    cfg = VaultEncryptionConfig.objects.get(workspace=ws)
    assert cfg.enabled is True
    assert cfg.wrapped_dek_b64 == "d3JhcHBlZA=="
    assert cfg.decoy_wrapped_dek_b64 == "ZGVjb3k="


def test_unlimited_tier_gate(api_client, user_b):
    user, ws, token = user_b
    _tier(user, PlanTier.FREE)
    r = api_client.get(f"{BASE}/beneficiaries", **_h(token, ws.id))
    assert r.status_code == 402
