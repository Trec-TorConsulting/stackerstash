"""Dealer Pro billing gate, Buy Desk math, police holds, consignment/memo ledgers, CRM and want lists."""

from __future__ import annotations

import base64
import io
import json
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from PIL import Image

from apps.accounts.models import (
    AccountSubscription,
    AuditLog,
    BillingInterval,
    PlanLimitExceeded,
    PlanTier,
    get_user_entitlement_status,
    has_dealer_suite,
    require_dealer_pro,
    require_tier,
    tier_includes,
)
from apps.catalog.models import TROY_OZ_GRAMS, CollectionItem
from apps.dealer_desk import calculator, privacy
from apps.dealer_desk import services as svc
from apps.dealer_desk.models import (
    BuyTicket,
    ConsignmentAgreement,
    CustomerProfile,
    CustomerWantListItem,
    MemoOutRecord,
    ResaleCertificate,
)
from apps.dealer_desk.tasks import purge_expired_seller_ids_task, send_dealer_alert_digests_task
from apps.tax.entitlements import form_8949_export_allowed
from apps.valuation.models import SpotPriceSnapshot


def _h(token, ws=None):
    h = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if ws is not None:
        h["HTTP_X_WORKSPACE_ID"] = str(ws)
    return h


def _json(client, method, url, token, ws=None, body=None):
    fn = getattr(client, method)
    kwargs = {"content_type": "application/json", **_h(token, ws)}
    if body is not None:
        kwargs["data"] = json.dumps(body)
    return fn(url, **kwargs)


def _tier(user, tier, **extra):
    AccountSubscription.objects.update_or_create(
        user=user,
        defaults={
            "tier": tier,
            "source": AccountSubscription.Source.ADMIN_OVERRIDE,
            "status": AccountSubscription.Status.ACTIVE,
            **extra,
        },
    )


def _spots(gold="2000", silver="30", platinum="1000"):
    for metal, price in (("GOLD", gold), ("SILVER", silver), ("PLATINUM", platinum)):
        SpotPriceSnapshot.objects.create(metal_type=metal, price_usd_per_troy_oz=Decimal(price))


def _png_data_url(color="white") -> str:
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), color).save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def _png_upload(name="id.png") -> SimpleUploadedFile:
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "gray").save(buf, format="PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


@pytest.fixture
def dealer(user_a, settings):
    user, ws, token = user_a
    _tier(user, PlanTier.DEALER_PRO)
    _spots()
    return user, ws, token


def _customer(api_client, token, ws, **kw):
    body = {"name": "Walk-in Seller", "customer_type": "SELLER", **kw}
    r = _json(api_client, "post", "/api/v1/dealer/customers", token, ws.id, body)
    assert r.status_code == 201, r.content
    return r.json()


def _item(ws, **kw):
    defaults = dict(workspace=ws, title="1921-D Morgan Dollar", category="COIN", quantity=1)
    defaults.update(kw)
    return CollectionItem.objects.create(**defaults)


# ---------------------------------------------------------------------------
# 1. Billing: DEALER_PRO tier, annual billing, gate helper
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_plans_catalog_exposes_monthly_annual_and_dealer_suite(api_client, settings):
    settings.STRIPE_SECRET_KEY = "sk_test"
    settings.STRIPE_PRICE_DEALER_PRO = "price_dp_m"
    settings.STRIPE_PRICE_DEALER_PRO_ANNUAL = "price_dp_y"
    plans = {p["tier"]: p for p in api_client.get("/api/v1/billing/plans").json()}
    assert list(plans) == ["FREE", "PLUS", "UNLIMITED", "DEALER_PRO", "DEDICATED"]
    assert (plans["PLUS"]["annual_price_cents"], plans["PLUS"]["annual_price_display"]) == (9900, "$99/yr")
    assert plans["UNLIMITED"]["annual_price_cents"] == 19900
    assert plans["DEALER_PRO"]["price_display"] == "$59.99/mo"
    assert plans["DEALER_PRO"]["annual_price_display"] == "$599/yr"
    assert plans["DEDICATED"]["annual_price_cents"] == 99900
    assert plans["DEALER_PRO"]["max_vaults"] is None and plans["DEALER_PRO"]["max_items"] is None
    assert plans["DEALER_PRO"]["dealer_suite"] is True and plans["UNLIMITED"]["dealer_suite"] is False
    assert plans["DEALER_PRO"]["checkout_enabled"] and plans["DEALER_PRO"]["annual_checkout_enabled"]
    assert not plans["PLUS"]["checkout_enabled"] and not plans["PLUS"]["annual_checkout_enabled"]


@pytest.mark.django_db
def test_annual_dealer_pro_checkout_uses_annual_price_and_webhook_records_interval(
    api_client, user_a, settings
):
    alice, _, token = user_a
    settings.STRIPE_SECRET_KEY = "sk_test"
    settings.STRIPE_WEBHOOK_SECRET = "whsec"
    settings.STRIPE_PRICE_DEALER_PRO = "price_dp_m"
    settings.STRIPE_PRICE_DEALER_PRO_ANNUAL = "price_dp_y"
    captured = {}

    def _create(params):
        captured.update(params)
        return {"id": "cs_1", "url": "https://checkout.stripe.com/pay/cs_1"}

    fake = SimpleNamespace(
        v1=SimpleNamespace(
            customers=SimpleNamespace(create=lambda params, options=None: {"id": "cus_dp"}),
            checkout=SimpleNamespace(sessions=SimpleNamespace(create=_create)),
        )
    )
    with patch("apps.accounts.billing_api._get_stripe_client", return_value=fake):
        r = _json(
            api_client, "post", "/api/v1/billing/checkout", token,
            body={"tier": "DEALER_PRO", "billing_interval": "annual"},
        )
    assert r.status_code == 200
    assert captured["line_items"] == [{"price": "price_dp_y", "quantity": 1}]
    assert captured["metadata"]["billing_interval"] == "annual"
    assert captured["metadata"]["tier"] == "DEALER_PRO"

    event = {
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "customer": "cus_dp",
                "subscription": "sub_dp",
                "payment_status": "paid",
                "metadata": {"user_id": str(alice.id), "tier": "DEALER_PRO", "billing_interval": "annual"},
            }
        },
    }
    with patch("apps.accounts.billing_api.stripe.Webhook.construct_event", return_value=event):
        wh = api_client.post(
            "/api/v1/billing/webhook", data=json.dumps(event), content_type="application/json",
            HTTP_STRIPE_SIGNATURE="sig",
        )
    assert wh.status_code == 200
    sub = AccountSubscription.objects.get(user=alice)
    assert sub.tier == PlanTier.DEALER_PRO and sub.billing_interval == BillingInterval.ANNUAL
    status = api_client.get("/api/v1/billing/status", **_h(token)).json()
    assert status["tier"] == "DEALER_PRO" and status["billing_interval"] == "annual"
    me = api_client.get("/api/v1/auth/me", **_h(token)).json()
    assert me["plan"]["dealer_suite"] is True and me["plan"]["billing_interval"] == "annual"
    assert me["plan"]["max_vaults"] is None

    # Subscription update maps price id -> tier + interval (monthly swap).
    updated = {
        "type": "customer.subscription.updated",
        "data": {
            "object": {
                "id": "sub_dp",
                "customer": "cus_dp",
                "status": "active",
                "metadata": {"user_id": str(alice.id)},
                "items": {"data": [{"price": {"id": "price_dp_m"}}]},
            }
        },
    }
    with patch("apps.accounts.billing_api.stripe.Webhook.construct_event", return_value=updated):
        api_client.post(
            "/api/v1/billing/webhook", data=json.dumps(updated), content_type="application/json",
            HTTP_STRIPE_SIGNATURE="sig",
        )
    sub.refresh_from_db()
    assert sub.tier == PlanTier.DEALER_PRO and sub.billing_interval == "monthly"

    deleted = {
        "type": "customer.subscription.deleted",
        "data": {"object": {"id": "sub_dp", "customer": "cus_dp", "metadata": {"user_id": str(alice.id)}}},
    }
    with patch("apps.accounts.billing_api.stripe.Webhook.construct_event", return_value=deleted):
        api_client.post(
            "/api/v1/billing/webhook", data=json.dumps(deleted), content_type="application/json",
            HTTP_STRIPE_SIGNATURE="sig",
        )
    sub.refresh_from_db()
    assert sub.tier == PlanTier.FREE and sub.billing_interval == "monthly"


@pytest.mark.django_db
def test_checkout_rejects_bad_interval_and_unconfigured_annual_price(api_client, user_a, settings):
    _, _, token = user_a
    settings.STRIPE_SECRET_KEY = "sk_test"
    settings.STRIPE_PRICE_PLUS = "price_plus_m"  # annual deliberately unset
    bad = _json(api_client, "post", "/api/v1/billing/checkout", token,
                body={"tier": "PLUS", "billing_interval": "weekly"})
    assert bad.status_code == 400
    missing = _json(api_client, "post", "/api/v1/billing/checkout", token,
                    body={"tier": "PLUS", "billing_interval": "annual"})
    assert missing.status_code == 503
    bad_tier = _json(api_client, "post", "/api/v1/billing/checkout", token, body={"tier": "FREE"})
    assert bad_tier.status_code == 400


@pytest.mark.django_db
def test_require_tier_helper_respects_enforcement_and_rank(user_a, settings):
    user, _, _ = user_a
    assert tier_includes(PlanTier.DEDICATED, PlanTier.DEALER_PRO)
    assert not tier_includes(PlanTier.UNLIMITED, PlanTier.DEALER_PRO)
    _tier(user, PlanTier.UNLIMITED)
    with pytest.raises(PlanLimitExceeded) as exc:
        require_tier(user, "DEALER_PRO")
    assert exc.value.required_tier == "DEALER_PRO" and exc.value.current_tier == "UNLIMITED"
    assert not has_dealer_suite(user)
    settings.BILLING_ENFORCE_TIERS = False
    assert require_dealer_pro(user)["tier"] == "UNLIMITED"
    assert has_dealer_suite(user)
    settings.BILLING_ENFORCE_TIERS = True
    _tier(user, PlanTier.DEDICATED)
    assert has_dealer_suite(user)
    _tier(user, PlanTier.DEALER_PRO)
    assert form_8949_export_allowed(user)
    assert get_user_entitlement_status(user)["plan"]["name"] == "Dealer / Shop Pro"


@pytest.mark.django_db
def test_dealer_pro_creates_unlimited_vaults(api_client, user_a):
    user, _, token = user_a
    _tier(user, PlanTier.DEALER_PRO)
    for i in range(12):
        r = _json(api_client, "post", "/api/v1/auth/workspaces", token, body={"name": f"Shop {i}"})
        assert r.status_code == 201, r.content


@pytest.mark.django_db
def test_unlimited_user_blocked_from_dealer_endpoints_with_required_tier(api_client, user_a):
    user, ws, token = user_a
    _tier(user, PlanTier.UNLIMITED)
    for method, url, body in (
        ("post", "/api/v1/dealer/buy-tickets/", {"lines": []}),
        ("post", "/api/v1/dealer/buy-tickets", {"lines": []}),
        ("get", "/api/v1/dealer/customers", None),
        ("get", "/api/v1/dealer/consignments", None),
        ("get", "/api/v1/dealer/memos", None),
        ("get", "/api/v1/dealer/want-lists", None),
    ):
        r = _json(api_client, method, url, token, ws.id, body)
        assert r.status_code == 402, (url, r.content)
        assert r.json()["code"] == "PLAN_LIMIT_REACHED"
        assert r.json()["required_tier"] == "DEALER_PRO"


@pytest.mark.django_db
def test_enforcement_off_unlocks_dealer_desk_and_viewer_is_forbidden(
    api_client, user_a, viewer_user, settings
):
    _, ws, token = user_a
    settings.BILLING_ENFORCE_TIERS = False
    assert _json(api_client, "get", "/api/v1/dealer/customers", token, ws.id).status_code == 200
    _, _, viewer_token = viewer_user
    assert _json(api_client, "get", "/api/v1/dealer/customers", viewer_token, ws.id).status_code == 403


# ---------------------------------------------------------------------------
# 2. Buy desk math & ingestion
# ---------------------------------------------------------------------------


def _spec_lines():
    return [
        {"kind": "SCRAP_GOLD", "karat": 14, "weight_g": "12.4", "payout_pct": "82"},
        {"kind": "JUNK_SILVER", "silver_type": "90", "face_value": "50", "x_face": "20.5"},
    ]


@pytest.mark.django_db
def test_calculator_spec_example_and_all_kinds(dealer):
    spots = {"GOLD": Decimal("2000"), "SILVER": Decimal("30"), "PLATINUM": Decimal("1000")}
    pcts = calculator.resolve_payout_pcts({"SLAB": "60", "BOGUS": "x", "GOLD_10K": "500"})
    assert pcts["SLAB"] == Decimal("60") and pcts["GOLD_10K"] == Decimal("75")

    out = calculator.price_ticket(_spec_lines(), spots, pcts)
    gold, junk = out["lines"]
    fine = Decimal("12.4") / TROY_OZ_GRAMS * Decimal("14") / Decimal("24")
    expected_gold = (fine.quantize(Decimal("0.000001")) * 2000 * Decimal("0.82")).quantize(Decimal("0.01"))
    assert abs(gold.payout - expected_gold) <= Decimal("0.02")
    assert junk.payout == Decimal("1025.00")  # $50 FV * 20.5x
    assert out["subtotal"] == gold.payout + junk.payout
    assert out["total_payout"] == out["subtotal"]

    sterling = calculator.price_line({"kind": "STERLING", "weight_g": "100"}, spots, pcts)
    assert sterling.payout == calculator.money(
        Decimal("100") / TROY_OZ_GRAMS * Decimal("0.925") * 30 * Decimal("0.75")
    ) or abs(sterling.payout - Decimal("66.89")) < Decimal("0.5")

    j40 = calculator.price_line({"kind": "JUNK_SILVER", "silver_type": "40", "face_value": "10"}, spots, pcts)
    assert j40.payout == calculator.money(Decimal("10") * Decimal("0.295") * 30 * Decimal("0.85"))
    j35 = calculator.price_line({"kind": "JUNK_SILVER", "silver_type": "35", "face_value": "5"}, spots, pcts)
    assert j35.payout > 0 and j35.detail["silver_type"] == "35"

    bullion = calculator.price_line(
        {"kind": "BULLION", "metal_type": "GOLD", "fine_troy_oz": "1", "quantity": 3}, spots, pcts
    )
    assert bullion.payout == Decimal("5820.00")  # 3 * 2000 * 97%
    from_weight = calculator.price_line(
        {"kind": "BULLION", "metal_type": "SILVER", "weight_value": "31.1034768", "weight_unit": "G",
         "purity": "0.999", "category": "ROUND"}, spots, pcts,
    )
    assert from_weight.item_fields["category"] == "ROUND"

    slab = calculator.price_line(
        {"kind": "SLAB", "bid_value": "200", "series": "Morgan Dollar", "year": "1921", "grade": "MS63",
         "quantity": 2}, spots, pcts,
    )
    assert slab.payout == Decimal("240.00")  # 2 * 200 * 60%
    assert slab.description == "1921 Morgan Dollar MS63"

    with_offset = calculator.price_ticket(_spec_lines(), spots, pcts, trade_in_offset="100.50")
    assert with_offset["total_payout"] == with_offset["subtotal"] - Decimal("100.50")


@pytest.mark.django_db
def test_calculator_validation_errors():
    spots = {"GOLD": Decimal("2000")}
    pcts = calculator.resolve_payout_pcts(None)
    bad_lines = [
        {"kind": "NOPE"},
        {"kind": "SCRAP_GOLD", "karat": 30, "weight_g": "1"},
        {"kind": "SCRAP_GOLD", "karat": 14},
        {"kind": "SCRAP_GOLD", "karat": 14, "weight_g": "-1"},
        {"kind": "SCRAP_GOLD", "karat": 14, "weight_g": "1", "payout_pct": "500"},
        {"kind": "STERLING", "weight_g": "10"},  # no silver spot
        {"kind": "JUNK_SILVER", "silver_type": "99", "face_value": "1"},
        {"kind": "BULLION", "metal_type": "COPPER", "fine_troy_oz": "1"},
        {"kind": "BULLION", "metal_type": "GOLD"},
        {"kind": "SLAB"},
    ]
    for line in bad_lines:
        with pytest.raises(calculator.BuyDeskError):
            calculator.price_line(line, spots, pcts)
    with pytest.raises(calculator.BuyDeskError):
        calculator.price_ticket([], spots, pcts)
    with pytest.raises(calculator.BuyDeskError):
        calculator.price_ticket([{"kind": "SCRAP_GOLD", "karat": 14, "weight_g": "1"}] * 101, spots, pcts)
    with pytest.raises(calculator.BuyDeskError):
        calculator.price_ticket([{"kind": "SCRAP_GOLD", "karat": 14, "weight_g": "1"}], spots, pcts,
                                trade_in_offset="99999")
    with pytest.raises(calculator.BuyDeskError):
        calculator.price_ticket([{"kind": "SCRAP_GOLD", "karat": 14, "weight_g": "1"}], spots, pcts,
                                trade_in_offset="-1")


@pytest.mark.django_db
def test_buy_ticket_commit_ingests_items_with_exact_cost_basis(api_client, dealer):
    user, ws, token = dealer
    calc = _json(api_client, "post", "/api/v1/dealer/buy-desk/calculate", token, ws.id,
                 {"lines": _spec_lines()})
    assert calc.status_code == 200
    preview = calc.json()
    assert len(preview["lines"]) == 2 and Decimal(preview["spot_prices"]["GOLD"]) == Decimal("2000")

    r = _json(
        api_client, "post", "/api/v1/dealer/buy-tickets/", token, ws.id,
        {
            "lines": _spec_lines(),
            "customer": {"name": "Jane Seller", "phone": "555-0100"},
            "payment_method": "cash",
            "hold_days": 14,
            "id_barcode_raw": "@\n\x1e\rANSI 636000090002DL00410278ZV03190008DLDAQD1234567\nDCSDOE\nDACJANE\nDBB01151980\nDBA01152030\nDAJNJ\n",
            "id_photo_data_url": _png_data_url(),
            "signature_data_url": _png_data_url("black"),
            "notes": "walk-in",
        },
    )
    assert r.status_code == 201, r.content
    body = r.json()
    assert body["total_payout"] == preview["total_payout"]
    assert body["hold_days"] == 14 and body["hold_until"]
    assert body["has_id_photo"] and body["has_signature"] and body["compliance_complete"]
    assert body["id_metadata"]["dl_number_last4"] == "4567"
    assert body["id_metadata"]["name"] == "Jane Doe"
    assert body["id_metadata"]["date_of_birth"] == "1980-01-15"

    lines = body["lines"]
    assert [ln["kind"] for ln in lines] == ["SCRAP_GOLD", "JUNK_SILVER"]
    for ln in lines:
        item = CollectionItem.objects.get(id=ln["item_id"])
        assert item.purchase_price == Decimal(ln["payout"])
        assert item.ownership_type == "OWNED" and item.hold_until is not None
        assert item.vendor == "Jane Seller"
    gold = CollectionItem.objects.get(id=lines[0]["item_id"])
    assert gold.metal_type == "GOLD" and gold.fine_troy_oz > 0 and gold.melt_value_unit > 0
    junk = CollectionItem.objects.get(id=lines[1]["item_id"])
    assert junk.metal_type == "SILVER" and junk.denomination == "Junk Silver 90%"

    cust = CustomerProfile.objects.get(name="Jane Seller")
    assert cust.dl_number_last4 == "4567" and cust.id_photo_path
    assert AuditLog.objects.filter(action="dealer.buy_ticket.created").exists()

    # private blobs are encrypted at rest and only readable via the audited endpoint
    ticket = BuyTicket.objects.get(id=body["id"])
    from django.core.files.storage import default_storage

    with default_storage.open(ticket.id_photo_path, "rb") as fh:
        assert not fh.read().startswith(b"\x89PNG")
    dl = api_client.get(f"/api/v1/dealer/buy-tickets/{ticket.id}/id-photo", **_h(token, ws.id))
    assert dl.status_code == 200 and dl.content.startswith(b"\x89PNG")
    assert "no-store" in dl["Cache-Control"]
    assert AuditLog.objects.filter(action="dealer.seller_id.viewed").exists()
    sig = api_client.get(f"/api/v1/dealer/buy-tickets/{ticket.id}/signature", **_h(token, ws.id))
    assert sig.status_code == 200

    listing = _json(api_client, "get", "/api/v1/dealer/buy-tickets", token, ws.id)
    assert listing.status_code == 200 and len(listing.json()) == 1
    detail = _json(api_client, "get", f"/api/v1/dealer/buy-tickets/{ticket.id}", token, ws.id)
    assert detail.json()["customer_name"] == "Jane Seller"
    filtered = _json(api_client, "get", f"/api/v1/dealer/buy-tickets?customer_id={cust.id}", token, ws.id)
    assert len(filtered.json()) == 1


@pytest.mark.django_db
def test_buy_ticket_trade_in_offset_and_atomic_rollback(api_client, dealer):
    _, ws, token = dealer
    ok = _json(api_client, "post", "/api/v1/dealer/buy-tickets", token, ws.id,
               {"lines": _spec_lines(), "customer": {"name": "A"}, "trade_in_offset": "100", "hold_days": 0})
    assert ok.status_code == 201
    body = ok.json()
    assert Decimal(body["trade_in_offset"]) == Decimal("100")
    assert Decimal(body["total_payout"]) == Decimal(body["subtotal"]) - 100
    assert body["hold_until"] is None
    # items keep full line payout as cost basis
    assert CollectionItem.objects.get(id=body["lines"][1]["item_id"]).purchase_price == Decimal("1025.00")

    before_items = CollectionItem.objects.count()
    before_tickets = BuyTicket.objects.count()
    dup = {"kind": "SLAB", "bid_value": "100", "cert_number": "CERT-1", "grading_service": "PCGS"}
    first = _json(api_client, "post", "/api/v1/dealer/buy-tickets", token, ws.id,
                  {"lines": [dup], "customer": {"name": "B"}})
    assert first.status_code == 201
    # second ticket has a good line then a duplicate cert => whole ticket rolls back
    second = _json(api_client, "post", "/api/v1/dealer/buy-tickets", token, ws.id,
                   {"lines": [_spec_lines()[0], dup], "customer": {"name": "C"}})
    assert second.status_code == 409
    assert CollectionItem.objects.count() == before_items + 1
    assert BuyTicket.objects.count() == before_tickets + 1
    assert not CustomerProfile.objects.filter(name="C").exists()


@pytest.mark.django_db
def test_buy_ticket_validation_errors(api_client, dealer):
    _, ws, token = dealer
    url = "/api/v1/dealer/buy-tickets"
    cases = [
        {"lines": [{"kind": "NOPE"}], "customer": {"name": "x"}},
        {"lines": _spec_lines(), "customer": {"name": "   "}},
        {"lines": _spec_lines(), "customer": {"name": "x", "customer_type": "BAD"}},
        {"lines": _spec_lines(), "customer": {"name": "x"}, "hold_days": 9999},
        {"lines": _spec_lines(), "customer": {"name": "x"}, "id_barcode_raw": "garbage"},
        {"lines": _spec_lines(), "customer": {"name": "x"}, "id_photo_data_url": "data:image/gif;base64,AAAA"},
        {"lines": _spec_lines(), "customer": {"name": "x"}, "id_photo_data_url": "data:image/png;base64,!!!"},
        {"lines": _spec_lines(), "customer": {"name": "x"}, "id_photo_data_url": "data:image/png;base64,AAAA"},
    ]
    for body in cases:
        assert _json(api_client, "post", url, token, ws.id, body).status_code == 400, body
    assert _json(api_client, "post", url, token, ws.id,
                 {"lines": _spec_lines(), "customer_id": "00000000-0000-0000-0000-000000000000"}).status_code == 404
    # no spot -> 400 and nothing persisted
    SpotPriceSnapshot.objects.all().delete()
    assert _json(api_client, "post", url, token, ws.id,
                 {"lines": _spec_lines(), "customer": {"name": "y"}}).status_code == 400
    assert BuyTicket.objects.count() == 0
    assert _json(api_client, "post", "/api/v1/dealer/buy-desk/calculate", token, ws.id,
                 {"lines": [{"kind": "NOPE"}]}).status_code == 400


@pytest.mark.django_db
def test_dealer_settings_override_payout_percentages(api_client, dealer, editor_user):
    _, ws, token = dealer
    cur = _json(api_client, "get", "/api/v1/dealer/settings", token, ws.id).json()
    assert cur["default_hold_days"] == 14 and "SLAB" in cur["line_kinds"]
    put = _json(api_client, "put", "/api/v1/dealer/settings", token, ws.id,
                {"payout_pcts": {"gold_14k": "90"}, "default_hold_days": 21, "id_retention_days": 30})
    assert put.status_code == 200 and put.json()["id_retention_days"] == 30
    calc = _json(api_client, "post", "/api/v1/dealer/buy-desk/calculate", token, ws.id,
                 {"lines": [{"kind": "SCRAP_GOLD", "karat": 14, "weight_g": "10"}]}).json()
    assert Decimal(calc["lines"][0]["payout_pct"]) == Decimal("90")
    t = _json(api_client, "post", "/api/v1/dealer/buy-tickets", token, ws.id,
              {"lines": [{"kind": "SCRAP_GOLD", "karat": 14, "weight_g": "10"}], "customer": {"name": "z"}})
    assert t.json()["hold_days"] == 21
    for bad in ({"payout_pcts": {"NOPE": "1"}}, {"payout_pcts": {"SLAB": "999"}},
                {"default_hold_days": 999}, {"id_retention_days": 99999}):
        assert _json(api_client, "put", "/api/v1/dealer/settings", token, ws.id, bad).status_code == 400
    _, _, editor_token = editor_user
    assert _json(api_client, "put", "/api/v1/dealer/settings", editor_token, ws.id,
                 {"default_hold_days": 5}).status_code == 403
    assert _json(api_client, "get", "/api/v1/dealer/settings", editor_token, ws.id).status_code == 200


def test_aamva_parser_edge_cases():
    assert privacy.parse_aamva_barcode("") == {}
    assert privacy.parse_aamva_barcode("x" * 5000) == {}
    assert privacy.parse_aamva_barcode("nothing here") == {}
    meta = privacy.parse_aamva_barcode("DAQ  99 88 77\nDCSSMITH\nDACAL\nDBB19800230\nDBA20300101\nDAJON\nDAIToronto")
    assert meta["dl_number_last4"] == "8877" and meta["name"] == "Al Smith"
    assert "date_of_birth" not in meta  # invalid calendar date
    assert meta["expiry"] == "2030-01-01" and meta["state"] == "ON" and meta["city"] == "Toronto"
    assert privacy._parse_aamva_date("123") == ""
    assert privacy.content_type_for("a/b.png.enc") == "image/png"
    assert privacy.content_type_for("a/b.bin.enc") == "application/octet-stream"


@pytest.mark.django_db
def test_parse_barcode_endpoint_and_blob_uploads(api_client, dealer):
    _, ws, token = dealer
    ok = _json(api_client, "post", "/api/v1/dealer/buy-tickets/parse-barcode", token, ws.id,
               {"barcode_raw": "DAQ1234567\nDCSROE\nDACRICH"})
    assert ok.status_code == 200 and ok.json()["dl_number_last4"] == "4567"
    assert _json(api_client, "post", "/api/v1/dealer/buy-tickets/parse-barcode", token, ws.id,
                 {"barcode_raw": "zzz"}).status_code == 400

    t = _json(api_client, "post", "/api/v1/dealer/buy-tickets", token, ws.id,
              {"lines": _spec_lines(), "customer": {"name": "Upload Guy"}}).json()
    assert t["compliance_complete"] is False
    up = api_client.post(
        f"/api/v1/dealer/buy-tickets/{t['id']}/id-photo",
        data={"file": _png_upload(), "barcode_raw": "DAQ7654321\nDCSDOE\nDACJOHN"},
        **_h(token, ws.id),
    )
    assert up.status_code == 200, up.content
    assert up.json()["has_id_photo"] and up.json()["id_metadata"]["dl_number_last4"] == "4321"
    replaced = api_client.post(
        f"/api/v1/dealer/buy-tickets/{t['id']}/id-photo", data={"file": _png_upload("again.png")},
        **_h(token, ws.id),
    )
    assert replaced.status_code == 200
    sig = api_client.post(
        f"/api/v1/dealer/buy-tickets/{t['id']}/signature", data={"file": _png_upload("sig.png")},
        **_h(token, ws.id),
    )
    assert sig.json()["compliance_complete"] is True
    bad_barcode = api_client.post(
        f"/api/v1/dealer/buy-tickets/{t['id']}/id-photo",
        data={"file": _png_upload(), "barcode_raw": "junk"}, **_h(token, ws.id),
    )
    assert bad_barcode.status_code == 400
    not_img = api_client.post(
        f"/api/v1/dealer/buy-tickets/{t['id']}/signature",
        data={"file": SimpleUploadedFile("x.png", b"not an image")}, **_h(token, ws.id),
    )
    assert not_img.status_code == 400
    empty = api_client.post(
        f"/api/v1/dealer/buy-tickets/{t['id']}/signature",
        data={"file": SimpleUploadedFile("x.png", b"")}, **_h(token, ws.id),
    )
    assert empty.status_code == 400
    pdf = api_client.post(
        f"/api/v1/dealer/buy-tickets/{t['id']}/signature",
        data={"file": SimpleUploadedFile("x.pdf", b"%PDF-1.4 minimal")}, **_h(token, ws.id),
    )
    assert pdf.status_code == 200
    bad_pdf = api_client.post(
        f"/api/v1/dealer/buy-tickets/{t['id']}/signature",
        data={"file": SimpleUploadedFile("x.pdf", b"%PDX nope")}, **_h(token, ws.id),
    )
    assert bad_pdf.status_code == 400
    # no file on record -> 404; unknown ticket -> 404
    blank = _json(api_client, "post", "/api/v1/dealer/buy-tickets", token, ws.id,
                  {"lines": _spec_lines(), "customer": {"name": "No Files"}}).json()
    assert api_client.get(f"/api/v1/dealer/buy-tickets/{blank['id']}/id-photo", **_h(token, ws.id)).status_code == 404
    assert api_client.get(f"/api/v1/dealer/buy-tickets/{blank['id']}/signature", **_h(token, ws.id)).status_code == 404


@pytest.mark.django_db
def test_seller_id_purge_after_hold_and_retention(api_client, dealer):
    _, ws, token = dealer
    t = _json(api_client, "post", "/api/v1/dealer/buy-tickets", token, ws.id,
              {"lines": _spec_lines(), "customer": {"name": "Purge Me"}, "hold_days": 14,
               "id_photo_data_url": _png_data_url(), "signature_data_url": _png_data_url(),
               "dl_number_last4": "1234"}).json()
    ticket = BuyTicket.objects.get(id=t["id"])
    id_path, sig_path = ticket.id_photo_path, ticket.signature_path
    assert purge_expired_seller_ids_task() == {"purged": 0}  # inside hold + retention window
    BuyTicket.objects.filter(id=ticket.id).update(hold_until=timezone.now() - timedelta(days=800))
    assert purge_expired_seller_ids_task() == {"purged": 1}
    ticket.refresh_from_db()
    assert ticket.id_photo_path == "" and ticket.signature_path == "" and ticket.id_purged_at
    from django.core.files.storage import default_storage

    assert not default_storage.exists(id_path) and not default_storage.exists(sig_path)
    cust = CustomerProfile.objects.get(name="Purge Me")
    assert cust.id_photo_path == "" and cust.dl_number_last4 == ""
    refreshed = _json(api_client, "get", f"/api/v1/dealer/buy-tickets/{ticket.id}", token, ws.id).json()
    assert refreshed["id_purged_at"] and not refreshed["has_id_photo"]
    gone = api_client.post(
        f"/api/v1/dealer/buy-tickets/{ticket.id}/id-photo", data={"file": _png_upload()}, **_h(token, ws.id)
    )
    assert gone.status_code == 409
    assert purge_expired_seller_ids_task() == {"purged": 0}


@pytest.mark.django_db
def test_seller_id_purge_honors_workspace_retention_override(api_client, dealer):
    _, ws, token = dealer
    _json(api_client, "put", "/api/v1/dealer/settings", token, ws.id, {"id_retention_days": 0})
    t = _json(api_client, "post", "/api/v1/dealer/buy-tickets", token, ws.id,
              {"lines": _spec_lines(), "customer": {"name": "Fast"}, "hold_days": 0,
               "signature_data_url": _png_data_url()}).json()
    assert purge_expired_seller_ids_task() == {"purged": 1}
    assert BuyTicket.objects.get(id=t["id"]).signature_path == ""


# ---------------------------------------------------------------------------
# 3. Police hold lock
# ---------------------------------------------------------------------------


def _held_item(ws, days=14, **kw):
    return _item(ws, hold_until=timezone.now() + timedelta(days=days), purchase_price=Decimal("100"), **kw)


@pytest.mark.django_db
def test_police_hold_blocks_sale_via_patch_bulk_and_dispose(api_client, dealer, editor_user):
    user, ws, token = dealer
    item = _held_item(ws)
    url = f"/api/v1/catalog/items/{item.id}"
    blocked = _json(api_client, "patch", url, token, ws.id, {"status": "SOLD", "sold_price": "300"})
    assert blocked.status_code == 409
    body = blocked.json()
    assert body["code"] == "HOLD_PERIOD_ACTIVE" and body["hold_until"] and body["item_ids"] == [str(item.id)]
    for status in ("FOR_SALE", "FOR_TRADE"):
        assert _json(api_client, "patch", url, token, ws.id, {"status": status}).status_code == 409
    # non-sale edits still work and out serializer reports hold
    ok = _json(api_client, "patch", url, token, ws.id, {"notes": "keep"})
    assert ok.status_code == 200 and ok.json()["hold_active"] is True and ok.json()["hold_until"]

    bulk = _json(api_client, "post", "/api/v1/catalog/items/bulk-update", token, ws.id,
                 {"item_ids": [str(item.id)], "status": "SOLD"})
    assert bulk.status_code == 409 and bulk.json()["code"] == "HOLD_PERIOD_ACTIVE"

    dispose = _json(api_client, "post", "/api/v1/tax/dispose", token, ws.id,
                    {"item_id": str(item.id), "quantity": 1, "unit_price": "300"})
    assert dispose.status_code == 409
    sim = _json(api_client, "post", "/api/v1/tax/dispose", token, ws.id,
                {"item_id": str(item.id), "quantity": 1, "unit_price": "300", "simulate": True})
    assert sim.status_code == 200

    # editors cannot override; owners can with an audit reason
    _, _, editor_token = editor_user
    denied = _json(api_client, "patch", url, editor_token, ws.id,
                   {"status": "SOLD", "hold_override_reason": "customer waiting"})
    assert denied.status_code == 403
    allowed = _json(api_client, "patch", url, token, ws.id,
                    {"status": "SOLD", "sold_price": "300", "hold_override_reason": "Police released by detective"})
    assert allowed.status_code == 200 and allowed.json()["status"] == "SOLD"
    log = AuditLog.objects.get(action="dealer.hold_override")
    assert log.diff["reason"] == "Police released by detective" and log.target_id == str(item.id)

    item2 = _held_item(ws, title="Held 2")
    bulk_ok = _json(api_client, "post", "/api/v1/catalog/items/bulk-update", token, ws.id,
                    {"item_ids": [str(item2.id)], "status": "SOLD", "hold_override_reason": "ok"})
    assert bulk_ok.status_code == 200
    item3 = _held_item(ws, title="Held 3")
    disp_ok = _json(api_client, "post", "/api/v1/tax/dispose", token, ws.id,
                    {"item_id": str(item3.id), "quantity": 1, "unit_price": "10", "hold_override_reason": "x"})
    assert disp_ok.status_code == 200


@pytest.mark.django_db
def test_expired_hold_allows_sale_and_release_hold_endpoint(api_client, dealer, editor_user):
    _, ws, token = dealer
    expired = _item(ws, hold_until=timezone.now() - timedelta(minutes=1), title="Expired hold")
    assert _json(api_client, "patch", f"/api/v1/catalog/items/{expired.id}", token, ws.id,
                 {"status": "SOLD", "sold_price": "5"}).status_code == 200
    held = _held_item(ws, title="Release me")
    _, _, editor_token = editor_user
    assert _json(api_client, "post", f"/api/v1/dealer/items/{held.id}/release-hold", editor_token, ws.id,
                 {"reason": "x"}).status_code == 403
    assert _json(api_client, "post", f"/api/v1/dealer/items/{held.id}/release-hold", token, ws.id,
                 {"reason": "  "}).status_code == 400
    rel = _json(api_client, "post", f"/api/v1/dealer/items/{held.id}/release-hold", token, ws.id,
                {"reason": "Hold waived by PD"})
    assert rel.status_code == 200 and rel.json()["hold_until"] is None
    held.refresh_from_db()
    assert held.hold_until is None and not held.hold_active
    assert AuditLog.objects.filter(action="dealer.hold_released").exists()
    assert _json(api_client, "patch", f"/api/v1/catalog/items/{held.id}", token, ws.id,
                 {"status": "FOR_SALE"}).status_code == 200


# ---------------------------------------------------------------------------
# 4. Consignment-In
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_consignment_sale_statement_and_settlement(api_client, dealer):
    _, ws, token = dealer
    consignor = _customer(api_client, token, ws, name="Carl Consignor", customer_type="CONSIGNOR")
    item = _item(ws, market_value_unit=Decimal("2500"))
    r = _json(api_client, "post", "/api/v1/dealer/consignments", token, ws.id,
              {"customer_id": consignor["id"], "item_id": str(item.id), "commission_pct": "15",
               "reserve_price": "1800"})
    assert r.status_code == 201, r.content
    cid = r.json()["id"]
    item.refresh_from_db()
    assert item.ownership_type == "CONSIGNED_IN"

    # consigned stock is excluded from the dealer's own equity rollups
    summary = api_client.get("/api/v1/analytics/summary", **_h(token, ws.id)).json()
    assert summary["total_items"] == 0 and Decimal(summary["total_market_value"]) == 0
    assert summary["consigned_in_count"] == 1 and Decimal(summary["consigned_in_value"]) == Decimal("2500")

    again = _json(api_client, "post", "/api/v1/dealer/consignments", token, ws.id,
                  {"customer_id": consignor["id"], "item_id": str(item.id), "commission_pct": "10"})
    assert again.status_code == 409

    low = _json(api_client, "post", f"/api/v1/dealer/consignments/{cid}/sell", token, ws.id,
                {"sale_price": "1000"})
    assert low.status_code == 400
    sold = _json(api_client, "post", f"/api/v1/dealer/consignments/{cid}/sell", token, ws.id,
                 {"sale_price": "2000"})
    assert sold.status_code == 200, sold.content
    data = sold.json()
    assert data["status"] == "PENDING_SETTLEMENT"
    assert Decimal(data["dealer_commission"]) == Decimal("300.00")
    assert Decimal(data["net_due_consignor"]) == Decimal("1700.00")
    item.refresh_from_db()
    assert item.status == "SOLD" and item.sold_price == Decimal("2000.00")
    assert _json(api_client, "post", f"/api/v1/dealer/consignments/{cid}/sell", token, ws.id,
                 {"sale_price": "2000"}).status_code == 409

    csv_resp = api_client.get(f"/api/v1/dealer/consignments/statement?consignment_id={cid}&format=csv",
                              **_h(token, ws.id))
    assert csv_resp.status_code == 200 and csv_resp["Content-Type"].startswith("text/csv")
    text = csv_resp.content.decode()
    assert "Carl Consignor" in text and "1700.00" in text and "TOTAL" in text
    pdf_resp = api_client.get(f"/api/v1/dealer/consignments/statement?customer_id={consignor['id']}&format=pdf",
                              **_h(token, ws.id))
    assert pdf_resp.status_code == 200 and pdf_resp.content.startswith(b"%PDF")
    assert api_client.get("/api/v1/dealer/consignments/statement?format=csv", **_h(token, ws.id)).status_code == 400
    assert api_client.get(f"/api/v1/dealer/consignments/statement?consignment_id={cid}&format=xml",
                          **_h(token, ws.id)).status_code == 400

    settle = _json(api_client, "post", "/api/v1/dealer/consignments/settle", token, ws.id,
                   {"consignment_ids": [cid], "payment_method": "check", "reference": "#1001"})
    assert settle.status_code == 200 and settle.json()[0]["status"] == "SETTLED"
    assert settle.json()[0]["settlement_reference"] == "#1001"
    assert _json(api_client, "post", "/api/v1/dealer/consignments/settle", token, ws.id,
                 {"consignment_ids": [cid]}).status_code == 409
    assert _json(api_client, "post", "/api/v1/dealer/consignments/settle", token, ws.id,
                 {"consignment_ids": ["00000000-0000-0000-0000-000000000000"]}).status_code == 400
    settled_stmt = api_client.get(
        f"/api/v1/dealer/consignments/statement?customer_id={consignor['id']}&include_settled=true",
        **_h(token, ws.id))
    assert settled_stmt.status_code == 200
    assert api_client.get(f"/api/v1/dealer/consignments/statement?customer_id={consignor['id']}",
                          **_h(token, ws.id)).status_code == 404
    got = _json(api_client, "get", f"/api/v1/dealer/consignments/{cid}", token, ws.id)
    assert got.json()["status"] == "SETTLED"
    listing = _json(api_client, "get", f"/api/v1/dealer/consignments?status=SETTLED&customer_id={consignor['id']}",
                    token, ws.id)
    assert len(listing.json()) == 1
    assert AuditLog.objects.filter(action="dealer.consignment.settled").exists()


@pytest.mark.django_db
def test_consignment_flat_fee_validation_return_and_item_sale_sync(api_client, dealer):
    _, ws, token = dealer
    cust = _customer(api_client, token, ws, name="Flat Fee Fred", customer_type="BUYER")
    item = _item(ws, title="Flat item")
    base = {"customer_id": cust["id"], "item_id": str(item.id)}
    for bad in ({}, {"commission_pct": "10", "flat_fee": "5"}, {"commission_pct": "150"}, {"flat_fee": "-1"}):
        assert _json(api_client, "post", "/api/v1/dealer/consignments", token, ws.id,
                     {**base, **bad}).status_code == 400
    ok = _json(api_client, "post", "/api/v1/dealer/consignments", token, ws.id, {**base, "flat_fee": "75"})
    assert ok.status_code == 201
    assert CustomerProfile.objects.get(id=cust["id"]).customer_type == "CONSIGNOR"
    agreement = ConsignmentAgreement.objects.get(id=ok.json()["id"])

    # marking the consigned item SOLD through the catalog API auto-computes the settlement
    patched = _json(api_client, "patch", f"/api/v1/catalog/items/{item.id}", token, ws.id,
                    {"status": "SOLD", "sold_price": "500"})
    assert patched.status_code == 200
    agreement.refresh_from_db()
    assert agreement.status == "PENDING_SETTLEMENT"
    assert agreement.dealer_commission == Decimal("75.00") and agreement.net_due_consignor == Decimal("425.00")

    # bulk path + commission cap at sale price
    item2 = _item(ws, title="Cheap item")
    ag2 = svc.create_consignment(
        workspace=ws, customer=CustomerProfile.objects.get(id=cust["id"]), item=item2,
        commission_pct=None, flat_fee=Decimal("75"), reserve_price=None,
    )
    CollectionItem.objects.filter(id=item2.id).update(sold_price=Decimal("50"))
    bulk = _json(api_client, "post", "/api/v1/catalog/items/bulk-update", token, ws.id,
                 {"item_ids": [str(item2.id)], "status": "SOLD"})
    assert bulk.status_code == 200
    ag2.refresh_from_db()
    assert ag2.dealer_commission == Decimal("50.00") and ag2.net_due_consignor == Decimal("0.00")

    assert svc.sync_consignment_on_item_sold(_item(ws, title="Plain")) is None
    no_price = _item(ws, title="No price", ownership_type="CONSIGNED_IN", status="SOLD")
    assert svc.sync_consignment_on_item_sold(no_price) is None
    no_agreement = _item(ws, title="Orphan", ownership_type="CONSIGNED_IN", status="SOLD",
                         sold_price=Decimal("5"))
    assert svc.sync_consignment_on_item_sold(no_agreement) is None

    # return unsold consignment
    item3 = _item(ws, title="Return me")
    ag3 = _json(api_client, "post", "/api/v1/dealer/consignments", token, ws.id,
                {"customer_id": cust["id"], "item_id": str(item3.id), "commission_pct": "20"}).json()
    ret = _json(api_client, "post", f"/api/v1/dealer/consignments/{ag3['id']}/return", token, ws.id)
    assert ret.status_code == 200 and ret.json()["status"] == "RETURNED"
    item3.refresh_from_db()
    assert item3.status == "SOLD" and "Returned to consignor" in item3.notes
    assert _json(api_client, "post", f"/api/v1/dealer/consignments/{ag3['id']}/return", token, ws.id).status_code == 409
    # protected customer can't be deleted
    assert _json(api_client, "delete", f"/api/v1/dealer/customers/{cust['id']}", token, ws.id).status_code == 409


@pytest.mark.django_db
def test_consignment_sale_respects_police_hold_and_sold_item_rejected(api_client, dealer):
    _, ws, token = dealer
    cust = _customer(api_client, token, ws, name="Held Consignor", customer_type="CONSIGNOR")
    item = _held_item(ws, title="Held consign")
    ag = _json(api_client, "post", "/api/v1/dealer/consignments", token, ws.id,
               {"customer_id": cust["id"], "item_id": str(item.id), "commission_pct": "10"}).json()
    blocked = _json(api_client, "post", f"/api/v1/dealer/consignments/{ag['id']}/sell", token, ws.id,
                    {"sale_price": "500"})
    assert blocked.status_code == 409 and blocked.json()["code"] == "HOLD_PERIOD_ACTIVE"
    ok = _json(api_client, "post", f"/api/v1/dealer/consignments/{ag['id']}/sell", token, ws.id,
               {"sale_price": "500", "hold_override_reason": "released"})
    assert ok.status_code == 200
    sold_item = _item(ws, title="Already sold", status="SOLD")
    assert _json(api_client, "post", "/api/v1/dealer/consignments", token, ws.id,
                 {"customer_id": cust["id"], "item_id": str(sold_item.id), "commission_pct": "10"}).status_code == 409
    assert _json(api_client, "post", f"/api/v1/dealer/consignments/{ag['id']}/sell", token, ws.id,
                 {"sale_price": "0"}).status_code in {400, 409}


# ---------------------------------------------------------------------------
# 5. Memo-Out
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_memo_out_lifecycle_overdue_alerts_and_invoice(api_client, dealer):
    _, ws, token = dealer
    dealer_cust = _customer(api_client, token, ws, name="Other Dealer", customer_type="WHOLESALE")
    item = _item(ws, market_value_unit=Decimal("900"))
    yesterday = (timezone.localdate() - timedelta(days=3)).isoformat()
    r = _json(api_client, "post", "/api/v1/dealer/memos", token, ws.id,
              {"customer_id": dealer_cust["id"], "item_id": str(item.id), "due_date": yesterday,
               "memo_price": "850"})
    assert r.status_code == 201, r.content
    memo = r.json()
    assert memo["is_overdue"] is True and memo["days_overdue"] == 3 and memo["sight_seen"] is False
    item.refresh_from_db()
    assert item.ownership_type == "MEMO_OUT"
    assert _json(api_client, "post", "/api/v1/dealer/memos", token, ws.id,
                 {"customer_id": dealer_cust["id"], "item_id": str(item.id), "due_date": yesterday}).status_code == 409

    overdue = _json(api_client, "get", "/api/v1/dealer/memos?overdue=true", token, ws.id).json()
    assert [m["id"] for m in overdue] == [memo["id"]]
    alerts = _json(api_client, "get", "/api/v1/dealer/alerts", token, ws.id).json()
    assert alerts[0]["code"] == "MEMO_OVERDUE" and alerts[0]["days"] == 3

    seen = _json(api_client, "post", f"/api/v1/dealer/memos/{memo['id']}/sight-seen", token, ws.id)
    assert seen.json()["sight_seen"] is True

    # memo-out stock is still the dealer's equity and is reported separately
    summary = api_client.get("/api/v1/analytics/summary", **_h(token, ws.id)).json()
    assert summary["memo_out_count"] == 1 and Decimal(summary["memo_out_value"]) == Decimal("900")
    assert summary["total_items"] == 1

    sent = []
    with patch("apps.dealer_desk.tasks.send_email", side_effect=lambda **kw: sent.append(kw) or True):
        result = send_dealer_alert_digests_task()
    assert result == {"checked": 1, "sent": 1}
    assert "Other Dealer" in sent[0]["text"]

    inv = _json(api_client, "post", f"/api/v1/dealer/memos/{memo['id']}/invoice", token, ws.id,
                {"sold_price": "850"})
    assert inv.status_code == 200 and inv.json()["status"] == "INVOICED"
    item.refresh_from_db()
    assert item.status == "SOLD" and item.sold_price == Decimal("850.00") and item.ownership_type == "OWNED"
    assert _json(api_client, "post", f"/api/v1/dealer/memos/{memo['id']}/return", token, ws.id).status_code == 409
    assert _json(api_client, "post", f"/api/v1/dealer/memos/{memo['id']}/invoice", token, ws.id,
                 {"sold_price": "1"}).status_code == 409
    assert _json(api_client, "get", "/api/v1/dealer/memos?status=INVOICED", token, ws.id).json()[0]["id"] == memo["id"]


@pytest.mark.django_db
def test_memo_return_hold_and_validation(api_client, dealer):
    _, ws, token = dealer
    cust = _customer(api_client, token, ws, name="Memo Dealer", customer_type="WHOLESALE")
    future = (timezone.localdate() + timedelta(days=10)).isoformat()
    item = _held_item(ws, title="Held memo")
    memo = _json(api_client, "post", "/api/v1/dealer/memos", token, ws.id,
                 {"customer_id": cust["id"], "item_id": str(item.id), "due_date": future}).json()
    assert memo["is_overdue"] is False
    assert _json(api_client, "get", "/api/v1/dealer/alerts", token, ws.id).json() == []
    blocked = _json(api_client, "post", f"/api/v1/dealer/memos/{memo['id']}/invoice", token, ws.id,
                    {"sold_price": "10"})
    assert blocked.status_code == 409 and blocked.json()["code"] == "HOLD_PERIOD_ACTIVE"
    bad_price = _json(api_client, "post", f"/api/v1/dealer/memos/{memo['id']}/invoice", token, ws.id,
                      {"sold_price": "0", "hold_override_reason": "ok"})
    assert bad_price.status_code == 400
    ret = _json(api_client, "post", f"/api/v1/dealer/memos/{memo['id']}/return", token, ws.id)
    assert ret.status_code == 200 and ret.json()["status"] == "RETURNED"
    item.refresh_from_db()
    assert item.ownership_type == "OWNED"
    sold = _item(ws, title="Sold", status="SOLD")
    assert _json(api_client, "post", "/api/v1/dealer/memos", token, ws.id,
                 {"customer_id": cust["id"], "item_id": str(sold.id), "due_date": future}).status_code == 409
    assert send_dealer_alert_digests_task() == {"checked": 1, "sent": 0}


# ---------------------------------------------------------------------------
# 6. CRM + certificates
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_customer_crud_and_validation(api_client, dealer):
    _, ws, token = dealer
    cust = _customer(api_client, token, ws, name="  Bob Buyer ", customer_type="BUYER", email="b@x.com")
    assert cust["name"] == "Bob Buyer" and cust["exempt_alert"] is None and cust["can_apply_exemption"] is False
    for bad in ({"name": " "}, {"name": "x", "customer_type": "NOPE"}, {"name": "x", "dl_number_last4": "12345"}):
        assert _json(api_client, "post", "/api/v1/dealer/customers", token, ws.id, bad).status_code == 400
    upd = _json(api_client, "patch", f"/api/v1/dealer/customers/{cust['id']}", token, ws.id,
                {"phone": "555-1", "customer_type": "WHOLESALE", "name": " Bobby ", "notes": "VIP"})
    assert upd.status_code == 200 and upd.json()["name"] == "Bobby" and upd.json()["customer_type"] == "WHOLESALE"
    assert _json(api_client, "patch", f"/api/v1/dealer/customers/{cust['id']}", token, ws.id,
                 {"customer_type": "NOPE"}).status_code == 400
    _customer(api_client, token, ws, name="Alice Seller", customer_type="SELLER")
    assert len(_json(api_client, "get", "/api/v1/dealer/customers?q=bobby", token, ws.id).json()) == 1
    assert len(_json(api_client, "get", "/api/v1/dealer/customers?customer_type=SELLER", token, ws.id).json()) == 1
    detail = _json(api_client, "get", f"/api/v1/dealer/customers/{cust['id']}", token, ws.id).json()
    assert detail["history"] == [] and detail["certificates"] == [] and detail["want_list_count"] == 0
    assert _json(api_client, "delete", f"/api/v1/dealer/customers/{cust['id']}", token, ws.id).status_code == 204
    assert _json(api_client, "get", f"/api/v1/dealer/customers/{cust['id']}", token, ws.id).status_code == 404


@pytest.mark.django_db
def test_customers_are_workspace_scoped(api_client, dealer, user_b):
    _, ws, token = dealer
    bob, bob_ws, bob_token = user_b
    _tier(bob, PlanTier.DEALER_PRO)
    cust = _customer(api_client, token, ws, name="Private Customer")
    assert _json(api_client, "get", f"/api/v1/dealer/customers/{cust['id']}", bob_token, bob_ws.id).status_code == 404
    assert _json(api_client, "get", "/api/v1/dealer/customers", bob_token, bob_ws.id).json() == []
    assert _json(api_client, "get", "/api/v1/dealer/customers", bob_token, ws.id).status_code == 403


@pytest.mark.django_db
def test_resale_certificate_alerts_documents_and_exemption_check(api_client, dealer):
    _, ws, token = dealer
    cust = _customer(api_client, token, ws, name="Wholesale Wally", customer_type="WHOLESALE")
    today = timezone.localdate()
    base = f"/api/v1/dealer/customers/{cust['id']}/certificates"
    for bad in ({"state_code": "TEXAS", "cert_number": "1"}, {"state_code": "T1", "cert_number": "1"},
                {"state_code": "TX", "cert_number": "  "}):
        assert _json(api_client, "post", base, token, ws.id, bad).status_code == 400

    soon = _json(api_client, "post", base, token, ws.id,
                 {"state_code": "tx", "cert_number": "RC-1", "expires_at": (today + timedelta(days=20)).isoformat()})
    assert soon.status_code == 201 and soon.json()["alert"] == "EXEMPT_CERT_EXPIRING"
    check = _json(api_client, "get", f"/api/v1/dealer/customers/{cust['id']}/exemption-check", token, ws.id).json()
    assert check == {"alert": "EXEMPT_CERT_EXPIRING", "can_apply_exemption": True, "certificate_count": 1}

    expired = _json(api_client, "post", base, token, ws.id,
                    {"state_code": "NJ", "cert_number": "RC-2", "expires_at": (today - timedelta(days=1)).isoformat()})
    assert expired.json()["alert"] == "EXEMPT_CERT_EXPIRED"
    far = _json(api_client, "post", base, token, ws.id,
                {"state_code": "FL", "cert_number": "RC-3", "expires_at": (today + timedelta(days=400)).isoformat()})
    assert far.json()["alert"] is None
    no_expiry = _json(api_client, "post", base, token, ws.id, {"state_code": "CA", "cert_number": "RC-4"})
    assert no_expiry.json()["alert"] is None

    ResaleCertificate.objects.filter(id__in=[far.json()["id"], no_expiry.json()["id"]]).delete()
    detail = _json(api_client, "get", f"/api/v1/dealer/customers/{cust['id']}", token, ws.id).json()
    assert detail["exempt_alert"] == "EXEMPT_CERT_EXPIRING" and len(detail["certificates"]) == 2
    ResaleCertificate.objects.filter(id=soon.json()["id"]).delete()
    only_expired = _json(api_client, "get", f"/api/v1/dealer/customers/{cust['id']}/exemption-check", token, ws.id).json()
    assert only_expired == {"alert": "EXEMPT_CERT_EXPIRED", "can_apply_exemption": False, "certificate_count": 1}
    ResaleCertificate.objects.filter(id=expired.json()["id"]).delete()
    ResaleCertificate.objects.create(workspace=ws, customer_id=cust["id"], state_code="TX", cert_number="OLD",
                                     expires_at=today - timedelta(days=5))
    ResaleCertificate.objects.create(workspace=ws, customer_id=cust["id"], state_code="TX", cert_number="OK",
                                     expires_at=today + timedelta(days=300))
    mixed = _json(api_client, "get", f"/api/v1/dealer/customers/{cust['id']}/exemption-check", token, ws.id).json()
    assert mixed["alert"] == "EXEMPT_CERT_EXPIRED" and mixed["can_apply_exemption"] is True

    cert = ResaleCertificate.objects.get(cert_number="OK")
    up = api_client.post(f"/api/v1/dealer/certificates/{cert.id}/document",
                         data={"file": _png_upload("cert.png")}, **_h(token, ws.id))
    assert up.status_code == 200 and up.json()["has_document"] is True
    again = api_client.post(f"/api/v1/dealer/certificates/{cert.id}/document",
                            data={"file": _png_upload("cert2.png")}, **_h(token, ws.id))
    assert again.status_code == 200
    dl = api_client.get(f"/api/v1/dealer/certificates/{cert.id}/document", **_h(token, ws.id))
    assert dl.status_code == 200 and dl.content.startswith(b"\x89PNG")
    assert AuditLog.objects.filter(action="dealer.resale_cert.viewed").exists()
    old = ResaleCertificate.objects.get(cert_number="OLD")
    assert api_client.get(f"/api/v1/dealer/certificates/{old.id}/document", **_h(token, ws.id)).status_code == 404

    expiring = _json(api_client, "get", "/api/v1/dealer/certificates?expiring=true", token, ws.id).json()
    assert [c["cert_number"] for c in expiring] == ["OLD"]
    assert len(_json(api_client, "get", "/api/v1/dealer/certificates", token, ws.id).json()) == 2
    alerts = _json(api_client, "get", "/api/v1/dealer/alerts", token, ws.id).json()
    assert [a["code"] for a in alerts] == ["EXEMPT_CERT_EXPIRED"]
    expiring_alert = ResaleCertificate.objects.create(
        workspace=ws, customer_id=cust["id"], state_code="NY", cert_number="SOON",
        expires_at=today + timedelta(days=10))
    codes = {a["code"] for a in _json(api_client, "get", "/api/v1/dealer/alerts", token, ws.id).json()}
    assert codes == {"EXEMPT_CERT_EXPIRED", "EXEMPT_CERT_EXPIRING"}
    assert _json(api_client, "delete", f"/api/v1/dealer/certificates/{cert.id}", token, ws.id).status_code == 204
    assert _json(api_client, "delete", f"/api/v1/dealer/certificates/{expiring_alert.id}", token, ws.id).status_code == 204

    sent = []
    with patch("apps.dealer_desk.tasks.send_email", side_effect=lambda **kw: sent.append(kw) or True):
        assert send_dealer_alert_digests_task() == {"checked": 1, "sent": 1}
    assert "expired" in sent[0]["text"]


@pytest.mark.django_db
def test_customer_history_lists_tickets_consignments_and_memos(api_client, dealer):
    _, ws, token = dealer
    t = _json(api_client, "post", "/api/v1/dealer/buy-tickets", token, ws.id,
              {"lines": _spec_lines(), "customer": {"name": "History Hal"}}).json()
    cust_id = t["customer_id"]
    item = _item(ws, title="Hist item")
    _json(api_client, "post", "/api/v1/dealer/consignments", token, ws.id,
          {"customer_id": cust_id, "item_id": str(item.id), "commission_pct": "10"})
    item2 = _item(ws, title="Memo item")
    _json(api_client, "post", "/api/v1/dealer/memos", token, ws.id,
          {"customer_id": cust_id, "item_id": str(item2.id),
           "due_date": (timezone.localdate() + timedelta(days=5)).isoformat()})
    detail = _json(api_client, "get", f"/api/v1/dealer/customers/{cust_id}", token, ws.id).json()
    assert {r["kind"] for r in detail["history"]} == {"BUY_TICKET", "CONSIGNMENT", "MEMO"}


# ---------------------------------------------------------------------------
# 7. Want lists
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_want_list_crud_validation_and_buy_desk_match_toast(api_client, dealer):
    _, ws, token = dealer
    cust = _customer(api_client, token, ws, name="Morgan Mike", customer_type="BUYER", phone="555-9", email="m@x.com")
    url = "/api/v1/dealer/want-lists"
    for bad in (
        {"customer_id": cust["id"], "criteria": {}},
        {"customer_id": cust["id"], "criteria": {"bogus": 1}},
        {"customer_id": cust["id"], "criteria": {"metal_type": "UNOBTAINIUM"}},
        {"customer_id": cust["id"], "criteria": {"year_min": "abc"}},
        {"customer_id": cust["id"], "criteria": {"year_min": 1930, "year_max": 1900}},
        {"customer_id": cust["id"], "criteria": {"grade_min": 70, "grade_max": 60}},
        {"customer_id": cust["id"], "criteria": {"weight_min_oz": "heavy"}},
        {"customer_id": cust["id"], "criteria": {"series": "Morgan"}, "max_price": "-5"},
    ):
        assert _json(api_client, "post", url, token, ws.id, bad).status_code == 400, bad
    w = _json(api_client, "post", url, token, ws.id,
              {"customer_id": cust["id"],
               "criteria": {"series": "Morgan", "year_min": 1921, "year_max": 1921, "mint": "d",
                            "grade_min": 60, "grade_max": 65, "metal_type": "silver"},
               "max_price": "450", "notes": "wants nice one"})
    assert w.status_code == 201, w.content
    want = w.json()
    assert want["criteria"]["metal_type"] == "SILVER" and Decimal(want["max_price"]) == 450

    # Buy-desk commit of a matching slab surfaces the match with customer + target price.
    ticket = _json(api_client, "post", "/api/v1/dealer/buy-tickets", token, ws.id,
                   {"lines": [{"kind": "SLAB", "bid_value": "300", "series": "Morgan Dollar", "year": "1921",
                               "mint_mark": "D", "grade": "MS63", "grading_service": "PCGS", "cert_number": "M63",
                               "title": "1921-D Morgan Dollar MS63"}],
                    "customer": {"name": "Seller"}})
    assert ticket.status_code == 201, ticket.content
    # slab metal_type is NONE -> metal criterion fails; relax and retry via patch
    assert ticket.json()["want_list_matches"] == []
    patched = _json(api_client, "patch", f"{url}/{want['id']}", token, ws.id,
                    {"criteria": {"series": "Morgan", "year_min": 1921, "year_max": 1921, "mint": "d",
                                  "grade_min": 60, "grade_max": 65}, "notes": "relaxed"})
    assert patched.status_code == 200 and "metal_type" not in patched.json()["criteria"]
    ticket2 = _json(api_client, "post", "/api/v1/dealer/buy-tickets", token, ws.id,
                    {"lines": [{"kind": "SLAB", "bid_value": "300", "series": "Morgan Dollar", "year": "1921",
                                "mint_mark": "D", "grade": "MS63", "grading_service": "PCGS", "cert_number": "M63B"}],
                     "customer": {"name": "Seller2"}})
    matches = ticket2.json()["want_list_matches"]
    assert len(matches) == 1
    assert matches[0]["customer_name"] == "Morgan Mike" and Decimal(matches[0]["max_price"]) == 450
    assert matches[0]["customer_phone"] == "555-9" and matches[0]["within_budget"] is True
    assert CustomerWantListItem.objects.get(id=want["id"]).last_matched_at is not None

    # Manual create_item through the catalog API also returns the match for the toast.
    created = _json(api_client, "post", "/api/v1/catalog/items", token, ws.id,
                    {"title": "1921-D Morgan Dollar", "category": "SLAB", "series": "Morgan Dollar", "year": "1921",
                     "mint_mark": "D", "grade": "MS64", "market_value_unit": "900"})
    assert created.status_code == 201
    m = created.json()["want_list_matches"]
    assert len(m) == 1 and m[0]["within_budget"] is False  # $900 > $450 budget
    other = _json(api_client, "post", "/api/v1/catalog/items", token, ws.id,
                  {"title": "1881-S Morgan Dollar", "category": "COIN", "series": "Morgan Dollar", "year": "1881",
                   "grade": "MS63"})
    assert other.json()["want_list_matches"] == []

    listing = _json(api_client, "get", f"{url}?customer_id={cust['id']}&active=true", token, ws.id).json()
    assert len(listing) == 1
    rescan = _json(api_client, "get", f"{url}/matches", token, ws.id).json()
    assert len(rescan) >= 2

    toggled = _json(api_client, "patch", f"{url}/{want['id']}", token, ws.id,
                    {"is_active": False, "max_price": "500"})
    assert toggled.json()["is_active"] is False
    assert _json(api_client, "get", f"{url}/matches", token, ws.id).json() == []
    assert _json(api_client, "get", f"{url}?active=false", token, ws.id).json()[0]["id"] == want["id"]
    assert _json(api_client, "patch", f"{url}/{want['id']}", token, ws.id,
                 {"max_price": "-1"}).status_code == 400
    assert _json(api_client, "patch", f"{url}/{want['id']}", token, ws.id,
                 {"criteria": {}}).status_code == 400
    assert _json(api_client, "delete", f"{url}/{want['id']}", token, ws.id).status_code == 204
    assert _json(api_client, "delete", f"{url}/{want['id']}", token, ws.id).status_code == 404


@pytest.mark.django_db
def test_want_list_reserve_flow_and_csv_import_hook(api_client, dealer):
    _, ws, token = dealer
    cust = _customer(api_client, token, ws, name="Reserve Rita")
    want = CustomerWantListItem.objects.create(
        workspace=ws, customer_id=cust["id"], criteria_json={"series": "Walking Liberty"}, max_price=Decimal("100"))
    csv_body = "title,series,year,grade\nWalking Liberty Half,Walking Liberty,1943,MS65\n"
    resp = api_client.post(
        "/api/v1/catalog/items/import/csv",
        data={"file": SimpleUploadedFile("c.csv", csv_body.encode(), content_type="text/csv")},
        **_h(token, ws.id),
    )
    assert resp.status_code == 200

    item = _item(ws, title="Walking Liberty Half", series="Walking Liberty", year="1943", grade="MS65")
    no_match = _item(ws, title="Seated Liberty", series="Seated")
    assert _json(api_client, "post", f"/api/v1/dealer/want-lists/{want.id}/reserve", token, ws.id,
                 {"item_id": str(no_match.id)}).status_code == 400
    ok = _json(api_client, "post", f"/api/v1/dealer/want-lists/{want.id}/reserve", token, ws.id,
               {"item_id": str(item.id)})
    assert ok.status_code == 200 and ok.json()["reserved_item_id"] == str(item.id)
    item.refresh_from_db()
    assert any(t.startswith("reserved:Reserve Rita") for t in item.tags)
    assert _json(api_client, "post", f"/api/v1/dealer/want-lists/{want.id}/reserve", token, ws.id,
                 {"item_id": str(item.id)}).status_code == 409
    # reserved wants no longer match new items
    assert svc.WantListMatcherService.match_item(_item(ws, title="Another", series="Walking Liberty")) == []


@pytest.mark.django_db
def test_matcher_rules_unit(dealer):
    _, ws, _ = dealer
    cust = CustomerProfile.objects.create(workspace=ws, name="Rule Rick")
    item = _item(ws, title="2024 American Silver Eagle", year="2024-W", metal_type="SILVER",
                 weight_value=Decimal("1"), purity=Decimal("0.999"), grade="PR70DCAM", series="Silver Eagle",
                 mint_or_refiner="West Point", market_value_unit=Decimal("0"))
    cm = svc.criteria_match
    assert cm({"title_contains": "eagle"}, item)
    assert not cm({"title_contains": "gold"}, item)
    assert cm({"mint": "w"}, item) and cm({"mint": "west point"}, item) and not cm({"mint": "d"}, item)
    assert cm({"year_min": 2020, "year_max": 2024}, item) and not cm({"year_min": 2025}, item)
    assert not cm({"year_max": 2000}, item)
    assert cm({"grade_min": 70}, item) and not cm({"grade_max": 69}, item)
    assert not cm({"grade_min": 1}, _item(ws, title="No grade", grade=""))
    assert not cm({"year_min": 1900}, _item(ws, title="Undated"))
    assert cm({"metal_type": "SILVER", "weight_min_oz": "0.9", "weight_max_oz": "1.1"}, item)
    assert not cm({"weight_min_oz": "2"}, item) and not cm({"weight_max_oz": "0.5"}, item)
    assert not cm({}, item)
    assert svc.grade_numeric("AU-55") == 55 and svc.grade_numeric("Good") is None
    CustomerWantListItem.objects.create(workspace=ws, customer=cust, criteria_json={"series": "Silver Eagle"})
    assert len(svc.WantListMatcherService.match_item(item)) == 1
    assert svc.WantListMatcherService.match_item(_item(ws, title="Sold eagle", series="Silver Eagle", status="SOLD")) == []
    assert svc.WantListMatcherService.match_item(
        _item(ws, title="Out", series="Silver Eagle", ownership_type="MEMO_OUT")) == []
    m = svc.WantListMatcherService.match_item(item)[0]
    assert m["within_budget"] is True and m["max_price"] is None


# ---------------------------------------------------------------------------
# Edge-case / branch coverage
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_model_str_representations(dealer):
    _, ws, _ = dealer
    cust = CustomerProfile.objects.create(workspace=ws, name="Str Sam")
    item = _item(ws)
    rendered = [
        str(svc.get_dealer_settings(ws)),
        str(cust),
        str(ResaleCertificate.objects.create(workspace=ws, customer=cust, state_code="NJ", cert_number="ST-1")),
        str(BuyTicket.objects.create(workspace=ws, customer=cust, total_payout=Decimal("5"))),
        str(ConsignmentAgreement.objects.create(workspace=ws, customer=cust, item=item, item_title="Morgan")),
        str(MemoOutRecord.objects.create(workspace=ws, customer=cust, item=item, due_date=date.today())),
        str(CustomerWantListItem.objects.create(workspace=ws, customer=cust, criteria_json={"series": "X"})),
    ]
    assert all(rendered) and "Str Sam" in rendered[1] and "NJ ST-1" == rendered[2]


@pytest.mark.django_db
def test_unknown_bullion_category_defaults_to_bar_and_private_ext_sanitised(dealer):
    _, ws, _ = dealer
    spots = {"GOLD": Decimal("2000"), "SILVER": Decimal("30"), "PLATINUM": Decimal("1000")}
    out = calculator.price_ticket(
        [{"kind": "BULLION", "metal_type": "SILVER", "fine_troy_oz": "10", "category": "weird"}],
        spots,
        calculator.resolve_payout_pcts({}),
    )
    assert out["lines"][0].item_fields["category"] == "BAR"
    for extra, expected in (({}, "299.70"), ({"purity": "0.5"}, "150.00")):  # 10 ozt x purity x $30
        priced = calculator.price_ticket(
            [{"kind": "BULLION", "metal_type": "SILVER", "weight_value": "10", "payout_pct": "100", **extra}],
            spots,
            calculator.resolve_payout_pcts({}),
        )
        assert priced["lines"][0].payout == Decimal(expected)
    path = privacy.store_private_blob(ws.id, b"x", "exe", kind="id")
    assert path.endswith(".bin.enc")
    # barcode carrying only a licence number / only names exercises both metadata branches
    assert privacy.parse_aamva_barcode("@\n\x1e\rANSI 636000090002DL00410278ZV03190008DLDAQD1234567\n") == {
        "dl_number_last4": "4567"
    }
    assert privacy.parse_aamva_barcode("ANSI 636000090002DL00410278ZV03190008DLDCSDOE\nDACJANE\n") == {
        "name": "Jane Doe"
    }


@pytest.mark.django_db
def test_blob_validation_limits_and_missing_file(api_client, dealer, monkeypatch):
    _, ws, token = dealer
    url = "/api/v1/dealer/buy-tickets"
    # raw base64 (no data: prefix) is accepted and no customer is attached
    raw = _png_data_url().split(",", 1)[1]
    ok = _json(api_client, "post", url, token, ws.id, {"lines": _spec_lines(), "id_photo_data_url": raw})
    assert ok.status_code == 201, ok.content
    ticket = BuyTicket.objects.get(id=ok.json()["id"])
    assert ticket.customer_id is None and ticket.id_photo_path

    # decrypt failure -> 404
    ticket.id_photo_path = f"workspaces/{ws.id}/dealer-private/id/missing.png.enc"
    ticket.save(update_fields=["id_photo_path"])
    missing = api_client.get(f"/api/v1/dealer/buy-tickets/{ticket.id}/id-photo", **_h(token, ws.id))
    assert missing.status_code == 404

    # non-image names fall back to sniffing the payload
    sniff = api_client.post(
        f"/api/v1/dealer/buy-tickets/{ticket.id}/signature",
        data={"file": SimpleUploadedFile("scan", _png_upload().read(), content_type="image/png")},
        **_h(token, ws.id),
    )
    assert sniff.status_code == 200, sniff.content
    pdf = api_client.post(
        f"/api/v1/dealer/buy-tickets/{ticket.id}/signature",
        data={"file": SimpleUploadedFile("scan", b"%PDF-1.4\n%%EOF", content_type="application/pdf")},
        **_h(token, ws.id),
    )
    assert pdf.status_code == 200, pdf.content

    monkeypatch.setattr("apps.dealer_desk.api.MAX_PRIVATE_BLOB_BYTES", 10)
    too_big_upload = api_client.post(
        f"/api/v1/dealer/buy-tickets/{ticket.id}/signature",
        data={"file": _png_upload()},
        **_h(token, ws.id),
    )
    assert too_big_upload.status_code == 400
    too_big_inline = _json(
        api_client, "post", url, token, ws.id, {"lines": _spec_lines(), "id_photo_data_url": _png_data_url()}
    )
    assert too_big_inline.status_code == 400 and "10 MB" in too_big_inline.json()["detail"]


@pytest.mark.django_db
def test_buy_ticket_customer_link_variants_and_partial_settings(api_client, dealer):
    _, ws, token = dealer
    url = "/api/v1/dealer/buy-tickets"
    cust = _customer(api_client, token, ws, name="Linked Lou")
    with_photo = _json(api_client, "post", url, token, ws.id,
                       {"lines": _spec_lines(), "customer_id": cust["id"], "id_photo_data_url": _png_data_url()})
    assert with_photo.status_code == 201, with_photo.content
    with_last4 = _json(api_client, "post", url, token, ws.id,
                       {"lines": _spec_lines(), "customer_id": cust["id"], "dl_number_last4": "9876"})
    assert with_last4.status_code == 201, with_last4.content
    profile = CustomerProfile.objects.get(id=cust["id"])
    assert profile.dl_number_last4 == "9876" and profile.id_photo_path

    # PUT settings with only payout_pcts leaves the other knobs alone
    put = _json(api_client, "put", "/api/v1/dealer/settings", token, ws.id, {"payout_pcts": {"SLAB": "60"}})
    assert put.status_code == 200, put.content
    assert put.json()["default_hold_days"] == svc.get_dealer_settings(ws).default_hold_days


@pytest.mark.django_db
def test_customer_patch_null_and_plain_lists(api_client, dealer):
    _, ws, token = dealer
    cust = _customer(api_client, token, ws, name="Null Nate", phone="555")
    patched = _json(api_client, "patch", f"/api/v1/dealer/customers/{cust['id']}", token, ws.id, {"phone": None})
    assert patched.status_code == 200 and patched.json()["phone"] == "555"
    assert _json(api_client, "get", "/api/v1/dealer/consignments", token, ws.id).json() == []
    assert _json(api_client, "get", "/api/v1/dealer/want-lists", token, ws.id).json() == []
    assert _json(api_client, "get", "/api/v1/dealer/want-lists?active=true", token, ws.id).json() == []


@pytest.mark.django_db
def test_orphaned_ledger_rows_when_item_was_deleted(api_client, dealer):
    _, ws, token = dealer
    cust = CustomerProfile.objects.create(workspace=ws, name="Orphan Olly", customer_type="CONSIGNOR")
    zero = ConsignmentAgreement.objects.create(
        workspace=ws, customer=cust, item=None, item_title="Gone", commission_pct=Decimal("10"))
    bad = _json(api_client, "post", f"/api/v1/dealer/consignments/{zero.id}/sell", token, ws.id, {"sale_price": "0"})
    assert bad.status_code == 400
    sold = _json(api_client, "post", f"/api/v1/dealer/consignments/{zero.id}/sell", token, ws.id, {"sale_price": "100"})
    assert sold.status_code == 200 and Decimal(sold.json()["net_due_consignor"]) == Decimal("90.00")
    returned = ConsignmentAgreement.objects.create(workspace=ws, customer=cust, item=None, item_title="Gone 2")
    assert _json(api_client, "post", f"/api/v1/dealer/consignments/{returned.id}/return", token, ws.id).status_code == 200

    memo_a = MemoOutRecord.objects.create(workspace=ws, customer=cust, item=None, item_title="m1",
                                          due_date=date.today())
    memo_b = MemoOutRecord.objects.create(workspace=ws, customer=cust, item=None, item_title="m2",
                                          due_date=date.today())
    assert _json(api_client, "post", f"/api/v1/dealer/memos/{memo_a.id}/return", token, ws.id).status_code == 200
    inv = _json(api_client, "post", f"/api/v1/dealer/memos/{memo_b.id}/invoice", token, ws.id, {"sold_price": "75"})
    assert inv.status_code == 200 and inv.json()["status"] == "INVOICED"


@pytest.mark.django_db
def test_alert_digest_skips_non_dealer_owner_and_matcher_edge_cases(dealer, user_b):
    _, ws, _ = dealer
    other_user, other_ws, _ = user_b
    cust = CustomerProfile.objects.create(workspace=other_ws, name="Lapsed")
    MemoOutRecord.objects.create(
        workspace=other_ws, customer=cust, item=None, item_title="late", due_date=date(2020, 1, 1))
    assert not has_dealer_suite(other_user)
    with patch("apps.dealer_desk.tasks.send_email", return_value=True) as mail:
        assert send_dealer_alert_digests_task() == {"checked": 1, "sent": 0}
    mail.assert_not_called()

    # blank criterion values are dropped; grade floor rejects lower grades
    assert svc.normalize_criteria({"series": "Morgan", "mint": ""}) == {"series": "Morgan"}
    item = _item(ws, title="MS60 coin", grade="MS60", series="Morgan")
    assert not svc.criteria_match({"grade_min": 65}, item)

    # reserving an item that already carries the tag does not duplicate it
    buyer = CustomerProfile.objects.create(workspace=ws, name="Tagged Tom")
    want = CustomerWantListItem.objects.create(workspace=ws, customer=buyer, criteria_json={"series": "Morgan"})
    item.tags = ["reserved:Tagged Tom"]
    item.save(update_fields=["tags"])
    svc.reserve_for_want(want, item)
    item.refresh_from_db()
    assert item.tags == ["reserved:Tagged Tom"]


@pytest.mark.django_db
def test_subscription_update_falls_back_to_metadata_interval_and_catalog_ownership_filter(
    api_client, dealer, settings
):
    alice, ws, token = dealer
    settings.STRIPE_SECRET_KEY = "sk_test"
    settings.STRIPE_WEBHOOK_SECRET = "whsec"
    updated = {
        "type": "customer.subscription.updated",
        "data": {
            "object": {
                "id": "sub_x",
                "customer": "cus_x",
                "status": "active",
                "metadata": {"user_id": str(alice.id), "tier": "DEALER_PRO", "billing_interval": "annual"},
                "items": {"data": [{"price": {"id": "price_unknown"}}]},
            }
        },
    }
    with patch("apps.accounts.billing_api.stripe.Webhook.construct_event", return_value=updated):
        resp = api_client.post(
            "/api/v1/billing/webhook", data=json.dumps(updated), content_type="application/json",
            HTTP_STRIPE_SIGNATURE="sig",
        )
    assert resp.status_code == 200
    assert AccountSubscription.objects.get(user=alice).billing_interval == BillingInterval.ANNUAL

    _item(ws, title="Own coin")
    consigned = _item(ws, title="Consigned coin", ownership_type="CONSIGNED_IN")
    listing = api_client.get("/api/v1/catalog/items?ownership_type=CONSIGNED_IN", **_h(token, ws.id)).json()
    rows = listing["items"] if isinstance(listing, dict) else listing
    assert [r["id"] for r in rows] == [str(consigned.id)]
