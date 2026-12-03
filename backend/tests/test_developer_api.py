"""Public API keys, HMAC webhooks, accounting COGS sync, CDN wholesale benchmarks."""

from __future__ import annotations

import hashlib
import hmac
import json
from decimal import Decimal
from unittest.mock import MagicMock

import httpx
import pytest
from django.core.cache import cache
from django.utils import timezone

from apps.accounts.models import AccountSubscription, PlanTier
from apps.catalog.models import CollectionItem
from apps.developer import accounting, webhooks
from apps.developer.models import (
    AccountingConnection,
    ApiKey,
    CdnExchangeCredential,
    WebhookDeliveryLog,
    WebhookEndpoint,
    generate_api_key_material,
    hash_api_key_secret,
)
from apps.developer.webhooks import sign_payload, verify_signature

DEV = "/api/v1/developer"
INT = "/api/v1/integrations"
PUB = "/api/v1/public"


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


@pytest.fixture
def dealer(user_a):
    user, ws, token = user_a
    _tier(user, PlanTier.DEALER_PRO)
    return user, ws, token


def test_api_key_create_read_and_reject_write_for_unlimited(api_client, unlimited):
    user, ws, token = unlimited
    resp = api_client.post(
        f"{DEV}/api-keys",
        data={"name": "bot", "scopes": ["items:read"], "rate_limit_rpm": 30},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert resp.status_code == 201, resp.content
    body = resp.json()
    assert body["secret"].startswith("ss_live_") and body["key_prefix"]
    secret = body["secret"]

    # write scope blocked for UNLIMITED
    bad = api_client.post(
        f"{DEV}/api-keys",
        data={"name": "w", "scopes": ["items:write"]},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert bad.status_code == 402

    CollectionItem.objects.create(workspace=ws, title="Morgan", category="COIN")
    listed = api_client.get(f"{PUB}/items", HTTP_AUTHORIZATION=f"Bearer {secret}")
    assert listed.status_code == 200 and listed.json()["count"] == 1

    created = api_client.post(
        f"{PUB}/items",
        data={"title": "Nope"},
        content_type="application/json",
        HTTP_AUTHORIZATION=f"Bearer {secret}",
    )
    assert created.status_code == 403
    assert "INSUFFICIENT_SCOPE" in created.json()["detail"]


def test_dealer_write_scope_and_rate_limit(api_client, dealer, settings):
    settings.BILLING_ENFORCE_TIERS = True
    _, ws, token = dealer
    resp = api_client.post(
        f"{DEV}/api-keys",
        data={"name": "rw", "scopes": ["items:read", "items:write"], "rate_limit_rpm": 2},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert resp.status_code == 201
    secret = resp.json()["secret"]
    cache.clear()
    ok = api_client.post(
        f"{PUB}/items",
        data={"title": "Eagle", "category": "COIN", "market_value_unit": "40.00"},
        content_type="application/json",
        HTTP_AUTHORIZATION=f"Bearer {secret}",
    )
    assert ok.status_code == 201, ok.content
    # burn remaining RPM
    api_client.get(f"{PUB}/items", HTTP_AUTHORIZATION=f"Bearer {secret}")
    limited = api_client.get(f"{PUB}/items", HTTP_AUTHORIZATION=f"Bearer {secret}")
    assert limited.status_code == 429


def test_webhook_hmac_sign_verify_and_retry_on_500(dealer, monkeypatch):
    _, ws, _ = dealer
    secret = "whsec_test"
    ep = WebhookEndpoint(workspace=ws, url="https://hooks.example.com/stackers", events=["item.sold"], is_active=True)
    ep.set_secret(secret)
    ep.save()

    body = b'{"hello":"world"}'
    header, ts = sign_payload(secret, body)
    assert verify_signature(secret, body, header)
    assert not verify_signature(secret, body, f"t={ts},v1=deadbeef")

    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        raw = request.content
        sig = request.headers["x-stackers-signature"]
        assert verify_signature(secret, raw, sig)
        if calls["n"] == 1:
            return httpx.Response(500, text="boom")
        return httpx.Response(200, text="ok")

    monkeypatch.setattr(
        webhooks,
        "create_safe_httpx_client",
        lambda **kwargs: httpx.Client(transport=httpx.MockTransport(handler)),
    )
    monkeypatch.setattr(webhooks, "validate_webhook_url", lambda url: url)

    item = CollectionItem.objects.create(workspace=ws, title="Sold coin", category="COIN", status="IN_COLLECTION")
    item.status = CollectionItem.Status.SOLD
    item.save()
    log = WebhookDeliveryLog.objects.filter(workspace=ws, event="item.sold").latest("created_at")
    assert log.status in {WebhookDeliveryLog.Status.RETRYING, WebhookDeliveryLog.Status.FAILED}
    assert log.attempt_count == 1 and log.next_retry_at
    # manual second attempt succeeds
    webhooks.deliver_once(log)
    log.refresh_from_db()
    assert log.status == WebhookDeliveryLog.Status.SUCCEEDED and log.attempt_count == 2


def test_webhook_ssrf_blocks_private_url(dealer):
    _, ws, token = dealer
    # use api via client
    from django.test import Client

    # direct validate
    with pytest.raises(Exception):
        webhooks.validate_webhook_url("http://127.0.0.1/hook")
    with pytest.raises(Exception):
        webhooks.validate_webhook_url("https://localhost/hook")


def test_accounting_cogs_math_and_idempotency(dealer):
    _, ws, _ = dealer
    conn = AccountingConnection.objects.create(
        workspace=ws,
        provider=AccountingConnection.Provider.QBO,
        account_mapping={
            "undeposited_funds": "UndepositedFunds",
            "sales_revenue": "SalesRevenue",
            "sales_tax_payable": "SalesTaxPayable",
            "cogs": "COGS",
            "inventory_asset": "InventoryAsset",
        },
    )
    conn.set_tokens({"access_token": "x"})
    conn.save()
    journal = accounting.build_sale_journal(
        sale_amount=Decimal("1000"),
        cost_basis=Decimal("600"),
        sales_tax=Decimal("60"),
        mapping=conn.account_mapping,
    )
    assert journal["totals"]["debits"] == "1660.00"
    assert journal["totals"]["credits"] == "1660.00"
    lines = {line["account"]: line for line in journal["lines"]}
    assert lines["SalesRevenue"]["credit"] == "1000.00"
    assert lines["SalesTaxPayable"]["credit"] == "60.00"
    assert lines["COGS"]["debit"] == "600.00"
    assert lines["InventoryAsset"]["credit"] == "600.00"

    job = accounting.run_accounting_sync(
        conn,
        [{"external_tx_id": "sale-1", "sale_amount": "1000", "cost_basis": "600", "sales_tax": "60"}],
    )
    assert job.status == "COMPLETED" and job.entries_synced == 1
    again = accounting.run_accounting_sync(
        conn,
        [{"external_tx_id": "sale-1", "sale_amount": "1000", "cost_basis": "600", "sales_tax": "60"}],
    )
    assert again.entries_synced == 0  # idempotent


def test_accounting_sync_endpoint(api_client, dealer):
    _, ws, token = dealer
    created = api_client.post(
        f"{INT}/accounting/connect",
        data={
            "provider": "QBO",
            "access_token": "tok",
            "realm_id": "123",
            "account_mapping": {"sales_revenue": "SalesRevenue", "cogs": "COGS", "inventory_asset": "InventoryAsset", "sales_tax_payable": "SalesTaxPayable", "undeposited_funds": "Cash"},
        },
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert created.status_code == 201, created.content
    conn_id = created.json()["id"]
    sync = api_client.post(
        f"{INT}/accounting/{conn_id}/sync",
        data={"sales": [{"external_tx_id": "pos-9", "sale_amount": "1000", "cost_basis": "600", "sales_tax": "60"}]},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert sync.status_code == 200 and sync.json()["entries_synced"] == 1


def test_cdn_wholesale_sync_flags_below_bid(dealer):
    _, ws, _ = dealer
    item = CollectionItem.objects.create(
        workspace=ws,
        title="MS65 Morgan",
        category="SLAB",
        cert_number="12345678",
        market_value_unit=Decimal("400.00"),
    )
    cred = CdnExchangeCredential(workspace=ws)
    cred.set_credentials({"api_key": "gs-key"})
    cred.save()
    from apps.developer.cdn import sync_wholesale_benchmarks

    out = sync_wholesale_benchmarks(
        cred,
        quotes=[{"cert_number": "12345678", "bid": "450.00", "cpg": "520.00"}],
    )
    assert out["updated"] == 1 and len(out["below_bid"]) == 1
    item.refresh_from_db()
    assert item.attributes["wholesale_bid"] == "450.00"
    assert item.attributes["below_wholesale_bid"] is True


def test_generate_api_key_hash_roundtrip():
    full, prefix, digest = generate_api_key_material()
    secret = full.split("_", 3)[-1]
    assert hash_api_key_secret(secret) == digest
    assert len(prefix) == 8
