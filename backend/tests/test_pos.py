"""Thermal label studio, cost cipher, state tax engine, staff PIN audit, offline POS sync and TV board."""

from __future__ import annotations

import json
import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.accounts.models import AccountSubscription, PlanTier
from apps.catalog.models import CollectionItem
from apps.dealer_desk.models import CustomerProfile, ResaleCertificate
from apps.pos import cipher, labels, tax
from apps.pos import services as svc
from apps.pos import staff as staff_svc
from apps.pos.models import (
    ImmutableAuditError,
    PosTransaction,
    StaffAuditLog,
    StaffPinProfile,
    StateBullionTaxRule,
    TvBoardConfig,
)
from apps.pos.tax_seed import STATE_RULE_ROWS, seed_state_rules
from apps.valuation.models import SpotPriceSnapshot


def _h(token, ws=None, staff_token=None):
    h = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if ws is not None:
        h["HTTP_X_WORKSPACE_ID"] = str(ws)
    if staff_token:
        h["HTTP_X_STAFF_TOKEN"] = staff_token
    return h


def _json(client, method, url, token=None, ws=None, body=None, staff_token=None):
    kwargs = {"content_type": "application/json"}
    if token:
        kwargs.update(_h(token, ws, staff_token))
    if body is not None:
        kwargs["data"] = json.dumps(body)
    return getattr(client, method)(url, **kwargs)


def _tier(user, tier):
    AccountSubscription.objects.update_or_create(
        user=user,
        defaults={
            "tier": tier,
            "source": AccountSubscription.Source.ADMIN_OVERRIDE,
            "status": AccountSubscription.Status.ACTIVE,
        },
    )


def _spots():
    for metal, price in (
        ("GOLD", "2000"),
        ("SILVER", "25"),
        ("PLATINUM", "1000"),
        ("PALLADIUM", "1100"),
        ("COPPER", "4"),
    ):
        SpotPriceSnapshot.objects.create(metal_type=metal, price_usd_per_troy_oz=Decimal(price))


def _item(ws, **kw):
    defaults = dict(workspace=ws, title="1921-D Morgan Dollar", category="COIN", quantity=1)
    defaults.update(kw)
    return CollectionItem.objects.create(**defaults)


@pytest.fixture
def dealer(user_a):
    user, ws, token = user_a
    _tier(user, PlanTier.DEALER_PRO)
    _spots()
    return user, ws, token


def _staff_token(client, token, ws, name="Pat", pin="1234", role="STAFF"):
    r = _json(client, "post", "/api/v1/pos/staff/", token, ws.id, {"display_name": name, "pin": pin, "role": role})
    assert r.status_code == 201, r.content
    sid = r.json()["id"]
    v = _json(client, "post", "/api/v1/pos/staff/verify-pin/", token, ws.id, {"pin": pin, "staff_id": sid})
    assert v.status_code == 200, v.content
    return sid, v.json()["staff_token"]


def _sale(item=None, *, unit="100.00", tx_id=None, **kw):
    line = {"description": "Silver Eagle", "quantity": 1, "unit_price": unit, "tax_class": "BULLION"}
    if item is not None:
        line["item_id"] = str(item.id)
        line["list_price"] = unit
    body = {
        "client_tx_id": tx_id or str(uuid.uuid4()),
        "lines": [line],
        "tenders": [{"method": "CASH", "amount": unit}],
        "state_code": "TX",
        "tax_amount": "0.00",
        "surcharge_amount": "0.00",
        "total": unit,
        "offline": True,
    }
    body.update(kw)
    return body


def _sync(client, token, ws, txs, **extra):
    return _json(client, "post", "/api/v1/pos/transactions/sync/", token, ws.id, {"transactions": txs, **extra})


# ---------------------------------------------------------------------------
# 1.1 Cost cipher
# ---------------------------------------------------------------------------


def test_cost_cipher_vectors_and_roundtrip():
    assert cipher.encode_cost("145.00", "BLACKHORSE") == "BCK"
    assert cipher.encode_cost(Decimal("145.25"), "blackhorse") == "BCK.LK"
    assert cipher.encode_cost(1000, "BLACKHORSE") == "BEEE"
    assert cipher.encode_cost(None, "BLACKHORSE") == ""
    assert cipher.encode_cost("", "BLACKHORSE") == ""
    assert cipher.encode_cost("0.05", "BLACKHORSE") == "E.EK"
    for value in ("145.00", "0.99", "12345.67", "9.10"):
        code = cipher.encode_cost(value, "BLACKHORSE")
        assert cipher.decode_cost(code, "BLACKHORSE") == Decimal(value)


@pytest.mark.parametrize("bad", ["SHORT", "BLACKHORSES1", "AABCDEFGHI", "BLACKHORS3", ""])
def test_cost_cipher_rejects_invalid_keys(bad):
    with pytest.raises(cipher.CipherError):
        cipher.normalize_cipher(bad)


def test_cost_cipher_rejects_bad_values():
    with pytest.raises(cipher.CipherError):
        cipher.encode_cost("-1", "BLACKHORSE")
    with pytest.raises(cipher.CipherError):
        cipher.encode_cost("abc", "BLACKHORSE")
    with pytest.raises(cipher.CipherError):
        cipher.decode_cost("BZ", "BLACKHORSE")
    with pytest.raises(cipher.CipherError):
        cipher.decode_cost("", "BLACKHORSE")
    with pytest.raises(cipher.CipherError):
        cipher.decode_cost("B.L", "BLACKHORSE")


# ---------------------------------------------------------------------------
# 1.2 Labels
# ---------------------------------------------------------------------------

LABEL_ITEM = {
    "sku": "SS-ABCD1234",
    "title": "1921-D Morgan ^Dollar~",
    "grading_service": "PCGS",
    "grade": "MS64",
    "cert_number": "12345678",
    "asking_price": "300",
    "cost": "145.00",
}


@pytest.mark.parametrize("size,dots", [("SLAB", (305, 102)), ("FLIP", (406, 406)), ("TRAY", (457, 254))])
def test_zpl_label_sizes_and_cost_cipher(size, dots):
    zpl = labels.render_zpl(size, [LABEL_ITEM], cipher="BLACKHORSE")
    assert labels.dims_dots(size) == dots
    assert f"^PW{dots[0]}" in zpl and f"^LL{dots[1]}" in zpl
    assert "^BQN,2," in zpl and "^FDQA,SS-ABCD1234^FS" in zpl
    assert "$300.00" in zpl
    assert "BCK" in zpl
    assert "145.00" not in zpl and "145" not in zpl.replace("12345678", "")
    assert "1921-D Morgan Dollar" in zpl  # control characters stripped
    assert "^XA" in zpl and zpl.rstrip().endswith("^XZ")
    if size == "FLIP":
        assert "^BCN" in zpl  # Code128 barcode under the QR


def test_zpl_copies_and_no_cost_without_cipher():
    zpl = labels.render_zpl("TRAY", [LABEL_ITEM, LABEL_ITEM], cipher=None, copies=3)
    assert zpl.count("^XA") == 2 and zpl.count("^PQ3") == 2
    assert "BCK" not in zpl
    with pytest.raises(labels.LabelError):
        labels.dims_dots("HUGE")
    assert labels.format_money(None) == "" and labels.format_money("1234.5") == "$1,234.50"


def test_pdf_label_pages():
    pdf = labels.render_pdf("FLIP", [LABEL_ITEM], cipher="BLACKHORSE", copies=2)
    assert pdf.startswith(b"%PDF") and pdf.count(b"/Type /Page\n") + pdf.count(b"/Type /Page ") >= 2
    assert labels.render_pdf("SLAB", [{**LABEL_ITEM, "cert_number": ""}], cipher=None).startswith(b"%PDF")
    assert labels.render_pdf("TRAY", [LABEL_ITEM], cipher="BLACKHORSE").startswith(b"%PDF")


@pytest.mark.django_db
def test_label_render_api_zpl_pdf_and_validation(api_client, dealer):
    user, ws, token = dealer
    item = _item(ws, purchase_price=Decimal("145.00"), grade="MS64", grading_service="PCGS", cert_number="999")
    r = _json(api_client, "put", "/api/v1/pos/settings/", token, ws.id, {"cost_cipher": "blackhorse"})
    assert r.status_code == 200 and r.json()["cost_cipher"] == "BLACKHORSE"
    body = {"items": [{"item_id": str(item.id), "asking_price": "300", "copies": 2}], "size": "FLIP", "format": "ZPL"}
    z = _json(api_client, "post", "/api/v1/pos/labels/render/", token, ws.id, body)
    assert z.status_code == 200 and z["Content-Type"].startswith("text/plain")
    text = z.content.decode()
    assert "BCK" in text and "145.00" not in text and "$300.00" in text
    assert text.count("^XA") == 2  # two copies expanded
    assert svc.item_sku(item) in text
    p = _json(api_client, "post", "/api/v1/pos/labels/render/", token, ws.id, {**body, "format": "PDF", "size": "SLAB"})
    assert p.status_code == 200 and p.content.startswith(b"%PDF")
    nocost = _json(api_client, "post", "/api/v1/pos/labels/render/", token, ws.id, {**body, "include_cost": False})
    assert "BCK" not in nocost.content.decode()
    assert _json(api_client, "post", "/api/v1/pos/labels/render/", token, ws.id, {**body, "size": "XL"}).status_code == 400
    assert _json(api_client, "post", "/api/v1/pos/labels/render/", token, ws.id, {**body, "format": "GIF"}).status_code == 400
    assert _json(api_client, "post", "/api/v1/pos/labels/render/", token, ws.id, {"items": []}).status_code == 400
    ghost = {"items": [{"item_id": str(uuid.uuid4())}]}
    assert _json(api_client, "post", "/api/v1/pos/labels/render/", token, ws.id, ghost).status_code == 404


@pytest.mark.django_db
def test_settings_validation_and_owner_only(api_client, dealer, editor_user):
    user, ws, token = dealer
    base = "/api/v1/pos/settings/"
    got = _json(api_client, "get", base, token, ws.id).json()
    assert got["cost_cipher"] == "BLACKHORSE" and Decimal(got["local_tax_rate"]) == 0
    for bad in (
        {"cost_cipher": "SHORT"},
        {"default_state_code": "ZZ"},
        {"local_tax_rate": "31"},
        {"card_surcharge_pct": "11"},
        {"tax_rule_overrides": {"ZZ": {"is_fully_exempt": True}}},
        {"tax_rule_overrides": {"CA": {"bogus": True}}},
        {"tax_rule_overrides": {"CA": {"min_threshold_usd": "-5"}}},
        {"tax_rule_overrides": {"CA": "x"}},
    ):
        assert _json(api_client, "put", base, token, ws.id, bad).status_code == 400, bad
    ok = _json(
        api_client,
        "put",
        base,
        token,
        ws.id,
        {
            "default_state_code": "ca",
            "local_tax_rate": "8.25",
            "card_surcharge_pct": "3",
            "receipt_footer": "Thanks!",
            "shop_name": "Stack Shop",
            "tax_rule_overrides": {"CA": {"min_threshold_usd": "5000", "applies_to_numismatics": False}, "NV": {}},
        },
    )
    assert ok.status_code == 200, ok.content
    assert ok.json()["default_state_code"] == "CA" and ok.json()["tax_rule_overrides"] == {
        "CA": {"min_threshold_usd": "5000", "applies_to_numismatics": False}
    }
    _, _, editor_token = editor_user
    ed = _json(api_client, "put", base, editor_token, ws.id, {"shop_name": "X"})
    assert ed.status_code == 403
    assert _json(api_client, "get", base, editor_token, ws.id).status_code == 200  # editors may read


# ---------------------------------------------------------------------------
# 2.1 State bullion tax engine
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_seed_covers_all_fifty_states_and_is_idempotent():
    codes = set(StateBullionTaxRule.objects.values_list("state_code", flat=True))
    assert len(STATE_RULE_ROWS) == 51 and len(codes) == 51 and "DC" in codes
    assert len(codes - {"DC"}) == 50
    ca = StateBullionTaxRule.objects.get(state_code="CA")
    assert ca.min_threshold_usd == Decimal("2000") and ca.applies_to_bullion
    assert StateBullionTaxRule.objects.get(state_code="NY").min_threshold_usd == Decimal("1000")
    assert StateBullionTaxRule.objects.get(state_code="FL").min_threshold_usd == Decimal("500")
    assert StateBullionTaxRule.objects.get(state_code="OR").is_fully_exempt
    ca.min_threshold_usd = Decimal("1500")
    ca.save()
    assert seed_state_rules() == 0
    assert StateBullionTaxRule.objects.get(state_code="CA").min_threshold_usd == Decimal("1500")


def _rule(code):
    return tax.effective_rule(StateBullionTaxRule.objects.get(state_code=code))


@pytest.mark.django_db
def test_california_threshold_exempts_qualifying_bullion():
    res = tax.compute_tax([{"tax_class": "BULLION", "amount": "2400"}], rule=_rule("CA"), local_rate_pct="8.25")
    assert res.tax_cents == 0 and res.exempt_reason == "BULLION_THRESHOLD"
    # exactly at the threshold counts as meeting it; one cent below is taxed
    at = tax.compute_tax([{"tax_class": "BULLION", "amount": "2000.00"}], rule=_rule("CA"), local_rate_pct="8.25")
    below = tax.compute_tax([{"tax_class": "BULLION", "amount": "1999.99"}], rule=_rule("CA"), local_rate_pct="8.25")
    assert at.tax_cents == 0 and below.tax_cents == 16500


@pytest.mark.django_db
def test_sub_threshold_numismatic_applies_rate_and_other_thresholds():
    res = tax.compute_tax([{"tax_class": "NUMISMATIC", "amount": "450"}], rule=_rule("CA"), local_rate_pct="8.25")
    assert res.tax_cents == 3713 and res.taxable_cents == 45000  # 37.125 rounds half up
    assert tax.compute_tax([{"tax_class": "BULLION", "amount": "1000"}], rule=_rule("NY"), local_rate_pct=8).tax_cents == 0
    assert tax.compute_tax([{"tax_class": "BULLION", "amount": "999"}], rule=_rule("NY"), local_rate_pct=8).tax_cents == 7992
    assert tax.compute_tax([{"tax_class": "BULLION", "amount": "500"}], rule=_rule("FL"), local_rate_pct=7).tax_cents == 0
    assert tax.compute_tax([{"tax_class": "BULLION", "amount": "499"}], rule=_rule("FL"), local_rate_pct=7).tax_cents == 3493
    # threshold applies to the bullion subtotal only; numismatics in the same sale are still taxed
    mixed = tax.compute_tax(
        [{"tax_class": "BULLION", "amount": "2500"}, {"tax_class": "NUMISMATIC", "amount": "100"}],
        rule=_rule("CA"),
        local_rate_pct=10,
    )
    assert mixed.tax_cents == 1000 and mixed.taxable_cents == 10000


@pytest.mark.django_db
def test_fully_exempt_exempt_taxed_resale_and_trade_in():
    oregon = tax.compute_tax([{"tax_class": "NUMISMATIC", "amount": "500"}], rule=_rule("OR"), local_rate_pct=5)
    assert oregon.tax_cents == 0 and oregon.exempt_reason == "NO_STATE_SALES_TAX"
    tx = tax.compute_tax(
        [{"tax_class": "BULLION", "amount": "100"}, {"tax_class": "CURRENCY", "amount": "50"}, {"tax_class": "OTHER", "amount": "10"}],
        rule=_rule("TX"),
        local_rate_pct=8,
    )
    assert tx.taxable_cents == 1000 and tx.exempt_reason == "BULLION_EXEMPT"
    il = tax.compute_tax([{"tax_class": "BULLION", "amount": "100"}], rule=_rule("IL"), local_rate_pct=10)
    assert il.tax_cents == 1000
    resale = tax.compute_tax(
        [{"tax_class": "NUMISMATIC", "amount": "450"}], rule=_rule("CA"), local_rate_pct=8.25, resale_exempt=True
    )
    assert resale.tax_cents == 0 and resale.exempt_reason == "RESALE_CERTIFICATE"
    credited = tax.compute_tax(
        [{"tax_class": "NUMISMATIC", "amount": "400"}, {"tax_class": "BULLION", "amount": "600"}],
        rule=_rule("TX"),
        local_rate_pct=10,
        trade_in_credit="100",
    )
    # taxable 400 of 1000 -> 40 of the 100 credit applies to it -> taxable 360
    assert credited.taxable_cents == 36000 and credited.tax_cents == 3600
    unknown = tax.compute_tax([{"tax_class": "weird", "amount": "10"}], rule=None, local_rate_pct=10)
    assert unknown.tax_cents == 100
    assert tax.cents_to_decimal(150) == Decimal("1.50")


@pytest.mark.django_db
def test_classify_item_tax_class(user_a):
    _, ws, _ = user_a
    assert tax.classify_item(_item(ws, category="PAPER")) == "CURRENCY"
    assert tax.classify_item(_item(ws, category="BAR", metal_type="SILVER")) == "BULLION"
    assert tax.classify_item(_item(ws, category="ROUND", metal_type="SILVER")) == "BULLION"
    assert (
        tax.classify_item(_item(ws, category="COIN", metal_type="SILVER", collectibility_tier="BULLION")) == "BULLION"
    )
    assert tax.classify_item(_item(ws, category="CARD")) == "OTHER"
    assert tax.classify_item(_item(ws, category="SLAB")) == "NUMISMATIC"


@pytest.mark.django_db
def test_tax_endpoints_rules_override_calculator_and_admin_edit(api_client, dealer, global_admin):
    user, ws, token = dealer
    rules = _json(api_client, "get", "/api/v1/pos/tax-rules/", token, ws.id).json()
    assert len(rules) == 51 and {r["state_code"] for r in rules} >= {"CA", "NY", "FL"}
    _json(api_client, "put", "/api/v1/pos/settings/", token, ws.id, {"default_state_code": "CA", "local_tax_rate": "8.25"})
    calc = lambda amount, **kw: _json(  # noqa: E731
        api_client,
        "post",
        "/api/v1/pos/tax/calculate/",
        token,
        ws.id,
        {"lines": [{"tax_class": "BULLION", "amount": amount}], **kw},
    )
    assert calc("2400").json()["tax_amount"] == "0.00"
    assert calc("450", card_amount="450").json()["surcharge_amount"] == "0.00"
    assert calc("450").json()["tax_amount"] == "37.13"
    # vault-level override raises CA's threshold so the $2,400 purchase becomes taxable
    _json(api_client, "put", "/api/v1/pos/settings/", token, ws.id, {"tax_rule_overrides": {"CA": {"min_threshold_usd": "3000"}}})
    assert calc("2400").json()["tax_amount"] == "198.00"
    assert [r for r in _json(api_client, "get", "/api/v1/pos/tax-rules/", token, ws.id).json() if r["state_code"] == "CA"][0]["overridden"]
    too_many = {"lines": [{"tax_class": "BULLION", "amount": "1"}] * 201}
    assert _json(api_client, "post", "/api/v1/pos/tax/calculate/", token, ws.id, too_many).status_code == 400
    # Global Admin edits the seeded default; a normal dealer cannot
    _, _, admin_token = global_admin
    admin_ws = global_admin[1]
    denied = _json(api_client, "put", "/api/v1/pos/tax-rules/CA/", token, ws.id, {"min_threshold_usd": "1"})
    assert denied.status_code == 403
    ok = _json(api_client, "put", "/api/v1/pos/tax-rules/ca/", admin_token, admin_ws.id, {"min_threshold_usd": "1500", "notes": "x"})
    assert ok.status_code == 200 and ok.json()["min_threshold_usd"] == "1500.00"
    assert _json(api_client, "put", "/api/v1/pos/tax-rules/CA/", admin_token, admin_ws.id, {"min_threshold_usd": "-1"}).status_code == 400
    assert _json(api_client, "put", "/api/v1/pos/tax-rules/ZZ/", admin_token, admin_ws.id, {"notes": "x"}).status_code == 404


@pytest.mark.django_db
def test_calculate_sale_resale_certificate_and_surcharge(user_a):
    user, ws, _ = user_a
    cust = CustomerProfile.objects.create(workspace=ws, name="Dealer Dan", customer_type="WHOLESALE")
    ResaleCertificate.objects.create(workspace=ws, customer=cust, state_code="CA", cert_number="R1")
    cfg = svc.get_pos_settings(ws)
    cfg.default_state_code, cfg.local_tax_rate, cfg.card_surcharge_pct = "CA", Decimal("8.25"), Decimal("3")
    cfg.save()
    lines = [{"tax_class": "NUMISMATIC", "amount": "450"}]
    taxed = svc.calculate_sale(ws, lines=lines, state_code=None, card_amount="350")
    assert taxed["tax_amount"] == "37.13" and taxed["surcharge_amount"] == "10.50"
    assert taxed["total"] == "497.63"
    exempt = svc.calculate_sale(ws, lines=lines, state_code="CA", customer_id=cust.id, resale_exempt=True)
    assert exempt["tax_amount"] == "0.00" and exempt["resale_exempt_applied"]
    expired = ResaleCertificate.objects.get(customer=cust)
    expired.expires_at = timezone.localdate() - timedelta(days=1)
    expired.save()
    assert not svc.calculate_sale(ws, lines=lines, state_code="CA", customer_id=cust.id, resale_exempt=True)["resale_exempt_applied"]
    assert not svc.valid_resale_certificate(ws, None, "CA")
    with pytest.raises(svc.PosValidationError):
        svc.money("abc")


# ---------------------------------------------------------------------------
# DEALER_PRO tier gate (reuses require_tier / require_dealer_pro)
# ---------------------------------------------------------------------------

GATED = (
    ("get", "/api/v1/pos/settings/", None),
    ("get", "/api/v1/pos/tax-rules/", None),
    ("get", "/api/v1/pos/catalog/", None),
    ("get", "/api/v1/pos/items/lookup/?code=x", None),
    ("post", "/api/v1/pos/labels/render/", {"items": []}),
    ("get", "/api/v1/pos/staff/", None),
    ("post", "/api/v1/pos/staff/verify-pin/", {"pin": "1234"}),
    ("post", "/api/v1/pos/transactions/sync/", {"transactions": []}),
    ("get", "/api/v1/pos/transactions/", None),
    ("get", "/api/v1/pos/tv-boards/", None),
    ("post", "/api/v1/pos/audit/", {"action": "pos.x"}),
)


@pytest.mark.django_db
@pytest.mark.parametrize("tier", [PlanTier.FREE, PlanTier.PLUS, PlanTier.UNLIMITED])
def test_pos_endpoints_require_dealer_pro(api_client, user_a, tier):
    user, ws, token = user_a
    _tier(user, tier)
    for method, url, body in GATED:
        r = _json(api_client, method, url, token, ws.id, body)
        assert r.status_code == 402, (url, r.status_code)
        assert r.json()["required_tier"] == "DEALER_PRO" and r.json()["code"] == "PLAN_LIMIT_REACHED"


@pytest.mark.django_db
def test_dealer_pro_dedicated_and_enforcement_off_pass_gate_and_viewer_blocked(
    api_client, user_a, viewer_user, settings
):
    user, ws, token = user_a
    _tier(user, PlanTier.DEALER_PRO)
    assert _json(api_client, "get", "/api/v1/pos/settings/", token, ws.id).status_code == 200
    _tier(user, PlanTier.UNLIMITED)
    settings.BILLING_ENFORCE_TIERS = False
    assert _json(api_client, "get", "/api/v1/pos/settings/", token, ws.id).status_code == 200
    settings.BILLING_ENFORCE_TIERS = True
    _tier(user, PlanTier.DEALER_PRO)
    _, _, vtoken = viewer_user
    assert _json(api_client, "get", "/api/v1/pos/settings/", vtoken, ws.id).status_code == 403
    assert _json(api_client, "get", "/api/v1/pos/settings/").status_code == 401


@pytest.mark.django_db
def test_public_tv_board_requires_owner_to_hold_dealer_pro(api_client, dealer):
    user, ws, token = dealer
    created = _json(api_client, "post", "/api/v1/pos/tv-boards/", token, ws.id, {"title": "Shop"}).json()
    url = f"/api/v1/pos/tv-board/{created['public_token']}/"
    assert api_client.get(url).status_code == 200
    _tier(user, PlanTier.UNLIMITED)
    assert api_client.get(url).status_code == 404


# ---------------------------------------------------------------------------
# 2.2 Staff PIN profiles and audit log
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_staff_pin_profile_hashing_and_validation(api_client, dealer):
    user, ws, token = dealer
    sid, stoken = _staff_token(api_client, token, ws)
    profile = StaffPinProfile.objects.get(id=sid)
    assert profile.pin_hash != "1234" and profile.pin_hash.startswith("pbkdf2_")
    base = "/api/v1/pos/staff/"
    for bad in ({"pin": "12"}, {"pin": "1234567"}, {"pin": "12a4"}, {"pin": "1234"}, {"pin": "4321", "role": "BOSS"}, {"pin": "4321", "display_name": " "}):
        body = {"display_name": "Sam", "pin": "4321", "role": "STAFF", **bad}
        assert _json(api_client, "post", base, token, ws.id, body).status_code == 400, bad
    listed = _json(api_client, "get", base, token, ws.id).json()
    assert [s["display_name"] for s in listed] == ["Pat"] and "pin_hash" not in listed[0]
    other = _json(api_client, "post", base, token, ws.id, {"display_name": "Sam", "pin": "5678", "role": "MANAGER"}).json()
    patch = lambda body: _json(api_client, "patch", f"{base}{other['id']}/", token, ws.id, body)  # noqa: E731
    assert patch({"pin": "1234"}).status_code == 400  # collides with Pat
    assert patch({"display_name": ""}).status_code == 400
    assert patch({"role": "X"}).status_code == 400
    assert patch({"pin": "999999", "display_name": "Samantha", "role": "STAFF"}).status_code == 200
    assert patch({"is_active": False}).status_code == 200
    assert len(_json(api_client, "get", base, token, ws.id).json()) == 1
    assert _json(api_client, "patch", f"{base}{uuid.uuid4()}/", token, ws.id, {"role": "STAFF"}).status_code == 404


@pytest.mark.django_db
def test_verify_pin_variants_lockout_and_token(api_client, dealer, user_b):
    user, ws, token = dealer
    sid, _ = _staff_token(api_client, token, ws)
    verify = lambda body: _json(api_client, "post", "/api/v1/pos/staff/verify-pin/", token, ws.id, body)  # noqa: E731
    ok = verify({"pin": "1234"})  # PIN-only sign-in
    assert ok.status_code == 200 and ok.json()["display_name"] == "Pat"
    assert verify({"pin": "0000"}).status_code == 401
    assert verify({"pin": "abcd"}).status_code == 401
    assert verify({"pin": "1234", "staff_id": str(uuid.uuid4())}).status_code == 401
    for _ in range(5):
        assert verify({"pin": "0000", "staff_id": sid}).status_code == 401
    assert verify({"pin": "1234", "staff_id": sid}).status_code == 423  # locked
    assert verify({"pin": "1234"}).status_code == 401  # PIN-only skips locked profiles
    StaffPinProfile.objects.filter(id=sid).update(locked_until=timezone.now() - timedelta(seconds=1))
    assert verify({"pin": "1234", "staff_id": sid}).status_code == 200
    assert StaffPinProfile.objects.get(id=sid).failed_attempts == 0
    # tokens only resolve inside the workspace that issued them
    profile = StaffPinProfile.objects.get(id=sid)
    tok = staff_svc.issue_staff_token(profile)
    assert staff_svc.resolve_staff_token(ws, tok) == profile
    assert staff_svc.resolve_staff_token(user_b[1], tok) is None
    assert staff_svc.resolve_staff_token(ws, "garbage") is None
    assert staff_svc.resolve_staff_token(ws, None) is None
    profile.is_active = False
    profile.save()
    assert staff_svc.resolve_staff_token(ws, tok) is None


@pytest.mark.django_db
def test_staff_audit_log_is_immutable(user_a):
    _, ws, _ = user_a
    staff = staff_svc.create_staff(ws, display_name="Pat", pin="1234", role="STAFF")
    row = staff_svc.log_staff_action(ws, staff, action="pos.sale", target_id="x", before=1, after=2, extra={"k": "v"})
    assert row.staff_name == "Pat" and row.diff_json == {"before": 1, "after": 2, "k": "v"}
    row.action = "tampered"
    with pytest.raises(ImmutableAuditError):
        row.save()
    with pytest.raises(ImmutableAuditError):
        row.delete()
    with pytest.raises(ImmutableAuditError):
        StaffAuditLog.objects.all().delete()
    with pytest.raises(ImmutableAuditError):
        StaffAuditLog.objects.all().update(action="x")
    with pytest.raises(ImmutableAuditError):
        StaffAuditLog.objects.bulk_update([row], ["action"])
    assert StaffAuditLog.objects.get(id=row.id).action == "pos.sale"
    anon = staff_svc.log_staff_action(ws, None, action="pos.sale")
    assert anon.staff_name == "" and str(anon) == "pos.sale by unknown"


@pytest.mark.django_db
def test_staff_price_override_logged_with_pin_identity_via_audit_api(api_client, dealer):
    user, ws, token = dealer
    sid, stoken = _staff_token(api_client, token, ws)
    item = _item(ws)
    body = {"action": "pos.price_override", "target_id": str(item.id), "before": "300.00", "after": "275.00"}
    r = _json(api_client, "post", "/api/v1/pos/audit/", token, ws.id, body, staff_token=stoken)
    assert r.status_code == 201, r.content
    assert r.json()["staff_id"] == sid and r.json()["staff_name"] == "Pat"
    assert r.json()["diff_json"] == {"before": "300.00", "after": "275.00"}
    assert _json(api_client, "post", "/api/v1/pos/audit/", token, ws.id, body).status_code == 401  # no staff token
    assert _json(api_client, "post", "/api/v1/pos/audit/", token, ws.id, {**body, "action": "Bad Action"}, staff_token=stoken).status_code == 400
    rows = _json(api_client, "get", "/api/v1/pos/audit/?action=pos.price_override", token, ws.id).json()
    assert len(rows) == 1 and rows[0]["target_id"] == str(item.id)
    by_staff = _json(api_client, "get", f"/api/v1/pos/audit/?staff_id={sid}&limit=1", token, ws.id).json()
    assert by_staff and all(row["staff_id"] == sid for row in by_staff)


@pytest.mark.django_db
def test_buy_desk_and_inventory_edit_are_logged_with_staff_token(api_client, dealer):
    user, ws, token = dealer
    sid, stoken = _staff_token(api_client, token, ws)
    ticket = _json(
        api_client,
        "post",
        "/api/v1/dealer/buy-tickets/",
        token,
        ws.id,
        {
            "lines": [{"kind": "BULLION", "title": "1oz Eagle", "metal_type": "SILVER", "fine_troy_oz": "1", "quantity": 1}],
            "customer": {"name": "Seller"},
            "payment_method": "CASH",
        },
        staff_token=stoken,
    )
    assert ticket.status_code == 201, ticket.content
    assert StaffAuditLog.objects.filter(action="buy_desk.ticket_created", staff_id=sid).count() == 1
    item = _item(ws, market_value_unit=Decimal("50.00"))
    patched = _json(api_client, "patch", f"/api/v1/catalog/items/{item.id}", token, ws.id, {"market_value_unit": "60.00", "title": item.title}, staff_token=stoken)
    assert patched.status_code == 200, patched.content
    edit = StaffAuditLog.objects.get(action="inventory.edit", staff_id=sid)
    assert edit.diff_json["before"] == {"market_value_unit": "50.00"}
    assert edit.diff_json["after"] == {"market_value_unit": "60.00"}
    # no-op edit adds nothing; edits without a token are not staff-logged
    _json(api_client, "patch", f"/api/v1/catalog/items/{item.id}", token, ws.id, {"title": item.title}, staff_token=stoken)
    _json(api_client, "patch", f"/api/v1/catalog/items/{item.id}", token, ws.id, {"market_value_unit": "70.00"})
    assert StaffAuditLog.objects.filter(action="inventory.edit").count() == 1


# ---------------------------------------------------------------------------
# 3.1 Offline sync
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_sync_creates_transaction_marks_item_sold_and_logs_staff(api_client, dealer):
    user, ws, token = dealer
    sid, stoken = _staff_token(api_client, token, ws)
    item = _item(ws, category="ROUND", metal_type="SILVER", purchase_price=Decimal("20.00"), market_value_unit=Decimal("30"))
    tx = _sale(item, unit="35.00", staff_token=stoken, occurred_at="2026-12-01T15:00:00Z")
    r = _sync(api_client, token, ws, [tx])
    assert r.status_code == 200, r.content
    res = r.json()["results"][0]
    assert res["status"] == "CREATED" and res["flags"] == [] and res["conflicts"] == []
    item.refresh_from_db()
    assert item.status == CollectionItem.Status.SOLD and item.quantity == 0
    stored = PosTransaction.objects.get(client_tx_id=tx["client_tx_id"])
    assert str(stored.staff_id) == sid and stored.status == "COMPLETED" and stored.offline
    assert stored.lines.get().item_id == item.id and stored.total == Decimal("35.00")
    log = StaffAuditLog.objects.get(action="pos.sale")
    assert str(log.staff_id) == sid and log.target_id == str(stored.id)


@pytest.mark.django_db
def test_sync_is_idempotent_on_client_tx_id(api_client, dealer):
    user, ws, token = dealer
    item = _item(ws, quantity=3)
    tx = _sale(item, unit="10.00")
    tx["lines"][0]["quantity"] = 2
    tx["tenders"][0]["amount"] = "20.00"
    tx["total"] = "20.00"
    first = _sync(api_client, token, ws, [tx]).json()["results"][0]
    again = _sync(api_client, token, ws, [tx, tx]).json()["results"]
    assert first["status"] in {"CREATED", "CONFLICT"}
    assert [x["status"] for x in again] == ["DUPLICATE", "DUPLICATE"]
    assert {x["transaction_id"] for x in again} == {first["transaction_id"]}
    assert PosTransaction.objects.count() == 1
    item.refresh_from_db()
    assert item.quantity == 1 and item.status == CollectionItem.Status.IN_COLLECTION  # decremented exactly once


@pytest.mark.django_db
def test_sync_integrity_race_returns_duplicate(user_a, monkeypatch):
    """Another request commits the same client_tx_id between the pre-check and the insert."""
    from types import SimpleNamespace

    user, ws, _ = user_a
    cid = uuid.uuid4()
    winner = PosTransaction.objects.create(workspace=ws, client_tx_id=cid)
    real_filter = PosTransaction.objects.filter
    calls = {"n": 0}

    def flaky_filter(*args, **kwargs):
        calls["n"] += 1
        return PosTransaction.objects.none() if calls["n"] == 1 else real_filter(*args, **kwargs)

    monkeypatch.setattr(PosTransaction.objects, "filter", flaky_filter)
    req = SimpleNamespace(workspace=ws, user=user)
    payload = {"client_tx_id": str(cid), "lines": [{"description": "x", "unit_price": "1"}],
               "tenders": [{"method": "CASH", "amount": "1"}], "total": "1.00"}
    res = svc.process_sync_transaction(req, payload)
    assert res["status"] == "DUPLICATE" and res["transaction_id"] == str(winner.id)


@pytest.mark.django_db
def test_sync_flags_offline_double_sell_conflict(api_client, dealer):
    user, ws, token = dealer
    slab = _item(ws, category="SLAB", title="1-of-1 slab")
    first = _sync(api_client, token, ws, [_sale(slab, unit="500.00", state_code="TX")]).json()["results"][0]
    assert first["status"] == "CREATED"
    # Second device sold the same slab offline.
    second = _sync(api_client, token, ws, [_sale(slab, unit="500.00", state_code="TX")]).json()["results"][0]
    assert second["status"] == "CONFLICT"
    assert second["conflicts"] == [{"item_id": str(slab.id), "code": "CONFLICT_ALREADY_SOLD"}]
    assert second["transaction_status"] == "NEEDS_REVIEW"
    stored = PosTransaction.objects.get(id=second["transaction_id"])
    assert stored.lines.get().conflict == "CONFLICT_ALREADY_SOLD"
    slab.refresh_from_db()
    assert slab.status == CollectionItem.Status.SOLD and slab.sold_price == Decimal("500.00")
    # Manager / owner resolves it.
    r = _json(api_client, "post", f"/api/v1/pos/transactions/{stored.id}/resolve/", token, ws.id, {"note": "refunded"})
    assert r.status_code == 200 and r.json()["status"] == "RESOLVED"
    again = _json(api_client, "post", f"/api/v1/pos/transactions/{stored.id}/resolve/", token, ws.id, {})
    assert again.status_code == 409
    assert StaffAuditLog.objects.filter(action="pos.transaction_resolved").count() == 1
    listed = _json(api_client, "get", "/api/v1/pos/transactions/?status=RESOLVED", token, ws.id).json()
    assert [t["id"] for t in listed] == [str(stored.id)] and listed[0]["lines"][0]["conflict"]


@pytest.mark.django_db
def test_resolve_requires_owner_or_manager(api_client, dealer, editor_user):
    user, ws, token = dealer
    slab = _item(ws, category="SLAB")
    _sync(api_client, token, ws, [_sale(slab)])
    tx = _sync(api_client, token, ws, [_sale(slab)]).json()["results"][0]["transaction_id"]
    _, _, etoken = editor_user
    assert _json(api_client, "post", f"/api/v1/pos/transactions/{tx}/resolve/", etoken, ws.id, {}).status_code == 403
    sid, stoken = _staff_token(api_client, token, ws, name="Mgr", pin="2468", role="MANAGER")
    ok = _json(api_client, "post", f"/api/v1/pos/transactions/{tx}/resolve/", etoken, ws.id, {}, staff_token=stoken)
    assert ok.status_code == 200
    assert _json(api_client, "post", f"/api/v1/pos/transactions/{uuid.uuid4()}/resolve/", token, ws.id, {}).status_code == 404


@pytest.mark.django_db
def test_sync_respects_police_hold_and_owner_override(api_client, dealer):
    user, ws, token = dealer
    held = _item(ws, hold_until=timezone.now() + timedelta(days=5), title="Held coin")
    res = _sync(api_client, token, ws, [_sale(held)]).json()["results"][0]
    assert res["status"] == "HELD" and res["code"] == "HOLD_PERIOD_ACTIVE"
    assert res["conflicts"][0]["item_id"] == str(held.id)
    assert PosTransaction.objects.count() == 0
    held.refresh_from_db()
    assert held.status == CollectionItem.Status.IN_COLLECTION
    ok = _sync(api_client, token, ws, [_sale(held)], override_reason="Cleared by sheriff").json()["results"][0]
    assert ok["status"] == "CREATED"
    held.refresh_from_db()
    assert held.status == CollectionItem.Status.SOLD


@pytest.mark.django_db
def test_sync_flags_tax_total_tender_staff_and_resale_mismatches(api_client, dealer):
    user, ws, token = dealer
    _json(api_client, "put", "/api/v1/pos/settings/", token, ws.id, {"default_state_code": "CA", "local_tax_rate": "8.25", "card_surcharge_pct": "3"})
    item = _item(ws, title="Morgan", purchase_price=Decimal("300"))
    tx = {
        "client_tx_id": str(uuid.uuid4()),
        "lines": [{"item_id": str(item.id), "description": "Morgan", "unit_price": "450.00", "list_price": "475.00", "tax_class": "NUMISMATIC"}],
        "tenders": [{"method": "CASH", "amount": "100.00"}, {"method": "CARD", "amount": "350.00", "reference": "x1"}],
        "state_code": "CA",
        "tax_amount": "0.00",
        "surcharge_amount": "5.00",
        "total": "999.00",
        "resale_exempt": True,
        "customer_id": str(uuid.uuid4()),
        "occurred_at": "garbage",
        "staff_token": "forged-token",
    }
    res = _sync(api_client, token, ws, [tx]).json()["results"][0]
    assert res["status"] == "CREATED" and res["transaction_status"] == "NEEDS_REVIEW"
    assert set(res["flags"]) == {"STAFF_UNVERIFIED", "RESALE_UNVERIFIED", "TAX_MISMATCH", "SURCHARGE_MISMATCH", "TOTAL_MISMATCH", "TENDER_MISMATCH"}
    stored = PosTransaction.objects.get(id=res["transaction_id"])
    assert stored.tax_breakdown["server"]["tax_amount"] == "37.13"
    assert StaffAuditLog.objects.filter(action="pos.price_override").count() == 1  # 475 -> 450
    receipt = _json(api_client, "get", f"/api/v1/pos/transactions/{stored.id}/receipt/", token, ws.id)
    assert receipt.status_code == 200 and receipt.content.startswith(b"%PDF")


@pytest.mark.django_db
def test_sync_matching_split_tender_with_surcharge_is_clean(api_client, dealer):
    user, ws, token = dealer
    _json(api_client, "put", "/api/v1/pos/settings/", token, ws.id, {"default_state_code": "TX", "card_surcharge_pct": "3", "receipt_footer": "Thanks"})
    sid, stoken = _staff_token(api_client, token, ws)
    tx = {
        "client_tx_id": str(uuid.uuid4()),
        "staff_token": stoken,
        "lines": [{"description": "Mixed lot", "unit_price": "550.00", "tax_class": "BULLION"}],
        "tenders": [{"method": "CASH", "amount": "200"}, {"method": "CARD", "amount": "350"}],
        "tax_amount": "0.00",
        "surcharge_amount": "10.50",
        "total": "560.50",
    }
    res = _sync(api_client, token, ws, [tx]).json()["results"][0]
    assert res["flags"] == [] and res["status"] == "CREATED"
    stored = PosTransaction.objects.get(id=res["transaction_id"])
    assert stored.surcharge_amount == Decimal("10.50") and stored.total == Decimal("560.50")
    assert [t["method"] for t in stored.tenders_json] == ["CASH", "CARD"]
    # server computes totals when the client omits them
    bare = {"client_tx_id": str(uuid.uuid4()), "staff_token": stoken, "lines": [{"description": "Cup", "unit_price": "5"}], "tenders": [{"method": "ZELLE", "amount": "5"}]}
    assert _sync(api_client, token, ws, [bare]).json()["results"][0]["flags"] == []
    rec = _json(api_client, "get", f"/api/v1/pos/transactions/{stored.id}/receipt/", token, ws.id)
    assert rec.status_code == 200


@pytest.mark.django_db
def test_sync_trade_in_credit_and_resale_exemption(api_client, dealer):
    user, ws, token = dealer
    ws_cust = CustomerProfile.objects.create(workspace=ws, name="Reseller", customer_type="WHOLESALE")
    ResaleCertificate.objects.create(workspace=ws, customer=ws_cust, state_code="CA", cert_number="R9")
    _json(api_client, "put", "/api/v1/pos/settings/", token, ws.id, {"default_state_code": "CA", "local_tax_rate": "8.25"})
    sid, stoken = _staff_token(api_client, token, ws)
    base = {
        "staff_token": stoken,
        "lines": [{"description": "Morgan", "unit_price": "450.00", "tax_class": "NUMISMATIC"}],
        "state_code": "CA",
    }
    exempt = {**base, "client_tx_id": str(uuid.uuid4()), "customer_id": str(ws_cust.id), "resale_exempt": True,
              "tax_amount": "0.00", "total": "450.00", "tenders": [{"method": "CHECK", "amount": "450.00"}]}
    assert _sync(api_client, token, ws, [exempt]).json()["results"][0]["flags"] == []
    traded = {**base, "client_tx_id": str(uuid.uuid4()), "trade_in_credit": "100.00",
              "tax_amount": "28.88", "total": "378.88", "tenders": [{"method": "CASH", "amount": "378.88"}]}
    res = _sync(api_client, token, ws, [traded]).json()["results"][0]
    assert res["flags"] == [], res
    too_much = {**base, "client_tx_id": str(uuid.uuid4()), "trade_in_credit": "900.00", "tenders": []}
    assert _sync(api_client, token, ws, [too_much]).json()["results"][0]["status"] == "REJECTED"


@pytest.mark.django_db
def test_sync_rejects_malformed_transactions_without_failing_batch(api_client, dealer):
    user, ws, token = dealer
    good = _sale()
    bad_id = {"client_tx_id": "not-a-uuid", "lines": []}
    cases = [
        {"client_tx_id": str(uuid.uuid4()), "lines": []},
        {**_sale(), "client_tx_id": str(uuid.uuid4()), "tenders": [{"method": "BITCOIN", "amount": "1"}]},
        {**_sale(), "client_tx_id": str(uuid.uuid4()), "tenders": [{"method": "CASH", "amount": "-1"}]},
        {**_sale(), "client_tx_id": str(uuid.uuid4()), "tenders": [{"method": "CASH", "amount": "abc"}]},
        {**_sale(), "client_tx_id": str(uuid.uuid4()), "lines": [{"description": "x", "quantity": 0, "unit_price": "1"}]},
        {**_sale(), "client_tx_id": str(uuid.uuid4()), "lines": [{"description": "x", "unit_price": "-1"}]},
        {**_sale(), "client_tx_id": str(uuid.uuid4()), "lines": [{"description": "x", "unit_price": "1", "item_id": "nope"}]},
        {**_sale(), "client_tx_id": str(uuid.uuid4()), "lines": [{"description": "x", "unit_price": "1"}] * 201},
        {**_sale(), "client_tx_id": str(uuid.uuid4()), "trade_in_credit": "-5"},
    ]
    res = _sync(api_client, token, ws, [good, bad_id, *cases]).json()["results"]
    assert res[0]["status"] == "CREATED" and all(r["status"] == "REJECTED" for r in res[1:])
    assert all(r["detail"] for r in res[1:])
    assert PosTransaction.objects.count() == 1
    assert _sync(api_client, token, ws, []).status_code == 400
    assert _sync(api_client, token, ws, [good] * 101).status_code == 400


@pytest.mark.django_db
def test_sync_missing_and_unsellable_items_become_conflicts(api_client, dealer):
    user, ws, token = dealer
    ghost = {**_sale(), "client_tx_id": str(uuid.uuid4())}
    ghost["lines"][0]["item_id"] = str(uuid.uuid4())
    memo = _item(ws, ownership_type="MEMO_OUT", title="On memo")
    wish = _item(ws, status="WISHLIST", title="Wish")
    out = _sync(api_client, token, ws, [ghost, _sale(memo), _sale(wish)]).json()["results"]
    assert [r["status"] for r in out] == ["CONFLICT"] * 3
    assert [r["conflicts"][0]["code"] for r in out] == ["ITEM_NOT_FOUND", "ITEM_ON_MEMO", "CONFLICT_ALREADY_SOLD"]
    memo.refresh_from_db()
    assert memo.status != CollectionItem.Status.SOLD


@pytest.mark.django_db
def test_sync_consigned_item_settles_agreement_and_tax_fallback(api_client, dealer, monkeypatch):
    from apps.tax import services as tax_services

    user, ws, token = dealer
    item = _item(ws, ownership_type="CONSIGNED_IN", quantity=2)
    monkeypatch.setattr(
        tax_services, "plan_disposition", lambda **kw: (_ for _ in ()).throw(tax_services.TaxValidationError("x"))
    )
    tx = _sale(item, unit="40.00")
    tx["lines"][0]["quantity"] = 2
    tx["tenders"][0]["amount"] = "80.00"
    tx["total"] = "80.00"
    assert _sync(api_client, token, ws, [tx]).json()["results"][0]["status"] == "CREATED"
    item.refresh_from_db()
    assert item.status == CollectionItem.Status.SOLD and item.quantity == 0 and item.sold_price == Decimal("40.00")
    partial = _item(ws, quantity=3)
    tx2 = _sale(partial, unit="5.00")
    assert _sync(api_client, token, ws, [tx2]).json()["results"][0]["status"] == "CREATED"
    partial.refresh_from_db()
    assert partial.quantity == 2 and partial.status == CollectionItem.Status.IN_COLLECTION


# ---------------------------------------------------------------------------
# Catalog snapshot / lookup
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_catalog_snapshot_sku_lookup_and_asking_price(api_client, dealer):
    user, ws, token = dealer
    a = _item(ws, title="Slab A", cert_number="CERT-1", serial_number="SN-7", attributes={"asking_price": "123.4"})
    b = _item(ws, title="Bar B", category="BAR", metal_type="SILVER", market_value_unit=Decimal("31.50"))
    _item(ws, title="Sold", status="SOLD")
    _item(ws, title="On memo", ownership_type="MEMO_OUT")
    _item(ws, title="Wish", status="WISHLIST")
    snap = _json(api_client, "get", "/api/v1/pos/catalog/", token, ws.id).json()
    assert [r["title"] for r in snap] == ["Bar B", "Slab A"]
    assert snap[0]["tax_class"] == "BULLION" and snap[0]["price"] == "31.50"
    assert [r for r in snap if r["id"] == str(a.id)][0]["price"] == "123.40"
    lookup = lambda code: _json(api_client, "get", f"/api/v1/pos/items/lookup/?code={code}", token, ws.id).json()  # noqa: E731
    assert [r["id"] for r in lookup(svc.item_sku(a).lower())] == [str(a.id)]
    assert [r["id"] for r in lookup(str(b.id))] == [str(b.id)]
    assert [r["id"] for r in lookup("cert-1")] == [str(a.id)]
    assert [r["id"] for r in lookup("sn-7")] == [str(a.id)]
    assert lookup("nothing-here") == [] and lookup("%20") == []
    a.attributes = {"asking_price": "oops"}
    a.save()
    assert svc.asking_price(a) == Decimal("0.00")


# ---------------------------------------------------------------------------
# 4.1 TV board
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_tv_board_config_and_public_feed_exposes_no_vault_data(api_client, dealer):
    user, ws, token = dealer
    item = _item(ws, title="SECRET PRIVATE COIN", market_value_unit=Decimal("98765.00"))
    rules = [
        {"label": "90% Silver", "metal": "silver", "display": "x_face", "ozt_per_unit": "0.715", "buy_pct": "90", "sell_pct": "110"},
        {"label": "ASE", "metal": "SILVER", "buy_premium": "-1", "sell_premium": "4.5"},
        {"label": "Gold Maple", "metal": "GOLD", "buy_pct": "97", "sell_pct": "104", "sell_premium": "20"},
    ]
    created = _json(api_client, "post", "/api/v1/pos/tv-boards/", token, ws.id, {"title": "Main Shop", "spread_rules": rules, "theme": "light"})
    assert created.status_code == 201, created.content
    board = created.json()
    assert board["public_path"] == f"/tv-board?board_id={board['public_token']}" and board["theme"] == "light"
    feed = api_client.get(f"/api/v1/pos/tv-board/{board['public_token']}/")  # no auth header
    assert feed.status_code == 200, feed.content
    data = feed.json()
    assert set(data) == {"title", "theme", "spot", "gsr", "tiles", "updated_at"}
    assert set(data["spot"]) == {"GOLD", "SILVER", "PLATINUM", "PALLADIUM", "COPPER"}
    assert data["gsr"] == "80.00"
    tiles = {t["label"]: t for t in data["tiles"]}
    assert tiles["90% Silver"]["buy"] == "16.09" and tiles["90% Silver"]["sell"] == "19.66"  # 25 * .715 = 17.875
    assert tiles["90% Silver"]["display"] == "X_FACE"
    assert tiles["ASE"]["buy"] == "24.00" and tiles["ASE"]["sell"] == "29.50"
    assert tiles["Gold Maple"]["buy"] == "1940.00" and tiles["Gold Maple"]["sell"] == "2100.00"
    body = feed.content.decode()
    for secret in (str(ws.id), "SECRET PRIVATE COIN", "98765", str(item.id), user.email, "owner"):
        assert secret not in body
    assert api_client.get("/api/v1/pos/tv-board/not-a-real-token/").status_code == 404
    assert feed["Cache-Control"] == "no-store"


@pytest.mark.django_db
def test_tv_board_crud_validation_rotation_and_limits(api_client, dealer, editor_user):
    user, ws, token = dealer
    base = "/api/v1/pos/tv-boards/"
    board = _json(api_client, "post", base, token, ws.id, {}).json()
    assert board["title"] == "Live Spot Prices" and board["spread_rules"] == []
    bad_rules = [
        [{"label": "", "metal": "GOLD"}],
        [{"label": "x", "metal": "TIN"}],
        [{"label": "x", "metal": "GOLD", "display": "EUR"}],
        [{"label": "x", "metal": "GOLD", "buy_pct": "abc"}],
        [{"label": "x", "metal": "GOLD", "ozt_per_unit": "0"}],
        [{"label": "x", "metal": "GOLD", "sell_pct": "900"}],
        [{"label": "x", "metal": "GOLD"}] * 25,
    ]
    for rules in bad_rules:
        r = _json(api_client, "patch", f"{base}{board['id']}/", token, ws.id, {"spread_rules": rules})
        assert r.status_code == 400, rules
    assert _json(api_client, "patch", f"{base}{board['id']}/", token, ws.id, {"theme": "neon"}).status_code == 400
    ok = _json(api_client, "patch", f"{base}{board['id']}/", token, ws.id, {"title": "  Window  ", "theme": "dark"})
    assert ok.json()["title"] == "Window"
    assert _json(api_client, "patch", f"{base}{board['id']}/", token, ws.id, {"title": "   "}).json()["title"] == "Window"
    old = board["public_token"]
    rotated = _json(api_client, "post", f"{base}{board['id']}/rotate-token/", token, ws.id).json()
    assert rotated["public_token"] != old
    assert api_client.get(f"/api/v1/pos/tv-board/{old}/").status_code == 404
    _, _, etoken = editor_user
    assert _json(api_client, "post", base, etoken, ws.id, {}).status_code == 403  # owner-only
    assert len(_json(api_client, "get", base, etoken, ws.id).json()) == 1  # editors may list
    for _ in range(4):
        assert _json(api_client, "post", base, token, ws.id, {}).status_code == 201
    assert _json(api_client, "post", base, token, ws.id, {}).status_code == 400  # max 5
    assert _json(api_client, "delete", f"{base}{board['id']}/", token, ws.id).status_code == 204
    assert TvBoardConfig.objects.count() == 4
    assert _json(api_client, "get", base, token, ws.id).status_code == 200


@pytest.mark.django_db
def test_tv_board_feed_handles_missing_spot_data(api_client, user_a):
    user, ws, token = user_a
    _tier(user, PlanTier.DEALER_PRO)
    board = TvBoardConfig.objects.create(
        workspace=ws,
        spread_rules_json=[{"label": "ASE", "metal": "SILVER", "display": "USD", "ozt_per_unit": "1",
                            "buy_pct": "100", "sell_pct": "100", "buy_premium": "0", "sell_premium": "0"}],
    )
    data = api_client.get(f"/api/v1/pos/tv-board/{board.public_token}/").json()
    assert data["spot"] == {} and data["tiles"] == [] and data["gsr"] is None and data["updated_at"] is None


@pytest.mark.django_db
def test_public_feed_is_rate_limited(api_client, dealer, settings):
    from django.core.cache import cache

    user, ws, token = dealer
    board = TvBoardConfig.objects.create(workspace=ws)
    cache.clear()
    codes = {api_client.get(f"/api/v1/pos/tv-board/{board.public_token}/").status_code for _ in range(125)}
    assert 429 in codes and 200 in codes


# ---------------------------------------------------------------------------
# Residual edge coverage
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_edge_cases_models_str_receipt_and_errors(api_client, dealer):
    user, ws, token = dealer
    cfg = svc.get_pos_settings(ws)
    assert str(cfg).startswith("POS settings")
    assert str(StateBullionTaxRule.objects.get(state_code="CA")) == "CA bullion tax rule"
    sid, stoken = _staff_token(api_client, token, ws, role="MANAGER")
    assert str(StaffPinProfile.objects.get(id=sid)) == "Pat (MANAGER)"
    assert str(TvBoardConfig.objects.create(workspace=ws, title="T")) == "TV board T"
    item = _item(ws)
    tx = _sale(item, unit="50.00", staff_token=stoken, trade_in_credit="10.00",
               tenders=[{"method": "CASH", "amount": "40.00"}], total="40.00", state_code="TX")
    res = _sync(api_client, token, ws, [tx]).json()["results"][0]
    assert res["flags"] == [], res
    stored = PosTransaction.objects.get(id=res["transaction_id"])
    assert str(stored) == "POS " + str(stored.client_tx_id) + " $40.00"
    assert str(stored.lines.get()) == "Silver Eagle x1"
    receipt = _json(api_client, "get", f"/api/v1/pos/transactions/{stored.id}/receipt/", token, ws.id)
    assert receipt.status_code == 200 and receipt["Content-Disposition"].startswith("inline")
    assert _json(api_client, "get", f"/api/v1/pos/transactions/{uuid.uuid4()}/receipt/", token, ws.id).status_code == 404
    # unlisted tx statuses & default (no filter) listing
    assert len(_json(api_client, "get", "/api/v1/pos/transactions/", token, ws.id).json()) == 1
    # unknown state => no rule => taxed at the local rate
    calc = svc.calculate_sale(ws, lines=[{"tax_class": "BULLION", "amount": "100"}], state_code="ZZ", local_rate_pct="5")
    assert calc["tax_amount"] == "5.00"
    # None values in a rule override are ignored
    rule = StateBullionTaxRule.objects.get(state_code="CA")
    assert tax.effective_rule(rule, {"min_threshold_usd": None, "applies_to_bullion": False})["applies_to_bullion"] is False
    assert tax.effective_rule(rule, {"min_threshold_usd": None})["min_threshold_usd"] == Decimal("2000")
    # non-integer quantity is rejected, not a 500
    bad = _sale()
    bad["lines"][0]["quantity"] = "two"
    assert _sync(api_client, token, ws, [bad]).json()["results"][0]["status"] == "REJECTED"
    # corrupted stored cipher surfaces as a 400 rather than leaking a traceback
    CollectionItem.objects.filter(id=item.id).update(purchase_price=Decimal("10"))
    cfg.cost_cipher = "BAD"
    cfg.save()
    body = {"items": [{"item_id": str(item.id)}], "size": "SLAB", "format": "ZPL"}
    assert _json(api_client, "post", "/api/v1/pos/labels/render/", token, ws.id, body).status_code == 400
    # PATCHing a rule with explicit nulls leaves it unchanged
    user.is_staff = True
    user.save()
    ok = _json(api_client, "put", "/api/v1/pos/tax-rules/CA/", token, ws.id, {"notes": None, "is_fully_exempt": None})
    assert ok.status_code == 200 and ok.json()["is_fully_exempt"] is False


@pytest.mark.django_db
def test_vaults_without_staff_pins_are_not_flagged_but_configured_vaults_are(api_client, dealer):
    user, ws, token = dealer
    assert _sync(api_client, token, ws, [_sale()]).json()["results"][0]["flags"] == []
    _staff_token(api_client, token, ws)
    unattributed = _sync(api_client, token, ws, [_sale()]).json()["results"][0]
    assert unattributed["flags"] == ["STAFF_UNVERIFIED"] and unattributed["transaction_status"] == "NEEDS_REVIEW"


@pytest.mark.django_db
def test_catalog_snapshot_exposes_only_the_encoded_cost(api_client, dealer):
    user, ws, token = dealer
    _item(ws, title="Costed", purchase_price=Decimal("145.00"))
    _item(ws, title="No cost")
    rows = {r["title"]: r for r in _json(api_client, "get", "/api/v1/pos/catalog/", token, ws.id).json()}
    assert rows["Costed"]["cost_code"] == "BCK" and rows["No cost"]["cost_code"] == ""
    assert "145" not in json.dumps(rows["Costed"]).replace(rows["Costed"]["id"], "")
    cfg = svc.get_pos_settings(ws)
    cfg.cost_cipher = "BAD"
    cfg.save()
    again = {r["title"]: r for r in _json(api_client, "get", "/api/v1/pos/catalog/", token, ws.id).json()}
    assert again["Costed"]["cost_code"] == ""
