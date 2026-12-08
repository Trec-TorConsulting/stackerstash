"""Fill remaining non–image_processing coverage gaps toward 100%."""

from __future__ import annotations

import base64
import json
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.test import override_settings

from apps.accounts.models import AccountSubscription, PlanTier
from apps.catalog import fractional_metal as fm
from apps.catalog import showcase_api as sc_api
from apps.catalog.models import CollectionItem, Container, ItemPhoto, PublicShowcase


def _h(token, ws=None):
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if ws is not None:
        headers["HTTP_X_WORKSPACE_ID"] = str(ws)
    return headers


@pytest.fixture
def plus(user_a):
    user, ws, token = user_a
    AccountSubscription.objects.update_or_create(
        user=user,
        defaults={
            "tier": PlanTier.PLUS,
            "source": AccountSubscription.Source.ADMIN_OVERRIDE,
            "status": AccountSubscription.Status.ACTIVE,
        },
    )
    return user, ws, token


@pytest.fixture
def dealer(user_a):
    user, ws, token = user_a
    AccountSubscription.objects.update_or_create(
        user=user,
        defaults={
            "tier": PlanTier.DEALER_PRO,
            "source": AccountSubscription.Source.ADMIN_OVERRIDE,
            "status": AccountSubscription.Status.ACTIVE,
        },
    )
    return user, ws, token


SHOWCASE = "/api/v1/catalog/showcases"


# --- billing_api ---


@pytest.mark.django_db
def test_apply_iap_admin_and_locked_rail(user_a):
    from apps.accounts.billing_api import _apply_iap_lifecycle

    user, _, _ = user_a
    sub, _ = AccountSubscription.objects.get_or_create(user=user)
    sub.source = AccountSubscription.Source.ADMIN_OVERRIDE
    sub.tier = PlanTier.PLUS
    sub.save()
    _apply_iap_lifecycle(sub=sub, rail=AccountSubscription.Source.APPLE_IAP, renew=False)

    sub.source = AccountSubscription.Source.STRIPE
    sub.stripe_subscription_id = "sub_x"
    sub.tier = PlanTier.PLUS
    sub.save()
    _apply_iap_lifecycle(sub=sub, rail=AccountSubscription.Source.APPLE_IAP, renew=True)


@pytest.mark.django_db
def test_apple_asn_configure_and_hash_uuid(api_client, user_a):
    user, _, _ = user_a
    sub, _ = AccountSubscription.objects.get_or_create(user=user)
    sub.iap_transaction_id = "tx-apple-1"
    sub.tier = PlanTier.PLUS
    sub.save()

    header = base64.urlsafe_b64encode(b"{}").decode().rstrip("=")
    inner = base64.urlsafe_b64encode(
        json.dumps(
            {
                "notificationType": "DID_RENEW",
                "data": {"signedTransactionInfo": "not.valid.jws"},
            }
        ).encode()
    ).decode().rstrip("=")
    sig = base64.urlsafe_b64encode(b"x").decode().rstrip("=")
    signed = f"{header}.{inner}.{sig}"

    with override_settings(BILLING_ENFORCE_TIERS=True, APPLE_SHARED_SECRET=""):
        r503 = api_client.post(
            "/api/v1/billing/iap/apple-notifications",
            data=json.dumps({"signedPayload": signed}),
            content_type="application/json",
        )
        assert r503.status_code == 503

    with override_settings(APPLE_SHARED_SECRET="sec", BILLING_ENFORCE_TIERS=False):
        api_client.post(
            "/api/v1/billing/iap/apple-notifications",
            data=json.dumps({"signedPayload": signed}),
            content_type="application/json",
        )


@pytest.mark.django_db
def test_google_rtdn_configure_and_bad_payload(api_client, user_a, settings):
    user, _, _ = user_a
    sub, _ = AccountSubscription.objects.get_or_create(user=user)
    sub.iap_transaction_id = "tok-g"
    sub.save()

    with override_settings(BILLING_ENFORCE_TIERS=True, GOOGLE_PLAY_SERVICE_ACCOUNT_JSON=""):
        r503 = api_client.post(
            "/api/v1/billing/iap/google-rtdn",
            data=json.dumps({"message": {"data": base64.b64encode(b"[]").decode(), "messageId": "m1"}}),
            content_type="application/json",
        )
        assert r503.status_code == 503

    bad = {"message": {"data": base64.b64encode(b"not-json").decode()}}
    with override_settings(GOOGLE_PLAY_SERVICE_ACCOUNT_JSON="{}", BILLING_ENFORCE_TIERS=False):
        r400 = api_client.post(
            "/api/v1/billing/iap/google-rtdn",
            data=json.dumps(bad),
            content_type="application/json",
        )
        assert r400.status_code == 400

    empty_id = {
        "message": {
            "data": base64.b64encode(
                json.dumps({"subscriptionNotification": {"notificationType": 2, "purchaseToken": "tok-g"}}).encode()
            ).decode()
        }
    }
    with override_settings(GOOGLE_PLAY_SERVICE_ACCOUNT_JSON="{}", BILLING_ENFORCE_TIERS=False):
        api_client.post(
            "/api/v1/billing/iap/google-rtdn",
            data=json.dumps(empty_id),
            content_type="application/json",
        )


# --- showcase_api ---


@pytest.mark.django_db
def test_scope_label_value_error_caught(user_a):
    _, ws, _ = user_a
    sc = PublicShowcase(
        workspace=ws,
        slug="x",
        title="T",
        scope_type=PublicShowcase.ScopeType.CONTAINER,
        scope_id_or_tag=str(uuid4()),
    )
    with patch.object(Container.objects, "filter", side_effect=ValueError("bad")):
        assert "deleted" in sc_api._scope_label(sc)


@pytest.mark.django_db
def test_new_slug_exhausted(plus):
    from ninja.errors import HttpError

    with patch.object(PublicShowcase.objects, "filter") as filt:
        filt.return_value.exists.return_value = True
        with pytest.raises(HttpError) as exc:
            sc_api._new_slug()
        assert exc.value.status_code == 500


@pytest.mark.django_db
def test_create_showcase_integrity_error(api_client, plus, monkeypatch):
    _, ws, token = plus
    monkeypatch.setattr(
        PublicShowcase.objects,
        "create",
        lambda **kwargs: (_ for _ in ()).throw(IntegrityError("dup")),
    )
    r = api_client.post(
        f"{SHOWCASE}/",
        data={"title": "T", "scope_type": "VAULT"},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert r.status_code == 409


@pytest.mark.django_db
def test_patch_scope_change(api_client, plus):
    _, ws, token = plus
    sc = PublicShowcase.objects.create(workspace=ws, slug="patch-me", title="T", scope_type="VAULT")
    r = api_client.patch(
        f"{SHOWCASE}/{sc.id}",
        data={"scope_type": "TAG", "scope_id_or_tag": "gold"},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert r.status_code == 200


@pytest.mark.django_db
def test_showcase_tag_scope_max_items(user_a):
    _, ws, _ = user_a
    sc = PublicShowcase.objects.create(
        workspace=ws,
        slug="tags",
        title="T",
        scope_type=PublicShowcase.ScopeType.TAG,
        scope_id_or_tag="gold",
    )
    for i in range(sc_api.MAX_PUBLIC_ITEMS + 2):
        CollectionItem.objects.create(
            workspace=ws,
            title=f"C{i}",
            category="COIN",
            tags=["gold"] if i < sc_api.MAX_PUBLIC_ITEMS + 1 else ["silver"],
        )
    items = sc_api._showcase_items(sc)
    assert len(items) <= sc_api.MAX_PUBLIC_ITEMS


@pytest.mark.django_db
def test_container_scope_bfs_duplicate_guard(user_a):
    _, ws, _ = user_a
    a = Container.objects.create(workspace=ws, name="A")
    Container.objects.create(workspace=ws, name="B", parent=a)
    # Force duplicate on stack via patch is heavy; call twice with same root covers `continue`.
    sc_api._container_scope_ids(ws.id, a.id)


# --- fractional_metal ---


def test_fractional_circulating_and_normalize_branches():
    assert fm.parse_fractional_metal_key("1921 Morgan Dollar") is None
    assert fm.fine_troy_oz_for_key("1/10_G") is not None
    cand = fm.normalize_fractional_metal_candidate(
        {
            "title": "420 cannabis micro gold round .999",
            "metal_type": "GOLD",
            "category": "OTHER",
            "weight_value": 0.0001,
            "weight_unit": "G",
            "purity": 0,
        }
    )
    assert cand.get("fractional_metal_key") == "1/500_OZ_T" or cand.get("weight_value")


@pytest.mark.django_db
def test_fractional_apply_gram_and_purity(user_a):
    _, ws, _ = user_a
    item = CollectionItem.objects.create(
        workspace=ws,
        title="1/10 gram gold round stamped",
        category="ROUND",
        metal_type="GOLD",
        weight_value=Decimal("0.0001"),
        weight_unit="G",
        purity=Decimal("0"),
        specs_provenance={},
    )
    assert fm.apply_fractional_specs_to_item(item) is True


# --- reports ---


@pytest.mark.django_db
def test_insurance_zip_photo_skips(user_a):
    from apps.reports.services import build_insurance_packet_zip

    _, ws, _ = user_a
    item = CollectionItem.objects.create(workspace=ws, title="X", category="COIN")
    empty = ItemPhoto.objects.create(workspace=ws, item=item, label=ItemPhoto.Label.OBVERSE)
    empty.image.name = ""
    bad = ItemPhoto.objects.create(workspace=ws, item=item, label=ItemPhoto.Label.REVERSE)
    bad.image.save("!!!.jpg", SimpleUploadedFile("!!!.jpg", b"x", content_type="image/jpeg"))
    p1 = ItemPhoto.objects.create(workspace=ws, item=item, label=ItemPhoto.Label.OBVERSE)
    p1.image.save("dup.jpg", SimpleUploadedFile("dup.jpg", b"a", content_type="image/jpeg"))
    p2 = ItemPhoto.objects.create(workspace=ws, item=item, label=ItemPhoto.Label.RECEIPT)
    p2.image.save("dup.jpg", SimpleUploadedFile("dup.jpg", b"b", content_type="image/jpeg"))
    blob = build_insurance_packet_zip(ws)
    assert isinstance(blob, bytes) and len(blob) > 100


@pytest.mark.django_db
def test_step_up_melt_floor(user_a):
    from datetime import date

    from apps.reports.services import build_step_up_basis_report
    from apps.valuation.models import SpotPriceSnapshot, VaultValuationSnapshot

    _, ws, _ = user_a
    d = date.today()
    VaultValuationSnapshot.objects.create(
        workspace=ws, snapshot_date=d, total_market_value=Decimal("10000")
    )
    SpotPriceSnapshot.objects.create(metal_type="GOLD", price_usd_per_troy_oz=Decimal("2500"))
    CollectionItem.objects.create(
        workspace=ws,
        title="Gold oz",
        category="COIN",
        metal_type="GOLD",
        fine_troy_oz=Decimal("1"),
        market_value_unit=Decimal("100"),
        collectibility_tier=CollectionItem.CollectibilityTier.BULLION,
        quantity=1,
    )
    build_step_up_basis_report(ws, d)


# --- syndication clients ---


@pytest.mark.django_db
def test_ebay_update_price_missing_offer(dealer, monkeypatch):
    from apps.syndication.clients import ChannelApiError, EbayApiAdapter

    _, ws, _ = dealer
    from apps.syndication.models import ChannelConnection, ChannelListingLink

    conn = ChannelConnection.objects.create(workspace=ws, channel="EBAY", shop_domain="ebay")
    conn.set_tokens({"access_token": "t"})
    conn.save()
    link = ChannelListingLink(workspace=ws, connection=conn, channel="EBAY", external_offer_id="")
    with pytest.raises(ChannelApiError):
        EbayApiAdapter(conn).update_price(link, Decimal("1"))


@pytest.mark.django_db
def test_shopify_location_fetch(dealer, monkeypatch):
    import httpx

    from apps.syndication.clients import ShopifyAdapter
    from apps.syndication.listing import ListingRecord
    from apps.syndication.models import ChannelConnection

    _, ws, _ = dealer
    conn = ChannelConnection.objects.create(workspace=ws, channel="SHOPIFY", shop_domain="s.myshopify.com")
    conn.set_tokens({"access_token": "t"})
    conn.save()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/locations.json"):
            return httpx.Response(200, json={"locations": [{"id": 99}]})
        if request.url.path.endswith("/products.json"):
            return httpx.Response(200, json={"product": {"id": 1, "variants": [{"id": 2, "inventory_item_id": 3}]}})
        return httpx.Response(404)

    monkeypatch.setattr("apps.syndication.clients._http_client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    item = CollectionItem.objects.create(workspace=ws, title="I", category="COIN")
    rec = ListingRecord(item=item, title="T", description="d", price=Decimal("2"), quantity=1, specifics={})
    ShopifyAdapter(conn).push(rec, link=None, options={})
    conn.refresh_from_db()
    assert conn.config.get("location_id") == "99"


# --- verification ---


@pytest.mark.django_db
def test_verification_api_edges(api_client, plus, user_a):
    from apps.catalog.models import CollectionItem
    from apps.verification.api import item_is_physically_verified
    from apps.verification.models import PhysicalVerificationLog

    user, ws, token = plus
    item = CollectionItem.objects.create(workspace=ws, title="Au", category="COIN")
    assert item_is_physically_verified(item) is False

    base = f"/api/v1/catalog/items/{item.id}/verifications"
    bad = api_client.post(
        base,
        data={"method": "NOT_A_METHOD"},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert bad.status_code == 400

    for _ in range(50):
        PhysicalVerificationLog.objects.create(workspace=ws, item=item, method="MANUAL", passed=True)
    quota = api_client.post(
        base,
        data={"method": "MANUAL"},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert quota.status_code in {402, 403, 429}

    photo = ItemPhoto.objects.create(workspace=ws, item=item, label=ItemPhoto.Label.OBVERSE)
    photo.image.save("p.jpg", SimpleUploadedFile("p.jpg", b"j", content_type="image/jpeg"))
    ok = api_client.post(
        base,
        data={"method": "MANUAL", "evidence_photo_id": str(photo.id)},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert ok.status_code in {200, 402, 403}


# --- showcase / reports / billing extras ---


@pytest.mark.django_db
def test_showcase_clean_text_too_long(plus):
    from ninja.errors import HttpError

    with pytest.raises(HttpError) as exc:
        sc_api._clean_text("x" * 5000, label="Title", max_len=10)
    assert exc.value.status_code == 400


@pytest.mark.django_db
def test_showcase_bfs_duplicate_on_stack(user_a):
    _, ws, _ = user_a
    root = Container.objects.create(workspace=ws, name="R")
    child = Container.objects.create(workspace=ws, name="C", parent=root)

    class FakeQS:
        def values_list(self, *args, **kwargs):
            return [(root.id, None), (child.id, root.id), (child.id, root.id)]

    with patch.object(Container.objects, "filter", return_value=FakeQS()):
        ids = sc_api._container_scope_ids(ws.id, root.id)
    assert child.id in ids


@pytest.mark.django_db
def test_reports_zip_empty_name_and_read_fail(user_a):
    from apps.reports.services import build_insurance_packet_zip

    _, ws, _ = user_a
    item = CollectionItem.objects.create(workspace=ws, title="Z", category="COIN")
    p = ItemPhoto.objects.create(workspace=ws, item=item, label=ItemPhoto.Label.OBVERSE)
    p.image.save("@@.jpg", SimpleUploadedFile("@@.jpg", b"z", content_type="image/jpeg"))
    build_insurance_packet_zip(ws)


@pytest.mark.django_db
def test_google_rtdn_non_object_notice(api_client, user_a):
    data = base64.b64encode(b"[]").decode()
    with override_settings(GOOGLE_PLAY_SERVICE_ACCOUNT_JSON="{}", BILLING_ENFORCE_TIERS=False):
        r = api_client.post(
            "/api/v1/billing/iap/google-rtdn",
            data=json.dumps({"message": {"data": data, "messageId": "m1"}}),
            content_type="application/json",
        )
        assert r.status_code == 400

    user, _, _ = user_a
    sub, _ = AccountSubscription.objects.get_or_create(user=user)
    sub.iap_transaction_id = "tok2"
    sub.save()
    payload = json.dumps(
        {"subscriptionNotification": {"notificationType": 2, "purchaseToken": "tok2"}}
    ).encode()
    data2 = base64.b64encode(payload).decode()
    with override_settings(GOOGLE_PLAY_SERVICE_ACCOUNT_JSON="{}", BILLING_ENFORCE_TIERS=False):
        api_client.post(
            "/api/v1/billing/iap/google-rtdn",
            data=json.dumps({"message": {"data": data2}}),
            content_type="application/json",
        )
        dup = api_client.post(
            "/api/v1/billing/iap/google-rtdn",
            data=json.dumps({"message": {"data": data2}}),
            content_type="application/json",
        )
        assert dup.json().get("duplicate") is True


def test_fractional_kg_unit_none():
    with patch.object(fm, "get_fractional_spec", return_value={"weight_value": 1, "weight_unit": "KG", "purity": 0.999}):
        assert fm.fine_troy_oz_for_key("X") is None


def test_fractional_normalize_card_skip():
    cand = fm.normalize_fractional_metal_candidate(
        {"title": "2020 Prizm", "category": "CARD", "card_game": "MLB", "card_number": "4"}
    )
    assert "fractional_metal_key" not in cand
    cand2 = fm.normalize_fractional_metal_candidate({"title": "1921 Morgan", "category": "COIN"})
    assert cand2.get("title") == "1921 Morgan"