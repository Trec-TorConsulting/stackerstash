"""Public showcase: owner CRUD, tier quota, strict redaction, cert masking, inquiry relay."""

from __future__ import annotations

import json
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.core.files.base import ContentFile
from django.utils import timezone

from apps.accounts.models import AccountSubscription, PlanTier
from apps.catalog.models import CollectionItem, Container, ItemPhoto, PublicShowcase, ShowcaseInquiry
from apps.catalog.showcase_api import mask_cert_number

SHOWCASES = "/api/v1/catalog/showcases/"
PUBLIC = "/api/v1/public/showcases"

SECRET_LOCATION = "Home safe behind the closet, 123 Secret Lane"
SECRET_CONTAINER = "Hidden Safe Vault Name"
SECRET_VENDOR = "Shady Pawn Vendor LLC"
SECRET_NOTES = "paid cash under the table"
SECRET_SERIAL = "SERIAL-PRIVATE-9981"
OWNER_EMAIL = "alice@example.com"
FULL_CERT = "48291048"


def _h(token, ws=None):
    h = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if ws is not None:
        h["HTTP_X_WORKSPACE_ID"] = str(ws)
    return h


def _post(client, url, token, body, ws=None):
    return client.post(url, data=json.dumps(body), content_type="application/json", **_h(token, ws))


def _patch(client, url, token, body):
    return client.patch(url, data=json.dumps(body), content_type="application/json", **_h(token))


def _upgrade(user, tier=PlanTier.PLUS):
    AccountSubscription.objects.update_or_create(
        user=user,
        defaults={
            "tier": tier,
            "source": AccountSubscription.Source.STRIPE,
            "status": AccountSubscription.Status.ACTIVE,
        },
    )


def _png_file(name="coin.png"):
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (8, 8), (200, 160, 40)).save(buf, format="PNG")
    return ContentFile(buf.getvalue(), name=name)


@pytest.fixture
def seeded(user_a):
    user, ws, token = user_a
    safe = Container.objects.create(
        workspace=ws, name=SECRET_CONTAINER, container_type="SAFE", location_notes=SECRET_LOCATION
    )
    album = Container.objects.create(
        workspace=ws, name="Dansco 7070", container_type="BINDER", parent=safe,
        location_notes=SECRET_LOCATION,
    )
    item = CollectionItem.objects.create(
        workspace=ws,
        container=album,
        title="1909-S VDB Lincoln Cent",
        year="1909",
        grading_service="PCGS",
        grade="MS64",
        cert_number=FULL_CERT,
        purchase_price=Decimal("1234.56"),
        sold_price=Decimal("999.99"),
        market_value_unit=Decimal("2500.00"),
        vendor=SECRET_VENDOR,
        notes=SECRET_NOTES,
        serial_number=SECRET_SERIAL,
        tags=["lincoln", "key-date"],
    )
    other = CollectionItem.objects.create(
        workspace=ws, container=None, title="Loose Silver Round", market_value_unit=Decimal("30.00"),
        tags=["silver"],
    )
    sold = CollectionItem.objects.create(
        workspace=ws, container=album, title="Sold Coin", status="SOLD", market_value_unit=Decimal("5"),
    )
    wish = CollectionItem.objects.create(
        workspace=ws, container=album, title="Wishlist Coin", status="WISHLIST",
    )
    obverse = ItemPhoto.objects.create(
        workspace=ws, item=item, label="OBVERSE", is_primary=True, image=_png_file("obv.png")
    )
    label = ItemPhoto.objects.create(
        workspace=ws, item=item, label="SLAB_LABEL", image=_png_file("label.png")
    )
    receipt = ItemPhoto.objects.create(
        workspace=ws, item=item, label="RECEIPT", image=_png_file("receipt.png")
    )
    return dict(
        user=user, ws=ws, token=token, safe=safe, album=album, item=item, other=other,
        sold=sold, wish=wish, obverse=obverse, label=label, receipt=receipt,
    )


def _make(seeded, **kw):
    defaults = dict(
        workspace=seeded["ws"],
        created_by=seeded["user"],
        slug="abcdef123456",
        title="My Showcase",
        scope_type="VAULT",
    )
    defaults.update(kw)
    return PublicShowcase.objects.create(**defaults)


# ------------------------------------------------------------------ cert masking


@pytest.mark.parametrize(
    "raw,expected",
    [("48291048", "****1048"), ("1234", "****"), ("12", "****"), ("", ""), (" 123456 ", "****3456")],
)
def test_mask_cert_number(raw, expected):
    assert mask_cert_number(raw) == expected


# ------------------------------------------------------------------ management CRUD


@pytest.mark.django_db
def test_create_container_showcase_generates_random_slug(api_client, seeded):
    resp = _post(
        api_client, SHOWCASES, seeded["token"],
        {"title": "Dansco", "scope_type": "CONTAINER", "scope_id_or_tag": str(seeded["album"].id)},
    )
    assert resp.status_code == 201, resp.content
    body = resp.json()
    assert len(body["slug"]) >= 12
    assert body["public_path"] == f"/s/{body['slug']}"
    assert body["show_cost_basis"] is False
    assert body["mask_cert_numbers"] is True
    assert body["scope_label"] == "Container: Dansco 7070"
    slugs = {PublicShowcase.objects.create(
        workspace=seeded["ws"], slug=f"x{i}-slug-pad", title="t", is_active=False).slug for i in range(2)}
    assert body["slug"] not in slugs


@pytest.mark.django_db
def test_create_validates_scope_and_text(api_client, seeded):
    t = seeded["token"]
    assert _post(api_client, SHOWCASES, t, {"title": "  "}).status_code == 400
    assert _post(api_client, SHOWCASES, t, {"title": "x", "scope_type": "BOGUS"}).status_code == 400
    assert _post(api_client, SHOWCASES, t, {"title": "x", "scope_type": "TAG"}).status_code == 400
    assert _post(
        api_client, SHOWCASES, t, {"title": "x", "scope_type": "CONTAINER", "scope_id_or_tag": "nope"}
    ).status_code == 400
    import uuid

    assert _post(
        api_client, SHOWCASES, t,
        {"title": "x", "scope_type": "CONTAINER", "scope_id_or_tag": str(uuid.uuid4())},
    ).status_code == 404
    past = (timezone.now() - timedelta(days=1)).isoformat()
    assert _post(api_client, SHOWCASES, t, {"title": "x", "expires_at": past}).status_code == 400


@pytest.mark.django_db
def test_container_scope_from_other_workspace_rejected(api_client, seeded, user_b):
    _, ws_b, _ = user_b
    foreign = Container.objects.create(workspace=ws_b, name="Bob safe")
    resp = _post(
        api_client, SHOWCASES, seeded["token"],
        {"title": "x", "scope_type": "CONTAINER", "scope_id_or_tag": str(foreign.id)},
    )
    assert resp.status_code == 404


@pytest.mark.django_db
def test_free_tier_allows_only_one_active_showcase(api_client, seeded):
    t = seeded["token"]
    assert _post(api_client, SHOWCASES, t, {"title": "One"}).status_code == 201
    second = _post(api_client, SHOWCASES, t, {"title": "Two"})
    assert second.status_code == 402
    assert second.json()["code"] == "PLAN_LIMIT_REACHED"
    assert second.json()["limit_type"] == "showcases"
    paused = _post(api_client, SHOWCASES, t, {"title": "Paused", "is_active": False})
    assert paused.status_code == 201
    react = _patch(api_client, f"{SHOWCASES}{paused.json()['id']}", t, {"is_active": True})
    assert react.status_code == 402


@pytest.mark.django_db
def test_free_tier_can_swap_by_pausing(api_client, seeded):
    t = seeded["token"]
    first = _post(api_client, SHOWCASES, t, {"title": "One"}).json()
    assert _patch(api_client, f"{SHOWCASES}{first['id']}", t, {"is_active": False}).status_code == 200
    assert _post(api_client, SHOWCASES, t, {"title": "Two"}).status_code == 201


@pytest.mark.django_db
def test_expired_showcase_does_not_count_toward_quota(api_client, seeded):
    _make(seeded, slug="expired-showcase-1", expires_at=timezone.now() - timedelta(days=1))
    assert _post(api_client, SHOWCASES, seeded["token"], {"title": "Fresh"}).status_code == 201


@pytest.mark.django_db
def test_plus_tier_unlimited_showcases_custom_slug_and_inquiries(api_client, seeded):
    _upgrade(seeded["user"])
    t = seeded["token"]
    for i in range(3):
        assert _post(api_client, SHOWCASES, t, {"title": f"S{i}"}).status_code == 201
    ok = _post(api_client, SHOWCASES, t, {"title": "Custom", "slug": "my-cool-stack", "allow_inquiries": True})
    assert ok.status_code == 201
    assert ok.json()["slug"] == "my-cool-stack"
    assert ok.json()["allow_inquiries"] is True
    dup = _post(api_client, SHOWCASES, t, {"title": "Dup", "slug": "my-cool-stack"})
    assert dup.status_code == 409
    bad = _post(api_client, SHOWCASES, t, {"title": "Bad", "slug": "Bad Slug!"})
    assert bad.status_code == 400


@pytest.mark.django_db
def test_free_tier_blocks_custom_slug_and_inquiries(api_client, seeded):
    t = seeded["token"]
    r1 = _post(api_client, SHOWCASES, t, {"title": "A", "slug": "custom-slug-a"})
    assert r1.status_code == 402 and r1.json()["limit_type"] == "showcase_custom_slug"
    r2 = _post(api_client, SHOWCASES, t, {"title": "A", "allow_inquiries": True})
    assert r2.status_code == 402 and r2.json()["limit_type"] == "showcase_inquiries"


@pytest.mark.django_db
def test_update_list_get_delete_showcase(api_client, seeded):
    t = seeded["token"]
    created = _post(api_client, SHOWCASES, t, {"title": "Original"}).json()
    sid = created["id"]
    listing = api_client.get(SHOWCASES, **_h(t)).json()
    assert [s["id"] for s in listing] == [sid]
    upd = _patch(
        api_client, f"{SHOWCASES}{sid}", t,
        {"title": "Renamed", "show_cost_basis": True, "mask_cert_numbers": False,
         "scope_type": "TAG", "scope_id_or_tag": "lincoln"},
    )
    assert upd.status_code == 200
    assert upd.json()["title"] == "Renamed"
    assert upd.json()["show_cost_basis"] is True
    assert upd.json()["scope_label"] == "Tag: lincoln"
    assert api_client.get(f"{SHOWCASES}{sid}", **_h(t)).json()["mask_cert_numbers"] is False
    assert _patch(api_client, f"{SHOWCASES}{sid}", t, {"title": ""}).status_code == 400
    assert api_client.delete(f"{SHOWCASES}{sid}", **_h(t)).status_code == 204
    assert api_client.get(f"{SHOWCASES}{sid}", **_h(t)).status_code == 404


@pytest.mark.django_db
def test_showcase_management_requires_auth_and_editor_role(api_client, seeded, viewer_user, editor_user):
    assert api_client.get(SHOWCASES).status_code == 401
    _, ws, v_token = viewer_user
    assert api_client.get(SHOWCASES, **_h(v_token, ws.id)).status_code == 403
    assert _post(api_client, SHOWCASES, v_token, {"title": "x"}, ws.id).status_code == 403
    _, _, e_token = editor_user
    assert _post(api_client, SHOWCASES, e_token, {"title": "From editor"}, ws.id).status_code == 201


@pytest.mark.django_db
def test_showcases_are_tenant_isolated(api_client, seeded, user_b):
    _, _, b_token = user_b
    sc = _make(seeded)
    assert api_client.get(f"{SHOWCASES}{sc.id}", **_h(b_token)).status_code == 404
    assert _patch(api_client, f"{SHOWCASES}{sc.id}", b_token, {"title": "hax"}).status_code == 404
    assert api_client.delete(f"{SHOWCASES}{sc.id}", **_h(b_token)).status_code == 404
    assert api_client.get(SHOWCASES, **_h(b_token)).json() == []


# ------------------------------------------------------------------ public redaction


@pytest.mark.django_db
def test_public_get_requires_no_auth_and_defaults_redact(api_client, seeded):
    _make(seeded, slug="vault-showcase-1")
    resp = api_client.get(f"{PUBLIC}/vault-showcase-1")
    assert resp.status_code == 200
    assert resp["X-Robots-Tag"] == "noindex, nofollow"
    data = resp.json()
    assert data["slug"] == "vault-showcase-1"
    titles = {i["title"] for i in data["items"]}
    assert titles == {"1909-S VDB Lincoln Cent", "Loose Silver Round"}
    lincoln = next(i for i in data["items"] if i["title"].startswith("1909"))
    assert lincoln["cert_number"] == "****1048"
    assert lincoln["cert_masked"] is True
    assert lincoln["grade"] == "MS64"
    assert "purchase_price" not in lincoln
    assert "sold_price" not in lincoln
    assert lincoln["market_value_unit"] == "2500.00"


@pytest.mark.django_db
def test_public_payload_has_zero_pii_cost_or_location_leakage(api_client, seeded):
    _make(seeded, slug="leak-check-slug", show_cost_basis=False, show_market_value=False)
    resp = api_client.get(f"{PUBLIC}/leak-check-slug")
    assert resp.status_code == 200
    raw = resp.content.decode()
    for secret in (
        SECRET_LOCATION, SECRET_CONTAINER, "Dansco 7070", SECRET_VENDOR, SECRET_NOTES,
        SECRET_SERIAL, OWNER_EMAIL, FULL_CERT, "1234.56", "999.99", "2500", "location_notes",
        "container", "purchase_price", "sold_price", "vendor", "owner", "notes", "market_value_unit",
        "total_market_value",
        "/media/workspaces", "workspace_id", seeded["ws"].name,
    ):
        assert secret not in raw, f"leaked: {secret}"
    item = next(i for i in resp.json()["items"] if i["title"].startswith("1909"))
    assert set(item.keys()) == {
        "id", "title", "category", "status", "country", "year", "mint_or_refiner", "denomination",
        "series", "quantity", "metal_type", "weight_value", "weight_unit", "grading_service",
        "grade", "cert_number", "cert_masked", "mint_mark", "variety", "photos",
    }


@pytest.mark.django_db
def test_container_name_and_location_never_exposed_even_when_scoped_to_container(api_client, seeded):
    _make(
        seeded, slug="container-scope-1", scope_type="CONTAINER",
        scope_id_or_tag=str(seeded["safe"].id), show_cost_basis=True, show_market_value=True,
    )
    resp = api_client.get(f"{PUBLIC}/container-scope-1")
    raw = resp.content.decode()
    assert SECRET_LOCATION not in raw and SECRET_CONTAINER not in raw and "Dansco" not in raw
    assert "container_id" not in raw and "location" not in raw
    # Child container items roll up into the parent container scope.
    assert [i["title"] for i in resp.json()["items"]] == ["1909-S VDB Lincoln Cent"]


@pytest.mark.django_db
def test_cost_basis_and_market_value_only_when_opted_in(api_client, seeded):
    _make(seeded, slug="cost-on-slug-1", show_cost_basis=True, show_market_value=True)
    item = next(
        i for i in api_client.get(f"{PUBLIC}/cost-on-slug-1").json()["items"]
        if i["title"].startswith("1909")
    )
    assert item["purchase_price"] == "1234.56"
    assert item["sold_price"] == "999.99"
    assert item["market_value_unit"] == "2500.00"
    assert item["total_market_value"] == "2500.00"
    # Even opted in, owner PII / location are never present.
    raw = json.dumps(item)
    assert SECRET_VENDOR not in raw and SECRET_NOTES not in raw and SECRET_SERIAL not in raw


@pytest.mark.django_db
def test_market_value_omitted_when_disabled(api_client, seeded):
    _make(seeded, slug="mv-off-slug-1", show_market_value=False)
    for item in api_client.get(f"{PUBLIC}/mv-off-slug-1").json()["items"]:
        assert "market_value_unit" not in item and "total_market_value" not in item


@pytest.mark.django_db
def test_unmasked_cert_shown_only_when_owner_disables_masking(api_client, seeded):
    _make(seeded, slug="unmasked-slug-1", mask_cert_numbers=False)
    item = next(
        i for i in api_client.get(f"{PUBLIC}/unmasked-slug-1").json()["items"]
        if i["title"].startswith("1909")
    )
    assert item["cert_number"] == FULL_CERT
    assert item["cert_masked"] is False


@pytest.mark.django_db
def test_photos_are_signed_and_sensitive_labels_excluded(api_client, seeded):
    _make(seeded, slug="photos-slug-1")
    item = next(
        i for i in api_client.get(f"{PUBLIC}/photos-slug-1").json()["items"]
        if i["title"].startswith("1909")
    )
    assert [p["label"] for p in item["photos"]] == ["OBVERSE"]
    assert "/media/s/" in item["photos"][0]["url"]
    assert "/media/s/" in item["photos"][0]["thumbnail_url"]
    # Slab label photos only appear once the owner disables cert masking; receipts never.
    PublicShowcase.objects.filter(slug="photos-slug-1").update(mask_cert_numbers=False)
    item = next(
        i for i in api_client.get(f"{PUBLIC}/photos-slug-1").json()["items"]
        if i["title"].startswith("1909")
    )
    assert {p["label"] for p in item["photos"]} == {"OBVERSE", "SLAB_LABEL"}


@pytest.mark.django_db
def test_tag_scope_filters_items(api_client, seeded):
    _make(seeded, slug="tag-scope-slug", scope_type="TAG", scope_id_or_tag="Silver")
    items = api_client.get(f"{PUBLIC}/tag-scope-slug").json()["items"]
    assert [i["title"] for i in items] == ["Loose Silver Round"]


@pytest.mark.django_db
def test_inactive_expired_and_unknown_showcases_404(api_client, seeded):
    _make(seeded, slug="paused-slug-1", is_active=False)
    _make(seeded, slug="expired-slug-1", expires_at=timezone.now() - timedelta(minutes=1))
    for slug in ("paused-slug-1", "expired-slug-1", "does-not-exist"):
        assert api_client.get(f"{PUBLIC}/{slug}").status_code == 404


@pytest.mark.django_db
def test_view_count_increments(api_client, seeded):
    sc = _make(seeded, slug="views-slug-1")
    api_client.get(f"{PUBLIC}/views-slug-1")
    api_client.get(f"{PUBLIC}/views-slug-1")
    sc.refresh_from_db()
    assert sc.view_count == 2


@pytest.mark.django_db
def test_public_view_is_rate_limited(api_client, seeded):
    _make(seeded, slug="ratelimited-slug")
    codes = [api_client.get(f"{PUBLIC}/ratelimited-slug").status_code for _ in range(125)]
    assert codes[0] == 200 and codes[-1] == 429


# ------------------------------------------------------------------ inquiry relay


def _inquire(client, slug, body, *, fresh=False):
    if fresh:
        from django.core.cache import cache

        cache.clear()
    return client.post(
        f"{PUBLIC}/{slug}/inquire", data=json.dumps(body), content_type="application/json"
    )


@pytest.mark.django_db
def test_inquiry_relays_email_without_leaking_owner_or_private_data(api_client, seeded):
    sc = _make(seeded, slug="inquiry-slug-1", allow_inquiries=True)
    with patch("apps.catalog.showcase_api.send_email", return_value=True) as mocked:
        resp = _inquire(
            api_client, "inquiry-slug-1",
            {"item_id": str(seeded["item"].id), "name": "Bob <b>Buyer</b>",
             "email": "buyer@example.org", "message": "Interested <script>x</script>"},
        )
    assert resp.status_code == 202
    assert OWNER_EMAIL not in resp.content.decode()
    kwargs = mocked.call_args.kwargs
    assert kwargs["to"] == OWNER_EMAIL
    assert "buyer@example.org" in kwargs["text"]
    assert "<script>" not in kwargs["html"] and "&lt;script&gt;" in kwargs["html"]
    for blob in (kwargs["text"], kwargs["html"], kwargs["subject"]):
        for secret in (SECRET_LOCATION, SECRET_CONTAINER, "1234.56", FULL_CERT, SECRET_VENDOR):
            assert secret not in blob
    inquiry = ShowcaseInquiry.objects.get(showcase=sc)
    assert inquiry.relayed is True and inquiry.item_id == seeded["item"].id


@pytest.mark.django_db
def test_inquiry_stored_but_not_relayed_when_email_fails(api_client, seeded):
    _make(seeded, slug="inquiry-slug-2", allow_inquiries=True)
    with patch("apps.catalog.showcase_api.send_email", return_value=False):
        resp = _inquire(api_client, "inquiry-slug-2", {"email": "a@b.co", "message": "hi"})
    assert resp.status_code == 202
    assert ShowcaseInquiry.objects.get().relayed is False


@pytest.mark.django_db
def test_inquiry_disabled_validation_and_scope(api_client, seeded):
    _make(seeded, slug="no-inquiry-slug", allow_inquiries=False)
    _make(seeded, slug="inquiry-slug-3", allow_inquiries=True, scope_type="TAG", scope_id_or_tag="silver")
    with patch("apps.catalog.showcase_api.send_email", return_value=True) as mocked:
        assert _inquire(api_client, "no-inquiry-slug", {"email": "a1@b.co", "message": "hi"}, fresh=True).status_code == 403
        assert _inquire(api_client, "nope-slug-xyz", {"email": "a2@b.co", "message": "hi"}, fresh=True).status_code == 404
        assert _inquire(api_client, "inquiry-slug-3", {"email": "not-an-email", "message": "hi"}, fresh=True).status_code == 400
        assert _inquire(api_client, "inquiry-slug-3", {"email": "a3@b.co", "message": "  "}, fresh=True).status_code == 400
        assert _inquire(api_client, "inquiry-slug-3", {"email": "a4@b.co", "message": "x" * 2001}, fresh=True).status_code == 400
        # item outside the showcase scope (not tagged silver) or hidden (sold) is rejected
        assert _inquire(
            api_client, "inquiry-slug-3",
            {"email": "a5@b.co", "message": "hi", "item_id": str(seeded["item"].id)},
            fresh=True,
        ).status_code == 404
        assert _inquire(
            api_client, "inquiry-slug-3",
            {"email": "a6@b.co", "message": "hi", "item_id": str(seeded["sold"].id)},
            fresh=True,
        ).status_code == 404
    mocked.assert_not_called()


@pytest.mark.django_db
def test_inquiry_is_rate_limited(api_client, seeded):
    _make(seeded, slug="inquiry-slug-4", allow_inquiries=True)
    with patch("apps.catalog.showcase_api.send_email", return_value=True):
        codes = [
            _inquire(api_client, "inquiry-slug-4", {"email": "a@b.co", "message": "hi"}).status_code
            for _ in range(7)
        ]
    assert codes[:5] == [202] * 5
    assert codes[5] == 429
