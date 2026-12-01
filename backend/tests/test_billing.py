from __future__ import annotations

import json
from datetime import UTC, datetime
from unittest.mock import patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.accounts.auth import issue_access_token
from apps.accounts.models import (
    AccountSubscription,
    DedicatedServerInstance,
    PlanTier,
    User,
    Workspace,
    WorkspaceInvitation,
    WorkspaceMembership,
    create_default_workspace_for_user,
)
from apps.catalog.models import CollectionItem


def _headers(token: str, workspace_id=None) -> dict[str, str]:
    h = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if workspace_id is not None:
        h["HTTP_X_WORKSPACE_ID"] = str(workspace_id)
    return h


@pytest.mark.django_db
def test_public_plans_and_default_free_status(api_client, user_a):
    _, _, token = user_a

    plans_resp = api_client.get("/api/v1/billing/plans")
    assert plans_resp.status_code == 200
    plans = plans_resp.json()
    assert [p["tier"] for p in plans] == ["FREE", "PLUS", "UNLIMITED", "DEDICATED"]
    assert plans[0]["max_vaults"] == 1
    assert plans[0]["max_items"] == 100
    assert plans[1]["monthly_price_cents"] == 999
    assert plans[1]["max_vaults"] == 10
    assert plans[1]["max_items"] is None
    assert plans[2]["monthly_price_cents"] == 1999
    assert plans[3]["monthly_price_cents"] == 9999
    assert plans[3]["dedicated_server"] is True

    status_resp = api_client.get("/api/v1/billing/status", **_headers(token))
    assert status_resp.status_code == 200
    st = status_resp.json()
    assert st["tier"] == "FREE"
    assert st["max_vaults"] == 1
    assert st["max_items"] == 100
    assert st["owned_vault_count"] == 1
    assert st["active_item_count"] == 0
    assert st["enforce_tiers"] is True

    me = api_client.get("/api/v1/auth/me", **_headers(token)).json()
    assert me["plan"]["tier"] == "FREE"
    assert me["plan"]["max_vaults"] == 1
    assert me["plan"]["max_items"] == 100


@pytest.mark.django_db
def test_billing_enforce_tiers_false_bypasses_all_caps(api_client, user_a, settings):
    settings.BILLING_ENFORCE_TIERS = False
    alice, ws, token = user_a

    st = api_client.get("/api/v1/billing/status", **_headers(token)).json()
    assert st["enforce_tiers"] is False
    assert st["max_vaults"] is None
    assert st["max_items"] is None

    # Create additional owned vault without paid upgrade
    resp = api_client.post(
        "/api/v1/auth/workspaces",
        data=json.dumps({"name": "Self Hosted Secondary"}),
        content_type="application/json",
        **_headers(token),
    )
    assert resp.status_code == 201

    CollectionItem.objects.bulk_create(
        [
            CollectionItem(
                workspace=ws,
                title=f"Item {i}",
                status=CollectionItem.Status.IN_COLLECTION,
            )
            for i in range(105)
        ]
    )
    over_cap = api_client.post(
        "/api/v1/catalog/items",
        data=json.dumps({"category": "COIN", "title": "106th Unmetered"}),
        content_type="application/json",
        **_headers(token, ws.id),
    )
    assert over_cap.status_code == 201


@pytest.mark.django_db
def test_owned_vault_limits_and_shared_collaborator_exemption(api_client, user_a, user_b):
    alice, _, alice_token = user_a
    bob, _, bob_token = user_b

    # FREE user already has 1 default vault -> creating 2nd returns 402
    blocked = api_client.post(
        "/api/v1/auth/workspaces",
        data=json.dumps({"name": "Extra Vault"}),
        content_type="application/json",
        **_headers(alice_token),
    )
    assert blocked.status_code == 402
    body = blocked.json()
    assert body["code"] == "PLAN_LIMIT_REACHED"
    assert body["limit_type"] == "vaults"
    assert body["limit"] == 1
    assert body["current_usage"] == 1
    assert body["current_tier"] == "FREE"

    # Shared vaults accepted by a FREE user do NOT count against owned-vault limit
    for idx in range(3):
        ext_ws = Workspace.objects.create(
            name=f"Shared From Bob {idx}",
            slug=f"shared-bob-{idx}",
            owner=bob,
            is_default=False,
        )
        inv = WorkspaceInvitation.objects.create(
            workspace=ext_ws,
            invited_by=bob,
            email=alice.email,
            role=WorkspaceInvitation.Role.EDITOR,
        )
        acc = api_client.post(
            f"/api/v1/auth/invites/{inv.token}/accept",
            **_headers(alice_token),
        )
        assert acc.status_code == 200

    # Alice upgrades to PLUS -> can create up to 10 total owned vaults, 11th -> 402
    AccountSubscription.objects.update_or_create(
        user=alice,
        defaults={
            "tier": PlanTier.PLUS,
            "source": AccountSubscription.Source.STRIPE,
            "status": AccountSubscription.Status.ACTIVE,
        },
    )
    for n in range(2, 11):
        ok_ws = api_client.post(
            "/api/v1/auth/workspaces",
            data=json.dumps({"name": f"Vault #{n}"}),
            content_type="application/json",
            **_headers(alice_token),
        )
        assert ok_ws.status_code == 201

    vault_11 = api_client.post(
        "/api/v1/auth/workspaces",
        data=json.dumps({"name": "Vault #11"}),
        content_type="application/json",
        **_headers(alice_token),
    )
    assert vault_11.status_code == 402
    assert vault_11.json()["limit"] == 10

    # UNLIMITED allows creating past 10
    AccountSubscription.objects.filter(user=alice).update(tier=PlanTier.UNLIMITED)
    vault_unlim = api_client.post(
        "/api/v1/auth/workspaces",
        data=json.dumps({"name": "Vault #11 Unlimited"}),
        content_type="application/json",
        **_headers(alice_token),
    )
    assert vault_unlim.status_code == 201


@pytest.mark.django_db
def test_active_item_quotas_csv_imports_sold_downgrade_and_shared_owner_eval(
    api_client, user_a, user_b
):
    alice, alice_ws, alice_token = user_a
    bob, _, bob_token = user_b

    # 95 active entries (including multi-unit tube counted as 1 entry) + 3 SOLD items
    CollectionItem.objects.bulk_create(
        [
            CollectionItem(
                workspace=alice_ws,
                title=f"Eagle #{i}",
                quantity=20 if i == 0 else 1,
                status=CollectionItem.Status.IN_COLLECTION,
            )
            for i in range(95)
        ]
    )
    sold_item = CollectionItem.objects.create(
        workspace=alice_ws,
        title="Sold Sovereign",
        status=CollectionItem.Status.SOLD,
    )

    # CSV import with 10 active rows -> creates first 5 (reaches 100), records 5 quota errors
    csv_lines = ["category,title,status"] + [
        f"COIN,CSV Coin {idx},IN_COLLECTION" for idx in range(10)
    ]
    partial_import = api_client.post(
        "/api/v1/catalog/items/import/csv",
        data={
            "file": SimpleUploadedFile(
                "batch.csv",
                "\n".join(csv_lines).encode("utf-8"),
                content_type="text/csv",
            )
        },
        **_headers(alice_token, alice_ws.id),
    )
    assert partial_import.status_code == 200
    imp_body = partial_import.json()
    assert imp_body["created_count"] == 5
    assert len(imp_body["errors"]) == 5

    # Now at 100 active items: creating, duplicating, reactivating SOLD, and full mapped/raw CSV import -> 402
    assert (
        api_client.post(
            "/api/v1/catalog/items",
            data=json.dumps({"category": "COIN", "title": "101st Blocked"}),
            content_type="application/json",
            **_headers(alice_token, alice_ws.id),
        ).status_code
        == 402
    )
    existing_item = CollectionItem.objects.filter(
        workspace=alice_ws, status=CollectionItem.Status.IN_COLLECTION
    ).first()
    assert (
        api_client.post(
            f"/api/v1/catalog/items/{existing_item.id}/duplicate",
            **_headers(alice_token, alice_ws.id),
        ).status_code
        == 402
    )
    assert (
        api_client.patch(
            f"/api/v1/catalog/items/{sold_item.id}",
            data=json.dumps({"status": "IN_COLLECTION"}),
            content_type="application/json",
            **_headers(alice_token, alice_ws.id),
        ).status_code
        == 402
    )
    assert (
        api_client.post(
            "/api/v1/catalog/items/bulk-update",
            data=json.dumps(
                {"item_ids": [str(sold_item.id)], "status": "IN_COLLECTION"}
            ),
            content_type="application/json",
            **_headers(alice_token, alice_ws.id),
        ).status_code
        == 402
    )

    # Full-zero mapped CSV import returns HTTP 402
    assert (
        api_client.post(
            "/api/v1/catalog/items/import/mapped",
            data={
                "file": SimpleUploadedFile(
                    "mapped.csv",
                    b"title,category\nMapped Overflow,COIN\n",
                    content_type="text/csv",
                )
            },
            **_headers(alice_token, alice_ws.id),
        ).status_code
        == 402
    )

    # Creating a SOLD item while at 100 active is still permitted!
    sold_create = api_client.post(
        "/api/v1/catalog/items",
        data=json.dumps(
            {"category": "COIN", "title": "Already Sold Record", "status": "SOLD"}
        ),
        content_type="application/json",
        **_headers(alice_token, alice_ws.id),
    )
    assert sold_create.status_code == 201

    # Upgrade to PLUS -> add items above 100, share with FREE Bob (EDITOR) who can also add!
    AccountSubscription.objects.update_or_create(
        user=alice,
        defaults={
            "tier": PlanTier.PLUS,
            "source": AccountSubscription.Source.STRIPE,
            "status": AccountSubscription.Status.ACTIVE,
        },
    )
    WorkspaceMembership.objects.create(
        workspace=alice_ws,
        user=bob,
        role=WorkspaceMembership.Role.EDITOR,
    )
    bob_add = api_client.post(
        "/api/v1/catalog/items",
        data=json.dumps({"category": "COIN", "title": "Shared 101st via Owner PLUS"}),
        content_type="application/json",
        **_headers(bob_token, alice_ws.id),
    )
    assert bob_add.status_code == 201

    # Downgrade Alice back to FREE: all 101 items retained, readable & editable, no deletions
    AccountSubscription.objects.filter(user=alice).update(
        tier=PlanTier.FREE,
        status=AccountSubscription.Status.CANCELED,
    )
    assert (
        api_client.get(
            f"/api/v1/catalog/items/{existing_item.id}",
            **_headers(alice_token, alice_ws.id),
        ).status_code
        == 200
    )
    assert (
        api_client.patch(
            f"/api/v1/catalog/items/{existing_item.id}",
            data=json.dumps({"notes": "Still editable after downgrade"}),
            content_type="application/json",
            **_headers(alice_token, alice_ws.id),
        ).status_code
        == 200
    )
    assert (
        api_client.post(
            "/api/v1/catalog/items",
            data=json.dumps({"category": "COIN", "title": "102nd Blocked"}),
            content_type="application/json",
            **_headers(alice_token, alice_ws.id),
        ).status_code
        == 402
    )


@pytest.mark.django_db
def test_stripe_checkout_portal_webhook_and_override_precedence(
    api_client, user_a, settings
):
    alice, _, alice_token = user_a

    # Missing Stripe keys -> 503
    settings.STRIPE_SECRET_KEY = ""
    settings.STRIPE_WEBHOOK_SECRET = ""
    assert (
        api_client.post(
            "/api/v1/billing/checkout",
            data=json.dumps({"tier": "PLUS"}),
            content_type="application/json",
            **_headers(alice_token),
        ).status_code
        == 503
    )
    assert (
        api_client.post("/api/v1/billing/portal", **_headers(alice_token)).status_code
        == 503
    )
    assert (
        api_client.post(
            "/api/v1/billing/webhook",
            data=b"{}",
            content_type="application/json",
        ).status_code
        == 503
    )

    # Configure Stripe test secrets & price IDs
    settings.STRIPE_SECRET_KEY = "sk_test_123"
    settings.STRIPE_WEBHOOK_SECRET = "whsec_123"
    settings.STRIPE_PRICE_PLUS = "price_plus_999"
    settings.STRIPE_PRICE_UNLIMITED = "price_unlim_1999"
    settings.STRIPE_PRICE_DEDICATED = "price_ded_9999"

    from types import SimpleNamespace

    fake_client = SimpleNamespace(
        v1=SimpleNamespace(
            customers=SimpleNamespace(
                create=lambda params, options=None: {"id": "cus_alice_123"}
            ),
            checkout=SimpleNamespace(
                sessions=SimpleNamespace(
                    create=lambda params: {"id": "cs_test_1", "url": "https://checkout.stripe.com/pay/cs_test_1"}
                )
            ),
            billing_portal=SimpleNamespace(
                sessions=SimpleNamespace(
                    create=lambda params: {"url": "https://billing.stripe.com/session/bps_1"}
                )
            ),
        )
    )
    with patch("apps.accounts.billing_api._get_stripe_client", return_value=fake_client):
        co_resp = api_client.post(
            "/api/v1/billing/checkout",
            data=json.dumps({"tier": "DEDICATED", "requested_subdomain": "alice-vault"}),
            content_type="application/json",
            **_headers(alice_token),
        )
        assert co_resp.status_code == 200
        assert co_resp.json()["url"] == "https://checkout.stripe.com/pay/cs_test_1"
        # DedicatedServerInstance is NOT created before paid webhook confirmation
        assert not DedicatedServerInstance.objects.filter(user=alice).exists()

        portal_resp = api_client.post("/api/v1/billing/portal", **_headers(alice_token))
        assert portal_resp.status_code == 200
        assert portal_resp.json()["url"] == "https://billing.stripe.com/session/bps_1"

    # Invalid webhook signature -> 400
    with patch(
        "apps.accounts.billing_api.stripe.Webhook.construct_event",
        side_effect=ValueError("bad sig"),
    ):
        bad_wh = api_client.post(
            "/api/v1/billing/webhook",
            data=b"{}",
            content_type="application/json",
            HTTP_STRIPE_SIGNATURE="invalid",
        )
        assert bad_wh.status_code == 400

    # Valid checkout.session.completed upgrades tier to UNLIMITED
    completed_event = {
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "customer": "cus_alice_123",
                "subscription": "sub_alice_123",
                "payment_status": "paid",
                "metadata": {"user_id": str(alice.id), "tier": "UNLIMITED"},
            }
        },
    }
    with patch(
        "apps.accounts.billing_api.stripe.Webhook.construct_event",
        return_value=completed_event,
    ):
        wh_ok = api_client.post(
            "/api/v1/billing/webhook",
            data=json.dumps(completed_event),
            content_type="application/json",
            HTTP_STRIPE_SIGNATURE="sig_ok",
        )
        assert wh_ok.status_code == 200

    sub = AccountSubscription.objects.get(user=alice)
    assert sub.tier == PlanTier.UNLIMITED
    assert sub.source == AccountSubscription.Source.STRIPE

    # customer.subscription.updated -> DEDICATED creates DedicatedServerInstance
    period_ts = int(datetime(2027, 1, 1, tzinfo=UTC).timestamp())
    updated_event = {
        "type": "customer.subscription.updated",
        "data": {
            "object": {
                "id": "sub_alice_123",
                "customer": "cus_alice_123",
                "status": "active",
                "cancel_at_period_end": False,
                "current_period_end": period_ts,
                "items": {"data": [{"price": {"id": "price_ded_9999"}}]},
            }
        },
    }
    with patch(
        "apps.accounts.billing_api.stripe.Webhook.construct_event",
        return_value=updated_event,
    ):
        assert (
            api_client.post(
                "/api/v1/billing/webhook",
                data=b"{}",
                content_type="application/json",
                HTTP_STRIPE_SIGNATURE="sig_ok",
            ).status_code
            == 200
        )

    sub.refresh_from_db()
    assert sub.tier == PlanTier.DEDICATED
    assert DedicatedServerInstance.objects.filter(user=alice).exists()

    # Global Admin sets ADMIN_OVERRIDE -> subsequent customer.subscription.deleted preserves override
    sub.source = AccountSubscription.Source.ADMIN_OVERRIDE
    sub.tier = PlanTier.DEDICATED
    sub.save()

    deleted_event = {
        "type": "customer.subscription.deleted",
        "data": {"object": {"id": "sub_alice_123", "customer": "cus_alice_123"}},
    }
    with patch(
        "apps.accounts.billing_api.stripe.Webhook.construct_event",
        return_value=deleted_event,
    ):
        assert (
            api_client.post(
                "/api/v1/billing/webhook",
                data=b"{}",
                content_type="application/json",
                HTTP_STRIPE_SIGNATURE="sig_ok",
            ).status_code
            == 200
        )

    sub.refresh_from_db()
    assert sub.tier == PlanTier.DEDICATED
    assert sub.source == AccountSubscription.Source.ADMIN_OVERRIDE

    # Normal Stripe subscription deletion (non-override) reverts to FREE
    sub.source = AccountSubscription.Source.STRIPE
    sub.save()
    with patch(
        "apps.accounts.billing_api.stripe.Webhook.construct_event",
        return_value=deleted_event,
    ):
        assert (
            api_client.post(
                "/api/v1/billing/webhook",
                data=b"{}",
                content_type="application/json",
                HTTP_STRIPE_SIGNATURE="sig_ok",
            ).status_code
            == 200
        )

    sub.refresh_from_db()
    assert sub.tier == PlanTier.FREE
    assert sub.status == AccountSubscription.Status.CANCELED


@pytest.mark.django_db
def test_billing_hardening_idempotency_ordering_and_deletion(api_client, settings):
    from types import SimpleNamespace
    import stripe
    from apps.accounts.auth import issue_access_token
    from apps.accounts.models import (
        AccountSubscription,
        DedicatedServerInstance,
        PlanTier,
        User,
        create_default_workspace_for_user,
        validate_dedicated_subdomain,
        validate_dedicated_url,
    )

    settings.STRIPE_SECRET_KEY = "sk_test_hardening"
    settings.STRIPE_WEBHOOK_SECRET = "whsec_hardening"
    settings.STRIPE_PRICE_PLUS = "price_plus_h"
    settings.STRIPE_PRICE_DEDICATED = "price_ded_h"
    settings.DEDICATED_HOST_BASE_DOMAIN = "stackerstash.com"

    user = User.objects.create_user(email="billhard@example.com", password="Password123!")
    create_default_workspace_for_user(user)
    tok = issue_access_token(user)
    hdr = {"HTTP_AUTHORIZATION": f"Bearer {tok}"}

    # Subdomain & URL validators
    assert validate_dedicated_subdomain("valid-node1") == "valid-node1"
    with pytest.raises(ValueError):
        validate_dedicated_subdomain("admin")
    with pytest.raises(ValueError):
        validate_dedicated_subdomain("A!")
    with pytest.raises(ValueError):
        validate_dedicated_url("http://insecure.stackerstash.com")
    with pytest.raises(ValueError):
        validate_dedicated_url("https://evil.example.com")
    with pytest.raises(ValueError):
        validate_dedicated_url("https://" + "a" * 200 + ".stackerstash.com")
    assert validate_dedicated_url("https://vip.stackerstash.com") == "https://vip.stackerstash.com"

    # Bad subdomain rejected on /checkout with 400
    assert (
        api_client.post(
            "/api/v1/billing/checkout",
            data=json.dumps({"tier": "DEDICATED", "requested_subdomain": "admin"}),
            content_type="application/json",
            **hdr,
        ).status_code
        == 400
    )

    # Unpaid checkout.session.completed does NOT activate subscription
    unpaid_evt = {
        "id": "evt_unpaid_1",
        "type": "checkout.session.completed",
        "created": 2000,
        "data": {
            "object": {
                "customer": "cus_bh",
                "subscription": "sub_bh",
                "payment_status": "unpaid",
                "metadata": {"user_id": str(user.id), "tier": "DEDICATED", "requested_subdomain": "bh-node"},
            }
        },
    }
    with patch("apps.accounts.billing_api.stripe.Webhook.construct_event", return_value=unpaid_evt):
        r = api_client.post("/api/v1/billing/webhook", data=b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="ok")
        assert r.status_code == 200 and r.json()["pending_payment"] is True
        # Duplicate event ID returns duplicate=True
        r_dup = api_client.post("/api/v1/billing/webhook", data=b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="ok")
        assert r_dup.status_code == 200 and r_dup.json()["duplicate"] is True

    sub = AccountSubscription.objects.get(user=user)
    assert sub.tier == PlanTier.FREE

    # Paid async_payment_succeeded activates DEDICATED & creates DedicatedServerInstance
    paid_evt = {
        "id": "evt_paid_2",
        "type": "checkout.session.async_payment_succeeded",
        "created": 3000,
        "data": {
            "object": {
                "customer": "cus_bh",
                "subscription": "sub_bh",
                "payment_status": "paid",
                "metadata": {"user_id": str(user.id), "tier": "DEDICATED", "requested_subdomain": "bh-node"},
            }
        },
    }
    with patch("apps.accounts.billing_api.stripe.Webhook.construct_event", return_value=paid_evt):
        assert api_client.post("/api/v1/billing/webhook", data=b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="ok").status_code == 200
    sub.refresh_from_db()
    assert sub.tier == PlanTier.DEDICATED
    assert DedicatedServerInstance.objects.filter(user=user, requested_subdomain="bh-node").exists()

    # Duplicate active subscription blocked on /checkout with 409
    assert (
        api_client.post(
            "/api/v1/billing/checkout",
            data=json.dumps({"tier": "PLUS"}),
            content_type="application/json",
            **hdr,
        ).status_code
        == 409
    )

    # Stale out-of-order event ignored
    stale_evt = {
        "id": "evt_stale_1",
        "type": "customer.subscription.deleted",
        "created": 1000,
        "data": {"object": {"id": "sub_bh", "customer": "cus_bh"}},
    }
    with patch("apps.accounts.billing_api.stripe.Webhook.construct_event", return_value=stale_evt):
        r_stale = api_client.post("/api/v1/billing/webhook", data=b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="ok")
        assert r_stale.status_code == 200 and r_stale.json()["stale"] is True

    # invoice.payment_failed & async_payment_failed & customer.deleted
    fail_evt = {
        "id": "evt_fail_4",
        "type": "invoice.payment_failed",
        "created": 4000,
        "data": {"object": {"customer": "cus_bh", "subscription": "sub_bh"}},
    }
    with patch("apps.accounts.billing_api.stripe.Webhook.construct_event", return_value=fail_evt):
        assert api_client.post("/api/v1/billing/webhook", data=b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="ok").status_code == 200
    sub.refresh_from_db()
    assert sub.status == AccountSubscription.Status.PAST_DUE

    async_fail_evt = {
        "id": "evt_afail_5",
        "type": "checkout.session.async_payment_failed",
        "created": 4100,
        "data": {"object": {"customer": "cus_bh", "subscription": "sub_bh"}},
    }
    with patch("apps.accounts.billing_api.stripe.Webhook.construct_event", return_value=async_fail_evt):
        assert api_client.post("/api/v1/billing/webhook", data=b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="ok").status_code == 200

    # sync_subscription_from_stripe live Stripe sync & error fallback
    from apps.accounts.billing_api import sync_subscription_from_stripe

    live_client = SimpleNamespace(
        v1=SimpleNamespace(
            subscriptions=SimpleNamespace(
                retrieve=lambda sid: {
                    "status": "active",
                    "cancel_at_period_end": False,
                    "items": {"data": [{"price": {"id": "price_plus_h"}}]},
                }
            )
        )
    )
    with patch("apps.accounts.billing_api._get_stripe_client", return_value=live_client):
        sync_subscription_from_stripe(sub)
        assert sub.tier == PlanTier.PLUS

    err_client = SimpleNamespace(
        v1=SimpleNamespace(
            subscriptions=SimpleNamespace(
                retrieve=lambda sid: (_ for _ in ()).throw(stripe.StripeError("err")),
                cancel=lambda *a, **kw: (_ for _ in ()).throw(stripe.StripeError("stripe down")),
            ),
            customers=SimpleNamespace(
                create=lambda *a, **kw: (_ for _ in ()).throw(stripe.StripeError("cust err"))
            ),
            checkout=SimpleNamespace(
                sessions=SimpleNamespace(
                    create=lambda *a, **kw: (_ for _ in ()).throw(stripe.StripeError("sess err"))
                )
            ),
            billing_portal=SimpleNamespace(
                sessions=SimpleNamespace(
                    create=lambda *a, **kw: (_ for _ in ()).throw(stripe.StripeError("port err"))
                )
            ),
        )
    )
    with patch("apps.accounts.billing_api._get_stripe_client", return_value=err_client):
        sync_subscription_from_stripe(sub)
        assert sub.tier == PlanTier.FREE
        assert api_client.post("/api/v1/billing/portal", **hdr).status_code == 502
        sub.stripe_subscription_id = ""
        sub.status = AccountSubscription.Status.ACTIVE
        sub.save()
        assert (
            api_client.post(
                "/api/v1/billing/checkout",
                data=json.dumps({"tier": "PLUS"}),
                content_type="application/json",
                **hdr,
            ).status_code
            == 502
        )
        sub.stripe_subscription_id = "sub_bh"
        sub.save()

    # Mismatched subscription.deleted ignored (while sub still has cus_bh)
    mismatch_evt = {
        "id": "evt_del_other",
        "type": "customer.subscription.deleted",
        "created": 4500,
        "data": {"object": {"id": "sub_other_999", "customer": "cus_bh"}},
    }
    with patch("apps.accounts.billing_api.stripe.Webhook.construct_event", return_value=mismatch_evt):
        r_mm = api_client.post("/api/v1/billing/webhook", data=b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="ok")
        assert r_mm.json()["ignored_mismatch"] is True

    # sync_subscription_from_stripe canceled branch
    canceled_client = SimpleNamespace(
        v1=SimpleNamespace(
            subscriptions=SimpleNamespace(
                retrieve=lambda sid: {"status": "canceled", "items": {"data": []}}
            )
        )
    )
    with patch("apps.accounts.billing_api._get_stripe_client", return_value=canceled_client):
        sync_subscription_from_stripe(sub)
        assert sub.tier == PlanTier.FREE

    # DELETE /auth/me fails with 503 if Stripe cancel fails, succeeds when Stripe cancel succeeds
    sub.status = AccountSubscription.Status.ACTIVE
    sub.stripe_subscription_id = "sub_bh"
    sub.save()
    failing_client = SimpleNamespace(
        v1=SimpleNamespace(
            subscriptions=SimpleNamespace(
                cancel=lambda *a, **kw: (_ for _ in ()).throw(stripe.StripeError("stripe down"))
            )
        )
    )
    with patch("apps.accounts.billing_api._get_stripe_client", return_value=failing_client):
        assert (
            api_client.delete(
                "/api/v1/auth/me",
                data=json.dumps({"password": "Password123!"}),
                content_type="application/json",
                **hdr,
            ).status_code
            == 503
        )

    # customer.deleted clears customer & subscription
    cust_del_evt = {
        "id": "evt_cdel_6",
        "type": "customer.deleted",
        "created": 5000,
        "data": {"object": {"id": "cus_bh", "customer": "cus_bh"}},
    }
    with patch("apps.accounts.billing_api.stripe.Webhook.construct_event", return_value=cust_del_evt):
        assert api_client.post("/api/v1/billing/webhook", data=b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="ok").status_code == 200
    sub.refresh_from_db()
    assert sub.stripe_customer_id == ""
    assert sub.status == AccountSubscription.Status.CANCELED

    # cancel_stripe_subscription_for_user edge branches: canceled sub, empty STRIPE_SECRET_KEY, and real _get_stripe_client
    from apps.accounts.billing_api import _get_stripe_client, cancel_stripe_subscription_for_user

    assert _get_stripe_client("sk_test_123") is not None
    sub.status = AccountSubscription.Status.CANCELED
    sub.stripe_subscription_id = "sub_canceled_test"
    sub.save()
    cancel_stripe_subscription_for_user(user)
    sub.status = AccountSubscription.Status.ACTIVE
    sub.stripe_subscription_id = "sub_bh_active"
    sub.save()
    orig_sk = settings.STRIPE_SECRET_KEY
    settings.STRIPE_SECRET_KEY = ""
    cancel_stripe_subscription_for_user(user)
    settings.STRIPE_SECRET_KEY = orig_sk

    # Active sub DELETE /auth/me cancels Stripe subscription
    sub.status = AccountSubscription.Status.ACTIVE
    sub.stripe_subscription_id = "sub_bh_active"
    sub.save()
    ok_client = SimpleNamespace(
        v1=SimpleNamespace(subscriptions=SimpleNamespace(cancel=lambda *a, **kw: {"status": "canceled"}))
    )
    with patch("apps.accounts.billing_api._get_stripe_client", return_value=ok_client):
        assert (
            api_client.delete(
                "/api/v1/auth/me",
                data=json.dumps({"password": "Password123!"}),
                content_type="application/json",
                **hdr,
            ).status_code
            == 204
        )


@pytest.mark.django_db
def test_mobile_iap_verify_and_webhooks(api_client, user_a):
    from django.test import override_settings

    _, _, token = user_a
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    assert (
        api_client.post(
            "/api/v1/billing/iap/verify",
            data=json.dumps({"platform": "windows", "product_id": "com.stackerstash.plus.monthly", "transaction_id": "t1"}),
            content_type="application/json",
            **headers,
        ).status_code
        == 400
    )
    assert (
        api_client.post(
            "/api/v1/billing/iap/verify",
            data=json.dumps({"platform": "ios", "product_id": "unknown", "transaction_id": "t1"}),
            content_type="application/json",
            **headers,
        ).status_code
        == 400
    )
    assert (
        api_client.post(
            "/api/v1/billing/iap/verify",
            data=json.dumps({"platform": "ios", "product_id": "com.stackerstash.plus.monthly", "transaction_id": ""}),
            content_type="application/json",
            **headers,
        ).status_code
        == 400
    )

    with override_settings(BILLING_ENFORCE_TIERS=False):
        ios_resp = api_client.post(
            "/api/v1/billing/iap/verify",
            data=json.dumps({
                "platform": "ios",
                "product_id": "com.stackerstash.plus.monthly",
                "transaction_id": "apple_tx_123",
            }),
            content_type="application/json",
            **headers,
        )
        assert ios_resp.status_code == 200
        assert ios_resp.json()["tier"] == "PLUS"
        assert ios_resp.json()["source"] == "APPLE_IAP"

        and_resp = api_client.post(
            "/api/v1/billing/iap/verify",
            data=json.dumps({
                "platform": "android",
                "product_id": "com.stackerstash.unlimited.monthly",
                "transaction_id": "play_tx_456",
            }),
            content_type="application/json",
            **headers,
        )
        assert and_resp.status_code == 200
        assert and_resp.json()["tier"] == "UNLIMITED"
        assert and_resp.json()["source"] == "GOOGLE_PLAY"

    with override_settings(BILLING_ENFORCE_TIERS=True, APPLE_SHARED_SECRET=""):
        bad_resp = api_client.post(
            "/api/v1/billing/iap/verify",
            data=json.dumps({
                "platform": "ios",
                "product_id": "com.stackerstash.plus.monthly",
                "transaction_id": "apple_tx_789",
            }),
            content_type="application/json",
            **headers,
        )
        assert bad_resp.status_code == 402

    assert api_client.post("/api/v1/billing/iap/apple-notifications", data=b"{}", content_type="application/json").status_code == 400
    assert api_client.post(
        "/api/v1/billing/iap/apple-notifications",
        data=json.dumps({"signedPayload": "jws.payload.sig"}),
        content_type="application/json",
    ).status_code == 200
    assert api_client.post("/api/v1/billing/iap/google-rtdn", data=b"{}", content_type="application/json").status_code == 400
    assert api_client.post(
        "/api/v1/billing/iap/google-rtdn",
        data=json.dumps({"message": {"data": "eyJ2ZXJzaW9uIjoiMS4wIn0="}}),
        content_type="application/json",
    ).status_code == 200


@pytest.mark.django_db
def test_delete_account_with_subscription_and_dedicated_instance(api_client):
    user = User.objects.create_user(email="cleanup@example.com", password="Password123!")
    create_default_workspace_for_user(user, name="Temp Vault")
    AccountSubscription.objects.create(user=user, tier=PlanTier.DEDICATED)
    DedicatedServerInstance.objects.create(user=user, requested_subdomain="temp")
    token = issue_access_token(user)

    resp = api_client.delete(
        "/api/v1/auth/me",
        data=json.dumps({"password": "Password123!"}),
        content_type="application/json",
        **_headers(token),
    )
    assert resp.status_code == 204
    assert not User.objects.filter(email="cleanup@example.com").exists()


@pytest.mark.django_db
def test_billing_edge_branches_and_webhook_fallbacks(api_client, settings, user_a):
    from apps.accounts.billing_api import _serialize_dedicated_instance, _tier_for_price_id

    user, _, token = user_a
    headers = _headers(token)

    settings.STRIPE_SECRET_KEY = "sk_test_dummy"
    settings.STRIPE_WEBHOOK_SECRET = "whsec_dummy"
    settings.STRIPE_PRICE_PLUS = "price_plus"
    settings.STRIPE_PRICE_UNLIMITED = "price_unl"
    settings.STRIPE_PRICE_DEDICATED = "price_ded"

    assert _tier_for_price_id("") is None
    assert _tier_for_price_id("price_unknown") is None
    assert _serialize_dedicated_instance(None) is None

    # Invalid tier checkout -> 400; portal without customer -> 400
    assert (
        api_client.post(
            "/api/v1/billing/checkout",
            data=json.dumps({"tier": "FREE"}),
            content_type="application/json",
            **headers,
        ).status_code
        == 400
    )
    assert api_client.post("/api/v1/billing/portal", **headers).status_code == 400

    # Webhook when user cannot be resolved -> 200 received=True
    with patch(
        "apps.accounts.billing_api.stripe.Webhook.construct_event",
        return_value={"type": "checkout.session.completed", "data": {"object": {"id": "sub_none"}}},
    ):
        resp = api_client.post(
            "/api/v1/billing/webhook",
            data=b"{}",
            content_type="application/json",
            HTTP_STRIPE_SIGNATURE="ok",
        )
        assert resp.status_code == 200 and resp.json() == {"received": True}

    # Webhook ADMIN_OVERRIDE fills missing stripe_customer_id
    sub, _ = AccountSubscription.objects.update_or_create(
        user=user,
        defaults={
            "tier": PlanTier.PLUS,
            "source": AccountSubscription.Source.ADMIN_OVERRIDE,
            "stripe_subscription_id": "sub_admin_ovr",
            "stripe_customer_id": "",
        },
    )
    with patch(
        "apps.accounts.billing_api.stripe.Webhook.construct_event",
        return_value={
            "type": "customer.subscription.updated",
            "data": {"object": {"id": "sub_admin_ovr", "customer": "cus_backfill"}},
        },
    ):
        assert (
            api_client.post(
                "/api/v1/billing/webhook",
                data=b"{}",
                content_type="application/json",
                HTTP_STRIPE_SIGNATURE="ok",
            ).status_code
            == 200
        )
    sub.refresh_from_db()
    assert sub.stripe_customer_id == "cus_backfill"

    # Webhook checkout.session.completed for DEDICATED creates DedicatedServerInstance
    sub.source = AccountSubscription.Source.STRIPE
    sub.save()
    with patch(
        "apps.accounts.billing_api.stripe.Webhook.construct_event",
        return_value={
            "type": "checkout.session.completed",
            "data": {
                "object": {
                    "customer": "cus_backfill",
                    "subscription": "sub_ded_999",
                    "payment_status": "paid",
                    "metadata": {
                        "user_id": str(user.id),
                        "tier": "DEDICATED",
                        "requested_subdomain": "gold-node",
                    },
                }
            },
        },
    ):
        assert (
            api_client.post(
                "/api/v1/billing/webhook",
                data=b"{}",
                content_type="application/json",
                HTTP_STRIPE_SIGNATURE="ok",
            ).status_code
            == 200
        )
    assert DedicatedServerInstance.objects.filter(
        user=user, requested_subdomain="gold-node"
    ).exists()
    ded_status = api_client.get("/api/v1/billing/status", **headers)
    assert ded_status.status_code == 200
    assert ded_status.json()["dedicated_instance"]["requested_subdomain"] == "gold-node"

    # Webhook customer.subscription.updated with status='canceled' resets tier to FREE
    with patch(
        "apps.accounts.billing_api.stripe.Webhook.construct_event",
        return_value={
            "type": "customer.subscription.updated",
            "data": {
                "object": {
                    "id": "sub_ded_999",
                    "customer": "cus_backfill",
                    "status": "canceled",
                    "items": {"data": [{"price": {"id": "price_ded"}}]},
                }
            },
        },
    ):
        assert (
            api_client.post(
                "/api/v1/billing/webhook",
                data=b"{}",
                content_type="application/json",
                HTTP_STRIPE_SIGNATURE="ok",
            ).status_code
            == 200
        )
    sub.refresh_from_db()
    assert sub.tier == PlanTier.FREE
    assert sub.status == AccountSubscription.Status.CANCELED


@pytest.mark.django_db
def test_billing_hardening_idempotency_ordering_and_deletion(api_client, settings):
    from types import SimpleNamespace
    import stripe
    from apps.accounts.auth import issue_access_token
    from apps.accounts.models import (
        AccountSubscription,
        DedicatedServerInstance,
        PlanTier,
        User,
        create_default_workspace_for_user,
        validate_dedicated_subdomain,
        validate_dedicated_url,
    )

    settings.STRIPE_SECRET_KEY = "sk_test_hardening"
    settings.STRIPE_WEBHOOK_SECRET = "whsec_hardening"
    settings.STRIPE_PRICE_PLUS = "price_plus_h"
    settings.STRIPE_PRICE_DEDICATED = "price_ded_h"
    settings.DEDICATED_HOST_BASE_DOMAIN = "stackerstash.com"

    user = User.objects.create_user(email="billhard@example.com", password="Password123!")
    create_default_workspace_for_user(user)
    tok = issue_access_token(user)
    hdr = {"HTTP_AUTHORIZATION": f"Bearer {tok}"}

    # Subdomain & URL validators
    assert validate_dedicated_subdomain("valid-node1") == "valid-node1"
    with pytest.raises(ValueError):
        validate_dedicated_subdomain("admin")
    with pytest.raises(ValueError):
        validate_dedicated_subdomain("A!")
    with pytest.raises(ValueError):
        validate_dedicated_url("http://insecure.stackerstash.com")
    with pytest.raises(ValueError):
        validate_dedicated_url("https://evil.example.com")
    with pytest.raises(ValueError):
        validate_dedicated_url("https://" + "a" * 200 + ".stackerstash.com")
    assert validate_dedicated_url("https://vip.stackerstash.com") == "https://vip.stackerstash.com"

    # Bad subdomain rejected on /checkout with 400
    assert (
        api_client.post(
            "/api/v1/billing/checkout",
            data=json.dumps({"tier": "DEDICATED", "requested_subdomain": "admin"}),
            content_type="application/json",
            **hdr,
        ).status_code
        == 400
    )

    # Unpaid checkout.session.completed does NOT activate subscription
    unpaid_evt = {
        "id": "evt_unpaid_1",
        "type": "checkout.session.completed",
        "created": 2000,
        "data": {
            "object": {
                "customer": "cus_bh",
                "subscription": "sub_bh",
                "payment_status": "unpaid",
                "metadata": {"user_id": str(user.id), "tier": "DEDICATED", "requested_subdomain": "bh-node"},
            }
        },
    }
    with patch("apps.accounts.billing_api.stripe.Webhook.construct_event", return_value=unpaid_evt):
        r = api_client.post("/api/v1/billing/webhook", data=b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="ok")
        assert r.status_code == 200 and r.json()["pending_payment"] is True
        # Duplicate event ID returns duplicate=True
        r_dup = api_client.post("/api/v1/billing/webhook", data=b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="ok")
        assert r_dup.status_code == 200 and r_dup.json()["duplicate"] is True

    sub = AccountSubscription.objects.get(user=user)
    assert sub.tier == PlanTier.FREE

    # Paid async_payment_succeeded activates DEDICATED & creates DedicatedServerInstance
    paid_evt = {
        "id": "evt_paid_2",
        "type": "checkout.session.async_payment_succeeded",
        "created": 3000,
        "data": {
            "object": {
                "customer": "cus_bh",
                "subscription": "sub_bh",
                "payment_status": "paid",
                "metadata": {"user_id": str(user.id), "tier": "DEDICATED", "requested_subdomain": "bh-node"},
            }
        },
    }
    with patch("apps.accounts.billing_api.stripe.Webhook.construct_event", return_value=paid_evt):
        assert api_client.post("/api/v1/billing/webhook", data=b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="ok").status_code == 200
    sub.refresh_from_db()
    assert sub.tier == PlanTier.DEDICATED
    assert DedicatedServerInstance.objects.filter(user=user, requested_subdomain="bh-node").exists()

    # Duplicate active subscription blocked on /checkout with 409
    assert (
        api_client.post(
            "/api/v1/billing/checkout",
            data=json.dumps({"tier": "PLUS"}),
            content_type="application/json",
            **hdr,
        ).status_code
        == 409
    )

    # Stale out-of-order event ignored
    stale_evt = {
        "id": "evt_stale_1",
        "type": "customer.subscription.deleted",
        "created": 1000,
        "data": {"object": {"id": "sub_bh", "customer": "cus_bh"}},
    }
    with patch("apps.accounts.billing_api.stripe.Webhook.construct_event", return_value=stale_evt):
        r_stale = api_client.post("/api/v1/billing/webhook", data=b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="ok")
        assert r_stale.status_code == 200 and r_stale.json()["stale"] is True

    # invoice.payment_failed & async_payment_failed & customer.deleted
    fail_evt = {
        "id": "evt_fail_4",
        "type": "invoice.payment_failed",
        "created": 4000,
        "data": {"object": {"customer": "cus_bh", "subscription": "sub_bh"}},
    }
    with patch("apps.accounts.billing_api.stripe.Webhook.construct_event", return_value=fail_evt):
        assert api_client.post("/api/v1/billing/webhook", data=b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="ok").status_code == 200
    sub.refresh_from_db()
    assert sub.status == AccountSubscription.Status.PAST_DUE

    async_fail_evt = {
        "id": "evt_afail_5",
        "type": "checkout.session.async_payment_failed",
        "created": 4100,
        "data": {"object": {"customer": "cus_bh", "subscription": "sub_bh"}},
    }
    with patch("apps.accounts.billing_api.stripe.Webhook.construct_event", return_value=async_fail_evt):
        assert api_client.post("/api/v1/billing/webhook", data=b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="ok").status_code == 200

    # sync_subscription_from_stripe live Stripe sync & error fallback
    from apps.accounts.billing_api import sync_subscription_from_stripe

    live_client = SimpleNamespace(
        v1=SimpleNamespace(
            subscriptions=SimpleNamespace(
                retrieve=lambda sid: {
                    "status": "active",
                    "cancel_at_period_end": False,
                    "items": {"data": [{"price": {"id": "price_plus_h"}}]},
                }
            )
        )
    )
    with patch("apps.accounts.billing_api._get_stripe_client", return_value=live_client):
        sync_subscription_from_stripe(sub)
        assert sub.tier == PlanTier.PLUS

    err_client = SimpleNamespace(
        v1=SimpleNamespace(
            subscriptions=SimpleNamespace(
                retrieve=lambda sid: (_ for _ in ()).throw(stripe.StripeError("err")),
                cancel=lambda *a, **kw: (_ for _ in ()).throw(stripe.StripeError("stripe down")),
            ),
            customers=SimpleNamespace(
                create=lambda *a, **kw: (_ for _ in ()).throw(stripe.StripeError("cust err"))
            ),
            checkout=SimpleNamespace(
                sessions=SimpleNamespace(
                    create=lambda *a, **kw: (_ for _ in ()).throw(stripe.StripeError("sess err"))
                )
            ),
            billing_portal=SimpleNamespace(
                sessions=SimpleNamespace(
                    create=lambda *a, **kw: (_ for _ in ()).throw(stripe.StripeError("port err"))
                )
            ),
        )
    )
    with patch("apps.accounts.billing_api._get_stripe_client", return_value=err_client):
        sync_subscription_from_stripe(sub)
        assert sub.tier == PlanTier.FREE
        assert api_client.post("/api/v1/billing/portal", **hdr).status_code == 502
        sub.stripe_subscription_id = ""
        sub.status = AccountSubscription.Status.ACTIVE
        sub.save()
        assert (
            api_client.post(
                "/api/v1/billing/checkout",
                data=json.dumps({"tier": "PLUS"}),
                content_type="application/json",
                **hdr,
            ).status_code
            == 502
        )
        sub.stripe_subscription_id = "sub_bh"
        sub.save()

    # Mismatched subscription.deleted ignored (while sub still has cus_bh)
    mismatch_evt = {
        "id": "evt_del_other",
        "type": "customer.subscription.deleted",
        "created": 4500,
        "data": {"object": {"id": "sub_other_999", "customer": "cus_bh"}},
    }
    with patch("apps.accounts.billing_api.stripe.Webhook.construct_event", return_value=mismatch_evt):
        r_mm = api_client.post("/api/v1/billing/webhook", data=b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="ok")
        assert r_mm.json()["ignored_mismatch"] is True

    # sync_subscription_from_stripe canceled branch
    canceled_client = SimpleNamespace(
        v1=SimpleNamespace(
            subscriptions=SimpleNamespace(
                retrieve=lambda sid: {"status": "canceled", "items": {"data": []}}
            )
        )
    )
    with patch("apps.accounts.billing_api._get_stripe_client", return_value=canceled_client):
        sync_subscription_from_stripe(sub)
        assert sub.tier == PlanTier.FREE

    # DELETE /auth/me fails with 503 if Stripe cancel fails, succeeds when Stripe cancel succeeds
    sub.status = AccountSubscription.Status.ACTIVE
    sub.stripe_subscription_id = "sub_bh"
    sub.save()
    failing_client = SimpleNamespace(
        v1=SimpleNamespace(
            subscriptions=SimpleNamespace(
                cancel=lambda *a, **kw: (_ for _ in ()).throw(stripe.StripeError("stripe down"))
            )
        )
    )
    with patch("apps.accounts.billing_api._get_stripe_client", return_value=failing_client):
        assert (
            api_client.delete(
                "/api/v1/auth/me",
                data=json.dumps({"password": "Password123!"}),
                content_type="application/json",
                **hdr,
            ).status_code
            == 503
        )

    # customer.deleted clears customer & subscription
    cust_del_evt = {
        "id": "evt_cdel_6",
        "type": "customer.deleted",
        "created": 5000,
        "data": {"object": {"id": "cus_bh", "customer": "cus_bh"}},
    }
    with patch("apps.accounts.billing_api.stripe.Webhook.construct_event", return_value=cust_del_evt):
        assert api_client.post("/api/v1/billing/webhook", data=b"{}", content_type="application/json", HTTP_STRIPE_SIGNATURE="ok").status_code == 200
    sub.refresh_from_db()
    assert sub.stripe_customer_id == ""
    assert sub.status == AccountSubscription.Status.CANCELED

    # cancel_stripe_subscription_for_user edge branches: canceled sub, empty STRIPE_SECRET_KEY, and real _get_stripe_client
    from apps.accounts.billing_api import _get_stripe_client, cancel_stripe_subscription_for_user

    assert _get_stripe_client("sk_test_123") is not None
    sub.status = AccountSubscription.Status.CANCELED
    sub.stripe_subscription_id = "sub_canceled_test"
    sub.save()
    cancel_stripe_subscription_for_user(user)
    sub.status = AccountSubscription.Status.ACTIVE
    sub.stripe_subscription_id = "sub_bh_active"
    sub.save()
    orig_sk = settings.STRIPE_SECRET_KEY
    settings.STRIPE_SECRET_KEY = ""
    cancel_stripe_subscription_for_user(user)
    settings.STRIPE_SECRET_KEY = orig_sk

    # Active sub DELETE /auth/me cancels Stripe subscription
    sub.status = AccountSubscription.Status.ACTIVE
    sub.stripe_subscription_id = "sub_bh_active"
    sub.save()
    ok_client = SimpleNamespace(
        v1=SimpleNamespace(subscriptions=SimpleNamespace(cancel=lambda *a, **kw: {"status": "canceled"}))
    )
    with patch("apps.accounts.billing_api._get_stripe_client", return_value=ok_client):
        assert (
            api_client.delete(
                "/api/v1/auth/me",
                data=json.dumps({"password": "Password123!"}),
                content_type="application/json",
                **hdr,
            ).status_code
            == 204
        )


@pytest.mark.django_db
def test_mobile_iap_verify_and_webhooks(api_client, user_a):
    from django.test import override_settings

    _, _, token = user_a
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    assert (
        api_client.post(
            "/api/v1/billing/iap/verify",
            data=json.dumps({"platform": "windows", "product_id": "com.stackerstash.plus.monthly", "transaction_id": "t1"}),
            content_type="application/json",
            **headers,
        ).status_code
        == 400
    )
    assert (
        api_client.post(
            "/api/v1/billing/iap/verify",
            data=json.dumps({"platform": "ios", "product_id": "unknown", "transaction_id": "t1"}),
            content_type="application/json",
            **headers,
        ).status_code
        == 400
    )
    assert (
        api_client.post(
            "/api/v1/billing/iap/verify",
            data=json.dumps({"platform": "ios", "product_id": "com.stackerstash.plus.monthly", "transaction_id": ""}),
            content_type="application/json",
            **headers,
        ).status_code
        == 400
    )

    with override_settings(BILLING_ENFORCE_TIERS=False):
        ios_resp = api_client.post(
            "/api/v1/billing/iap/verify",
            data=json.dumps({
                "platform": "ios",
                "product_id": "com.stackerstash.plus.monthly",
                "transaction_id": "apple_tx_123",
            }),
            content_type="application/json",
            **headers,
        )
        assert ios_resp.status_code == 200
        assert ios_resp.json()["tier"] == "PLUS"
        assert ios_resp.json()["source"] == "APPLE_IAP"

        and_resp = api_client.post(
            "/api/v1/billing/iap/verify",
            data=json.dumps({
                "platform": "android",
                "product_id": "com.stackerstash.unlimited.monthly",
                "transaction_id": "play_tx_456",
            }),
            content_type="application/json",
            **headers,
        )
        assert and_resp.status_code == 200
        assert and_resp.json()["tier"] == "UNLIMITED"
        assert and_resp.json()["source"] == "GOOGLE_PLAY"

    with override_settings(BILLING_ENFORCE_TIERS=True, APPLE_SHARED_SECRET=""):
        bad_resp = api_client.post(
            "/api/v1/billing/iap/verify",
            data=json.dumps({
                "platform": "ios",
                "product_id": "com.stackerstash.plus.monthly",
                "transaction_id": "apple_tx_789",
            }),
            content_type="application/json",
            **headers,
        )
        assert bad_resp.status_code == 402

    assert api_client.post("/api/v1/billing/iap/apple-notifications", data=b"{}", content_type="application/json").status_code == 400
    assert api_client.post(
        "/api/v1/billing/iap/apple-notifications",
        data=json.dumps({"signedPayload": "jws.payload.sig"}),
        content_type="application/json",
    ).status_code == 200
    assert api_client.post("/api/v1/billing/iap/google-rtdn", data=b"{}", content_type="application/json").status_code == 400
    assert api_client.post(
        "/api/v1/billing/iap/google-rtdn",
        data=json.dumps({"message": {"data": "eyJ2ZXJzaW9uIjoiMS4wIn0="}}),
        content_type="application/json",
    ).status_code == 200

