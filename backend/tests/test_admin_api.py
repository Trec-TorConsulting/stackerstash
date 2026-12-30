import json
from decimal import Decimal
from uuid import uuid4

import pytest
import respx
from httpx import Response

from apps.accounts.auth import issue_access_token
from apps.accounts.email import RESEND_API_URL
from apps.accounts.models import (
    AuditLog,
    PasswordResetToken,
    User,
    create_default_workspace_for_user,
)
from apps.catalog.models import CollectionItem


@pytest.mark.django_db
def test_admin_endpoints_reject_non_staff(client):
    user = User.objects.create_user(email="collector@example.com", password="password123")
    create_default_workspace_for_user(user)
    token = issue_access_token(user)
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    assert client.get("/api/v1/admin/overview", **headers).status_code == 403
    assert client.get("/api/v1/admin/users", **headers).status_code == 403
    assert client.get("/api/v1/admin/workspaces", **headers).status_code == 403


@pytest.mark.django_db
def test_global_admin_overview_users_and_workspaces(client):
    admin = User.objects.create_superuser(
        email="admin@stackerstash.com",
        password="password123",
        display_name="Global Admin",
    )
    admin_ws = create_default_workspace_for_user(admin, name="Admin Vault")

    member = User.objects.create_user(
        email="stacker@example.com",
        password="password123",
        display_name="Silver Stacker",
    )
    member_ws = create_default_workspace_for_user(member, name="Silver Safe")
    CollectionItem.objects.create(
        workspace=member_ws,
        title="2024 American Silver Eagle",
        category=CollectionItem.Category.COIN,
        metal_type=CollectionItem.MetalType.SILVER,
        quantity=10,
        melt_value_unit=Decimal("30.00"),
        market_value_unit=Decimal("35.00"),
    )

    token = issue_access_token(admin)
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    overview = client.get("/api/v1/admin/overview", **headers)
    assert overview.status_code == 200
    data = overview.json()
    assert data["total_users"] == 2
    assert data["active_users"] == 2
    assert data["admin_users"] == 1
    assert data["total_workspaces"] == 2
    assert data["total_items"] == 1
    assert data["total_market_value"] == "350.00"
    assert data["total_melt_value"] == "300.00"

    users_resp = client.get("/api/v1/admin/users?q=Silver", **headers)
    assert users_resp.status_code == 200
    users = users_resp.json()
    assert len(users) == 1
    assert users[0]["email"] == "stacker@example.com"
    assert users[0]["total_market_value"] == "350.00"

    # Suspend member
    patch_resp = client.patch(
        f"/api/v1/admin/users/{member.id}",
        data={"is_active": False, "is_staff": True},
        content_type="application/json",
        **headers,
    )
    assert patch_resp.status_code == 200
    patched = patch_resp.json()
    assert patched["is_active"] is False
    assert patched["is_staff"] is True

    # Cannot self-deactivate
    self_patch = client.patch(
        f"/api/v1/admin/users/{admin.id}",
        data={"is_active": False},
        content_type="application/json",
        **headers,
    )
    assert self_patch.status_code == 400

    # Workspaces list
    ws_resp = client.get("/api/v1/admin/workspaces", **headers)
    assert ws_resp.status_code == 200
    workspaces = ws_resp.json()
    assert len(workspaces) == 2
    assert any(w["id"] == str(admin_ws.id) for w in workspaces)


@pytest.mark.django_db
def test_admin_overview_reports_background_job_and_dependency_health(client):
    from apps.valuation.models import AppraisalJob
    from apps.vision.models import IdentificationJob

    admin = User.objects.create_superuser(email="ops@stackerstash.com", password="password123")
    ws = create_default_workspace_for_user(admin, name="Ops Vault")
    item = CollectionItem.objects.create(
        workspace=ws,
        title="Queued Eagle",
        ai_enrichment_pending=True,
    )
    item2 = CollectionItem.objects.create(
        workspace=ws,
        title="Running Eagle",
    )
    AppraisalJob.objects.create(workspace=ws, item=item, status=AppraisalJob.Status.PENDING)
    AppraisalJob.objects.create(workspace=ws, item=item2, status=AppraisalJob.Status.RUNNING)
    AppraisalJob.objects.create(workspace=ws, item=item, status=AppraisalJob.Status.FAILED)
    IdentificationJob.objects.create(workspace=ws, provider_used="mock")

    token = issue_access_token(admin)
    resp = client.get("/api/v1/admin/overview", HTTP_AUTHORIZATION=f"Bearer {token}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["pending_appraisals"] == 1
    assert body["running_appraisals"] == 1
    assert body["failed_appraisals_24h"] == 1
    assert body["deferred_ai_items"] == 1
    assert body["recent_identifications_24h"] == 1
    assert body["db_healthy"] is True
    assert isinstance(body["redis_healthy"], bool)


@pytest.mark.django_db
def test_admin_user_aggregates_metrics_across_multiple_vaults(client):
    from apps.accounts.models import Workspace, WorkspaceMembership
    from apps.catalog.models import Container

    admin = User.objects.create_superuser(email="multi_admin@stackerstash.com", password="password123")
    create_default_workspace_for_user(admin, name="Ops Vault")

    collector = User.objects.create_user(email="multivault@example.com", password="password123")
    v1 = create_default_workspace_for_user(collector, name="Personal")
    v2 = Workspace.objects.create(name="IRA Bullion", slug="ira-bullion", owner=collector, is_default=False)
    v3 = Workspace.objects.create(name="Trading Cards", slug="trading-cards", owner=collector, is_default=False)
    WorkspaceMembership.objects.create(workspace=v2, user=collector, role=WorkspaceMembership.Role.OWNER)
    WorkspaceMembership.objects.create(workspace=v3, user=collector, role=WorkspaceMembership.Role.OWNER)

    Container.objects.create(workspace=v1, name="Safe 1")
    Container.objects.create(workspace=v2, name="Safe 2")
    CollectionItem.objects.create(workspace=v1, title="Eagle", quantity=2, market_value_unit=Decimal("35.00"))
    CollectionItem.objects.create(workspace=v2, title="Buffalo", quantity=1, market_value_unit=Decimal("2600.00"))
    CollectionItem.objects.create(workspace=v3, title="Charizard", quantity=1, market_value_unit=Decimal("300.00"))

    token = issue_access_token(admin)
    resp = client.get("/api/v1/admin/users?q=multivault", HTTP_AUTHORIZATION=f"Bearer {token}")
    assert resp.status_code == 200
    row = resp.json()[0]
    assert row["workspace_count"] == 3
    assert row["primary_workspace"]["id"] == str(v1.id)
    assert row["item_count"] == 3
    assert row["container_count"] == 2
    assert row["total_market_value"] == "2970.00"
    assert row["tier"] == "FREE"
    assert row["owned_vault_count"] == 3
    assert row["active_item_count"] == 3


@pytest.mark.django_db
def test_admin_subscription_overrides(client):
    import json

    from apps.accounts.models import PlanTier

    admin = User.objects.create_superuser(email="sub_admin@stackerstash.com", password="password123")
    create_default_workspace_for_user(admin, name="Ops Vault")
    collector = User.objects.create_user(email="vip@example.com", password="password123")
    create_default_workspace_for_user(collector, name="VIP Vault")

    headers = {"HTTP_AUTHORIZATION": f"Bearer {issue_access_token(admin)}"}

    # Override user to DEALER_PRO
    patch_sub = client.patch(
        f"/api/v1/admin/users/{collector.id}/subscription",
        data=json.dumps({
            "tier": "DEALER_PRO",
            "admin_notes": "Enterprise onboarding",
        }),
        content_type="application/json",
        **headers,
    )
    assert patch_sub.status_code == 200
    sub_data = patch_sub.json()
    assert sub_data["tier"] == PlanTier.DEALER_PRO
    assert sub_data["subscription_source"] == "ADMIN_OVERRIDE"

    # Clear override reverts back to FREE
    clr_resp = client.patch(
        f"/api/v1/admin/users/{collector.id}/subscription",
        data=json.dumps({"clear_override": True}),
        content_type="application/json",
        **headers,
    )
    assert clr_resp.status_code == 200
    assert clr_resp.json()["tier"] == "FREE"
    assert clr_resp.json()["subscription_source"] == "DEFAULT"


@pytest.mark.django_db
def test_admin_filters_validation_and_edge_branches(client):
    from apps.accounts.models import AccountSubscription, PlanTier

    su = User.objects.create_superuser(
        email="su-edge@stackerstash.com", password="password123", display_name="SU"
    )
    staff = User.objects.create_user(
        email="staff-edge@stackerstash.com", password="password123", is_staff=True
    )
    inactive = User.objects.create_user(
        email="inactive-edge@example.com", password="password123", is_active=False
    )
    create_default_workspace_for_user(su, name="SU Vault")
    create_default_workspace_for_user(staff, name="Staff Vault")

    su_headers = {"HTTP_AUTHORIZATION": f"Bearer {issue_access_token(su)}"}
    staff_headers = {"HTTP_AUTHORIZATION": f"Bearer {issue_access_token(staff)}"}
    bad_headers = {"HTTP_AUTHORIZATION": "Bearer invalid.jwt.token"}

    # Invalid JWT hits GlobalAdminAuth None return (line 39)
    assert client.get("/api/v1/admin/overview", **bad_headers).status_code == 401

    # Filter status branches (active, inactive, admins) + user with no workspaces (lines 173, 186)
    assert any(
        u["email"] == "inactive-edge@example.com" and u["primary_workspace"] is None
        for u in client.get("/api/v1/admin/users?status=inactive", **su_headers).json()
    )
    assert len(client.get("/api/v1/admin/users?status=active", **su_headers).json()) >= 2
    assert len(client.get("/api/v1/admin/users?status=admins", **su_headers).json()) >= 2

    # Workspaces query filter (line 303)
    assert len(client.get("/api/v1/admin/workspaces?q=Staff", **su_headers).json()) == 1

    # Missing user & permission guards on PATCH /users/{id}
    missing_id = "00000000-0000-0000-0000-000000000077"
    assert (
        client.patch(
            f"/api/v1/admin/users/{missing_id}",
            data=json.dumps({"display_name": "Nope"}),
            content_type="application/json",
            **su_headers,
        ).status_code
        == 404
    )
    # Non-superuser staff cannot strip own staff flag (lines 275-276)
    assert (
        client.patch(
            f"/api/v1/admin/users/{staff.id}",
            data=json.dumps({"is_staff": False}),
            content_type="application/json",
            **staff_headers,
        ).status_code
        == 400
    )
    # Non-superuser staff cannot deactivate superuser (line 279)
    assert (
        client.patch(
            f"/api/v1/admin/users/{su.id}",
            data=json.dumps({"is_active": False}),
            content_type="application/json",
            **staff_headers,
        ).status_code
        == 403
    )
    # Update display_name (lines 289-290)
    dn_resp = client.patch(
        f"/api/v1/admin/users/{inactive.id}",
        data=json.dumps({"display_name": "  Renamed Collector  "}),
        content_type="application/json",
        **su_headers,
    )
    assert dn_resp.status_code == 200 and dn_resp.json()["display_name"] == "Renamed Collector"

    # Subscription patch: 404, invalid tier 400, clear_override preserving Stripe subscription_id (line 366)
    assert (
        client.patch(
            f"/api/v1/admin/users/{missing_id}/subscription",
            data=json.dumps({"tier": "PLUS"}),
            content_type="application/json",
            **su_headers,
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/v1/admin/users/{staff.id}/subscription",
            data=json.dumps({"tier": "NONEXISTENT"}),
            content_type="application/json",
            **su_headers,
        ).status_code
        == 400
    )
    AccountSubscription.objects.update_or_create(
        user=staff,
        defaults={
            "tier": PlanTier.PLUS,
            "source": AccountSubscription.Source.ADMIN_OVERRIDE,
            "stripe_subscription_id": "sub_existing_123",
        },
    )
    clr = client.patch(
        f"/api/v1/admin/users/{staff.id}/subscription",
        data=json.dumps({"clear_override": True}),
        content_type="application/json",
        **su_headers,
    )
    assert clr.status_code == 200 and clr.json()["subscription_source"] == "DEFAULT"
    assert clr.json()["tier"] == "FREE"


@pytest.mark.django_db
def test_rbac_privilege_separation_audit_log_and_tenant_isolation(client):
    from apps.accounts.models import (
        AuditLog,
        WorkspaceMembership,
    )
    from apps.catalog.models import TaxonomyNode

    # 1. Workspace-less superuser can access GlobalAdminAuth even with bogus X-Workspace-Id
    su = User.objects.create_superuser(email="su-noworkspace@stackerstash.com", password="password123")
    assert not WorkspaceMembership.objects.filter(user=su).exists()
    su_headers = {
        "HTTP_AUTHORIZATION": f"Bearer {issue_access_token(su)}",
        "HTTP_X_WORKSPACE_ID": "00000000-0000-0000-0000-000000000099",
    }
    assert client.get("/api/v1/admin/overview", **su_headers).status_code == 200

    # 2. Non-superuser is_staff cannot modify is_staff, is_superuser, or grant/clear ADMIN_OVERRIDE
    staff = User.objects.create_user(email="staff-limited@stackerstash.com", password="password123", is_staff=True)
    target = User.objects.create_user(email="target-user@example.com", password="password123")
    ws_target = create_default_workspace_for_user(target, name="Target Vault")
    staff_headers = {"HTTP_AUTHORIZATION": f"Bearer {issue_access_token(staff)}"}

    assert (
        client.patch(
            f"/api/v1/admin/users/{target.id}",
            data=json.dumps({"is_staff": True}),
            content_type="application/json",
            **staff_headers,
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/admin/users/{su.id}",
            data=json.dumps({"display_name": "Hacked"}),
            content_type="application/json",
            **staff_headers,
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/admin/users/{target.id}/subscription",
            data=json.dumps({"tier": "PLUS"}),
            content_type="application/json",
            **staff_headers,
        ).status_code
        == 403
    )

    # Superuser CAN grant is_staff and ADMIN_OVERRIDE, and AuditLog records both
    assert (
        client.patch(
            f"/api/v1/admin/users/{target.id}",
            data=json.dumps({"is_staff": True}),
            content_type="application/json",
            **su_headers,
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/admin/users/{target.id}/subscription",
            data=json.dumps({"tier": "PLUS"}),
            content_type="application/json",
            **su_headers,
        ).status_code
        == 200
    )
    assert AuditLog.objects.filter(action="admin.user.update", target_id=str(target.id)).exists()
    assert AuditLog.objects.filter(action="admin.subscription.update", target_model="AccountSubscription").exists()

    # 3. VIEWER gets 403 on POST /api/v1/valuation/spots/refresh
    viewer = User.objects.create_user(email="viewer-rbac@example.com", password="password123")
    WorkspaceMembership.objects.create(workspace=ws_target, user=viewer, role=WorkspaceMembership.Role.VIEWER)
    viewer_headers = {
        "HTTP_AUTHORIZATION": f"Bearer {issue_access_token(viewer)}",
        "HTTP_X_WORKSPACE_ID": str(ws_target.id),
    }
    assert client.post("/api/v1/valuation/spots/refresh", **viewer_headers).status_code == 403

    # 4. Non-staff gets 403 on POST /api/v1/catalog/taxonomy/seed
    target_headers = {
        "HTTP_AUTHORIZATION": f"Bearer {issue_access_token(viewer)}",
        "HTTP_X_WORKSPACE_ID": str(ws_target.id),
    }
    assert client.post("/api/v1/catalog/taxonomy/seed", **target_headers).status_code == 403

    # 5. create_item/update_item do not create global TaxonomyNode rows, ignore internal fields, and validate bounds
    owner_headers = {
        "HTTP_AUTHORIZATION": f"Bearer {issue_access_token(target)}",
        "HTTP_X_WORKSPACE_ID": str(ws_target.id),
    }
    before_nodes = TaxonomyNode.objects.count()
    bad_resp = client.post(
        "/api/v1/catalog/items",
        data=json.dumps({"title": "Bad Coin", "weight_value": -1}),
        content_type="application/json",
        **owner_headers,
    )
    assert bad_resp.status_code == 400

    bad_purity = client.post(
        "/api/v1/catalog/items",
        data=json.dumps({"title": "Bad Purity", "purity": 1.5}),
        content_type="application/json",
        **owner_headers,
    )
    assert bad_purity.status_code == 400

    create_resp = client.post(
        "/api/v1/catalog/items",
        data=json.dumps({
            "title": "Custom Taxonomy Coin",
            "taxonomy_path": "Mars / Secret / Custom",
            "ai_confidence": 0.99,
            "valuation_source": "FORGED",
        }),
        content_type="application/json",
        **owner_headers,
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert TaxonomyNode.objects.count() == before_nodes
    assert created["ai_confidence"] is None
    assert created["valuation_source"] != "FORGED"


@pytest.mark.django_db
def test_admin_send_password_reset_email(client, settings):
    settings.RESEND_API_KEY = "re_test_key"
    settings.AUTH_RATE_LIMIT_MAX_ATTEMPTS = 100

    admin = User.objects.create_superuser(
        email="admin-reset@stackerstash.com",
        password="password123",
    )
    member = User.objects.create_user(
        email="needs-reset@example.com",
        password="password123",
        display_name="Needs Reset",
    )
    create_default_workspace_for_user(member)
    headers = {"HTTP_AUTHORIZATION": f"Bearer {issue_access_token(admin)}"}

    with respx.mock:
        route = respx.post(RESEND_API_URL).mock(return_value=Response(200, json={"id": "email_reset"}))
        resp = client.post(
            f"/api/v1/admin/users/{member.id}/send-password-reset",
            **headers,
        )
        assert resp.status_code == 200
        assert "needs-reset@example.com" in resp.json()["detail"]
        assert route.call_count == 1

    assert PasswordResetToken.objects.filter(user=member, used_at__isnull=True).exists()
    assert AuditLog.objects.filter(
        action="admin.user.password_reset",
        target_id=str(member.id),
    ).exists()

    missing = client.post(
        f"/api/v1/admin/users/{uuid4()}/send-password-reset",
        **headers,
    )
    assert missing.status_code == 404

    non_admin = User.objects.create_user(email="plain@example.com", password="password123")
    plain_headers = {"HTTP_AUTHORIZATION": f"Bearer {issue_access_token(non_admin)}"}
    assert (
        client.post(
            f"/api/v1/admin/users/{member.id}/send-password-reset",
            **plain_headers,
        ).status_code
        == 403
    )


@pytest.mark.django_db
def test_admin_send_password_reset_reports_resend_failure(client, settings):
    settings.RESEND_API_KEY = ""
    admin = User.objects.create_superuser(
        email="admin-reset-fail@stackerstash.com",
        password="password123",
    )
    member = User.objects.create_user(
        email="fail-reset@example.com",
        password="password123",
    )
    headers = {"HTTP_AUTHORIZATION": f"Bearer {issue_access_token(admin)}"}
    resp = client.post(
        f"/api/v1/admin/users/{member.id}/send-password-reset",
        **headers,
    )
    assert resp.status_code == 502
    assert "could not be sent" in resp.json()["detail"]


@pytest.mark.django_db
def test_admin_mfa_amr_preserved_across_web_cookie_refresh_and_passkey(client, settings):
    import time

    from django.test import override_settings

    from apps.accounts.auth import decode_access_token
    from apps.accounts.models import UserMFADevice, UserSession
    from apps.accounts.totp import _totp_at, generate_totp_secret, hash_token

    admin = User.objects.create_superuser(
        email="mfa-refresh@stackerstash.com",
        password="password123",
    )
    create_default_workspace_for_user(admin)
    secret = generate_totp_secret()
    device = UserMFADevice.objects.create(user=admin, is_verified=True)
    device.set_secret(secret)
    device.save(update_fields=["encrypted_secret"])

    with override_settings(MFA_ENABLED=True, ADMIN_REQUIRE_MFA=True):
        # 1. Login -> MFA verify (web client sets HttpOnly refresh cookie)
        login_resp = client.post(
            "/api/v1/auth/login",
            data=json.dumps({"email": "mfa-refresh@stackerstash.com", "password": "password123"}),
            content_type="application/json",
            HTTP_X_STACKER_CLIENT="web",
        )
        assert login_resp.status_code == 200
        assert login_resp.json()["mfa_required"] is True
        mfa_tok = login_resp.json()["mfa_token"]

        code = _totp_at(secret, int(time.time()) // 30)
        verify_resp = client.post(
            "/api/v1/auth/mfa/verify",
            data=json.dumps({"mfa_token": mfa_tok, "code": code}),
            content_type="application/json",
            HTTP_X_STACKER_CLIENT="web",
        )
        assert verify_resp.status_code == 200
        initial_tok = verify_resp.json()["access_token"]
        assert "totp" in (decode_access_token(initial_tok) or {}).get("amr", [])
        assert (
            client.get(
                "/api/v1/admin/overview",
                HTTP_AUTHORIZATION=f"Bearer {initial_tok}",
            ).status_code
            == 200
        )

        # 2. Chain two web-cookie refreshes; totp must stay in amr
        ref1 = client.post(
            "/api/v1/auth/refresh",
            data="{}",
            content_type="application/json",
            HTTP_X_STACKER_CLIENT="web",
            HTTP_ORIGIN=settings.APP_BASE_URL,
        )
        assert ref1.status_code == 200
        tok1 = ref1.json()["access_token"]
        assert "totp" in (decode_access_token(tok1) or {}).get("amr", [])
        assert (
            client.get(
                "/api/v1/admin/overview",
                HTTP_AUTHORIZATION=f"Bearer {tok1}",
            ).status_code
            == 200
        )

        ref2 = client.post(
            "/api/v1/auth/refresh",
            data="{}",
            content_type="application/json",
            HTTP_X_STACKER_CLIENT="web",
            HTTP_ORIGIN=settings.APP_BASE_URL,
        )
        assert ref2.status_code == 200
        tok2 = ref2.json()["access_token"]
        assert "totp" in (decode_access_token(tok2) or {}).get("amr", [])
        assert (
            client.get(
                "/api/v1/admin/overview",
                HTTP_AUTHORIZATION=f"Bearer {tok2}",
            ).status_code
            == 200
        )

        # 3. Disabling MFA strips "totp" from active UserSessions
        disable_code = _totp_at(secret, int(time.time()) // 30)
        disable_resp = client.post(
            "/api/v1/auth/mfa/disable",
            data=json.dumps({"code": disable_code}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {tok2}",
        )
        assert disable_resp.status_code == 200

        ref_after_disable = client.post(
            "/api/v1/auth/refresh",
            data="{}",
            content_type="application/json",
            HTTP_X_STACKER_CLIENT="web",
            HTTP_ORIGIN=settings.APP_BASE_URL,
        )
        assert ref_after_disable.status_code == 200
        tok_after = ref_after_disable.json()["access_token"]
        assert (decode_access_token(tok_after) or {}).get("amr") == ["pwd"]
        assert (
            client.get(
                "/api/v1/admin/overview",
                HTTP_AUTHORIZATION=f"Bearer {tok_after}",
            ).status_code
            == 403
        )

        # 4. Legacy session with empty amr fails closed to ["pwd"]
        from datetime import timedelta

        from django.utils import timezone

        raw_legacy = "legacy-refresh-token-123456"
        UserSession.objects.create(
            user=admin,
            token_hash=hash_token(raw_legacy),
            amr=[],
            expires_at=timezone.now() + timedelta(days=1),
        )
        ref_legacy = client.post(
            "/api/v1/auth/refresh",
            data=json.dumps({"refresh_token": raw_legacy}),
            content_type="application/json",
        )
        assert ref_legacy.status_code == 200
        tok_legacy = ref_legacy.json()["access_token"]
        assert (decode_access_token(tok_legacy) or {}).get("amr") == ["pwd"]
        assert (
            client.get(
                "/api/v1/admin/overview",
                HTTP_AUTHORIZATION=f"Bearer {tok_legacy}",
            ).status_code
            == 403
        )

        # 5. Passkey (webauthn) session preserves "webauthn" across refresh
        raw_passkey = "passkey-refresh-token-123456"
        UserSession.objects.create(
            user=admin,
            token_hash=hash_token(raw_passkey),
            amr=["webauthn"],
            expires_at=timezone.now() + timedelta(days=1),
        )
        ref_passkey = client.post(
            "/api/v1/auth/refresh",
            data=json.dumps({"refresh_token": raw_passkey}),
            content_type="application/json",
        )
        assert ref_passkey.status_code == 200
        tok_passkey = ref_passkey.json()["access_token"]
        assert (decode_access_token(tok_passkey) or {}).get("amr") == ["webauthn"]
        assert (
            client.get(
                "/api/v1/admin/overview",
                HTTP_AUTHORIZATION=f"Bearer {tok_passkey}",
            ).status_code
            == 200
        )


@pytest.mark.django_db
def test_admin_billing_settings_rbac_encryption_validation_and_live_effect(client, settings):
    from django.test import override_settings

    from apps.accounts.models import PlatformSetting, get_user_entitlement_status

    superuser = User.objects.create_superuser(
        email="billing-super@stackerstash.com",
        password="password123",
    )
    staff = User.objects.create_user(
        email="billing-staff@stackerstash.com",
        password="password123",
        is_staff=True,
    )
    create_default_workspace_for_user(superuser)
    create_default_workspace_for_user(staff)

    su_headers = {"HTTP_AUTHORIZATION": f"Bearer {issue_access_token(superuser)}"}
    staff_headers = {"HTTP_AUTHORIZATION": f"Bearer {issue_access_token(staff)}"}

    with override_settings(
        STRIPE_SECRET_KEY="",
        STRIPE_WEBHOOK_SECRET="",
        STRIPE_PRICE_PLUS="",
        STRIPE_PRICE_UNLIMITED="",
        STRIPE_PRICE_DEALER_PRO="",
        STRIPE_PRICE_PLUS_ANNUAL="",
        STRIPE_PRICE_UNLIMITED_ANNUAL="",
        STRIPE_PRICE_DEALER_PRO_ANNUAL="",
        APPLE_SHARED_SECRET="",
        GOOGLE_PLAY_SERVICE_ACCOUNT_JSON="",
        BILLING_ENFORCE_TIERS=True,
        APP_BASE_URL="https://stackerstash.com",
        DEBUG=False,
    ):
        # 1. Staff can read (can_edit=False) but cannot mutate (403)
        staff_get = client.get("/api/v1/admin/settings/billing", **staff_headers)
        assert staff_get.status_code == 200
        assert staff_get.json()["can_edit"] is False
        assert staff_get.json()["readiness"]["stripe_checkout_ready"] is False
        assert staff_get.json()["readiness"]["stripe_webhook_ready"] is False

        assert (
            client.put(
                "/api/v1/admin/settings/billing/STRIPE_SECRET_KEY",
                data=json.dumps({"value": "sk_" + "test_1234567890"}),
                content_type="application/json",
                **staff_headers,
            ).status_code
            == 403
        )
        assert (
            client.delete(
                "/api/v1/admin/settings/billing/STRIPE_SECRET_KEY",
                **staff_headers,
            ).status_code
            == 403
        )

        # 2. Validation failures return 400
        invalid_cases = [
            ("UNKNOWN_KEY", "foo"),
            ("STRIPE_SECRET_KEY", "pk_test_wrongprefix"),
            ("STRIPE_SECRET_KEY", ""),
            ("STRIPE_WEBHOOK_SECRET", "bad_secret"),
            ("STRIPE_PRICE_PLUS", "prod_not_a_price"),
            ("GOOGLE_PLAY_SERVICE_ACCOUNT_JSON", "{not valid json"),
            ("GOOGLE_PLAY_SERVICE_ACCOUNT_JSON", "[]"),
            ("BILLING_ENFORCE_TIERS", "maybe"),
            ("APP_BASE_URL", "http://insecure.example.com"),
            ("APP_BASE_URL", "https://stackerstash.com?foo=bar"),
        ]
        for key, bad_val in invalid_cases:
            bad_resp = client.put(
                f"/api/v1/admin/settings/billing/{key}",
                data=json.dumps({"value": bad_val}),
                content_type="application/json",
                **su_headers,
            )
            assert bad_resp.status_code == 400, f"Expected 400 for {key}={bad_val!r}, got {bad_resp.status_code}"

        assert (
            client.delete("/api/v1/admin/settings/billing/UNKNOWN_KEY", **su_headers).status_code
            == 400
        )

        # 3. Initially live plans have checkout_enabled=False and webhook returns 503
        plans_before = {p["tier"]: p for p in client.get("/api/v1/billing/plans").json()}
        assert plans_before["PLUS"]["checkout_enabled"] is False
        assert (
            client.post("/api/v1/billing/webhook", data="{}", content_type="application/json").status_code
            == 503
        )

        # 4. Superuser saves secrets & non-secrets — encrypted at rest, never returned plaintext, audited safely
        raw_sk = "sk_" + "test_supersecretvalue9876"
        raw_whsec = "whsec_" + "supersecretwebhook5432"
        raw_price = "price_plus_monthly_123"
        raw_sa = json.dumps({"type": "service_account", "client_email": "play-bot@stackerstash.iam.gserviceaccount.com"})

        put_sk = client.put(
            "/api/v1/admin/settings/billing/STRIPE_SECRET_KEY",
            data=json.dumps({"value": raw_sk}),
            content_type="application/json",
            **su_headers,
        )
        assert put_sk.status_code == 200
        assert put_sk.json()["can_edit"] is True
        sk_item = next(i for i in put_sk.json()["settings"] if i["key"] == "STRIPE_SECRET_KEY")
        assert sk_item["value"] == ""
        assert sk_item["source"] == "database"
        assert sk_item["is_configured"] is True
        assert raw_sk not in json.dumps(put_sk.json())
        assert sk_item["masked_hint"].endswith("9876")

        sk_row = PlatformSetting.objects.get(key="STRIPE_SECRET_KEY")
        assert sk_row.encrypted_value != raw_sk
        assert sk_row.get_value() == raw_sk

        sk_audit = AuditLog.objects.filter(
            action="admin.platform_setting.update", target_id="STRIPE_SECRET_KEY"
        ).first()
        assert sk_audit is not None
        assert raw_sk not in json.dumps(sk_audit.diff)
        assert sk_audit.diff["masked"] is True

        assert (
            client.put(
                "/api/v1/admin/settings/billing/STRIPE_WEBHOOK_SECRET",
                data=json.dumps({"value": raw_whsec}),
                content_type="application/json",
                **su_headers,
            ).status_code
            == 200
        )
        assert (
            client.put(
                "/api/v1/admin/settings/billing/STRIPE_PRICE_PLUS",
                data=json.dumps({"value": raw_price}),
                content_type="application/json",
                **su_headers,
            ).status_code
            == 200
        )
        put_sa = client.put(
            "/api/v1/admin/settings/billing/GOOGLE_PLAY_SERVICE_ACCOUNT_JSON",
            data=json.dumps({"value": raw_sa}),
            content_type="application/json",
            **su_headers,
        )
        assert put_sa.status_code == 200
        assert put_sa.json()["readiness"]["google_play_ready"] is True
        sa_item = next(
            i for i in put_sa.json()["settings"] if i["key"] == "GOOGLE_PLAY_SERVICE_ACCOUNT_JSON"
        )
        assert sa_item["value"] == ""
        assert "JSON (" in sa_item["masked_hint"]
        assert "play-bot@" not in sa_item["masked_hint"]

        put_base = client.put(
            "/api/v1/admin/settings/billing/APP_BASE_URL",
            data=json.dumps({"value": "https://pay.stackerstash.com/"}),
            content_type="application/json",
            **su_headers,
        )
        assert put_base.status_code == 200
        assert put_base.json()["readiness"]["app_base_url"] == "https://pay.stackerstash.com"
        assert (
            put_base.json()["readiness"]["webhook_urls"]["stripe"]
            == "https://pay.stackerstash.com/api/v1/billing/webhook"
        )

        # Readiness reflects test mode + PLUS monthly + webhook secret
        readiness = put_base.json()["readiness"]
        assert readiness["stripe_live_mode"] is False
        assert readiness["stripe_checkout_ready"] is True
        assert readiness["stripe_monthly_tiers_ready"] == ["PLUS"]
        assert readiness["stripe_webhook_ready"] is True

        # 5. Live billing endpoints immediately reflect DB overrides
        plans_after = {p["tier"]: p for p in client.get("/api/v1/billing/plans").json()}
        assert plans_after["PLUS"]["checkout_enabled"] is True
        assert plans_after["UNLIMITED"]["checkout_enabled"] is False

        # Webhook now validates signature (returns 400 invalid signature instead of 503 missing secret)
        wh_resp = client.post("/api/v1/billing/webhook", data="{}", content_type="application/json")
        assert wh_resp.status_code == 400

        # Tier enforcement toggle takes effect immediately
        assert get_user_entitlement_status(staff)["enforce_tiers"] is True
        assert (
            client.put(
                "/api/v1/admin/settings/billing/BILLING_ENFORCE_TIERS",
                data=json.dumps({"value": "false"}),
                content_type="application/json",
                **su_headers,
            ).status_code
            == 200
        )
        assert get_user_entitlement_status(staff)["enforce_tiers"] is False

        # 6. DELETE clears DB override and reverts to environment value
        del_resp = client.delete(
            "/api/v1/admin/settings/billing/STRIPE_PRICE_PLUS",
            **su_headers,
        )
        assert del_resp.status_code == 200
        assert del_resp.json()["readiness"]["stripe_checkout_ready"] is False
        assert AuditLog.objects.filter(
            action="admin.platform_setting.delete", target_id="STRIPE_PRICE_PLUS"
        ).exists()
        plans_reverted = {p["tier"]: p for p in client.get("/api/v1/billing/plans").json()}
        assert plans_reverted["PLUS"]["checkout_enabled"] is False


@pytest.mark.django_db
def test_platform_settings_edge_cases_and_key_rotation(settings):
    from io import StringIO
    from unittest.mock import patch

    from django.core.management import call_command
    from django.db import OperationalError
    from django.test import override_settings

    from apps.accounts.models import PlatformSetting
    from apps.accounts.platform_settings import (
        _db_setting_row,
        build_admin_billing_settings_payload,
        get_platform_bool,
        get_platform_setting,
        mask_setting_value,
        validate_platform_setting_value,
    )

    # PlatformSetting.__str__ and invalid JSON fallback in set_value
    ps = PlatformSetting(key=PlatformSetting.Key.GOOGLE_PLAY_SERVICE_ACCOUNT_JSON)
    assert str(ps) == "GOOGLE_PLAY_SERVICE_ACCOUNT_JSON"
    ps.set_value("not-json", is_secret=True)
    assert ps.masked_hint == "JSON configured"
    ps.save()

    # mask_setting_value branches
    assert mask_setting_value("STRIPE_SECRET_KEY", "", is_secret=True) == ""
    assert mask_setting_value("GOOGLE_PLAY_SERVICE_ACCOUNT_JSON", "not-json", is_secret=True) == "JSON configured"
    assert mask_setting_value("GOOGLE_PLAY_SERVICE_ACCOUNT_JSON", '{"x": 1}', is_secret=True) == "JSON configured"
    assert mask_setting_value("STRIPE_SECRET_KEY", "abcd1234", is_secret=True) == "••••1234"
    assert mask_setting_value("APP_BASE_URL", "https://example.com", is_secret=False) == "https://example.com"

    # OperationalError fallback on DB reads
    with patch("apps.accounts.models.PlatformSetting.objects.select_related", side_effect=OperationalError("down")):
        assert _db_setting_row("STRIPE_SECRET_KEY") is None
        empty_payload = build_admin_billing_settings_payload(can_edit=True)
        assert empty_payload["can_edit"] is True

    # Decrypt failure fallback for get_platform_setting, get_platform_bool, and payload builder
    bad_str = PlatformSetting(key=PlatformSetting.Key.STRIPE_SECRET_KEY, encrypted_value="corrupt")
    bad_str.save()
    bad_bool = PlatformSetting(key=PlatformSetting.Key.BILLING_ENFORCE_TIERS, encrypted_value="corrupt")
    bad_bool.save()
    with override_settings(STRIPE_SECRET_KEY="sk_" + "live_env9999", BILLING_ENFORCE_TIERS=False):
        assert get_platform_setting("STRIPE_SECRET_KEY") == "sk_" + "live_env9999"
        assert get_platform_bool("BILLING_ENFORCE_TIERS", True) is False
        payload = build_admin_billing_settings_payload(can_edit=True)
        assert payload["readiness"]["stripe_live_mode"] is True

    # Explicit "true" DB bool branch
    bad_bool.set_value("true", is_secret=False)
    bad_bool.save()
    with override_settings(BILLING_ENFORCE_TIERS=False):
        assert get_platform_bool("BILLING_ENFORCE_TIERS", False) is True

    # Validation edge cases (unknown key, DEBUG=True http://, bad scheme, >512 chars)
    with pytest.raises(ValueError, match="Unknown platform setting key"):
        validate_platform_setting_value("UNKNOWN_KEY", "x")
    with override_settings(DEBUG=True):
        assert validate_platform_setting_value("APP_BASE_URL", "http://localhost:5173/") == "http://localhost:5173"
        with pytest.raises(ValueError, match="http:// or https://"):
            validate_platform_setting_value("APP_BASE_URL", "ftp://example.com")
    with pytest.raises(ValueError, match="512 characters"):
        validate_platform_setting_value("APPLE_BUNDLE_ID", "a" * 513)
    assert validate_platform_setting_value("APPLE_BUNDLE_ID", "com.stackerstash.mobile") == "com.stackerstash.mobile"
    assert validate_platform_setting_value("BILLING_ENFORCE_TIERS", "yes") == "true"

    # Default value fallback when settings object has no explicit attribute
    from types import SimpleNamespace

    with patch("apps.accounts.platform_settings.settings", SimpleNamespace(DEBUG=False)):
        defaults_payload = build_admin_billing_settings_payload(can_edit=False)
        bundle_item = next(i for i in defaults_payload["settings"] if i["key"] == "APPLE_BUNDLE_ID")
        assert bundle_item["value"] == "com.stackerstash.mobile"
        assert bundle_item["source"] == "unset"

    # Key rotation rotates both ProviderCredential and PlatformSetting rows
    from apps.accounts.models import ProviderCredential

    u = User.objects.create_user(email="rot@example.com", password="password123")
    ws = create_default_workspace_for_user(u)
    cred = ProviderCredential(workspace=ws, provider=ProviderCredential.Provider.GEMINI)
    cred.set_secret("dummy-key-1234")
    cred.save()
    bad_str.delete()
    out = StringIO()
    call_command("rotate_provider_credentials", stdout=out)
    assert "Rotated 3" in out.getvalue()


@pytest.mark.django_db
def test_global_paas_platform_settings_routes_validation_and_runtime(client):
    from django.test import override_settings

    from apps.accounts.email import _default_reply_to
    from apps.accounts.platform_settings import validate_platform_setting_value
    from apps.accounts.platform_vision import platform_gemini_api_key, platform_gemini_model

    su = User.objects.create_superuser(email="paas-su@example.com", password="password123")
    create_default_workspace_for_user(su)
    token = issue_access_token(su)
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    # Validations for newly added global PaaS setting types
    assert validate_platform_setting_value("RESEND_API_KEY", "re_live_123456") == "re_live_123456"
    with pytest.raises(ValueError, match="re_"):
        validate_platform_setting_value("RESEND_API_KEY", "bad_key")

    assert validate_platform_setting_value("EBAY_OAUTH_ENV", "SANDBOX") == "sandbox"
    with pytest.raises(ValueError, match="production or sandbox"):
        validate_platform_setting_value("EBAY_OAUTH_ENV", "staging")

    assert validate_platform_setting_value("MFA_ENABLED", "false") == "false"
    with pytest.raises(ValueError, match="true or false"):
        validate_platform_setting_value("MFA_ENABLED", "nope")

    assert validate_platform_setting_value("DEALER_ID_RETENTION_DAYS", "365") == "365"
    with pytest.raises(ValueError, match="whole number"):
        validate_platform_setting_value("DEALER_ID_RETENTION_DAYS", "abc")
    with pytest.raises(ValueError, match="0 and 31536000"):
        validate_platform_setting_value("DEALER_ID_RETENTION_DAYS", "-5")

    assert validate_platform_setting_value("PLATFORM_OLLAMA_MIN_CONFIDENCE", "0.85") == "0.85"
    with pytest.raises(ValueError, match="must be a number"):
        validate_platform_setting_value("PLATFORM_OLLAMA_MIN_CONFIDENCE", "high")
    with pytest.raises(ValueError, match="0.0 and 1.0"):
        validate_platform_setting_value("PLATFORM_OLLAMA_MIN_CONFIDENCE", "1.5")

    assert validate_platform_setting_value("PLATFORM_OLLAMA_TIMEOUT_SECONDS", "25") == "25.0"
    with pytest.raises(ValueError, match="greater than 0"):
        validate_platform_setting_value("PLATFORM_OLLAMA_TIMEOUT_SECONDS", "0")

    assert validate_platform_setting_value("PLATFORM_OLLAMA_URL", "https://ollama.example.com/") == "https://ollama.example.com"
    with pytest.raises(ValueError, match="clean http:// or https://"):
        validate_platform_setting_value("PLATFORM_OLLAMA_URL", "ftp://bad.example.com")

    # Alias routes GET/PUT/DELETE /api/v1/admin/settings/platform + live runtime pickup
    resp_get = client.get("/api/v1/admin/settings/platform", **headers)
    assert resp_get.status_code == 200
    keys = {item["key"] for item in resp_get.json()["settings"]}
    assert {
        "RESEND_API_KEY",
        "PLATFORM_GEMINI_API_KEY",
        "PLATFORM_PCGS_API_TOKEN",
        "EBAY_OAUTH_CLIENT_ID",
        "VAPID_PUBLIC_KEY",
        "MFA_ENABLED",
        "GOOGLE_OAUTH_CLIENT_IDS",
        "DEALER_ID_RETENTION_DAYS",
    }.issubset(keys)

    put_resend = client.put(
        "/api/v1/admin/settings/platform/RESEND_API_KEY",
        data=json.dumps({"value": "re_test_999999"}),
        content_type="application/json",
        **headers,
    )
    assert put_resend.status_code == 200
    assert put_resend.json()["readiness"]["email_ready"] is True

    put_reply = client.put(
        "/api/v1/admin/settings/platform/EMAIL_REPLY_TO",
        data=json.dumps({"value": "support@stackerstash.com"}),
        content_type="application/json",
        **headers,
    )
    assert put_reply.status_code == 200
    assert _default_reply_to() == "support@stackerstash.com"

    put_gemini = client.put(
        "/api/v1/admin/settings/platform/PLATFORM_GEMINI_API_KEY",
        data=json.dumps({"value": "AIzaSyTestKey123456"}),
        content_type="application/json",
        **headers,
    )
    assert put_gemini.status_code == 200
    assert put_gemini.json()["readiness"]["platform_ai_ready"] is True
    assert platform_gemini_api_key() == "AIzaSyTestKey123456"

    put_model = client.put(
        "/api/v1/admin/settings/platform/PLATFORM_GEMINI_MODEL",
        data=json.dumps({"value": "gemini-2.5-pro"}),
        content_type="application/json",
        **headers,
    )
    assert put_model.status_code == 200
    assert platform_gemini_model() == "gemini-2.5-pro"

    with override_settings(GOOGLE_OAUTH_CLIENT_IDS=["g1.apps.googleusercontent.com", "g2.apps.googleusercontent.com"]):
        listed = client.get("/api/v1/admin/settings/platform", **headers).json()["settings"]
        g_item = next(i for i in listed if i["key"] == "GOOGLE_OAUTH_CLIENT_IDS")
        assert g_item["value"] == "g1.apps.googleusercontent.com, g2.apps.googleusercontent.com"

    del_resp = client.delete("/api/v1/admin/settings/platform/RESEND_API_KEY", **headers)
    assert del_resp.status_code == 200
    assert del_resp.json()["readiness"]["email_ready"] is False
