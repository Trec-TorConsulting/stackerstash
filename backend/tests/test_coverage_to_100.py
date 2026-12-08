"""Targeted tests to close statement-coverage gaps toward fail_under=100."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from django.core.cache import cache
from django.http import HttpRequest
from django.test import override_settings
from django.utils import timezone
from ninja.errors import HttpError
from PIL import Image

from apps.accounts.models import AccountSubscription, PlanTier
from apps.catalog import image_processing as ip
from apps.catalog.fractional_metal import (
    apply_fractional_specs_to_item,
    fine_troy_oz_for_key,
    normalize_fractional_metal_candidate,
    parse_fractional_metal_key,
)
from apps.catalog.models import CollectionItem, Container
from apps.developer import accounting, apikey_auth, cdn, webhooks
from apps.developer.models import (
    AccountingConnection,
    ApiKey,
    CdnExchangeCredential,
    WebhookDeliveryLog,
    WebhookEndpoint,
    generate_api_key_material,
)
from apps.developer.tasks import deliver_webhook_task, retry_pending_webhooks_task
from apps.emergency.models import EmergencyAccessRequest, EmergencyBeneficiary, VaultEncryptionConfig
from apps.emergency.stickers import build_container_tag_svg
from apps.grading.models import GradingSubmissionBatch
from apps.grading.services import allocate_batch_fees, set_batch_status
from apps.group_grading.allocator import allocate_shared_fees
from apps.group_grading.models import GroupSubmissionBatch
from apps.liquidity.models import DealAlertRule
from apps.liquidity.services import anonymized_item_snapshot, compute_premium, haversine_miles, search_dealers
from apps.liquidity.tasks import evaluate_deal_alerts_task
from apps.reports.models import InsurancePolicyProfile

DEV = "/api/v1/developer"
INT = "/api/v1/integrations"
PUB = "/api/v1/public"
EMG = "/api/v1/emergency"
GRD = "/api/v1/grading"
GRP = "/api/v1/group-grading"
LIQ = "/api/v1/liquidity"
RPT = "/api/v1/reports"


def _h(token, ws=None):
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if ws is not None:
        headers["HTTP_X_WORKSPACE_ID"] = str(ws)
    return headers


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


@pytest.fixture
def dealer(user_a):
    user, ws, token = user_a
    _tier(user, PlanTier.DEALER_PRO)
    return user, ws, token


# ---------------------------------------------------------------------------
# Developer API + apikey_auth + tasks + webhooks + cdn + accounting
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_developer_api_endpoints_and_validation(api_client, unlimited, dealer, monkeypatch):
    _, u_ws, u_tok = unlimited
    _, d_ws, d_tok = dealer

    listed = api_client.get(f"{DEV}/api-keys", **_h(u_tok, u_ws.id))
    assert listed.status_code == 200

    bad_scope = api_client.post(
        f"{DEV}/api-keys",
        data={"name": "x", "scopes": []},
        content_type="application/json",
        **_h(u_tok, u_ws.id),
    )
    assert bad_scope.status_code == 400

    unknown_scope = api_client.post(
        f"{DEV}/api-keys",
        data={"name": "x", "scopes": ["nope:read"]},
        content_type="application/json",
        **_h(u_tok, u_ws.id),
    )
    assert unknown_scope.status_code == 400

    bad_rpm = api_client.post(
        f"{DEV}/api-keys",
        data={"name": "x", "scopes": ["items:read"], "rate_limit_rpm": 0},
        content_type="application/json",
        **_h(u_tok, u_ws.id),
    )
    assert bad_rpm.status_code == 400

    created = api_client.post(
        f"{DEV}/api-keys",
        data={"name": "revoke-me", "scopes": ["items:read"]},
        content_type="application/json",
        **_h(u_tok, u_ws.id),
    )
    key_id = created.json()["id"]
    revoked = api_client.delete(f"{DEV}/api-keys/{key_id}", **_h(u_tok, u_ws.id))
    assert revoked.status_code == 204

    hooks = api_client.get(f"{DEV}/webhooks", **_h(d_tok, d_ws.id))
    assert hooks.status_code == 200

    bad_url = api_client.post(
        f"{DEV}/webhooks",
        data={"url": "http://insecure.example/hook", "events": ["item.sold"]},
        content_type="application/json",
        **_h(d_tok, d_ws.id),
    )
    assert bad_url.status_code == 400

    monkeypatch.setattr("apps.developer.api.validate_webhook_url", lambda url: url)

    wh = api_client.post(
        f"{DEV}/webhooks",
        data={"url": "https://hooks.example.com/ok", "events": ["item.sold"]},
        content_type="application/json",
        **_h(d_tok, d_ws.id),
    )
    assert wh.status_code == 201
    wh_id = wh.json()["id"]
    deliveries = api_client.get(f"{DEV}/webhooks/{wh_id}/deliveries", **_h(d_tok, d_ws.id))
    assert deliveries.status_code == 200
    assert api_client.delete(f"{DEV}/webhooks/{wh_id}", **_h(d_tok, d_ws.id)).status_code == 204

    write_key = api_client.post(
        f"{DEV}/api-keys",
        data={"name": "writer", "scopes": ["items:read", "items:write"], "rate_limit_rpm": 60},
        content_type="application/json",
        **_h(d_tok, d_ws.id),
    )
    secret = write_key.json()["secret"]
    empty_title = api_client.post(
        f"{PUB}/items",
        data={"title": "  "},
        content_type="application/json",
        HTTP_AUTHORIZATION=f"Bearer {secret}",
    )
    assert empty_title.status_code == 400

    acct_list = api_client.get(f"{INT}/accounting", **_h(d_tok, d_ws.id))
    assert acct_list.status_code == 200

    bad_provider = api_client.post(
        f"{INT}/accounting/connect",
        data={"provider": "NOPE", "access_token": "t"},
        content_type="application/json",
        **_h(d_tok, d_ws.id),
    )
    assert bad_provider.status_code == 400

    assert api_client.get(f"{INT}/cdn-exchange", **_h(d_tok, d_ws.id)).json() is None
    api_client.post(
        f"{INT}/cdn-exchange",
        data={"api_key": "k"},
        content_type="application/json",
        **_h(d_tok, d_ws.id),
    )
    from apps.accounts.auth import issue_access_token
    from apps.accounts.models import User, create_default_workspace_for_user

    stranger = User.objects.create_user(email="stranger@example.com", password="StrongPassword123!")
    other_ws = create_default_workspace_for_user(stranger, name="Stranger")
    other_tok = issue_access_token(stranger)
    _tier(stranger, PlanTier.DEALER_PRO)
    sync_miss = api_client.post(
        f"{INT}/cdn-exchange/sync",
        data={"quotes": []},
        content_type="application/json",
        **_h(other_tok, other_ws.id),
    )
    assert sync_miss.status_code == 404

    empty_sales = api_client.post(
        f"{INT}/accounting/connect",
        data={"provider": "QBO", "access_token": "t", "account_mapping": {}},
        content_type="application/json",
        **_h(d_tok, d_ws.id),
    )
    conn_id = empty_sales.json()["id"]
    sync_empty = api_client.post(
        f"{INT}/accounting/{conn_id}/sync",
        data={"sales": []},
        content_type="application/json",
        **_h(d_tok, d_ws.id),
    )
    assert sync_empty.status_code == 400


@pytest.mark.django_db
def test_apikey_auth_branches(monkeypatch):
    assert apikey_auth.parse_bearer_key("") is None
    assert apikey_auth.parse_bearer_key("Bearer_x") is None
    assert apikey_auth.parse_bearer_key("ss_live_tooshort") is None

    key = ApiKey(rate_limit_rpm=1, id="00000000-0000-0000-0000-000000000001")
    monkeypatch.setattr(apikey_auth.time, "time", lambda: 60.0)
    cache_key = f"{apikey_auth.CACHE_PREFIX}{key.id}:1"
    cache.set(cache_key, 1, timeout=120)
    with pytest.raises(HttpError) as exc:
        apikey_auth.enforce_api_key_rate_limit(key)
    assert exc.value.status_code == 429

    key2 = ApiKey(rate_limit_rpm=5, id="00000000-0000-0000-0000-000000000002")
    cache_key2 = f"{apikey_auth.CACHE_PREFIX}{key2.id}:1"
    cache.set(cache_key2, 2, timeout=120)

    def incr_raises(name, *args, **kwargs):
        raise ValueError("missing")

    with patch.object(cache, "incr", incr_raises):
        apikey_auth.enforce_api_key_rate_limit(key2)

    req = HttpRequest()
    with pytest.raises(HttpError) as exc401:
        apikey_auth.require_api_scope(req, "items:read")
    assert exc401.value.status_code == 401

    req.api_key = key
    with pytest.raises(HttpError) as exc400:
        apikey_auth.require_api_scope(req, "not-a-scope")
    assert exc400.value.status_code == 400

    auth = apikey_auth.ApiKeyAuth()
    assert auth.authenticate(HttpRequest(), "not-a-key") is None
    full, prefix, digest = generate_api_key_material()
    secret = full.split("_", 3)[-1]
    assert auth.authenticate(HttpRequest(), f"ss_live_{prefix}_{secret}wrong") is None


@pytest.mark.django_db
def test_developer_tasks_and_webhook_edges(dealer, monkeypatch):
    _, ws, _ = dealer
    ep = WebhookEndpoint(workspace=ws, url="https://hooks.example.com/x", events=["item.sold"], is_active=True)
    ep.set_secret("s")
    ep.save()

    assert deliver_webhook_task("00000000-0000-0000-0000-000000000000") == "missing"

    log = WebhookDeliveryLog.objects.create(
        endpoint=ep,
        workspace=ws,
        event="item.sold",
        delivery_id="d1",
        payload={"x": 1},
        status=WebhookDeliveryLog.Status.RETRYING,
        next_retry_at=timezone.now() - timedelta(seconds=1),
    )
    monkeypatch.setattr(webhooks, "deliver_once", lambda lg: lg)
    assert retry_pending_webhooks_task() == 1

    with pytest.raises(ValueError):
        webhooks.validate_webhook_url("http://example.com/hook")
    with pytest.raises(ValueError):
        webhooks.validate_webhook_url("https://")

    body = b"{}"
    sig, ts = webhooks.sign_payload("sec", body)
    assert not webhooks.verify_signature("sec", body, "t=notint,v1=dead")
    old_ts = int(timezone.now().timestamp()) - 10_000
    old_sig, _ = webhooks.sign_payload("sec", body, timestamp=old_ts)
    assert not webhooks.verify_signature("sec", body, old_sig, max_age_seconds=60)

    with pytest.raises(ValueError):
        webhooks.enqueue_event(ws.id, "not.real", {})

    log.attempt_count = 6
    webhooks._schedule_retry(log, "boom")
    assert log.status == WebhookDeliveryLog.Status.FAILED


@pytest.mark.django_db
def test_cdn_and_accounting_unit_branches(dealer):
    _, ws, _ = dealer
    cred = CdnExchangeCredential(workspace=ws)
    cred.set_credentials({})
    with pytest.raises(ValueError):
        cdn.sync_wholesale_benchmarks(cred, quotes=[])

    cred.set_credentials({"api_key": "k"})
    CollectionItem.objects.create(
        workspace=ws,
        title="Matching Title",
        category="SLAB",
        cert_number="CERT-9",
        market_value_unit=Decimal("100"),
    )
    out = cdn.sync_wholesale_benchmarks(cred, quotes=[{"cert_number": "CERT-9", "bid": "90", "cpg": "110"}])
    assert out["updated"] == 1
    CollectionItem.objects.create(workspace=ws, title="No wholesale", category="COIN")
    assert len(cdn._export_rows(ws.id)) >= 1

    conn = AccountingConnection.objects.create(workspace=ws, provider=AccountingConnection.Provider.QBO, account_mapping={})
    conn.set_tokens({"access_token": "x"})
    conn.save()
    sums = {"n": 0}

    def uneven_sum(iterable, start=Decimal("0.00")):
        sums["n"] += 1
        if sums["n"] == 1:
            return Decimal("1.00")
        return Decimal("2.00")

    with patch("builtins.sum", uneven_sum):
        with pytest.raises(ValueError, match="Unbalanced"):
            accounting.build_sale_journal(
                sale_amount=Decimal("1"),
                cost_basis=Decimal("1"),
                sales_tax=Decimal("0"),
                mapping=conn.account_mapping,
            )

    accounting.post_sale_sync(conn, external_tx_id="x1", sale_amount=Decimal("10"), cost_basis=Decimal("5"), sales_tax=Decimal("0"))
    with pytest.raises(ValueError, match="different payload"):
        accounting.post_sale_sync(
            conn,
            external_tx_id="x1",
            sale_amount=Decimal("99"),
            cost_basis=Decimal("5"),
            sales_tax=Decimal("0"),
        )

    bad_conn = AccountingConnection.objects.create(workspace=ws, provider=AccountingConnection.Provider.XERO, account_mapping={})
    bad_conn.set_tokens({"access_token": "y"})
    bad_conn.save()
    accounting.run_accounting_sync(bad_conn, [{"external_tx_id": "bad", "sale_amount": "1"}])
    with patch.object(accounting, "post_sale_sync", side_effect=RuntimeError("sync fail")):
        job2 = accounting.run_accounting_sync(bad_conn, [{"external_tx_id": "bad2", "sale_amount": "1"}])
    assert job2.status == "FAILED"


# ---------------------------------------------------------------------------
# Emergency API gaps
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_emergency_api_remaining_endpoints(api_client, unlimited, user_b):
    _, ws, token = unlimited
    heir, _, _ = user_b

    listed = api_client.get(f"{EMG}/beneficiaries", **_h(token, ws.id))
    assert listed.status_code == 200

    bad_wait = api_client.post(
        f"{EMG}/beneficiaries",
        data={"name": "H", "email": heir.email, "waiting_period_days": 3},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert bad_wait.status_code == 400

    ben_active = EmergencyBeneficiary.objects.create(
        workspace=ws, name="Heir Active", email="heir-active@example.com", waiting_period_days=7
    )
    ben_delete = EmergencyBeneficiary.objects.create(
        workspace=ws, name="Heir Del", email="heir-del@example.com", waiting_period_days=14
    )
    assert api_client.delete(f"{EMG}/beneficiaries/{ben_delete.id}", **_h(token, ws.id)).status_code == 200

    req = EmergencyAccessRequest.objects.create(
        beneficiary=ben_active,
        workspace=ws,
        expires_at=timezone.now() + timedelta(days=7),
    )
    assert api_client.get(f"{EMG}/access-requests", **_h(token, ws.id)).status_code == 200
    dup = api_client.post(f"/api/v1/public/emergency/request/{ben_active.invite_token}")
    assert dup.status_code == 409
    req.status = EmergencyAccessRequest.Status.GRANTED
    req.save()
    reject_bad = api_client.post(f"{EMG}/access-requests/{req.id}/reject", **_h(token, ws.id))
    assert reject_bad.status_code == 409

    container = Container.objects.create(workspace=ws, name="Bin", container_type=Container.ContainerType.SAFE)
    tag_resp = api_client.post(
        f"{EMG}/tags",
        data={"container_id": str(container.id), "label": ""},
        content_type="application/json",
        **_h(token, ws.id),
    )
    tag_id = tag_resp.json()["id"]
    assert api_client.get(f"{EMG}/tags", **_h(token, ws.id)).status_code == 200
    assert api_client.get(f"{EMG}/tags/{tag_id}", **_h(token, ws.id)).status_code == 200
    svg = api_client.get(f"{EMG}/tags/{tag_id}/sticker.svg", **_h(token, ws.id))
    assert svg.status_code == 200
    inline_svg = build_container_tag_svg(deep_link="stackerstash://x", label="L")
    assert "svg" in inline_svg.lower()

    assert api_client.get(f"{EMG}/vault-encryption", **_h(token, ws.id)).status_code == 200
    VaultEncryptionConfig.objects.get_or_create(workspace=ws)


# ---------------------------------------------------------------------------
# Grading + group grading
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_grading_api_and_services(api_client, unlimited):
    _, ws, token = unlimited
    item = CollectionItem.objects.create(workspace=ws, title="Note", category="PAPER")

    assert api_client.post(
        f"{GRD}/classify-serial",
        data={"serial": "12344321"},
        content_type="application/json",
        **_h(token, ws.id),
    ).status_code == 200

    patch = api_client.patch(
        f"{GRD}/items/{item.id}/variety",
        data={"vam_number": "VAM-1", "pick_number": "P-1"},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert patch.status_code == 200

    bad_batch = api_client.post(
        f"{GRD}/batches",
        data={"service": "NOPE", "lines": []},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert bad_batch.status_code == 400

    empty_lines = api_client.post(
        f"{GRD}/batches",
        data={"service": "PCGS", "lines": []},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert empty_lines.status_code == 400

    created = api_client.post(
        f"{GRD}/batches",
        data={
            "service": "PCGS",
            "lines": [{"item_id": str(item.id), "declared_value": "50", "grading_fee": "20"}],
        },
        content_type="application/json",
        **_h(token, ws.id),
    )
    batch_id = created.json()["id"]
    assert api_client.get(f"{GRD}/batches", **_h(token, ws.id)).status_code == 200
    assert api_client.get(f"{GRD}/batches/{batch_id}", **_h(token, ws.id)).status_code == 200
    status_up = api_client.post(
        f"{GRD}/batches/{batch_id}/status",
        data={"status": "SHIPPED"},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert status_up.status_code == 200

    bad_nfc = api_client.post(
        f"{GRD}/nfc/resolve",
        data={"uri": "not-a-cert"},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert bad_nfc.status_code == 400

    empty_batch = GradingSubmissionBatch.objects.create(workspace=ws, service="PCGS")
    assert allocate_batch_fees(empty_batch) == []
    with pytest.raises(ValueError):
        set_batch_status(empty_batch, "NOT_A_STATUS")


@pytest.fixture
def organizer(user_a):
    user, ws, token = user_a
    _tier(user, PlanTier.UNLIMITED)
    return user, ws, token


@pytest.fixture
def participant(db):
    from apps.accounts.auth import issue_access_token
    from apps.accounts.models import User, create_default_workspace_for_user

    user = User.objects.create_user(email="club2@example.com", password="StrongPassword123!")
    ws = create_default_workspace_for_user(user, name="Club2")
    _tier(user, PlanTier.FREE)
    return user, ws, issue_access_token(user)


@pytest.mark.django_db
def test_group_grading_api_error_paths(api_client, organizer, participant):
    org_user, org_ws, org_token = organizer
    part_user, part_ws, part_token = participant

    bad_mode = api_client.post(
        f"{GRP}/batches",
        data={"title": "X", "split_mode": "NOPE"},
        content_type="application/json",
        **_h(org_token, org_ws.id),
    )
    assert bad_mode.status_code == 400

    created = api_client.post(
        f"{GRP}/batches",
        data={"title": "Club", "split_mode": "EQUAL", "shared_shipping_fee": "5"},
        content_type="application/json",
        **_h(org_token, org_ws.id),
    )
    batch_id = created.json()["id"]
    assert api_client.get(f"{GRP}/batches", **_h(org_token, org_ws.id)).status_code == 200

    stranger_token = part_token
    assert api_client.get(f"{GRP}/batches/{batch_id}", **_h(stranger_token, part_ws.id)).status_code == 403

    token = created.json()["invite_token"]
    batch = GroupSubmissionBatch.objects.get(id=batch_id)
    batch.status = GroupSubmissionBatch.Status.SHIPPED
    batch.save()
    item = CollectionItem.objects.create(workspace=part_ws, title="Coin", category="COIN")
    locked = api_client.post(
        f"{GRP}/join/{token}",
        data={"item_id": str(item.id)},
        content_type="application/json",
        **_h(part_token, part_ws.id),
    )
    assert locked.status_code == 400

    batch.status = GroupSubmissionBatch.Status.PREPPING
    batch.save()
    joined = api_client.post(
        f"{GRP}/join/{token}",
        data={"item_id": str(item.id), "grading_fee": "10"},
        content_type="application/json",
        **_h(part_token, part_ws.id),
    )
    entry_id = joined.json()["id"]

    assert api_client.get(f"{GRP}/batches/{batch_id}", **_h(part_token, part_ws.id)).json()["invite_token"] == ""

    bad_status = api_client.post(
        f"{GRP}/batches/{batch_id}/status",
        data={"status": "NOPE"},
        content_type="application/json",
        **_h(part_token, part_ws.id),
    )
    assert bad_status.status_code == 403

    bad_stage = api_client.post(
        f"{GRP}/entries/{entry_id}/custody",
        data={"stage": "NOPE"},
        content_type="application/json",
        **_h(org_token, org_ws.id),
    )
    assert bad_stage.status_code == 400
    assert api_client.get(f"{GRP}/entries/{entry_id}/custody", **_h(part_token, part_ws.id)).status_code == 200

    ret_forbidden = api_client.post(
        f"{GRP}/entries/{entry_id}/return",
        data={"result_grade": "MS65", "result_cert_number": "1"},
        content_type="application/json",
        **_h(part_token, part_ws.id),
    )
    assert ret_forbidden.status_code == 403


@pytest.mark.django_db
def test_group_grading_allocator_modes():
    batch = MagicMock()
    batch.shared_shipping_fee = Decimal("9.99")
    batch.shared_insurance_fee = Decimal("0")
    batch.split_mode = GroupSubmissionBatch.SplitMode.EQUAL
    batch.entries.all.return_value = [
        SimpleNamespace(declared_value=Decimal("1")),
        SimpleNamespace(declared_value=Decimal("2")),
    ]
    shares = allocate_shared_fees(batch)
    assert sum(shares) == Decimal("9.99")

    batch.split_mode = GroupSubmissionBatch.SplitMode.PER_COIN
    assert sum(allocate_shared_fees(batch)) == Decimal("9.99")

    batch.split_mode = GroupSubmissionBatch.SplitMode.PROPORTIONAL_VALUE
    batch.entries.all.return_value = [SimpleNamespace(declared_value=Decimal("0")), SimpleNamespace(declared_value=Decimal("0"))]
    assert sum(allocate_shared_fees(batch)) == Decimal("9.99")

    empty = MagicMock(entries=MagicMock(all=MagicMock(return_value=[])))
    empty.shared_shipping_fee = Decimal("1")
    empty.shared_insurance_fee = Decimal("0")
    empty.split_mode = GroupSubmissionBatch.SplitMode.EQUAL
    assert allocate_shared_fees(empty) == []

    zero_total = MagicMock(
        shared_shipping_fee=Decimal("0"),
        shared_insurance_fee=Decimal("0"),
        split_mode=GroupSubmissionBatch.SplitMode.EQUAL,
    )
    zero_total.entries.all.return_value = [SimpleNamespace(declared_value=Decimal("1"))]
    assert allocate_shared_fees(zero_total) == [Decimal("0.00")]


# ---------------------------------------------------------------------------
# Liquidity
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_liquidity_api_and_services(api_client, dealer, unlimited):
    _, d_ws, d_tok = dealer
    _, u_ws, u_tok = unlimited

    with override_settings(BILLING_ENFORCE_TIERS=False):
        return _liquidity_api_and_services_inner(api_client, d_ws, d_tok, u_ws, u_tok)


def _liquidity_api_and_services_inner(api_client, d_ws, d_tok, u_ws, u_tok):
    assert api_client.get(f"{LIQ}/skus").status_code == 200

    with pytest.raises(ValueError):
        compute_premium(ask_price=Decimal("1"), spot_price=Decimal("0"), fine_ozt=Decimal("1"))

    ingest = api_client.post(
        f"{LIQ}/deals/ingest",
        data={"offers": []},
        content_type="application/json",
        **_h(d_tok, d_ws.id),
    )
    assert ingest.status_code == 400

    alerts = api_client.get(f"{LIQ}/deal-alerts", **_h(d_tok, d_ws.id))
    assert alerts.status_code == 200

    bad_alert = api_client.post(
        f"{LIQ}/deal-alerts",
        data={"canonical_sku": "NOPE", "metric": "PREMIUM_PCT", "max_value": "1"},
        content_type="application/json",
        **_h(d_tok, d_ws.id),
    )
    assert bad_alert.status_code == 400

    claim = api_client.post(
        f"{LIQ}/dealers/claim",
        data={
            "business_name": "Local Shop",
            "city": "Denver",
            "state": "co",
            "postal_code": "80202",
            "specialties": ["Bullion"],
        },
        content_type="application/json",
        **_h(d_tok, d_ws.id),
    )
    assert claim.status_code == 201

    search_dealers(postal_code="80202", specialty="Bullion", near_lat=39.7, near_lon=-104.9)
    assert haversine_miles(39.0, -105.0, 40.0, -105.0) > 0

    item = CollectionItem.objects.create(workspace=u_ws, title="Slab", category="SLAB", cert_number="1")
    qr = api_client.post(
        f"{LIQ}/quotes",
        data={"item_id": str(item.id), "quote_type": "BUYBACK"},
        content_type="application/json",
        **_h(u_tok, u_ws.id),
    )
    req_id = qr.json()["id"]
    assert api_client.get(f"{LIQ}/quotes", **_h(u_tok, u_ws.id)).status_code == 200

    for amt in ("100", "101", "102"):
        api_client.post(
            f"{LIQ}/quotes/{req_id}/responses",
            data={"partner_name": f"P{amt}", "offered_amount": amt},
            content_type="application/json",
            **_h(d_tok, d_ws.id),
        )
    fourth = api_client.post(
        f"{LIQ}/quotes/{req_id}/responses",
        data={"partner_name": "P4", "offered_amount": "103"},
        content_type="application/json",
        **_h(d_tok, d_ws.id),
    )
    assert fourth.status_code == 400

    DealAlertRule.objects.create(
        workspace=d_ws,
        user=d_ws.owner,
        canonical_sku="BUFFALO_1OZ",
        metric=DealAlertRule.Metric.PREMIUM_USD,
        max_value=Decimal("50"),
    )
    with patch("apps.liquidity.tasks.evaluate_deal_alerts", return_value=[{"ok": True}]):
        assert evaluate_deal_alerts_task() == 1


@pytest.mark.django_db
def test_liquidity_quote_type_guard(api_client, unlimited):
    _, ws, token = unlimited
    item = CollectionItem.objects.create(workspace=ws, title="C", category="COIN")
    bad = api_client.post(
        f"{LIQ}/quotes",
        data={"item_id": str(item.id), "quote_type": "NOPE"},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert bad.status_code == 400
    snap = anonymized_item_snapshot(item)
    assert "notes" not in snap


# ---------------------------------------------------------------------------
# Reports API
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_reports_api_branches(api_client, unlimited):
    _, ws, token = unlimited

    bad_carrier = api_client.put(
        f"{RPT}/insurance-profile",
        data={"carrier_preset": "NOT_REAL"},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert bad_carrier.status_code == 400

    api_client.put(
        f"{RPT}/insurance-profile",
        data={
            "carrier_preset": InsurancePolicyProfile.CarrierPreset.CHUBB,
            "policy_limit": "25000",
            "itemization_threshold": "15000",
            "policy_number": "PN-1",
            "carrier_name": "Chubb",
            "notes": "n",
            "acquisition_alert_days": 30,
        },
        content_type="application/json",
        **_h(token, ws.id),
    )

    guide = api_client.post(f"{RPT}/executor-guide", **_h(token, ws.id))
    assert guide.status_code == 200 and guide.content[:4] == b"%PDF"


# ---------------------------------------------------------------------------
# Fractional metal branches
# ---------------------------------------------------------------------------


def test_fractional_metal_normalization_branches():
    assert parse_fractional_metal_key("1883 Morgan Silver Dollar") is None
    assert fine_troy_oz_for_key(None) is None
    assert fine_troy_oz_for_key("NOPE") is None
    assert fine_troy_oz_for_key("0.5_G") is not None

    cand = normalize_fractional_metal_candidate(
        {
            "title": "Micro token",
            "notes": "tiny gold",
            "category": "CARD",
            "card_game": "Pokemon",
            "card_number": "4/102",
            "metal_type": "GOLD",
            "weight_value": "bad",
        }
    )
    assert cand.get("card_game") == "Pokemon"

    cand2 = normalize_fractional_metal_candidate(
        {
            "title": "420 Liquid Bullion micro",
            "notes": "novelty cannabis capsule micro gold .999",
            "category": "ROUND",
            "metal_type": "GOLD",
            "weight_value": 0.0001,
            "weight_unit": "G",
        }
    )
    # Candidate normalize refuses to invent 1/500 without a stamped troy legend;
    # apply_fractional_specs_to_item still maps 420/cannabis micro context.
    assert cand2.get("fractional_metal_key") is None

    stamped = normalize_fractional_metal_candidate(
        {
            "title": "Gold round",
            "notes": "1/2000 oz gold",
            "category": "ROUND",
            "metal_type": "NONE",
            "weight_value": 5.0,
            "weight_unit": "OZ_T",
            "purity": 0,
        }
    )
    assert stamped["metal_type"] == "GOLD"
    assert stamped["category"] == "ROUND"

    gram = normalize_fractional_metal_candidate(
        {
            "title": "0.5g gold",
            "notes": "0.5g .999 gold",
            "metal_type": "GOLD",
            "weight_value": 0,
            "weight_unit": "G",
        }
    )
    assert gram["fractional_metal_key"] == "0.5_G"
    assert gram.get("gross_weight_grams") == 0.5


@pytest.mark.django_db
def test_apply_fractional_specs_user_provenance(user_a):
    _, ws, _ = user_a
    item = CollectionItem.objects.create(
        workspace=ws,
        title="1/500 OZT 9999 GOLD round",
        category="ROUND",
        metal_type="GOLD",
        weight_value=Decimal("99"),
        weight_unit="OZ_T",
        specs_provenance={
            "weight_value": "USER",
            "weight_unit": "USER",
            "diameter_mm": "USER",
            "gross_weight_grams": "USER",
            "purity": "USER",
            "denomination": "USER",
            "metal_type": "USER",
            "category": "USER",
        },
    )
    before = item.weight_value
    assert apply_fractional_specs_to_item(item) is False
    assert item.weight_value == before

    item2 = CollectionItem.objects.create(
        workspace=ws,
        title="420 cannabis micro gold",
        category="ROUND",
        metal_type="GOLD",
        weight_value=Decimal("0"),
        weight_unit="OZ_T",
        specs_provenance={},
    )
    assert apply_fractional_specs_to_item(item2) is True


# ---------------------------------------------------------------------------
# Image processing remaining branches
# ---------------------------------------------------------------------------


def test_image_processing_union_shield_and_slab_rejection():
    rgba = np.zeros((200, 120, 4), dtype=np.uint8)
    rgba[:, :, 3] = 255
    rgba[20:180, 30:90, :3] = 80
    slab = Image.fromarray(rgba, mode="RGBA")
    assert ip.detect_coin_in_slab(slab) is None

    narrow = np.zeros((300, 80, 4), dtype=np.uint8)
    narrow[:, :, 3] = 255
    narrow[10:290, 5:75, :3] = 100
    assert ip.detect_coin_in_slab(Image.fromarray(narrow, mode="RGBA")) is None

    h, w = 128, 96
    shield = np.full((h, w), 180, dtype=np.uint8)
    mid = shield[int(h * 0.32) : int(h * 0.72), int(w * 0.30) : int(w * 0.70)]
    for col_i in range(0, mid.shape[1], 4):
        mid[:, col_i : col_i + 2] = 40
    shield[int(h * 0.32) : int(h * 0.72), int(w * 0.30) : int(w * 0.70)] = mid
    gy_band = int(h * 0.52)
    shield[gy_band - 3 : gy_band + 3, int(w * 0.22) : int(w * 0.78)] = 20
    shield[gy_band - 18 : gy_band - 8, int(w * 0.30) : int(w * 0.70)] = 10
    gray = shield
    with (
        patch.object(ip, "_union_shield_banner_peak_frac", return_value=0.55),
        patch.object(ip.cv2, "Sobel", side_effect=lambda *a, **k: np.ones((10, 10), dtype=np.float32) * 2.0),
    ):
        ip._looks_like_union_shield(gray)
    assert ip._union_shield_banner_peak_frac(np.zeros((32, 32), dtype=np.uint8)) is None
    assert ip._shield_banner_order_score(np.zeros((32, 32), dtype=np.uint8)) == 0.0

    peaked = np.zeros((100, 80), dtype=np.uint8)
    peaked[45:55, 20:60] = 250
    ip._shield_banner_order_score(peaked)

    small = np.zeros((8, 8, 4), dtype=np.uint8)
    assert ip._cutout_has_clean_transparent_margin(Image.fromarray(small, mode="RGBA")) is False