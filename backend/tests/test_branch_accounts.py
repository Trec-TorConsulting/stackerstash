"""Branch-coverage regression tests for apps.accounts (admin API, auth, billing, models)."""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import httpx
import pytest
import respx
from django.test import RequestFactory

from apps.accounts import auth as auth_mod
from apps.accounts.auth import issue_access_token
from apps.accounts.models import (
    AccountSubscription,
    DedicatedServerInstance,
    PlanTier,
    ProviderCredential,
    User,
    WorkspaceMembership,
    create_default_workspace_for_user,
)
from apps.accounts.totp import _totp_at
from apps.catalog.models import ItemPhoto


def _h(token, ws_id=None):
    out = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if ws_id is not None:
        out["HTTP_X_WORKSPACE_ID"] = str(ws_id)
    return out


def _j(client, method, url, body=None, **kw):
    return getattr(client, method)(
        url, data=json.dumps(body if body is not None else {}), content_type="application/json", **kw
    )


# ---------------------------------------------------------------- admin_api


@pytest.mark.django_db
def test_admin_user_patch_and_dedicated_instance_noop_branches(api_client, global_admin, user_a):
    admin, _, admin_token = global_admin
    alice, _, _ = user_a
    hdr = _h(admin_token)

    # Superuser editing own account with is_staff=False is allowed (superusers keep access).
    resp = _j(api_client, "patch", f"/api/v1/admin/users/{admin.id}", {"is_staff": False}, **hdr)
    assert resp.status_code == 200

    # Same display name -> no diff entry; empty payload -> no save/audit.
    alice.display_name = "Same Name"
    alice.save(update_fields=["display_name"])
    assert _j(api_client, "patch", f"/api/v1/admin/users/{alice.id}", {"display_name": "Same Name"}, **hdr).status_code == 200
    assert _j(api_client, "patch", f"/api/v1/admin/users/{alice.id}", {}, **hdr).status_code == 200

    # Subscription patch with only admin notes (neither clear_override nor tier).
    resp = _j(api_client, "patch", f"/api/v1/admin/users/{alice.id}/subscription", {"admin_notes": " note "}, **hdr)
    assert resp.status_code == 200

    # Dedicated instance: non-ACTIVE status, ACTIVE with existing provisioned_at, and notes-only patches.
    inst = DedicatedServerInstance.objects.create(user=alice, provisioned_at=datetime.now(UTC))
    url = f"/api/v1/admin/dedicated-instances/{inst.id}"
    assert _j(api_client, "patch", url, {"status": "PROVISIONING"}, **hdr).status_code == 200
    assert _j(api_client, "patch", url, {"status": "ACTIVE"}, **hdr).status_code == 200
    assert _j(api_client, "patch", url, {"admin_notes": "x"}, **hdr).status_code == 200
    assert _j(api_client, "patch", url, {"dedicated_url": "https://dedicated.example.com"}, **hdr).status_code in {200, 400}
    assert _j(api_client, "patch", url, {}, **hdr).status_code == 200


# ---------------------------------------------------------------- accounts api


@pytest.mark.django_db
def test_accounts_api_misc_branches(api_client, user_a, user_b, settings):
    from apps.accounts.api import _list_user_workspaces

    alice, alice_ws, alice_token = user_a
    bob, bob_ws, bob_token = user_b

    # No memberships -> empty aggregate branch.
    loner = User.objects.create_user(email="loner@example.com", password="StrongPassword123!")
    assert _list_user_workspaces(loner) == []

    # Logout without a body, and forgot-password for an unknown email.
    from apps.accounts.api import logout

    lreq = RequestFactory().post("/api/v1/auth/logout")
    lreq.user = alice
    assert logout(lreq, None) == {"detail": "Logged out."}
    assert _j(api_client, "post", "/api/v1/auth/logout", {"refresh_token": ""}, **_h(alice_token)).status_code == 200
    settings.AUTH_RATE_LIMIT_MAX_ATTEMPTS = 100
    assert _j(api_client, "post", "/api/v1/auth/forgot-password", {"email": "nobody@example.com"}).status_code == 200

    # Workspace settings PATCH with no fields is a no-op, and with only auto_sort / currency.
    hdr = _h(issue_access_token(alice), alice_ws.id)
    assert _j(api_client, "patch", "/api/v1/settings/workspace", {}, **hdr).status_code == 200
    assert _j(api_client, "patch", "/api/v1/settings/workspace", {"default_currency": "   "}, **hdr).status_code == 200

    # Invite preview with an authenticated caller who is neither invitee nor owner keeps emails masked.
    from apps.accounts.models import WorkspaceInvitation

    inv = WorkspaceInvitation.objects.create(workspace=alice_ws, email="friend@example.com", invited_by=alice)
    resp = api_client.get(f"/api/v1/auth/invites/{inv.token}", **_h(bob_token))
    assert resp.status_code == 200 and "*" in resp.json()["email"]
    owner_view = api_client.get(f"/api/v1/auth/invites/{inv.token}", **_h(issue_access_token(alice)))
    assert owner_view.json()["email"] == "friend@example.com"


@pytest.mark.django_db
def test_mfa_verify_with_valid_totp_and_delete_flows(api_client, user_a, settings):
    from apps.accounts.models import UserMFADevice

    alice, alice_ws, _ = user_a
    settings.AUTH_RATE_LIMIT_MAX_ATTEMPTS = 100
    secret = "JBSWY3DPEHPK3PXP"
    dev = UserMFADevice(user=alice, is_verified=True)
    dev.set_secret(secret)
    dev.save()
    from apps.accounts.auth import issue_mfa_pending_token

    pending = issue_mfa_pending_token(alice)
    code = _totp_at(secret, int(time.time()) // 30)
    resp = _j(api_client, "post", "/api/v1/auth/mfa/verify", {"mfa_token": pending, "code": code})
    assert resp.status_code == 200


@pytest.mark.django_db
def test_delete_account_and_workspace_media_branches(api_client, user_a, settings, tmp_path):
    from django.core.files.base import ContentFile

    alice, alice_ws, _ = user_a
    token = issue_access_token(alice)
    settings.AUTH_RATE_LIMIT_MAX_ATTEMPTS = 100

    # Second vault whose default is deleted; credentials copy across (existing provider skipped).
    other = create_default_workspace_for_user(alice, name="Second")
    ProviderCredential.objects.create(workspace=alice_ws, provider="GEMINI", encrypted_value="x", masked_hint="x")
    ProviderCredential.objects.create(workspace=alice_ws, provider="PCGS", encrypted_value="y", masked_hint="y")
    ProviderCredential.objects.create(workspace=other, provider="GEMINI", encrypted_value="z", masked_hint="z")
    alice_ws.refresh_from_db()
    other.is_default = False
    other.save(update_fields=["is_default"])
    alice_ws.is_default = True
    alice_ws.save(update_fields=["is_default"])

    # Photos: one with image only, one with thumbnail only, one with neither.
    from apps.catalog.models import CollectionItem

    item = CollectionItem.objects.create(workspace=alice_ws, title="Pic")
    p1 = ItemPhoto(workspace=alice_ws, item=item, label="OBVERSE")
    p1.image.save("a.jpg", ContentFile(b"1"), save=True)
    p2 = ItemPhoto(workspace=alice_ws, item=item, label="REVERSE")
    p2.thumbnail.save("t.jpg", ContentFile(b"2"), save=True)
    ItemPhoto.objects.create(workspace=alice_ws, item=item, label="OTHER")

    resp = api_client.delete(f"/api/v1/auth/workspaces/{alice_ws.id}", **_h(token))
    assert resp.status_code == 204
    assert ProviderCredential.objects.filter(workspace=other, provider="PCGS").exists()

    # Delete account: owned workspace with photos (image-only/thumb-only/none) and a user with no workspaces.
    item2 = CollectionItem.objects.create(workspace=other, title="Pic2")
    q1 = ItemPhoto(workspace=other, item=item2, label="OBVERSE")
    q1.image.save("b.jpg", ContentFile(b"1"), save=True)
    q2 = ItemPhoto(workspace=other, item=item2, label="REVERSE")
    q2.thumbnail.save("c.jpg", ContentFile(b"2"), save=True)
    ItemPhoto.objects.create(workspace=other, item=item2, label="OTHER")
    tok = issue_access_token(alice)
    resp = _j(api_client, "delete", "/api/v1/auth/me", {"password": "StrongPassword123!"}, **_h(tok))
    assert resp.status_code == 204

    solo = User.objects.create_user(email="solo@example.com", password="StrongPassword123!")
    # A user with no owned workspaces: WorkspaceAuth would 401, so call the handler directly.
    from apps.accounts.api import delete_me

    req = RequestFactory().delete("/api/v1/auth/me")
    req.user = solo
    req.META["REMOTE_ADDR"] = "203.0.113.200"
    out = delete_me(req, MagicMock(password="StrongPassword123!"))
    assert out.status_code == 204


# ---------------------------------------------------------------- auth helpers


def test_atomic_incr_redis_client_without_eval_and_role_fallbacks():
    fake_cache = MagicMock()
    fake_cache._cache.get_client.return_value = object()  # no `eval` attribute
    fake_cache.add.return_value = True
    with patch.object(auth_mod, "cache", fake_cache):
        assert auth_mod._atomic_incr("k", 60) == 1

    req = RequestFactory().get("/")
    assert auth_mod.get_request_workspace_role(req) == WorkspaceMembership.Role.VIEWER
    req.workspace = None
    req.user = None
    assert auth_mod.get_request_workspace_role(req) == WorkspaceMembership.Role.VIEWER


@pytest.mark.django_db
def test_get_request_workspace_role_membership_lookup(user_a, viewer_user):
    _, ws, _ = user_a
    viewer, _, _ = viewer_user
    req = RequestFactory().get("/")
    req.workspace = ws
    req.user = viewer
    assert auth_mod.get_request_workspace_role(req) == WorkspaceMembership.Role.VIEWER
    outsider = User.objects.create_user(email="outsider@example.com", password="StrongPassword123!")
    req.user = outsider
    assert auth_mod.get_request_workspace_role(req) == WorkspaceMembership.Role.VIEWER


# ---------------------------------------------------------------- models


@pytest.mark.django_db
def test_models_branch_edges(user_a, settings, monkeypatch):
    from apps.accounts import models as m

    alice, ws, _ = user_a
    # record_audit_event without a request
    m.record_audit_event(action="x.y", actor=alice, target_model="User", target_id=str(alice.id), diff={})

    # resolve credential: non-default workspace without override and default without inherited -> (None, False)
    other = create_default_workspace_for_user(alice, name="Other")
    ws.is_default = True
    ws.save(update_fields=["is_default"])
    other.is_default = False
    other.save(update_fields=["is_default"])
    assert m.resolve_workspace_credential(other, ProviderCredential.Provider.GEMINI) == (None, False)
    ProviderCredential.objects.create(workspace=ws, provider="GEMINI", encrypted_value="x", masked_hint="x")
    got, inherited = m.resolve_workspace_credential(other, ProviderCredential.Provider.GEMINI)
    assert inherited is True and got is not None

    settings.OLLAMA_ALLOWED_HOSTS = []
    assert m.validate_ollama_url("http://ollama.example.com:11434") == "http://ollama.example.com:11434"


@pytest.mark.django_db
def test_rotate_provider_credentials_skips_blank_values(user_a):
    from django.core.management import call_command

    _, ws, _ = user_a
    ProviderCredential.objects.create(workspace=ws, provider="GEMINI", encrypted_value="", masked_hint="")
    call_command("rotate_provider_credentials")


# ---------------------------------------------------------------- billing


def _wh(api_client, settings, event_type, obj, *, event_id="evt_x", created=None):
    settings.STRIPE_WEBHOOK_SECRET = "whsec_test"
    event = {
        "id": event_id,
        "type": event_type,
        "created": created if created is not None else int(time.time()),
        "data": {"object": obj},
    }
    with patch("apps.accounts.billing_api.stripe.Webhook.construct_event", return_value=event):
        return api_client.post(
            "/api/v1/billing/webhook",
            data=b"{}",
            content_type="application/json",
            HTTP_STRIPE_SIGNATURE="sig",
        )


@pytest.mark.django_db
def test_stripe_webhook_event_branches(api_client, user_a, settings):
    alice, _, _ = user_a
    sub, _ = AccountSubscription.objects.get_or_create(user=alice)
    meta = {"user_id": str(alice.id)}

    def reset(**kw):
        AccountSubscription.objects.filter(user=alice).update(
            source=AccountSubscription.Source.DEFAULT,
            tier=PlanTier.FREE,
            stripe_customer_id="cus_1",
            stripe_subscription_id="sub_1",
            last_stripe_event_created=None,
            **kw,
        )

    n = iter(range(1000))

    def fire(event_type, obj, **kw):
        return _wh(api_client, settings, event_type, obj, event_id=f"evt_{next(n)}", **kw)

    # Resolve user via metadata that doesn't exist -> customer lookup -> subscription lookup -> none.
    reset()
    assert fire("customer.deleted", {"metadata": {"user_id": "00000000-0000-0000-0000-000000000009"}, "customer": "cus_1"}).status_code == 200
    assert fire("customer.deleted", {"customer": "cus_nope", "id": "sub_nope"}).json() == {"received": True}
    assert fire("customer.deleted", {}).json() == {"received": True}
    reset()
    assert fire("invoice.payment_failed", {"subscription": "sub_1"}).status_code == 200

    # checkout.session.completed: invalid tier, no customer/subscription, admin override, no-tier.
    reset()
    fire("checkout.session.completed", {"metadata": {**meta, "tier": "BOGUS"}, "payment_status": "paid"})
    reset()
    fire("checkout.session.completed", {"metadata": {**meta, "tier": "PLUS"}, "payment_status": "paid", "customer": "cus_1"})
    reset()
    fire("checkout.session.completed", {"metadata": {**meta, "tier": "PLUS"}, "payment_status": "paid", "subscription": "sub_9"})
    reset(admin_notes="")
    AccountSubscription.objects.filter(user=alice).update(source=AccountSubscription.Source.ADMIN_OVERRIDE)
    fire("checkout.session.completed", {"metadata": {**meta, "tier": "PLUS"}, "payment_status": "paid", "customer": "cus_2", "subscription": "sub_2"})
    assert AccountSubscription.objects.get(user=alice).tier == PlanTier.FREE

    # async_payment_failed / invoice failed / customer.deleted with ADMIN_OVERRIDE source
    fire("checkout.session.async_payment_failed", {"metadata": meta})
    fire("invoice.payment_failed", {"metadata": meta})
    fire("customer.deleted", {"metadata": meta})
    reset()
    fire("checkout.session.async_payment_failed", {"metadata": meta})

    # subscription.updated variants: override source, unknown price id, no id/customer.
    AccountSubscription.objects.filter(user=alice).update(source=AccountSubscription.Source.ADMIN_OVERRIDE)
    fire("customer.subscription.updated", {"metadata": {**meta, "tier": "PLUS"}, "status": "active", "id": "sub_1", "customer": "cus_1"})
    reset()
    fire("customer.subscription.updated", {"metadata": meta, "status": "active"})
    reset()
    fire("customer.subscription.updated", {"metadata": {**meta, "tier": "PLUS"}, "status": "active", "id": "sub_1"})
    fire("customer.subscription.updated", {"metadata": {**meta, "tier": "PLUS"}, "status": "active", "customer": "cus_1"})
    # deleted event with override source
    AccountSubscription.objects.filter(user=alice).update(source=AccountSubscription.Source.ADMIN_OVERRIDE)
    fire("customer.subscription.deleted", {"metadata": meta, "id": "sub_1"})
    # non-dedicated tier keeps no instance; unmatched event type falls through
    assert fire("some.unknown.event", {"metadata": meta}).status_code == 200


@pytest.mark.django_db
def test_sync_subscription_from_stripe_dedicated_keeps_instance(user_a, settings):
    from apps.accounts.billing_api import sync_subscription_from_stripe

    alice, _, _ = user_a
    sub, _ = AccountSubscription.objects.get_or_create(user=alice)
    sub.stripe_subscription_id = "sub_live"
    sub.save()
    settings.STRIPE_SECRET_KEY = "sk_test_x"
    settings.STRIPE_PRICE_IDS = {"DEDICATED": "price_ded"}
    client = MagicMock()
    client.v1.subscriptions.retrieve.return_value = {
        "status": "active",
        "items": {"data": [{"price": {"id": "price_ded"}}]},
    }
    with patch("apps.accounts.billing_api._get_stripe_client", return_value=client), patch(
        "apps.accounts.billing_api._tier_for_price_id", return_value=PlanTier.DEDICATED
    ):
        sync_subscription_from_stripe(sub)
    assert sub.tier == PlanTier.DEDICATED


@pytest.mark.django_db
def test_apple_receipt_sandbox_fallback_and_iap_admin_override(api_client, user_a, settings):
    from apps.accounts.billing_api import _verify_apple_receipt

    settings.APPLE_SHARED_SECRET = "secret"
    with respx.mock:
        respx.post("https://buy.itunes.apple.com/verifyReceipt").mock(
            return_value=httpx.Response(200, json={"status": 21008})
        )
        assert _verify_apple_receipt("r", "t") is False
    with respx.mock:
        respx.post("https://buy.itunes.apple.com/verifyReceipt").mock(
            return_value=httpx.Response(200, json={"status": 0})
        )
        assert _verify_apple_receipt("r", "t") is True

    alice, _, token = user_a
    sub, _ = AccountSubscription.objects.get_or_create(user=alice)
    sub.source = AccountSubscription.Source.ADMIN_OVERRIDE
    sub.save()
    settings.APPLE_SHARED_SECRET = ""
    settings.BILLING_ENFORCE_TIERS = False
    resp = _j(
        api_client,
        "post",
        "/api/v1/billing/iap/verify",
        {"platform": "ios", "product_id": "com.stackerstash.plus.monthly", "transaction_id": "tx1"},
        **_h(token),
    )
    assert resp.status_code == 200
    assert AccountSubscription.objects.get(user=alice).source == AccountSubscription.Source.ADMIN_OVERRIDE
