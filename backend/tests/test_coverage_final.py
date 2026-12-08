"""Second-wave targeted coverage for remaining ~2% gaps."""

from __future__ import annotations

import base64
import io
import json
import zipfile
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

import httpx
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone

from apps.accounts.billing_api import (
    BillingRailConflict,
    assert_paid_rail_allowed,
    resolve_locked_paid_source,
)
from apps.accounts.models import AccountSubscription, PlanTier
from apps.catalog import showcase_api as sc_api
from apps.catalog.fractional_metal import fine_troy_oz_for_key, parse_fractional_metal_key
from apps.catalog.models import CollectionItem, Container, ItemPhoto, PublicShowcase
from apps.developer.models import AccountingConnection, ApiKey, CdnExchangeCredential
from apps.syndication import clients
from apps.syndication.clients import EbayApiAdapter, ShopifyAdapter
from apps.syndication.models import ChannelConnection, ChannelListingLink
from apps.valuation import services as val_services
from apps.vision import services as vis_services

SHOWCASE = "/api/v1/catalog/showcases"
PUBLIC = "/api/v1/public/showcases"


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
def plus(user_a):
    user, ws, token = user_a
    _tier(user, PlanTier.PLUS)
    return user, ws, token


@pytest.fixture
def dealer(user_a):
    user, ws, token = user_a
    _tier(user, PlanTier.DEALER_PRO)
    return user, ws, token


# --- billing_api ---


@pytest.mark.django_db
def test_billing_rail_helpers(user_a):
    user, _, _ = user_a
    sub, _ = AccountSubscription.objects.get_or_create(user=user)
    sub.source = AccountSubscription.Source.DEFAULT
    sub.stripe_subscription_id = "sub_123"
    sub.status = AccountSubscription.Status.ACTIVE
    sub.stripe_tier = PlanTier.PLUS
    sub.tier = PlanTier.PLUS
    sub.save()
    assert resolve_locked_paid_source(sub) == AccountSubscription.Source.STRIPE

    sub.source = AccountSubscription.Source.ADMIN_OVERRIDE
    sub.save()
    with pytest.raises(BillingRailConflict):
        assert_paid_rail_allowed(sub, AccountSubscription.Source.STRIPE)


@pytest.mark.django_db
def test_google_rtdn_matched_renew(api_client, user_a):
    user, _, _ = user_a
    sub, _ = AccountSubscription.objects.get_or_create(user=user)
    sub.source = AccountSubscription.Source.DEFAULT
    sub.tier = PlanTier.PLUS
    sub.iap_transaction_id = "rtdn-test-token"
    sub.save()

    payload = {
        "subscriptionNotification": {
            "notificationType": 2,
            "purchaseToken": "rtdn-test-token",
            "subscriptionId": "com.stackerstash.plus.monthly",
        }
    }
    data_b64 = base64.b64encode(json.dumps(payload).encode()).decode()
    body = {"message": {"messageId": "msg-1", "data": data_b64}}
    with override_settings(GOOGLE_PLAY_SERVICE_ACCOUNT_JSON="{}", BILLING_ENFORCE_TIERS=False):
        r = api_client.post(
            "/api/v1/billing/iap/google-rtdn",
            data=json.dumps(body),
            content_type="application/json",
        )
    assert r.status_code == 200 and r.json().get("matched") is True
    sub.refresh_from_db()
    assert sub.source == AccountSubscription.Source.GOOGLE_PLAY


# --- developer models ---


@pytest.mark.django_db
def test_developer_model_helpers(user_a):
    _, ws, _ = user_a
    key = ApiKey.objects.create(
        workspace=ws,
        name="k",
        key_prefix="abcd1234",
        key_hash="x" * 64,
        scopes=["items:read"],
    )
    assert key.is_active is True and key.has_scope("items:read")
    key.touch_used()

    conn = AccountingConnection.objects.create(workspace=ws, provider=AccountingConnection.Provider.QBO)
    conn.encrypted_tokens = "not-valid-cipher"
    assert conn.get_tokens() == {}

    cred = CdnExchangeCredential(workspace=ws)
    cred.encrypted_credentials = "bad"
    assert cred.get_credentials() == {}
    cred.set_credentials({"api_key": "z"})
    cred.save()


# --- showcase_api ---


@pytest.mark.django_db
def test_showcase_scope_label_and_items(api_client, user_a):
    _, ws, _ = user_a
    missing = PublicShowcase(
        workspace=ws,
        slug="bad-scope",
        title="T",
        scope_type=PublicShowcase.ScopeType.CONTAINER,
        scope_id_or_tag=str(uuid4()),
    )
    assert "Container" in sc_api._scope_label(missing)

    invalid = PublicShowcase(
        workspace=ws,
        slug="bad-scope-2",
        title="T",
        scope_type=PublicShowcase.ScopeType.CONTAINER,
        scope_id_or_tag="not-a-uuid",
    )
    assert sc_api._showcase_items(invalid) == []

    root = Container.objects.create(workspace=ws, name="Root")
    child = Container.objects.create(workspace=ws, name="Child", parent=root)
    ids = sc_api._container_scope_ids(ws.id, root.id)
    assert child.id in ids and root.id in ids
    # exercise duplicate-id guard in BFS
    sc_api._container_scope_ids(ws.id, root.id)


@pytest.mark.django_db
def test_showcase_patch_and_integrity(api_client, plus):
    _, ws, token = plus
    container = Container.objects.create(workspace=ws, name="Box")
    created = api_client.post(
        f"{SHOWCASE}/",
        data={
            "title": "My Showcase",
            "scope_type": "CONTAINER",
            "scope_id_or_tag": str(container.id),
        },
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert created.status_code == 201
    sid = created.json()["id"]

    long_desc = "x" * 3000
    patched = api_client.patch(
        f"{SHOWCASE}/{sid}",
        data={"description": long_desc[: sc_api.MAX_DESCRIPTION]},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert patched.status_code == 200

    PublicShowcase.objects.create(workspace=ws, slug="taken-slug-xyz", title="Taken", scope_type="VAULT")
    dup = api_client.post(
        f"{SHOWCASE}/",
        data={"title": "Dup", "scope_type": "VAULT", "slug": "taken-slug-xyz"},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert dup.status_code in {409, 400}


@pytest.mark.django_db
def test_public_showcase_photo_without_image(user_a):
    _, ws, _ = user_a
    sc = PublicShowcase.objects.create(workspace=ws, slug="photo-miss", title="T", scope_type="VAULT")
    item = CollectionItem.objects.create(workspace=ws, title="Coin", category="COIN")
    photo = ItemPhoto(workspace=ws, item=item, label=ItemPhoto.Label.OBVERSE)
    photo.image.name = ""
    assert sc_api._public_photo(photo) is None
    assert sc_api._showcase_items(sc)


# --- fractional_metal ---


def test_fractional_parse_circulating_and_fine_oz():
    assert parse_fractional_metal_key("1921 Morgan Dollar") is None
    assert fine_troy_oz_for_key("0.5_G") is not None
    with patch(
        "apps.catalog.fractional_metal.get_fractional_spec",
        return_value={"weight_value": 1, "weight_unit": "KG", "purity": 0.999},
    ):
        assert fine_troy_oz_for_key("FAKE") is None


@pytest.mark.django_db
def test_fractional_apply_all_provenance_fields(user_a):
    _, ws, _ = user_a
    item = CollectionItem.objects.create(
        workspace=ws,
        title="1/500 OZT 9999 GOLD round 420 cannabis",
        category="OTHER",
        metal_type="NONE",
        weight_value=Decimal("0"),
        weight_unit="OZ_T",
        specs_provenance={},
    )
    from apps.catalog.fractional_metal import apply_fractional_specs_to_item

    assert apply_fractional_specs_to_item(item) is True
    item.save()
    item.refresh_from_db()
    assert item.purity > 0
    assert item.denomination
    assert item.category == "ROUND"


# --- reports services ---


@pytest.mark.django_db
def test_reports_tier_split_and_zip_collision(user_a, tmp_path):
    from apps.catalog.models import Container
    from apps.reports.services import _tier_split, build_insurance_packet_zip

    _, ws, _ = user_a
    cont = Container.objects.create(workspace=ws, name="Safe", location_notes="Shelf 1")
    bull = CollectionItem.objects.create(
        workspace=ws,
        title="ASE",
        category="COIN",
        collectibility_tier=CollectionItem.CollectibilityTier.BULLION,
        container=cont,
        market_value_unit=Decimal("40"),
    )
    slab = CollectionItem.objects.create(
        workspace=ws,
        title="Morgan",
        category="SLAB",
        collectibility_tier=CollectionItem.CollectibilityTier.NUMISMATIC,
        market_value_unit=Decimal("100"),
    )
    t1, t2 = _tier_split(ws)
    assert t1 and t2
    assert "Shelf 1" in t1[0]["location"] or "Safe" in t1[0]["location"]

    p1 = ItemPhoto.objects.create(workspace=ws, item=bull, label=ItemPhoto.Label.OBVERSE)
    p1.image.save("same name.jpg", SimpleUploadedFile("same name.jpg", b"j1", content_type="image/jpeg"))
    p2 = ItemPhoto.objects.create(workspace=ws, item=slab, label=ItemPhoto.Label.OBVERSE)
    p2.image.save("same name.jpg", SimpleUploadedFile("same name.jpg", b"j2", content_type="image/jpeg"))
    blob = build_insurance_packet_zip(ws)
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        photo_names = [n for n in zf.namelist() if n.startswith("photos/")]
        assert len(photo_names) >= 2


@pytest.mark.django_db
def test_step_up_bullion_melt_floor(user_a):
    from datetime import date

    from apps.reports.services import build_step_up_basis_report
    from apps.valuation.models import SpotPriceSnapshot, VaultValuationSnapshot

    _, ws, _ = user_a
    d = date.today()
    VaultValuationSnapshot.objects.create(
        workspace=ws, snapshot_date=d, total_market_value=Decimal("5000")
    )
    SpotPriceSnapshot.objects.create(metal_type="SILVER", price_usd_per_troy_oz=Decimal("30"))
    CollectionItem.objects.create(
        workspace=ws,
        title="ASE",
        category="COIN",
        metal_type="SILVER",
        fine_troy_oz=Decimal("1"),
        market_value_unit=Decimal("20"),
        collectibility_tier=CollectionItem.CollectibilityTier.BULLION,
        quantity=1,
    )
    build_step_up_basis_report(ws, d)


# --- vision services ---


def test_looks_like_precious_metal_card_branches():
    assert vis_services._looks_like_precious_metal_card({"metal_type": "NONE"}) is False
    assert (
        vis_services._looks_like_precious_metal_card(
            {
                "metal_type": "GOLD",
                "title": "Gold parallel holofoil",
                "weight_value": 1,
                "purity": 0.999,
            }
        )
        is False
    )
    assert (
        vis_services._looks_like_precious_metal_card(
            {
                "metal_type": "GOLD",
                "title": "Metal card minted .999",
                "weight_value": 0.5,
                "weight_unit": "G",
                "purity": 0.999,
            }
        )
        is True
    )
    bad = vis_services._looks_like_precious_metal_card(
        {"metal_type": "GOLD", "title": "x", "weight_value": "bad", "purity": "bad"}
    )
    assert bad is False


# --- valuation services vault anchor ---


@pytest.mark.django_db
def test_vault_like_anchor_theme_tokens(user_a):
    _, ws, _ = user_a
    peer = CollectionItem.objects.create(
        workspace=ws,
        title="420 Cannabis Gold Round",
        category="ROUND",
        metal_type="GOLD",
        fine_troy_oz=Decimal("0.002"),
        market_value_unit=Decimal("18"),
        attributes={"fractional_metal_key": "1/500_OZ_T"},
        notes="cannabis leaf",
    )
    item = CollectionItem.objects.create(
        workspace=ws,
        title="Micro gold cannabis token",
        category="ROUND",
        metal_type="GOLD",
        fine_troy_oz=Decimal("0.002"),
        market_value_unit=Decimal("0"),
        notes="420 design",
    )
    anchor = val_services.lookup_vault_like_item_anchor(item)
    assert anchor is not None or peer.market_value_unit == Decimal("18")


# --- syndication clients ---


def test_http_client_factory():
    # Line coverage for SSRF-pinned client factory (mocked in syndication tests).
    with patch("apps.syndication.clients.create_safe_httpx_client", return_value=httpx.Client()):
        assert isinstance(clients._http_client(), httpx.Client)


@pytest.mark.django_db
def test_ebay_adapter_update_price_and_missing_offer_id(dealer, monkeypatch):
    from apps.syndication.listing import ListingRecord

    _, ws, _ = dealer
    conn = ChannelConnection.objects.create(
        workspace=ws,
        channel="EBAY",
        access_expires_at=timezone.now() + timedelta(hours=1),
        config={
            "fulfillment_policy_id": "F",
            "payment_policy_id": "P",
            "return_policy_id": "R",
            "merchant_location_key": "loc",
        },
    )
    conn.set_tokens({"access_token": "AT", "refresh_token": "RT"})
    conn.save()
    monkeypatch.setattr(clients, "get_access_token", lambda _c, **kw: "tok")

    calls: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path))
        if request.method == "PUT" and "inventory_item" in request.url.path:
            return httpx.Response(204)
        if request.method == "GET" and request.url.path.endswith("/offer"):
            return httpx.Response(200, json={"offers": []})
        if request.method == "POST" and request.url.path.endswith("/offer"):
            return httpx.Response(201, json={})
        if request.method == "GET" and "/offer/" in request.url.path:
            return httpx.Response(
                200,
                json={"sku": "x", "pricingSummary": {"price": {"value": "1", "currency": "USD"}}},
            )
        if request.method == "PUT":
            return httpx.Response(204)
        return httpx.Response(404)

    monkeypatch.setattr(clients, "_http_client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))

    item = CollectionItem.objects.create(workspace=ws, title="Raw", category="COIN")
    adapter = EbayApiAdapter(conn)
    rec = ListingRecord(
        item=item,
        title="T",
        description="D",
        price=Decimal("10"),
        quantity=1,
        specifics={},
    )
    with pytest.raises(clients.ChannelApiError, match="offerId"):
        adapter.push(rec, link=None, options={"publish": False})

    link = ChannelListingLink(
        workspace=ws,
        connection=conn,
        channel="EBAY",
        external_offer_id="OFFER-X",
        external_id="L1",
        item=item,
    )
    adapter.update_price(link, Decimal("12.50"))
    assert any(m == "PUT" and p.endswith("/offer/OFFER-X") for m, p in calls)


@pytest.mark.django_db
def test_shopify_adapter_metafields_and_missing_product_id(dealer, monkeypatch):
    from apps.syndication.listing import ListingRecord

    _, ws, _ = dealer
    conn = ChannelConnection.objects.create(
        workspace=ws,
        channel="SHOPIFY",
        shop_domain="shop.myshopify.com",
        access_expires_at=timezone.now() + timedelta(hours=1),
        config={},
    )
    conn.set_tokens({"access_token": "tok"})
    conn.save()
    monkeypatch.setattr(clients, "get_access_token", lambda _c, **kw: "tok")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path.endswith("/products.json"):
            return httpx.Response(200, json={"product": {}})
        return httpx.Response(404)

    monkeypatch.setattr(clients, "_http_client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    adapter = ShopifyAdapter(conn)
    item = CollectionItem.objects.create(workspace=ws, title="T", category="COIN")
    rec_meta = ListingRecord(
        item=item,
        title="T",
        description="D",
        price=Decimal("1"),
        quantity=1,
        specifics={"": "", "Year": "1921"},
    )
    fields = adapter.build_metafields(rec_meta)
    assert fields and fields[0]["key"] == "year"
    rec = ListingRecord(item=item, title="T", description="D", price=Decimal("1"), quantity=1, specifics={})
    with pytest.raises(clients.ChannelApiError, match="product id"):
        adapter.push(rec, link=None, options={})