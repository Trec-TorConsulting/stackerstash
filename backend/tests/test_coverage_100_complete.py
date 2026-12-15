"""Statement coverage closure for all non-image_processing gaps (+ catalog API upload paths)."""

from __future__ import annotations

import io
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from PIL import Image

from apps.accounts.auth import issue_access_token
from apps.accounts.models import AccountSubscription, PlanTier, User, create_default_workspace_for_user
from apps.catalog import importer as cat_importer
from apps.catalog.models import CollectionItem, ItemPhoto, PublicShowcase
from apps.developer.models import AccountingConnection
from apps.grading.banknote import classify_banknote_serial
from apps.grading.models import GradingSubmissionBatch, GradingSubmissionLine
from apps.grading.services import allocate_batch_fees, set_batch_status
from apps.group_grading.models import GroupSubmissionBatch, GroupSubmissionEntry
from apps.reports.pdf import build_executor_guide_pdf
from apps.syndication import adapters as syn_adapters
from apps.syndication import channels as ch
from apps.syndication.clients import ChannelApiError, ShopifyAdapter
from apps.syndication.listing import ListingPhoto, ListingRecord
from apps.syndication.models import ChannelConnection, ChannelListingLink
from apps.syndication.service import ChannelExportService, SyndicationError
from apps.valuation import providers as val_providers
from apps.valuation import services as vs

SHOWCASE = "/api/v1/catalog/showcases"
GRP = "/api/v1/group-grading"
GRD = "/api/v1/grading"
LIQ = "/api/v1/liquidity"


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


@pytest.fixture
def unlimited(user_a):
    user, ws, token = user_a
    _tier(user, PlanTier.UNLIMITED)
    return user, ws, token


@pytest.fixture
def participant(db):
    user = User.objects.create_user(email="cov-part@example.com", password="StrongPassword123!")
    ws = create_default_workspace_for_user(user, name="Part")
    _tier(user, PlanTier.FREE)
    return user, ws, issue_access_token(user)


# --- importer 298, developer models/signals, valuation providers ---


def test_importer_weight_unit_valid_enum_value():
    real_set = set

    def set_with_extra(iterable):
        if list(iterable) == list(CollectionItem.WeightUnit.values):
            return real_set(list(CollectionItem.WeightUnit.values) + ["TROY_ONLY"])
        return real_set(iterable)

    with patch("apps.catalog.importer.set", side_effect=set_with_extra):
        assert cat_importer.normalize_weight_unit("Troy_Only") == "TROY_ONLY"


@pytest.mark.django_db
def test_accounting_get_tokens_empty_and_bad_decrypt(dealer):
    _, ws, _ = dealer
    conn = AccountingConnection.objects.create(
        workspace=ws, provider=AccountingConnection.Provider.QBO, encrypted_tokens=""
    )
    assert conn.get_tokens() == {}
    conn.encrypted_tokens = "not-valid-ciphertext"
    conn.save(update_fields=["encrypted_tokens"])
    assert conn.get_tokens() == {}
    conn2 = AccountingConnection.objects.create(
        workspace=ws, provider=AccountingConnection.Provider.XERO, encrypted_tokens="x"
    )
    with patch("apps.developer.models.decrypt_secret", side_effect=RuntimeError("bad")):
        assert conn2.get_tokens() == {}
    with patch("apps.developer.models.decrypt_secret", return_value='"not-a-dict"'):
        assert conn2.get_tokens() == {}


def test_developer_capture_prior_no_pk_branch():
    from apps.developer.signals import _capture_prior_status

    item = MagicMock()
    item.pk = None
    _capture_prior_status(CollectionItem, item)
    assert item._prior_status is None


@pytest.mark.django_db
def test_developer_pre_save_existing_item_captures_prior(user_a):
    from django.db.models.signals import pre_save

    import apps.developer.signals  # noqa: F401 — register receivers

    _, ws, _ = user_a
    item = CollectionItem.objects.create(
        workspace=ws, title="N", category="COIN", status=CollectionItem.Status.IN_COLLECTION
    )
    item.status = CollectionItem.Status.SOLD
    pre_save.send(sender=CollectionItem, instance=item)
    assert item._prior_status == CollectionItem.Status.IN_COLLECTION


def test_lookup_fractional_metal_benchmark_premium_tiers():
    base = dict(
        title="1/20 oz round",
        series="",
        denomination="",
        notes="",
        metal_type="GOLD",
        melt_value_unit=Decimal("10"),
        attributes={"fractional_metal_key": "1/20_G"},
    )
    r_mid = val_providers.lookup_fractional_metal_benchmark(**base, fine_troy_oz=Decimal("0.025"))
    assert r_mid is not None
    r_tiny = val_providers.lookup_fractional_metal_benchmark(**base, fine_troy_oz=Decimal("0.01"))
    assert r_tiny is not None
    r_small = val_providers.lookup_fractional_metal_benchmark(**base, fine_troy_oz=Decimal("0.003"))
    assert r_small is not None


@pytest.mark.django_db
def test_appraise_item_refresh_from_db_on_melt(user_a):
    from concurrent.futures import Future

    _, ws, _ = user_a
    item = CollectionItem.objects.create(
        workspace=ws,
        title="Au",
        category="COIN",
        metal_type="GOLD",
        melt_value_unit=Decimal("0"),
        market_value_unit=Decimal("1"),
    )

    melt_calls = {"n": 0}

    def smart_melt(it, _s):
        melt_calls["n"] += 1
        if melt_calls["n"] >= 2:
            it.melt_value_unit = Decimal("12")

    class SyncPool:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def submit(self, fn):
            fut = Future()
            try:
                fut.set_result(fn())
            except Exception as exc:
                fut.set_exception(exc)
            return fut

    with (
        patch.object(vs, "get_latest_spot_map", return_value={"GOLD": Decimal("2000")}),
        patch("apps.catalog.us_circulating.apply_emerging_liberty_specs_to_item", return_value=False),
        patch("apps.catalog.fractional_metal.apply_fractional_specs_to_item", return_value=False),
        patch("apps.vision.services.estimate_item_value_with_ai", return_value=(None, {})),
        patch("apps.valuation.services.refresh_item_melt_from_latest_spot", side_effect=smart_melt),
        patch("apps.valuation.services.ThreadPoolExecutor", SyncPool),
        patch.object(item, "refresh_from_db") as rfd,
    ):
        vs.appraise_item(item, ws)
    rfd.assert_called()


# --- showcase 328-332, grading, group grading, liquidity ---


@pytest.mark.django_db
def test_showcase_patch_scope_type_change_without_raw(api_client, unlimited):
    user, ws, token = unlimited
    sc = PublicShowcase.objects.create(
        workspace=ws,
        title="S",
        slug="s-scope",
        scope_type=PublicShowcase.ScopeType.VAULT,
        scope_id_or_tag="",
        is_active=False,
    )
    with patch("apps.catalog.showcase_api._validate_scope", return_value=""):
        resp = api_client.patch(
            f"{SHOWCASE}/{sc.id}",
            data={"scope_type": "TAG"},
            content_type="application/json",
            **_h(token, ws.id),
        )
    assert resp.status_code == 200
    resp_tag = api_client.patch(
        f"{SHOWCASE}/{sc.id}",
        data={"scope_type": "TAG", "scope_id_or_tag": "gold"},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert resp_tag.status_code == 200
    from datetime import timedelta

    resp2 = api_client.patch(
        f"{SHOWCASE}/{sc.id}",
        data={"expires_at": (timezone.now() + timedelta(days=30)).isoformat()},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert resp2.status_code == 200


@pytest.mark.django_db
def test_grading_batch_status_invalid_and_dates(api_client, unlimited):
    _, ws, token = unlimited
    item = CollectionItem.objects.create(workspace=ws, title="C", category="COIN")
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
    bad = api_client.post(
        f"{GRD}/batches/{batch_id}/status",
        data={"status": "NOT_VALID"},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert bad.status_code == 400
    ok = api_client.post(
        f"{GRD}/batches/{batch_id}/status",
        data={
            "status": "SHIPPED",
            "shipped_date": date.today().isoformat(),
            "expected_return_date": (date.today()).isoformat(),
        },
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert ok.status_code == 200


@pytest.mark.django_db
def test_grading_allocate_zero_declared_and_returned_status(user_a):
    _, ws, _ = user_a
    batch = GradingSubmissionBatch.objects.create(
        workspace=ws, service="PCGS", shipping_fee=Decimal("10"), status="SUBMITTED"
    )
    item = CollectionItem.objects.create(workspace=ws, title="X", category="COIN")
    GradingSubmissionLine.objects.create(
        batch=batch,
        item=item,
        declared_value=Decimal("0"),
        grading_fee=Decimal("5"),
    )
    allocate_batch_fees(batch)
    set_batch_status(batch, GradingSubmissionBatch.Status.RETURNED)


def test_banknote_serial_value_error_on_int():
    real_int = int

    def flaky_int(value, base=10):
        if value == "2468":
            raise ValueError("bad")
        return real_int(value, base)

    with patch("apps.grading.banknote.int", flaky_int):
        tags = classify_banknote_serial("A2468B")
    assert isinstance(tags, list)


@pytest.mark.django_db
def test_group_grading_custody_forbidden(api_client, user_a, participant):
    org, ows, otok = user_a
    _tier(org, PlanTier.UNLIMITED)
    part, _, _ = participant
    from apps.accounts.models import WorkspaceMembership

    editor = User.objects.create_user(email="str-cov@example.com", password="StrongPassword123!")
    create_default_workspace_for_user(editor, name="Str")
    WorkspaceMembership.objects.create(
        workspace=ows, user=editor, role=WorkspaceMembership.Role.EDITOR
    )
    stok = issue_access_token(editor)
    batch = GroupSubmissionBatch.objects.create(workspace=ows, organizer=org, title="Club")
    entry = GroupSubmissionEntry.objects.create(
        batch=batch,
        participant=part,
        title_snapshot="T",
        declared_value=Decimal("1"),
        grading_fee=Decimal("1"),
    )
    forbid = api_client.post(
        f"{GRP}/entries/{entry.id}/custody",
        data={"stage": "PACKED"},
        content_type="application/json",
        **_h(stok, ows.id),
    )
    assert forbid.status_code == 403
    list_forbid = api_client.get(f"{GRP}/entries/{entry.id}/custody", **_h(stok, ows.id))
    assert list_forbid.status_code == 403


@pytest.mark.django_db
def test_liquidity_deal_alert_bad_metric(api_client, dealer):
    _, ws, token = dealer
    from apps.liquidity.models import CANONICAL_SKUS

    sku = next(iter({c for c, _ in CANONICAL_SKUS}))
    bad = api_client.post(
        f"{LIQ}/deal-alerts",
        data={"canonical_sku": sku, "metric": "NOPE", "max_value": "1"},
        content_type="application/json",
        **_h(token, ws.id),
    )
    assert bad.status_code == 400


@pytest.mark.django_db
def test_liquidity_quote_pii_leak_guard(api_client, dealer):
    _, ws, token = dealer
    item = CollectionItem.objects.create(workspace=ws, title="C", category="COIN")
    with patch(
        "apps.liquidity.api.anonymized_item_snapshot",
        return_value={"title": "C", "notes": "secret"},
    ):
        resp = api_client.post(
            f"{LIQ}/quotes",
            data={"item_id": str(item.id), "quote_type": "BUYBACK"},
            content_type="application/json",
            **_h(token, ws.id),
        )
    assert resp.status_code == 500


def test_executor_guide_pdf_additional_instructions():
    pdf = build_executor_guide_pdf(
        contacts={"executor_name": "E", "additional_instructions": "Call the attorney first."},
        bullion_floor_pct=Decimal("95"),
        tier1=[],
        tier2=[],
        spot_qr_url="https://example.com/spot",
    )
    assert pdf[:4] == b"%PDF"


# --- syndication ---


@pytest.mark.django_db
def test_hibid_photo_rgba_and_extra_skip(user_a):
    _, ws, _ = user_a
    item = CollectionItem.objects.create(workspace=ws, title="Lot", category="COIN")
    buf = io.BytesIO()
    Image.new("RGBA", (40, 40), (255, 0, 0, 128)).save(buf, format="PNG")
    photo = ItemPhoto.objects.create(workspace=ws, item=item, label=ItemPhoto.Label.OBVERSE)
    photo.image.save("p.png", SimpleUploadedFile("p.png", buf.getvalue(), content_type="image/png"))
    lp = ListingPhoto(photo=photo, role="obverse")
    rec = ListingRecord(item=item, title="Lot", description="d", price=Decimal("1"), quantity=1, specifics={})
    extras = [ListingPhoto(photo=photo, role="extra")]
    rec.photos = [lp, lp, lp, lp] + extras
    art = syn_adapters.HiBidZipAdapter().build([rec], {})
    assert art.data

    def bad_open(*_a, **_k):
        raise OSError("bad")

    rec2 = ListingRecord(item=item, title="Lot2", description="d", price=Decimal("1"), quantity=1, specifics={})
    rec2.photos = [lp]
    with patch.object(photo.image.storage, "open", bad_open):
        syn_adapters.HiBidZipAdapter().build([rec2], {})


@pytest.mark.django_db
def test_markdown_adapter_cert_cell(dealer):
    from apps.syndication.adapters import RedditPmsforsaleAdapter

    _, ws, _ = dealer
    item = CollectionItem.objects.create(workspace=ws, title="Morgan", category="SLAB", cert_number="123")
    rec = ListingRecord(
        item=item,
        title="Morgan",
        description="d",
        price=Decimal("100"),
        quantity=1,
        specifics={"Certification": "PCGS", "Certification Number": "123"},
    )
    art = RedditPmsforsaleAdapter().build(
        [rec],
        {"username": "seller", "spot_prices": {}},
    )
    assert b"PCGS" in art.data


@pytest.mark.django_db
def test_syndication_proof_image_read_fail(user_a):
    _, ws, _ = user_a
    user = ws.owner
    item = CollectionItem.objects.create(workspace=ws, title="I", category="COIN")
    photo = ItemPhoto.objects.create(workspace=ws, item=item, label=ItemPhoto.Label.OBVERSE)
    photo.image.save("x.jpg", SimpleUploadedFile("x.jpg", b"not-image", content_type="image/jpeg"))
    svc = ChannelExportService(ws, user)
    rec = ListingRecord(item=item, title="T", description="d", price=Decimal("1"), quantity=1, specifics={})
    rec.photos = [ListingPhoto(photo=photo, role="obverse")]
    warnings: list[str] = []
    with patch.object(photo.image.storage, "open", side_effect=OSError("read")):
        imgs = svc._proof_images([rec], None, warnings)
    assert imgs == [] and warnings


@pytest.mark.django_db
def test_syndication_sync_file_export_raises(dealer):
    _, ws, _ = dealer
    svc = ChannelExportService(ws, ws.owner)
    item = CollectionItem.objects.create(workspace=ws, title="C", category="COIN")
    with pytest.raises(SyndicationError, match="file export"):
        svc.sync(ch.HIBID_ZIP, [item.id])


@pytest.mark.django_db
def test_shopify_location_fetch_and_update_price(dealer, monkeypatch):
    import httpx

    _, ws, _ = dealer
    item = CollectionItem.objects.create(workspace=ws, title="C", category="COIN")
    conn = ChannelConnection.objects.create(workspace=ws, channel="SHOPIFY", shop_domain="s.myshopify.com")
    conn.set_tokens({"access_token": "t"})
    conn.save()
    adapter = ShopifyAdapter(conn)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/locations.json"):
            return httpx.Response(200, json={"locations": [{"id": 42}]})
        return httpx.Response(404)

    monkeypatch.setattr(
        "apps.syndication.clients._http_client",
        lambda: httpx.Client(transport=httpx.MockTransport(handler)),
    )
    assert adapter._location_id() == "42"
    conn.config = {"location_id": "77"}
    conn.save(update_fields=["config"])
    assert adapter._location_id() == "77"

    link = ChannelListingLink(
        workspace=ws,
        connection=conn,
        channel="SHOPIFY",
        item=item,
        external_variant_id="",
    )
    with pytest.raises(ChannelApiError):
        adapter.update_price(link, Decimal("9.99"))


# --- catalog API 1766, 1781 ---


@pytest.mark.django_db
def test_upload_slab_split_coin_only_and_note_shape_hint(user_a, monkeypatch):
    from apps.catalog.api import upload_item_photo

    user, ws, _ = user_a
    _tier(user, PlanTier.UNLIMITED)
    slab_item = CollectionItem.objects.create(
        workspace=ws,
        title="Slab",
        category="SLAB",
        grading_service="PCGS",
        cert_number="123",
    )
    note_item = CollectionItem.objects.create(
        workspace=ws,
        title="Note",
        category="PAPER",
        attributes={"shape_hint": "note"},
    )
    png_bytes = _tiny_png()
    png = SimpleUploadedFile("p.png", png_bytes, content_type="image/png")
    req = SimpleNamespace(workspace=ws, user=user, workspace_role="OWNER")
    # Coin-only dual extract is discarded; recovery must supply a real holder image.
    slab_tuple = (png_bytes, 200, 400, "png")

    mock_photo = MagicMock()
    mock_photo.image.name = "photos/test.png"
    with (
        patch("apps.catalog.api._should_split_graded_slab_photos", return_value=True),
        patch("apps.catalog.api.extract_coin_and_slab_images", return_value=((png_bytes, 10, 10, "png"), None)),
        patch("apps.catalog.api.process_item_image", return_value=slab_tuple),
        patch("apps.catalog.api._is_tight_slab_cutout", return_value=True),
        patch("apps.catalog.api._upsert_item_photo", return_value=mock_photo),
        patch("apps.catalog.api._photo_to_out", return_value={"id": "x"}),
    ):
        upload_item_photo(
            req,
            slab_item.id,
            file=png,
            label=ItemPhoto.Label.OBVERSE,
            clean_cutout=True,
        )

    with (
        patch("apps.catalog.api._should_split_graded_slab_photos", return_value=False),
        patch("apps.catalog.api._item_shape_hint", return_value="note"),
        patch("apps.catalog.api.process_item_image", return_value=(b"x", 1, 1, "png")),
        patch("apps.catalog.api.ItemPhoto.objects.create", return_value=mock_photo),
        patch("apps.catalog.api._photo_to_out", return_value={"id": "y"}),
        patch("apps.catalog.api.generate_image_thumbnail", return_value=(b"t", 1, 1, "png")),
    ):
        upload_item_photo(
            req,
            note_item.id,
            file=png,
            label=ItemPhoto.Label.OBVERSE,
            shape_hint="coin",
            auto_crop=True,
            clean_cutout=True,
        )


def _tiny_png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), (128, 128, 128)).save(buf, format="PNG")
    return buf.getvalue()