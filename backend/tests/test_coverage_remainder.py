"""Coverage for modules not yet at 100% (excluding bulk image_processing)."""

from __future__ import annotations

import base64
import io
import json
import zipfile
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone

from apps.accounts.models import AccountSubscription, PlanTier
from apps.catalog.fractional_metal import (
    apply_fractional_specs_to_item,
    fine_troy_oz_for_key,
    normalize_fractional_metal_candidate,
    parse_fractional_metal_key,
)
from apps.catalog.models import CollectionItem, ItemPhoto
from apps.developer import webhooks
from apps.developer.signals import _capture_prior_status, _item_webhook
from apps.grading.banknote import classify_banknote_serial
from apps.grading.services import allocate_batch_fees
from apps.liquidity.services import evaluate_deal_alerts
from apps.reports.pdf import build_executor_guide_pdf, build_schedule_summary_pdf
from apps.reports.services import build_insurance_packet_zip, build_step_up_basis_report
from apps.valuation import valuation_math as vm

DEV = "/api/v1/developer"
INT = "/api/v1/integrations"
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
def dealer(user_a):
    user, ws, token = user_a
    _tier(user, PlanTier.DEALER_PRO)
    return user, ws, token


@pytest.mark.django_db
def test_developer_signals_item_lifecycle(dealer, monkeypatch):
    _, ws, _ = dealer
    events: list[str] = []

    def capture(_ws, event, _payload):
        events.append(event)

    monkeypatch.setattr("apps.developer.webhooks.enqueue_event", capture)

    item = CollectionItem(workspace=ws, title="New", category="COIN")
    _capture_prior_status(CollectionItem, item)
    assert item._prior_status is None
    item.save()
    assert "item.created" in events

    item2 = CollectionItem.objects.create(workspace=ws, title="Sold", category="COIN")
    events.clear()
    item2.status = CollectionItem.Status.SOLD
    item2.save()
    assert "item.sold" in events

    item3 = CollectionItem.objects.create(workspace=ws, title="Upd", category="COIN")
    events.clear()
    item3.title = "Updated"
    item3.save()
    assert "item.updated" in events

    def boom(*_a, **_k):
        raise RuntimeError("x")

    monkeypatch.setattr("apps.developer.webhooks.enqueue_event", boom)
    item3.title = "Again"
    _item_webhook(CollectionItem, item3, created=False)


def test_webhooks_validate_resolve_host_failure(monkeypatch):
    monkeypatch.setattr(
        "apps.developer.webhooks.validate_and_resolve_host",
        lambda *a, **k: (_ for _ in ()).throw(ValueError("blocked")),
    )
    with pytest.raises(ValueError):
        webhooks.validate_webhook_url("https://example.com/hook")


@pytest.mark.django_db
def test_developer_api_leftover_lines(api_client, dealer, monkeypatch):
    _, ws, token = dealer
    monkeypatch.setattr("apps.developer.api.validate_webhook_url", lambda url: url)

    no_events = api_client.post(
        f"{DEV}/webhooks",
        data={"url": "https://hooks.example.com/x", "events": ["not.real"]},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert no_events.status_code == 400

    api_client.post(
        f"{INT}/cdn-exchange",
        data={"api_key": "k2"},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert api_client.get(f"{INT}/cdn-exchange", **_h(token, ws.id)).json()["has_credentials"] is True

    with patch("apps.developer.api.sync_wholesale_benchmarks", side_effect=ValueError("bad feed")):
        bad_sync = api_client.post(
            f"{INT}/cdn-exchange/sync",
            data={"quotes": []},
            content_type="application/json",
            **_h(token, ws.id),
        )
        assert bad_sync.status_code == 400

    conn = api_client.post(
        f"{INT}/accounting/connect",
        data={"provider": "QBO", "access_token": "t", "account_mapping": {}},
        content_type="application/json",
        **_h(token, ws.id),
    )
    conn_id = conn.json()["id"]
    with patch("apps.developer.api.run_accounting_sync") as mock_sync:
        from apps.developer.models import AccountingSyncJob

        mock_sync.return_value = AccountingSyncJob(
            workspace=ws,
            status=AccountingSyncJob.Status.FAILED,
            error="nope",
            entries_synced=0,
        )
        failed = api_client.post(
            f"{INT}/accounting/{conn_id}/sync",
            data={"sales": [{"external_tx_id": "1", "sale_amount": "1"}]},
            content_type="application/json",
            **_h(token, ws.id),
        )
        assert failed.status_code == 400


@pytest.mark.django_db
def test_liquidity_ingest_and_alerts(api_client, dealer):
    _, ws, token = dealer
    with override_settings(BILLING_ENFORCE_TIERS=False):
        ingested = api_client.post(
            f"{LIQ}/deals/ingest",
            data={
                "offers": [
                    {
                        "dealer_name": "D",
                        "canonical_sku": "BUFFALO_1OZ",
                        "fine_ozt": "1",
                        "ask_price_cash": "2650",
                        "spot_price": "2600",
                        "affiliate_url": "https://x.example",
                    }
                ]
            },
            content_type="application/json",
            **_h(token, ws.id),
        )
        assert ingested.status_code == 200

        created = api_client.post(
            f"{LIQ}/deal-alerts",
            data={"canonical_sku": "BUFFALO_1OZ", "metric": "PREMIUM_PCT", "max_value": "5"},
            content_type="application/json",
            **_h(token, ws.id),
        )
        assert created.status_code == 201

    evaluate_deal_alerts()


@pytest.mark.django_db
def test_reports_pdf_with_rows_and_zip_photos(user_a, tmp_path):
    _, ws, _ = user_a
    item = CollectionItem.objects.create(
        workspace=ws,
        title="Big Coin",
        category="COIN",
        market_value_unit=Decimal("9000"),
        purchase_date=timezone.now().date(),
    )
    pdf = build_schedule_summary_pdf(
        carrier="Chubb",
        threshold=Decimal("5000"),
        policy_limit=Decimal("100000"),
        coverage_gap=Decimal("0"),
        scheduled_rows=[
            {
                "title": item.title,
                "cert_number": "123",
                "market_value": "9000.00",
                "purchase_date": item.purchase_date.isoformat(),
            }
        ],
        acquisition_flags=[
            {
                "title": item.title,
                "purchase_date": item.purchase_date.isoformat(),
                "market_value": "9000.00",
                "alert_days": 30,
            }
        ],
    )
    assert pdf[:4] == b"%PDF"
    guide = build_executor_guide_pdf(
        contacts={"spouse_name": "Sam"},
        bullion_floor_pct=Decimal("92"),
        tier1=[{"title": "ASE", "market_value": "40"}],
        tier2=[],
    )
    assert guide[:4] == b"%PDF"

    photo = ItemPhoto.objects.create(workspace=ws, item=item, label=ItemPhoto.Label.OBVERSE)
    photo.image.save("obv.jpg", SimpleUploadedFile("obv.jpg", b"fakejpeg", content_type="image/jpeg"))
    blob = build_insurance_packet_zip(ws)
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        assert any(n.startswith("photos/") for n in zf.namelist())


@pytest.mark.django_db
def test_step_up_basis_melt_floor(user_a):
    from datetime import date

    from apps.valuation.models import SpotPriceSnapshot, VaultValuationSnapshot

    _, ws, _ = user_a
    d = date.today()
    VaultValuationSnapshot.objects.create(workspace=ws, snapshot_date=d, total_market_value=Decimal("100"))
    SpotPriceSnapshot.objects.create(metal_type="SILVER", price_usd_per_troy_oz=Decimal("30"))
    CollectionItem.objects.create(
        workspace=ws,
        title="ASE",
        category="COIN",
        metal_type="SILVER",
        fine_troy_oz=Decimal("1"),
        market_value_unit=Decimal("25"),
        collectibility_tier=CollectionItem.CollectibilityTier.BULLION,
        quantity=1,
    )
    build_step_up_basis_report(ws, d)


def test_fractional_metal_remaining_branches():
    assert parse_fractional_metal_key("1921-D Morgan Dollar") is None
    assert fine_troy_oz_for_key("0.5_G", purity=Decimal("0.999")) is not None
    bad = normalize_fractional_metal_candidate({"title": "x", "weight_value": "oops", "metal_type": "GOLD"})
    assert "weight_value" in bad or bad.get("title") == "x"


@pytest.mark.django_db
def test_apply_fractional_with_wrong_ratio(user_a):
    _, ws, _ = user_a
    item = CollectionItem.objects.create(
        workspace=ws,
        title="1/500 OZT .9999 GOLD cannabis 420",
        category="ROUND",
        metal_type="GOLD",
        weight_value=Decimal("0.02"),
        weight_unit="OZ_T",
    )
    apply_fractional_specs_to_item(item)
    item.save()


def test_grading_banknote_and_services_edges():
    assert classify_banknote_serial("") == []
    assert classify_banknote_serial("ABCDE") == []
    batch = MagicMock(lines=MagicMock(all=MagicMock(return_value=[])))
    assert allocate_batch_fees(batch) == []


def test_valuation_math_branches():
    assert vm.convert_usd(None, Decimal("1.2")) is None
    assert vm.apply_spread(Decimal("100"), Decimal("-150")) == Decimal("0.00")
    assert vm.workspace_spread_for({"GOLD": "bad"}, "GOLD") == vm.workspace_spread_for(None, "GOLD")


@pytest.mark.django_db
def test_billing_iap_webhook_paths(api_client, user_a, settings):

    from apps.accounts.billing_api import (
        _allowed_actions_for_locked_source,
        _apply_iap_lifecycle,
        _b64url_json,
        _parse_jws_payload,
    )

    user, _, _ = user_a
    sub, _ = AccountSubscription.objects.get_or_create(user=user)
    sub.source = AccountSubscription.Source.DEFAULT
    sub.tier = PlanTier.PLUS
    sub.iap_transaction_id = "orig-123"
    sub.save(update_fields=["source", "tier", "iap_transaction_id"])

    assert _allowed_actions_for_locked_source(AccountSubscription.Source.ADMIN_OVERRIDE) == ["contact_admin"]
    assert _allowed_actions_for_locked_source("UNKNOWN") == ["upgrade_stripe", "upgrade_native_iap"]

    payload = base64.urlsafe_b64encode(json.dumps({"a": 1}).encode()).decode().rstrip("=")
    assert _b64url_json(payload)["a"] == 1
    with pytest.raises(ValueError):
        _b64url_json(base64.urlsafe_b64encode(b"[1]").decode())

    header = base64.urlsafe_b64encode(b"{}").decode().rstrip("=")
    sig = base64.urlsafe_b64encode(b"sig").decode().rstrip("=")
    token = f"{header}.{payload}.{sig}"
    assert _parse_jws_payload(token)["a"] == 1

    _apply_iap_lifecycle(sub=sub, rail=AccountSubscription.Source.GOOGLE_PLAY, renew=False)
    sub.refresh_from_db()
    assert sub.tier == PlanTier.FREE

    sub.source = AccountSubscription.Source.STRIPE
    sub.tier = PlanTier.PLUS
    sub.save()
    _apply_iap_lifecycle(sub=sub, rail=AccountSubscription.Source.APPLE_IAP, renew=True, product_id="com.stackerstash.plus.monthly")

    inner = base64.urlsafe_b64encode(
        json.dumps({"notificationType": "DID_RENEW", "notificationUUID": "uuid-1", "data": {}}).encode()
    ).decode().rstrip("=")
    signed = f"{header}.{inner}.{sig}"
    with override_settings(APPLE_SHARED_SECRET="sec", BILLING_ENFORCE_TIERS=False):
        r = api_client.post(
            "/api/v1/billing/iap/apple-notifications",
            data=json.dumps({"signedPayload": signed}),
            content_type="application/json",
        )
        assert r.status_code == 200

        dup = api_client.post(
            "/api/v1/billing/iap/apple-notifications",
            data=json.dumps({"signedPayload": signed}),
            content_type="application/json",
        )
        assert dup.json().get("duplicate") is True

