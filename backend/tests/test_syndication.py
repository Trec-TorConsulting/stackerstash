"""Omnichannel listing syndication: adapters, tier gates, OAuth, API sync, spot pegging, proof watermark."""

from __future__ import annotations

import csv
import io
import json
import zipfile
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

import httpx
import pytest
from django.core.files.base import ContentFile
from django.utils import timezone
from PIL import Image

from apps.accounts.models import AccountSubscription, PlanTier, ProviderCredential, Workspace
from apps.catalog.models import CollectionItem, ItemPhoto
from apps.syndication import adapters, channels, clients, service
from apps.syndication.models import ChannelConnection, ChannelListingLink, ListingExportJob
from apps.syndication.proof import compose_proof_image, proof_label
from apps.valuation.models import SpotPriceSnapshot

BASE = "/api/v1/syndication"


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _h(token, ws=None):
    h = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if ws is not None:
        h["HTTP_X_WORKSPACE_ID"] = str(ws)
    return h


def _post(client, path, token, body=None, ws=None):
    return client.post(f"{BASE}{path}", data=body or {}, content_type="application/json", **_h(token, ws))


def _get(client, path, token, ws=None):
    return client.get(f"{BASE}{path}", **_h(token, ws))


def _patch(client, path, token, body, ws=None):
    return client.patch(f"{BASE}{path}", data=body, content_type="application/json", **_h(token, ws))


def _delete(client, path, token, ws=None):
    return client.delete(f"{BASE}{path}", **_h(token, ws))


def _tier(user, tier):
    AccountSubscription.objects.update_or_create(
        user=user,
        defaults={
            "tier": tier,
            "source": AccountSubscription.Source.ADMIN_OVERRIDE,
            "status": AccountSubscription.Status.ACTIVE,
        },
    )


def _png(color=(200, 160, 40), size=(400, 300)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


def _photo(item, label=ItemPhoto.Label.OBVERSE, color=(200, 160, 40), primary=False):
    return ItemPhoto.objects.create(
        workspace=item.workspace,
        item=item,
        image=ContentFile(_png(color), name="p.png"),
        label=label,
        is_primary=primary,
    )


def _item(ws, title="1921 Morgan Dollar", photos=True, **kw):
    defaults = dict(
        workspace=ws,
        title=title,
        category=CollectionItem.Category.COIN,
        year="1921",
        mint_mark="S",
        market_value_unit=Decimal("100.00"),
        purchase_price=Decimal("60.00"),
        quantity=1,
    )
    defaults.update(kw)
    item = CollectionItem.objects.create(**defaults)
    if photos:
        _photo(item, ItemPhoto.Label.OBVERSE, primary=True)
        _photo(item, ItemPhoto.Label.REVERSE, (40, 160, 200))
    return item


def _eagle(ws, **kw):
    defaults = dict(
        title="2024 American Silver Eagle",
        category=CollectionItem.Category.ROUND,
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("1"),
        weight_unit=CollectionItem.WeightUnit.OZ_T,
        purity=Decimal("0.999"),
        market_value_unit=Decimal("40.00"),
    )
    defaults.update(kw)
    return _item(ws, **defaults)


def _ids(*items):
    return [str(i.id) for i in items]


def _csv_rows(data: bytes) -> list[dict]:
    return list(csv.DictReader(io.StringIO(data.decode("utf-8"))))


def _mock_http(monkeypatch, handler):
    monkeypatch.setattr(clients, "_http_client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))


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


@pytest.fixture
def oauth_settings(settings):
    settings.EBAY_OAUTH_CLIENT_ID = "ebay-client"
    settings.EBAY_OAUTH_CLIENT_SECRET = "ebay-secret"
    settings.EBAY_OAUTH_RU_NAME = "Stackers-RuName"
    settings.SHOPIFY_APP_CLIENT_ID = "shop-client"
    settings.SHOPIFY_APP_CLIENT_SECRET = "shop-secret"
    settings.SHOPIFY_API_VERSION = "2025-01"
    return settings


# ---------------------------------------------------------------------------
# CSV sanitization + Whatnot / eBay / HiBid
# ---------------------------------------------------------------------------


def test_sanitize_csv_row_neutralizes_formula_injection():
    row = adapters.sanitize_csv_row(["=SUM(A1)", "+1+1", "@cmd", "-2+3", "-5", "ok", None, 7, "\tTab"])
    assert row[:3] == ["'=SUM(A1)", "'+1+1", "'@cmd"]
    assert row[3] == "'-2+3"
    assert row[4] == "-5"  # genuine signed number stays numeric
    assert row[5] == "ok" and row[6] == "" and row[7] == 7 and row[8] == "'\tTab"


def test_whatnot_bulk_csv_15_items_unlimited(api_client, unlimited):
    _, ws, token = unlimited
    items = [_item(ws, f"Morgan {n}") for n in range(15)]
    resp = _post(api_client, "/export/", token, {"channel": "WHATNOT_CSV", "item_ids": _ids(*items)}, ws.id)
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert body["status"] == "COMPLETED" and body["row_count"] == 15
    job = ListingExportJob.objects.get(id=body["id"])
    assert job.workspace_id == ws.id and len(job.item_ids) == 15

    fetched = api_client.get(body["artifact_url"])
    assert fetched.status_code == 200
    data = b"".join(fetched.streaming_content)
    rows = _csv_rows(data)
    assert len(rows) == 15
    for col in ("Title", "Description", "Category", "Starting Price", "Quantity", "Image URL 1", "Image URL 2"):
        assert col in rows[0]
    assert rows[0]["Starting Price"] == "100.00" and rows[0]["Quantity"] == "1"
    assert rows[0]["Image URL 1"].startswith("http") and "/media/s/" in rows[0]["Image URL 1"]
    assert rows[0]["Type"] == "Auction"


def test_whatnot_csv_blocks_formula_injection_in_title(api_client, unlimited):
    _, ws, token = unlimited
    item = _item(ws, "=HYPERLINK(\"http://evil\")", notes="@SUM(1)")
    body = _post(api_client, "/export", token, {"channel": "WHATNOT_CSV", "item_ids": _ids(item)}, ws.id).json()
    data = b"".join(api_client.get(body["artifact_url"]).streaming_content)
    row = _csv_rows(data)[0]
    assert row["Title"].startswith("'=")
    assert row["Description"].startswith("'@")


def test_whatnot_options_buy_it_now_and_bad_type(api_client, unlimited):
    _, ws, token = unlimited
    item = _item(ws, category=CollectionItem.Category.PAPER)
    resp = _post(api_client, "/export", token, {
        "channel": "WHATNOT_CSV", "item_ids": _ids(item),
        "options": {"listing_type": "BUY_IT_NOW"},
    }, ws.id)
    assert resp.status_code == 200
    data = b"".join(api_client.get(resp.json()["artifact_url"]).streaming_content)
    row = _csv_rows(data)[0]
    assert row["Type"] == "Buy it Now" and row["Sub Category"] == "Paper Money" and row["Offerable"] == "TRUE"
    bad = _post(api_client, "/export", token, {
        "channel": "WHATNOT_CSV", "item_ids": _ids(item), "options": {"listing_type": "NOPE"},
    }, ws.id)
    assert bad.status_code == 400
    start = adapters.WhatnotCsvAdapter().build(
        [service.build_listing(item)], {"starting_bid_pct": "50"}
    )
    assert _csv_rows(start.data)[0]["Starting Price"] == "50.00"


def test_ebay_csv_maps_item_specifics(api_client, unlimited):
    _, ws, token = unlimited
    slab = _item(
        ws, "1881-S Morgan Dollar PCGS MS65", category=CollectionItem.Category.SLAB,
        grading_service=CollectionItem.GradingService.PCGS, cert_number="12345678", grade="MS65",
        metal_type=CollectionItem.MetalType.SILVER, weight_value=Decimal("0.7734"), purity=Decimal("0.9"),
        composition="90% Silver",
    )
    resp = _post(api_client, "/export", token, {"channel": "EBAY_CSV", "item_ids": _ids(slab)}, ws.id)
    assert resp.status_code == 200
    rows = _csv_rows(b"".join(api_client.get(resp.json()["artifact_url"]).streaming_content))
    row = rows[0]
    assert row["C:Year"] == "1921" and row["C:Mint Location"] == "S"
    assert row["C:Certification"] == "PCGS" and row["C:Certification Number"] == "12345678"
    assert row["C:Fineness"] == "0.9" and row["C:Composition"] == "90% Silver"
    assert row["*ConditionID"] == "275000" and row["*Format"] == "FixedPrice" and row["*Duration"] == "GTC"
    assert "|" in row["PicURL"]
    assert row["*StartPrice"] == "100.00" and row["CustomLabel"] == str(slab.id)

    bad = _post(api_client, "/export", token, {
        "channel": "EBAY_CSV", "item_ids": _ids(slab), "options": {"format": "Dutch"},
    }, ws.id)
    assert bad.status_code == 400


def test_ebay_csv_title_truncated_and_condition_ids(unlimited):
    _, ws, _ = unlimited
    long = _item(ws, "X" * 150, category=CollectionItem.Category.BAR)
    raw = _item(ws, "Raw coin")
    art = adapters.EbayCsvAdapter().build(
        [service.build_listing(long), service.build_listing(raw)], {"format": "Chinese", "category_id": "999"}
    )
    rows = _csv_rows(art.data)
    assert len(rows[0]["*Title"]) <= 80
    assert rows[0]["*ConditionID"] == "1000" and rows[1]["*ConditionID"] == "275010"
    assert rows[0]["*Category"] == "999" and rows[0]["*Duration"] == "Days_7"


def test_hibid_zip_requires_dealer_pro_and_contains_images(api_client, user_a, dealer):
    user, ws, token = dealer
    items = [_item(ws, f"Lot coin {n}") for n in range(3)]
    slab = items[0]
    _photo(slab, ItemPhoto.Label.SLAB_LABEL)
    resp = _post(api_client, "/export", token, {"channel": "HIBID_ZIP", "item_ids": _ids(*items)}, ws.id)
    assert resp.status_code == 200, resp.content
    body = resp.json()
    data = b"".join(api_client.get(body["artifact_url"]).streaming_content)
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        names = set(zf.namelist())
        assert {"catalog.csv", "images/lot-0001-obverse.jpg", "images/lot-0001-reverse.jpg",
                "images/lot-0001-slab.jpg", "images/lot-0003-obverse.jpg"} <= names
        rows = _csv_rows(zf.read("catalog.csv"))
        assert [r["Lot Number"] for r in rows] == ["1", "2", "3"]
        assert rows[0]["Image 1"] == "images/lot-0001-obverse.jpg"
        assert rows[0]["Starting Bid"] == "50.00"
        with Image.open(io.BytesIO(zf.read("images/lot-0001-obverse.jpg"))) as img:
            assert img.format == "JPEG"


def test_hibid_zip_warns_on_missing_photos(unlimited):
    _, ws, _ = unlimited
    bare = _item(ws, "No photo coin", photos=False)
    art = adapters.HiBidZipAdapter().build([service.build_listing(bare)], {"start_lot": 10})
    assert any("no photos" in w for w in art.warnings)
    broken = _item(ws, "Broken photo coin", photos=False)
    photo = _photo(broken)
    photo.image.storage.delete(photo.image.name)
    art = adapters.HiBidZipAdapter().build([service.build_listing(ItemPhoto.objects.get(id=photo.id).item)], {})
    assert any("could not read" in w for w in art.warnings)


# ---------------------------------------------------------------------------
# Tier gates
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("tier", [PlanTier.FREE, PlanTier.PLUS])
def test_plus_blocked_from_whatnot_csv(api_client, user_a, tier):
    user, ws, token = user_a
    _tier(user, tier)
    item = _item(ws)
    resp = _post(api_client, "/export", token, {"channel": "WHATNOT_CSV", "item_ids": _ids(item)}, ws.id)
    assert resp.status_code == 402
    body = resp.json()
    assert body["code"] == "PLAN_LIMIT_REACHED" and body["required_tier"] == "UNLIMITED"
    assert ListingExportJob.objects.count() == 0
    assert _post(api_client, "/preview", token, {"channel": "EBAY_CSV", "item_ids": _ids(item)}, ws.id).status_code == 402
    assert _post(api_client, "/pmsforsale", token, {"item_ids": _ids(item), "username": "stacker"}, ws.id).status_code == 402


def test_unlimited_blocked_from_dealer_pro_channels(api_client, unlimited):
    _, ws, token = unlimited
    item = _item(ws)
    for channel in ("HIBID_ZIP", "EBAY_API", "SHOPIFY"):
        body = {"channel": channel, "item_ids": _ids(item)}
        path = "/export" if channel == "HIBID_ZIP" else "/sync"
        resp = _post(api_client, path, token, body, ws.id)
        assert resp.status_code == 402, channel
        assert resp.json()["required_tier"] == "DEALER_PRO"
    resp = _post(api_client, "/connections/ebay/oauth", token, {}, ws.id)
    assert resp.status_code == 402


def test_dedicated_includes_dealer_channels(api_client, user_a):
    user, ws, token = user_a
    _tier(user, PlanTier.DEALER_PRO)
    item = _item(ws)
    assert _post(api_client, "/export", token, {"channel": "HIBID_ZIP", "item_ids": _ids(item)}, ws.id).status_code == 200


def test_tier_enforcement_off_allows_everything(api_client, user_a, settings):
    user, ws, token = user_a
    settings.BILLING_ENFORCE_TIERS = False
    item = _item(ws)
    assert _post(api_client, "/export", token, {"channel": "WHATNOT_CSV", "item_ids": _ids(item)}, ws.id).status_code == 200
    assert _post(api_client, "/export", token, {"channel": "HIBID_ZIP", "item_ids": _ids(item)}, ws.id).status_code == 200


def test_viewer_cannot_export(api_client, unlimited, viewer_user):
    _, ws, _ = unlimited
    _, _, vtoken = viewer_user
    item = _item(ws)
    resp = _post(api_client, "/export", vtoken, {"channel": "WHATNOT_CSV", "item_ids": _ids(item)}, ws.id)
    assert resp.status_code == 403
    assert _get(api_client, "/jobs", vtoken, ws.id).status_code == 403
    # but the channel catalog is readable by any vault member
    assert _get(api_client, "/channels", vtoken, ws.id).status_code == 200


def test_editor_uses_vault_owner_plan(api_client, unlimited, editor_user):
    _, ws, _ = unlimited
    _, _, etoken = editor_user
    item = _item(ws)
    assert _post(api_client, "/export", etoken, {"channel": "WHATNOT_CSV", "item_ids": _ids(item)}, ws.id).status_code == 200


def test_unknown_channel_and_wrong_endpoint(api_client, dealer):
    _, ws, token = dealer
    item = _item(ws)
    assert _post(api_client, "/export", token, {"channel": "NOPE", "item_ids": _ids(item)}, ws.id).status_code == 400
    assert _post(api_client, "/export", token, {"channel": "REDDIT_PMSFORSALE", "item_ids": _ids(item)}, ws.id).status_code == 400
    assert _post(api_client, "/export", token, {"channel": "EBAY_API", "item_ids": _ids(item)}, ws.id).status_code == 400
    assert _post(api_client, "/sync", token, {"channel": "WHATNOT_CSV", "item_ids": _ids(item)}, ws.id).status_code == 400


def test_channels_catalog_reflects_tier(api_client, unlimited):
    _, ws, token = unlimited
    body = _get(api_client, "/channels", token, ws.id).json()
    by_code = {c["code"]: c for c in body["channels"]}
    assert by_code["WHATNOT_CSV"]["accessible"] is True
    assert by_code["REDDIT_PMSFORSALE"]["accessible"] is True
    assert by_code["HIBID_ZIP"]["accessible"] is False and by_code["HIBID_ZIP"]["min_tier"] == "DEALER_PRO"
    assert by_code["EBAY_API"]["connected"] is False and by_code["WHATNOT_CSV"]["connected"] is None
    assert "USPS_PM_INSURED" in body["shipping_presets"] and "ZELLE" in body["payment_presets"]


# ---------------------------------------------------------------------------
# Selection validation, holds
# ---------------------------------------------------------------------------


def test_export_selection_validation(api_client, unlimited, user_b):
    _, ws, token = unlimited
    _, ws_b, _ = user_b
    mine = _item(ws)
    foreign = _item(ws_b, "Not mine")
    sold = _item(ws, "Sold coin", status=CollectionItem.Status.SOLD)
    memo = _item(ws, "Memo coin", ownership_type=CollectionItem.OwnershipType.MEMO_OUT)

    def go(ids):
        return _post(api_client, "/export", token, {"channel": "WHATNOT_CSV", "item_ids": ids}, ws.id)

    assert go([]).status_code == 400
    assert go(_ids(mine, foreign)).status_code == 400
    assert go(_ids(sold)).status_code == 400
    assert go(_ids(memo)).status_code == 400
    assert go(_ids(mine, mine)).json()["row_count"] == 1  # duplicates collapse
    too_many = [str(uuid4()) for _ in range(service.MAX_EXPORT_ITEMS + 1)]
    assert go(too_many).status_code == 400


def test_police_hold_blocks_export_unless_owner_override(api_client, unlimited, editor_user):
    _, ws, token = unlimited
    _, _, etoken = editor_user
    held = _item(ws, "Held coin", hold_until=timezone.now() + timedelta(days=3))
    body = {"channel": "WHATNOT_CSV", "item_ids": _ids(held)}
    resp = _post(api_client, "/export", token, body, ws.id)
    assert resp.status_code == 409 and resp.json()["code"] == "HOLD_PERIOD_ACTIVE"
    resp = _post(api_client, "/export", etoken, {**body, "hold_override_reason": "Cleared by officer"}, ws.id)
    assert resp.status_code == 403
    resp = _post(api_client, "/export", token, {**body, "hold_override_reason": "Cleared by officer"}, ws.id)
    assert resp.status_code == 200


# ---------------------------------------------------------------------------
# Fee / net-profit preview
# ---------------------------------------------------------------------------


def test_fee_preview_math(api_client, unlimited):
    _, ws, token = unlimited
    item = _item(ws, market_value_unit=Decimal("100.00"), purchase_price=Decimal("50.00"))
    no_cost = _item(ws, "No cost basis", purchase_price=None)

    def preview(channel, **extra):
        return _post(api_client, "/preview", token, {"channel": channel, "item_ids": _ids(item), **extra}, ws.id).json()

    ebay = preview("EBAY_CSV")
    line = ebay["items"][0]
    assert Decimal(line["fee"]) == Decimal("13.55") and Decimal(line["net_proceeds"]) == Decimal("86.45")
    assert Decimal(line["net_profit"]) == Decimal("36.45")
    assert Decimal(ebay["totals"]["net_profit"]) == Decimal("36.45")
    whatnot = preview("WHATNOT_CSV")["items"][0]
    assert Decimal(whatnot["fee"]) == Decimal("6.90")
    reddit = preview("REDDIT_PMSFORSALE")["items"][0]
    assert Decimal(reddit["fee"]) == Decimal("0.00") and Decimal(reddit["net_profit"]) == Decimal("50.00")
    over = preview("EBAY_CSV", price_overrides={str(item.id): "200"}, fee_pct_override="10")
    assert Decimal(over["items"][0]["fee"]) == Decimal("20.30")
    mixed = _post(api_client, "/preview", token, {"channel": "WHATNOT_CSV", "item_ids": _ids(item, no_cost)}, ws.id).json()
    assert mixed["totals"]["net_profit"] is None and mixed["items"][1]["net_profit"] is None
    assert channels.estimate_fee(channels.CHANNELS["EBAY_CSV"], Decimal("0")) == Decimal("0.00")


def test_unit_price_falls_back_to_melt(unlimited):
    _, ws, _ = unlimited
    melt_only = _item(ws, market_value_unit=Decimal("0"), melt_value_unit=Decimal("25.50"))
    assert service.build_listing(melt_only).price == Decimal("25.50")
    assert service.build_listing(melt_only, price_override=Decimal("-3")).price == Decimal("0.00")


# ---------------------------------------------------------------------------
# r/pmsforsale + proof watermark
# ---------------------------------------------------------------------------


def test_pmsforsale_markdown_and_proof(api_client, unlimited):
    _, ws, token = unlimited
    SpotPriceSnapshot.objects.create(metal_type="SILVER", price_usd_per_troy_oz=Decimal("30.0000"))
    items = [_eagle(ws, title=f"2024 ASE | Tube {n}") for n in range(5)]
    resp = _post(api_client, "/pmsforsale/", token, {
        "item_ids": _ids(*items), "username": "u/Stack_Master", "shipping_preset": "FREE_OVER_100",
        "payment_presets": ["ZELLE", "CASHAPP"], "notes": "Comment before PM.",
    }, ws.id)
    assert resp.status_code == 200, resp.content
    body = resp.json()
    md = body["result"]["markdown"]
    today = timezone.localdate().isoformat()
    assert f"u/Stack_Master - {today}" in md
    assert md.count("\n| ") >= 5 + 1
    assert "2024 ASE \\| Tube 0" in md  # pipes escaped, table stays intact
    assert "Silver $30.00/ozt" in md
    assert "$40.00" in md and "$29.97" in md  # price and melt (0.999 ozt * $30)
    assert "free USPS Priority Mail" in md and "Zelle, Cash App" in md
    assert body["result"]["username"] == "Stack_Master" and body["result"]["date"] == today
    assert "proof_image_path" not in body["result"]

    proof = api_client.get(body["proof_image_url"])
    assert proof.status_code == 200
    png = b"".join(proof.streaming_content)
    assert png.startswith(b"\x89PNG")
    with Image.open(io.BytesIO(png)) as img:
        assert img.width <= 1600 and img.height > 0
    job = ListingExportJob.objects.get(id=body["id"])
    assert job.artifact_path.endswith("pmsforsale-post.md")
    md_file = b"".join(api_client.get(body["artifact_url"]).streaming_content).decode()
    assert md_file == md


def test_pmsforsale_validation_and_options(api_client, unlimited):
    _, ws, token = unlimited
    item = _item(ws, photos=False)
    base = {"item_ids": _ids(item), "username": "valid_user"}

    def go(**kw):
        return _post(api_client, "/pmsforsale", token, {**base, **kw}, ws.id)

    assert go(username="x").status_code == 400
    assert go(username="has space").status_code == 400
    assert go(shipping_preset="WARP").status_code == 400
    assert go(payment_presets=["BARTER"]).status_code == 400
    ok = go()
    assert ok.status_code == 200
    assert ok.json()["proof_image_url"] == ""
    assert any("No readable photos" in w for w in ok.json()["result"]["warnings"])
    assert go(include_proof=False).json()["proof_image_url"] == ""
    assert go(proof_photo_id=str(uuid4())).status_code == 400


def test_pmsforsale_proof_photo_selection(api_client, unlimited, user_b):
    _, ws, token = unlimited
    _, ws_b, _ = user_b
    item = _item(ws)
    other = _item(ws_b, "Other vault")
    extra = _photo(item, ItemPhoto.Label.OTHER, color=(250, 10, 10))
    ok = _post(api_client, "/pmsforsale", token, {
        "item_ids": _ids(item), "username": "valid_user", "proof_photo_id": str(extra.id),
    }, ws.id)
    assert ok.status_code == 200 and ok.json()["proof_image_url"]
    foreign = other.photos.first()
    bad = _post(api_client, "/pmsforsale", token, {
        "item_ids": _ids(item), "username": "valid_user", "proof_photo_id": str(foreign.id),
    }, ws.id)
    assert bad.status_code == 400


def test_reddit_username_normalization():
    assert adapters.normalize_reddit_username("/u/Some_Name") == "Some_Name"
    assert adapters.normalize_reddit_username("@abc") == "abc"
    with pytest.raises(ValueError):
        adapters.normalize_reddit_username("")
    assert adapters.md_escape("a|b *c*\nd") == "a\\|b \\*c\\* d"


def test_reddit_melt_fallbacks(unlimited):
    _, ws, _ = unlimited
    cached = _eagle(ws, melt_value_unit=Decimal("28.00"))
    rec = service.build_listing(cached)
    assert adapters._melt_for(rec, {}) == Decimal("28.00")
    plain = service.build_listing(_item(ws))
    assert adapters._melt_for(plain, {"SILVER": Decimal("30")}) is None
    art = adapters.RedditPmsforsaleAdapter().build([plain, rec], {"username": "abcde", "today": date(2026, 12, 3)})
    assert "2026-12-03" in art.extra["markdown"]
    assert "[USA] [H] 2 items" in art.extra["post_title"]


def test_proof_watermark_bands_and_text():
    src = Image.new("RGB", (800, 600), (255, 255, 255))
    png = compose_proof_image([src], "Stack_Master", date(2026, 12, 3))
    with Image.open(io.BytesIO(png)) as out:
        assert out.size == (800, 600)
        px = out.convert("RGB")
        top_mid = px.getpixel((400, 150))
        assert top_mid == (255, 255, 255)  # photo area untouched away from the corner stamp
        banner = px.getpixel((5, 595))
        assert max(banner) < 140  # semi-transparent dark banner over the white photo
        bright_in_band = [
            px.getpixel((x, y)) for x in range(0, 800, 2) for y in range(540, 600, 2)
            if min(px.getpixel((x, y))) > 200
        ]
        assert bright_in_band, "banner text pixels should be rendered over the dark band"
    assert proof_label("abc", date(2026, 12, 3)) == "u/abc  \u2022  2026-12-03"


def test_proof_collage_and_limits():
    imgs = [Image.new("RGBA", (500, 700), (10 * i, 80, 160, 255)) for i in range(5)]
    png = compose_proof_image(imgs, "abc", date(2026, 1, 2))
    with Image.open(io.BytesIO(png)) as out:
        assert out.width <= 1600 and out.height >= 640
    with pytest.raises(ValueError):
        compose_proof_image([], "abc", date(2026, 1, 2))
    wide = Image.new("RGB", (4000, 100), (1, 2, 3))
    with Image.open(io.BytesIO(compose_proof_image([wide], "abc", date(2026, 1, 2)))) as out:
        assert out.width == 1600


def test_font_fallback_to_default(monkeypatch):
    from apps.syndication import proof

    monkeypatch.setattr(proof, "_FONT_CANDIDATES", ("/nonexistent/font.ttf",))
    assert proof._load_font(20) is not None


# ---------------------------------------------------------------------------
# Jobs
# ---------------------------------------------------------------------------


def test_jobs_listing_scoped_to_workspace(api_client, unlimited, user_b):
    user_b_user, ws_b, tok_b = user_b
    _, ws, token = unlimited
    _tier(user_b_user, PlanTier.UNLIMITED)
    item = _item(ws)
    created = _post(api_client, "/export", token, {"channel": "EBAY_CSV", "item_ids": _ids(item)}, ws.id).json()
    jobs = _get(api_client, "/jobs?limit=5", token, ws.id).json()
    assert [j["id"] for j in jobs] == [created["id"]]
    assert _get(api_client, f"/jobs/{created['id']}", token, ws.id).json()["channel"] == "EBAY_CSV"
    assert _get(api_client, f"/jobs/{created['id']}", tok_b, ws_b.id).status_code == 404
    assert _get(api_client, "/jobs", tok_b, ws_b.id).json() == []


# ---------------------------------------------------------------------------
# OAuth connections
# ---------------------------------------------------------------------------


def test_connection_encrypts_tokens_and_hides_them(user_a, settings):
    user, ws, _ = user_a
    conn = ChannelConnection.objects.create(workspace=ws, channel="EBAY")
    assert conn.get_tokens() == {}
    conn.set_tokens({"access_token": "SECRET-ACCESS", "refresh_token": "SECRET-REFRESH"})
    conn.save()
    raw = ChannelConnection.objects.get(id=conn.id).encrypted_tokens
    assert "SECRET" not in raw
    assert conn.get_tokens()["refresh_token"] == "SECRET-REFRESH"
    conn.encrypted_tokens = "not-a-fernet-token"
    assert conn.get_tokens() == {}
    conn.encrypted_tokens = ""
    conn.set_tokens({})  # empty dict still encrypts
    assert conn.get_tokens() == {}


def test_ebay_oauth_start_and_complete(api_client, dealer, oauth_settings, monkeypatch):
    user, ws, token = dealer
    start = _post(api_client, "/connections/ebay/oauth/", token, {}, ws.id)
    assert start.status_code == 200
    out = start.json()
    assert out["authorize_url"].startswith("https://auth.ebay.com/oauth2/authorize?")
    assert "client_id=ebay-client" in out["authorize_url"] and "redirect_uri=Stackers-RuName" in out["authorize_url"]

    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = request.content.decode()
        seen["auth"] = request.headers["authorization"]
        return httpx.Response(200, json={
            "access_token": "AT-1", "refresh_token": "RT-1", "expires_in": 7200, "refresh_token_expires_in": 47304000,
        })

    _mock_http(monkeypatch, handler)
    done = _post(api_client, "/connections/ebay/oauth", token, {"code": "auth-code", "state": out["state"]}, ws.id)
    assert done.status_code == 200, done.content
    conn_json = done.json()["connection"]
    assert conn_json["channel"] == "EBAY" and conn_json["status"] == "ACTIVE"
    assert "token" not in json.dumps(conn_json).lower()
    assert "grant_type=authorization_code" in seen["body"] and "code=auth-code" in seen["body"]
    assert seen["auth"].startswith("Basic ")
    conn = ChannelConnection.objects.get(id=conn_json["id"])
    assert "AT-1" not in conn.encrypted_tokens and conn.get_tokens()["refresh_token"] == "RT-1"
    assert conn.access_expires_at is not None and conn.connected_by_id == user.id
    assert [c["id"] for c in _get(api_client, "/connections", token, ws.id).json()] == [conn_json["id"]]
    listed = _get(api_client, "/channels", token, ws.id).json()["channels"]
    assert {c["code"]: c["connected"] for c in listed}["EBAY_API"] is True


def test_oauth_state_validation(api_client, dealer, user_b, oauth_settings, monkeypatch):
    user, ws, token = dealer
    started = _post(api_client, "/connections/ebay/oauth", token, {}, ws.id).json()
    _mock_http(monkeypatch, lambda r: httpx.Response(200, json={"access_token": "a", "refresh_token": "r"}))
    assert _post(api_client, "/connections/ebay/oauth", token, {"code": "c"}, ws.id).status_code == 400
    assert _post(api_client, "/connections/ebay/oauth", token, {"code": "c", "state": "forged"}, ws.id).status_code == 400
    # a Shopify-channel state cannot be replayed against eBay
    shopify_state = _post(api_client, "/connections/shopify/oauth", token, {"shop_domain": "my-shop.myshopify.com"}, ws.id).json()["state"]
    assert _post(api_client, "/connections/ebay/oauth", token, {"code": "c", "state": shopify_state}, ws.id).status_code == 400
    # a state minted for another user cannot be completed by this user
    other_user, ws_b, tok_b = user_b
    _tier(other_user, PlanTier.DEALER_PRO)
    stolen = _post(api_client, "/connections/ebay/oauth", tok_b, {}, ws_b.id).json()["state"]
    assert _post(api_client, "/connections/ebay/oauth", token, {"code": "c", "state": stolen}, ws.id).status_code == 400
    with patch("apps.syndication.clients.OAUTH_STATE_MAX_AGE_SECONDS", -1):
        assert _post(api_client, "/connections/ebay/oauth", token, {"code": "c", "state": started["state"]}, ws.id).status_code == 400


def test_oauth_requires_owner_and_known_channel_and_config(api_client, dealer, editor_user, settings):
    _, ws, token = dealer
    _, _, etoken = editor_user
    assert _post(api_client, "/connections/ebay/oauth", etoken, {}, ws.id).status_code == 403
    assert _post(api_client, "/connections/etsy/oauth", token, {}, ws.id).status_code == 404
    settings.EBAY_OAUTH_CLIENT_ID = settings.EBAY_OAUTH_CLIENT_SECRET = settings.EBAY_OAUTH_RU_NAME = ""
    settings.SHOPIFY_APP_CLIENT_ID = ""
    assert _post(api_client, "/connections/ebay/oauth", token, {}, ws.id).status_code == 503
    assert _post(api_client, "/connections/shopify/oauth", token, {"shop_domain": "a.myshopify.com"}, ws.id).status_code == 503


def test_ebay_credentials_fall_back_to_vault_provider_credentials(dealer, settings):
    _, ws, _ = dealer
    settings.EBAY_OAUTH_CLIENT_ID = settings.EBAY_OAUTH_CLIENT_SECRET = ""
    settings.EBAY_OAUTH_RU_NAME = "RuName"
    for provider, value in (
        (ProviderCredential.Provider.EBAY_CLIENT_ID, "vault-id"),
        (ProviderCredential.Provider.EBAY_CLIENT_SECRET, "vault-secret"),
    ):
        cred = ProviderCredential(workspace=ws, provider=provider)
        cred.set_secret(value)
        cred.save()
    assert clients.ebay_app_credentials(ws) == ("vault-id", "vault-secret")


def test_shopify_oauth_flow_and_domain_validation(api_client, dealer, oauth_settings, monkeypatch):
    _, ws, token = dealer
    for bad in ("", "evil.com", "http://127.0.0.1", "a.myshopify.com.evil.com", "internal.local/x"):
        assert _post(api_client, "/connections/shopify/oauth", token, {"shop_domain": bad}, ws.id).status_code == 400, bad
    out = _post(api_client, "/connections/shopify/oauth", token, {"shop_domain": "https://My-Shop.myshopify.com/"}, ws.id).json()
    assert out["authorize_url"].startswith("https://my-shop.myshopify.com/admin/oauth/authorize?")
    assert "client_id=shop-client" in out["authorize_url"] and "write_products" in out["authorize_url"]

    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["json"] = json.loads(request.content)
        return httpx.Response(200, json={"access_token": "shpat_123", "scope": "write_products"})

    _mock_http(monkeypatch, handler)
    mismatch = _post(api_client, "/connections/shopify/oauth", token, {
        "code": "c", "state": out["state"], "shop_domain": "other.myshopify.com"}, ws.id)
    assert mismatch.status_code == 400
    done = _post(api_client, "/connections/shopify/oauth", token, {"code": "c", "state": out["state"]}, ws.id)
    assert done.status_code == 200, done.content
    assert seen["url"] == "https://my-shop.myshopify.com/admin/oauth/access_token"
    assert seen["json"]["client_secret"] == "shop-secret" and seen["json"]["code"] == "c"
    conn = ChannelConnection.objects.get(workspace=ws, channel="SHOPIFY")
    assert conn.shop_domain == "my-shop.myshopify.com" and conn.get_tokens()["access_token"] == "shpat_123"
    assert "shpat" not in conn.encrypted_tokens


def test_oauth_exchange_failures(api_client, dealer, oauth_settings, monkeypatch):
    _, ws, token = dealer
    state = _post(api_client, "/connections/ebay/oauth", token, {}, ws.id).json()["state"]
    _mock_http(monkeypatch, lambda r: httpx.Response(400, json={"error_description": "bad code"}))
    resp = _post(api_client, "/connections/ebay/oauth", token, {"code": "x", "state": state}, ws.id)
    assert resp.status_code == 502 and "bad code" in resp.json()["detail"]
    _mock_http(monkeypatch, lambda r: httpx.Response(200, json={"access_token": "a"}))
    assert _post(api_client, "/connections/ebay/oauth", token, {"code": "x", "state": state}, ws.id).status_code == 502
    sstate = _post(api_client, "/connections/shopify/oauth", token, {"shop_domain": "a.myshopify.com"}, ws.id).json()["state"]
    _mock_http(monkeypatch, lambda r: httpx.Response(200, json={}))
    assert _post(api_client, "/connections/shopify/oauth", token, {"code": "x", "state": sstate}, ws.id).status_code == 502
    with pytest.raises(ValueError):
        clients.start_oauth(ws, ws.owner, "ETSY")
    with pytest.raises(ValueError):
        clients.complete_oauth(ws, ws.owner, "ETSY", code="c", state=clients.make_oauth_state(ws, ws.owner, "ETSY"))


def test_connection_config_patch_and_delete(api_client, dealer, editor_user):
    _, ws, token = dealer
    _, _, etoken = editor_user
    conn = ChannelConnection.objects.create(workspace=ws, channel="EBAY")
    ok = _patch(api_client, f"/connections/{conn.id}", token, {"config": {
        "fulfillment_policy_id": "FP-1", "merchant_location_key": "main"}})
    assert ok.status_code == 200 and ok.json()["config"]["fulfillment_policy_id"] == "FP-1"
    cleared = _patch(api_client, f"/connections/{conn.id}", token, {"config": {"fulfillment_policy_id": ""}}).json()
    assert "fulfillment_policy_id" not in cleared["config"]
    assert _patch(api_client, f"/connections/{conn.id}", token, {"config": {"hack": "1"}}).status_code == 400
    assert _patch(api_client, f"/connections/{conn.id}", token, {"config": {"category_id": "a b;"}}).status_code == 400
    assert _patch(api_client, f"/connections/{conn.id}", etoken, {"config": {}}, ws.id).status_code == 403
    assert _delete(api_client, f"/connections/{conn.id}", etoken, ws.id).status_code == 403
    assert _delete(api_client, f"/connections/{conn.id}", token).status_code == 204
    assert not ChannelConnection.objects.filter(id=conn.id).exists()


# ---------------------------------------------------------------------------
# Token refresh + backoff
# ---------------------------------------------------------------------------


def _ebay_conn(ws, *, expired=False, **kw):
    conn = ChannelConnection.objects.create(
        workspace=ws, channel="EBAY",
        access_expires_at=timezone.now() + (timedelta(minutes=-5) if expired else timedelta(hours=1)), **kw,
    )
    conn.set_tokens({"access_token": "AT-old", "refresh_token": "RT-1"})
    conn.save()
    return conn


def test_ebay_token_refresh_when_expired(dealer, oauth_settings, monkeypatch):
    _, ws, _ = dealer
    fresh = _ebay_conn(ws)
    assert clients.get_access_token(fresh) == "AT-old"  # still valid: no network call

    conn = ChannelConnection.objects.get(id=fresh.id)
    conn.access_expires_at = timezone.now() - timedelta(minutes=1)
    conn.save()
    calls = []

    def handler(request):
        calls.append(request.content.decode())
        return httpx.Response(200, json={"access_token": "AT-new", "expires_in": 7200})

    _mock_http(monkeypatch, handler)
    assert clients.get_access_token(conn) == "AT-new"
    assert "grant_type=refresh_token" in calls[0] and "refresh_token=RT-1" in calls[0]
    conn.refresh_from_db()
    assert conn.get_tokens() == {**conn.get_tokens(), "access_token": "AT-new", "refresh_token": "RT-1"}
    assert conn.access_expires_at > timezone.now() + timedelta(hours=1)


def test_ebay_token_refresh_rejected_marks_needs_reauth(dealer, oauth_settings, monkeypatch):
    _, ws, _ = dealer
    conn = _ebay_conn(ws, expired=True)
    _mock_http(monkeypatch, lambda r: httpx.Response(400, json={"error": "invalid_grant"}))
    with pytest.raises(clients.ChannelApiError):
        clients.get_access_token(conn)
    conn.refresh_from_db()
    assert conn.status == ChannelConnection.Status.NEEDS_REAUTH and conn.last_error
    no_refresh = ChannelConnection.objects.create(workspace=ws, channel="SHOPIFY", shop_domain="a.myshopify.com")
    with pytest.raises(clients.ChannelApiError):
        clients.get_access_token(no_refresh)
    ebay_empty = ChannelConnection.objects.create(workspace=ws, channel="EBAY", shop_domain="x")
    with pytest.raises(clients.ChannelApiError):
        clients.get_access_token(ebay_empty)
    revoked = ChannelConnection.objects.create(
        workspace=ws, channel="SHOPIFY", shop_domain="b.myshopify.com", status="REVOKED")
    with pytest.raises(clients.ChannelApiError):
        clients.get_access_token(revoked)
    _mock_http(monkeypatch, lambda r: httpx.Response(200, json={}))
    conn.status = "ACTIVE"
    with pytest.raises(clients.ChannelApiError):
        clients.refresh_ebay_token(conn)


def test_request_backoff_on_429_and_5xx():
    attempts = []

    def handler(request):
        attempts.append(1)
        if len(attempts) == 1:
            return httpx.Response(429, headers={"Retry-After": "2"})
        if len(attempts) == 2:
            return httpx.Response(503)
        return httpx.Response(200, json={"ok": True})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with patch("apps.syndication.clients.time.sleep") as sleeper:
        resp = clients.request_with_backoff(client, "GET", "https://api.ebay.com/x")
    assert resp.status_code == 200 and len(attempts) == 3
    assert [c.args[0] for c in sleeper.call_args_list] == [2.0, 2.0]  # Retry-After, then 2**1

    always = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500)))
    with patch("apps.syndication.clients.time.sleep"):
        assert clients.request_with_backoff(always, "GET", "https://api.ebay.com/x", retries=2).status_code == 500

    def boom(request):
        raise httpx.ConnectError("down")

    failing = httpx.Client(transport=httpx.MockTransport(boom))
    with patch("apps.syndication.clients.time.sleep"), pytest.raises(clients.ChannelApiError):
        clients.request_with_backoff(failing, "GET", "https://api.ebay.com/x", retries=2)


def test_raise_for_formats_errors():
    for payload in ({"errors": [{"message": "bad sku"}]}, {"errors": "oops"}, {"errors": {"title": "x"}}, {}):
        with pytest.raises(clients.ChannelApiError):
            clients._raise_for(httpx.Response(422, json=payload), "Shopify create")
    with pytest.raises(clients.ChannelApiError):
        clients._raise_for(httpx.Response(500, content=b"not json"), "x")
    clients._raise_for(httpx.Response(204), "ok")
    assert clients._json(httpx.Response(200, json=[1])) == {}


# ---------------------------------------------------------------------------
# eBay API sync
# ---------------------------------------------------------------------------


class EbayServer:
    """Tiny stateful fake of the eBay Sell Inventory API."""

    def __init__(self, *, offers=None, fail_inventory=False):
        self.calls: list[tuple[str, str, dict | None]] = []
        self.offers = offers or []
        self.fail_inventory = fail_inventory

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        path = request.url.path
        self.calls.append((request.method, path, body))
        if path.startswith("/sell/inventory/v1/inventory_item/"):
            if self.fail_inventory:
                return httpx.Response(400, json={"errors": [{"message": "Invalid aspect"}]})
            return httpx.Response(204)
        if path == "/sell/inventory/v1/offer" and request.method == "GET":
            if not self.offers:
                return httpx.Response(404)
            return httpx.Response(200, json={"offers": self.offers})
        if path == "/sell/inventory/v1/offer" and request.method == "POST":
            return httpx.Response(201, json={"offerId": "OFFER-1"})
        if path.endswith("/publish"):
            return httpx.Response(200, json={"listingId": "LISTING-9"})
        if path.startswith("/sell/inventory/v1/offer/") and request.method == "GET":
            return httpx.Response(200, json={"offerId": "OFFER-1", "status": "PUBLISHED", "sku": "x",
                                             "pricingSummary": {"price": {"value": "1.00", "currency": "USD"}}})
        if path.startswith("/sell/inventory/v1/offer/") and request.method == "PUT":
            return httpx.Response(204)
        return httpx.Response(404)


def _graded_morgan(ws):
    return _item(
        ws, "1881-S Morgan Dollar PCGS MS65", category=CollectionItem.Category.SLAB,
        grading_service=CollectionItem.GradingService.PCGS, cert_number="87654321", grade="MS65",
        year="1881", mint_mark="S",
    )


def test_ebay_api_push_maps_graded_specifics_and_publishes(api_client, dealer, monkeypatch, oauth_settings):
    _, ws, token = dealer
    conn = _ebay_conn(ws, config={
        "fulfillment_policy_id": "F1", "payment_policy_id": "P1", "return_policy_id": "R1",
        "merchant_location_key": "loc-1",
    })
    morgan = _graded_morgan(ws)
    server = EbayServer()
    _mock_http(monkeypatch, server)
    resp = _post(api_client, "/sync/", token, {"channel": "EBAY_API", "item_ids": _ids(morgan)}, ws.id)
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert body["status"] == "COMPLETED" and body["results"][0]["status"] == "OK"
    assert body["results"][0]["external_id"] == "LISTING-9"

    put = next(c for c in server.calls if c[0] == "PUT" and "inventory_item" in c[1])
    product = put[2]["product"]
    assert product["aspects"]["Certification"] == ["PCGS"]
    assert product["aspects"]["Certification Number"] == ["87654321"]
    assert product["aspects"]["Year"] == ["1881"] and product["aspects"]["Mint Location"] == ["S"]
    assert product["imageUrls"] and product["imageUrls"][0].startswith("http")
    assert put[2]["availability"]["shipToLocationAvailability"]["quantity"] == 1
    offer = next(c for c in server.calls if c[0] == "POST" and c[1] == "/sell/inventory/v1/offer")[2]
    assert offer["pricingSummary"]["price"]["value"] == "100.00" and offer["sku"] == str(morgan.id)
    assert offer["listingPolicies"]["fulfillmentPolicyId"] == "F1" and offer["merchantLocationKey"] == "loc-1"
    assert offer["categoryId"] == "11116"

    link = ChannelListingLink.objects.get(item=morgan)
    assert (link.external_id, link.external_offer_id, link.connection_id) == ("LISTING-9", "OFFER-1", conn.id)
    assert link.last_synced_price == Decimal("100.00") and link.status == "ACTIVE" and link.last_synced_at

    # Re-pushing updates the existing offer and does not publish again.
    server.calls.clear()
    again = _post(api_client, "/sync", token, {
        "channel": "EBAY_API", "item_ids": _ids(morgan), "price_overrides": {str(morgan.id): "125.50"}}, ws.id)
    assert again.status_code == 200
    methods = [(m, p) for m, p, _ in server.calls]
    assert ("PUT", "/sell/inventory/v1/offer/OFFER-1") in methods
    assert not any(p.endswith("/publish") for _, p in methods)
    assert ChannelListingLink.objects.get(item=morgan).asking_price == Decimal("125.50")
    # links API
    links = _get(api_client, f"/links?item_id={morgan.id}", token, ws.id).json()
    assert len(links) == 1 and links[0]["external_id"] == "LISTING-9"


def test_ebay_api_draft_offer_without_policies_and_existing_offer_lookup(api_client, dealer, monkeypatch, oauth_settings):
    _, ws, token = dealer
    _ebay_conn(ws)
    item = _item(ws, "Raw Morgan")
    server = EbayServer(offers=[{"offerId": "OFFER-EXIST"}])
    _mock_http(monkeypatch, server)
    resp = _post(api_client, "/sync", token, {"channel": "EBAY_API", "item_ids": _ids(item)}, ws.id)
    result = resp.json()["results"][0]
    assert result["status"] == "OK" and "Draft offer" in result["message"]
    assert ChannelListingLink.objects.get(item=item).external_offer_id == "OFFER-EXIST"
    assert any(m == "PUT" and p.endswith("/offer/OFFER-EXIST") for m, p, _ in server.calls)
    assert not any(p.endswith("/publish") for _, p, _ in server.calls)


def test_ebay_api_errors_are_per_item(api_client, dealer, monkeypatch, oauth_settings):
    _, ws, token = dealer
    _ebay_conn(ws)
    item = _item(ws)
    server = EbayServer(fail_inventory=True)
    _mock_http(monkeypatch, server)
    resp = _post(api_client, "/sync", token, {"channel": "EBAY_API", "item_ids": _ids(item)}, ws.id).json()
    assert resp["status"] == "FAILED" and "Invalid aspect" in resp["results"][0]["error"]
    job = ListingExportJob.objects.get(id=resp["job_id"])
    assert job.error and job.row_count == 0
    # existing link flips to ERROR on failure
    conn = ChannelConnection.objects.get(workspace=ws)
    ChannelListingLink.objects.create(workspace=ws, item=item, connection=conn, channel="EBAY", external_id="L1")
    _post(api_client, "/sync", token, {"channel": "EBAY_API", "item_ids": _ids(item)}, ws.id)
    link = ChannelListingLink.objects.get(item=item)
    assert link.status == "ERROR" and "Invalid aspect" in link.last_error


def test_sync_partial_status_and_missing_connection(api_client, dealer, monkeypatch, oauth_settings):
    _, ws, token = dealer
    item_a, item_b = _item(ws, "A"), _item(ws, "B")
    resp = _post(api_client, "/sync", token, {"channel": "EBAY_API", "item_ids": _ids(item_a)}, ws.id)
    assert resp.status_code == 409 and "Connect your eBay" in resp.json()["detail"]

    _ebay_conn(ws)

    class Flaky(EbayServer):
        def __call__(self, request):
            if "inventory_item" in request.url.path and str(item_b.id) in request.url.path:
                return httpx.Response(400, json={"errors": [{"message": "nope"}]})
            return super().__call__(request)

    _mock_http(monkeypatch, Flaky())
    out = _post(api_client, "/sync", token, {"channel": "EBAY_API", "item_ids": _ids(item_a, item_b)}, ws.id).json()
    assert out["status"] == "PARTIAL"
    assert sorted(r["status"] for r in out["results"]) == ["ERROR", "OK"]


def test_sync_validation(api_client, dealer, monkeypatch, oauth_settings):
    _, ws, token = dealer
    conn = _ebay_conn(ws)
    item = _item(ws)
    base = {"channel": "EBAY_API", "item_ids": _ids(item)}
    assert _post(api_client, "/sync", token, {**base, "pricing_mode": "BOGUS"}, ws.id).status_code == 400
    assert _post(api_client, "/sync", token, {**base, "min_price_delta_pct": "150"}, ws.id).status_code == 400
    too_many = [str(uuid4()) for _ in range(service.MAX_SYNC_ITEMS + 1)]
    assert _post(api_client, "/sync", token, {**base, "item_ids": too_many}, ws.id).status_code == 400
    assert _post(api_client, "/sync", token, {**base, "connection_id": str(uuid4())}, ws.id).status_code == 409
    held = _item(ws, "Held", hold_until=timezone.now() + timedelta(days=1))
    assert _post(api_client, "/sync", token, {**base, "item_ids": _ids(held)}, ws.id).status_code == 409
    # eBay forces FIXED even if spot pricing is requested
    _mock_http(monkeypatch, EbayServer())
    ok = _post(api_client, "/sync", token, {**base, "pricing_mode": "SPOT_PLUS_PREMIUM", "connection_id": str(conn.id)}, ws.id)
    assert ok.status_code == 200
    assert ChannelListingLink.objects.get(item=item).pricing_mode == "FIXED"


# ---------------------------------------------------------------------------
# Shopify sync + spot-pegged pricing
# ---------------------------------------------------------------------------


def _shopify_conn(ws, domain="my-shop.myshopify.com"):
    conn = ChannelConnection.objects.create(workspace=ws, channel="SHOPIFY", shop_domain=domain)
    conn.set_tokens({"access_token": "shpat_abc"})
    conn.save()
    return conn


class ShopifyServer:
    def __init__(self, fail_price=False, inventory_status=200):
        self.calls: list[tuple[str, str, dict | None]] = []
        self.headers: list[str] = []
        self.fail_price = fail_price
        self.inventory_status = inventory_status
        self.locations: list[dict] = [{"id": 777}]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        path = request.url.path.replace("/admin/api/2025-01", "")
        self.calls.append((request.method, path, body))
        self.headers.append(request.headers.get("x-shopify-access-token", ""))
        assert request.url.host == "my-shop.myshopify.com"
        if path == "/products.json" and request.method == "POST":
            return httpx.Response(201, json={"product": {
                "id": 555, "variants": [{"id": 666, "inventory_item_id": 888}]}})
        if path.startswith("/products/") and request.method == "PUT":
            return httpx.Response(200, json={"product": {"id": 555}})
        if path == "/locations.json":
            return httpx.Response(200, json={"locations": self.locations})
        if path == "/inventory_levels/set.json":
            return httpx.Response(self.inventory_status, json={})
        if path.startswith("/variants/") and request.method == "PUT":
            if self.fail_price:
                return httpx.Response(422, json={"errors": {"price": ["invalid"]}})
            return httpx.Response(200, json={"variant": {"id": 666}})
        return httpx.Response(404)


def test_shopify_push_creates_product_with_metafields(api_client, dealer, monkeypatch, oauth_settings):
    _, ws, token = dealer
    conn = _shopify_conn(ws)
    morgan = _graded_morgan(ws)
    morgan.tags = ["morgan", "silver"]
    morgan.save()
    server = ShopifyServer()
    _mock_http(monkeypatch, server)
    resp = _post(api_client, "/sync", token, {"channel": "SHOPIFY", "item_ids": _ids(morgan)}, ws.id)
    assert resp.status_code == 200, resp.content
    assert resp.json()["results"][0]["external_id"] == "555"
    product = next(c for c in server.calls if c[1] == "/products.json")[2]["product"]
    metafields = {m["key"]: m["value"] for m in product["metafields"]}
    assert metafields["certification"] == "PCGS" and metafields["certification_number"] == "87654321"
    assert metafields["year"] == "1881" and all(m["namespace"] == "stackers" for m in product["metafields"])
    assert product["variants"][0]["price"] == "100.00" and product["variants"][0]["sku"] == str(morgan.id)
    assert product["images"] and product["tags"] == "morgan, silver"
    assert set(server.headers) == {"shpat_abc"}
    assert ("POST", "/inventory_levels/set.json") in [(m, p) for m, p, _ in server.calls]
    link = ChannelListingLink.objects.get(item=morgan)
    assert (link.external_id, link.external_variant_id, link.pricing_mode) == ("555", "666", "FIXED")
    conn.refresh_from_db()
    assert conn.config["location_id"] == "777"

    server.calls.clear()
    again = _post(api_client, "/sync", token, {
        "channel": "SHOPIFY", "item_ids": _ids(morgan), "price_overrides": {str(morgan.id): "110"}}, ws.id)
    assert again.status_code == 200
    paths = [(m, p) for m, p, _ in server.calls]
    assert ("PUT", "/products/555.json") in paths and ("PUT", "/variants/666.json") in paths
    assert ChannelListingLink.objects.get(item=morgan).last_synced_price == Decimal("110.00")


def test_shopify_inventory_notes_and_html_escaping(api_client, dealer, monkeypatch, oauth_settings):
    _, ws, token = dealer
    _shopify_conn(ws)
    item = _item(ws, "A <b>bold</b> & coin", notes="line1\nline2")
    server = ShopifyServer(inventory_status=422)
    _mock_http(monkeypatch, server)
    res = _post(api_client, "/sync", token, {"channel": "SHOPIFY", "item_ids": _ids(item)}, ws.id).json()["results"][0]
    assert res["status"] == "OK" and "Inventory level not set (HTTP 422)" in res["message"]
    product = next(c for c in server.calls if c[1] == "/products.json")[2]["product"]
    assert "<b>" not in product["body_html"] and "<br>" in product["body_html"]

    server2 = ShopifyServer()
    server2.locations = []
    _mock_http(monkeypatch, server2)
    other = _item(ws, "Another")
    ChannelConnection.objects.filter(workspace=ws).update(config={})
    msg = _post(api_client, "/sync", token, {"channel": "SHOPIFY", "item_ids": _ids(other)}, ws.id).json()["results"][0]["message"]
    assert "no location" in msg


def test_shopify_spot_pegged_sync_and_task(api_client, dealer, monkeypatch, oauth_settings):
    user, ws, token = dealer
    conn = _shopify_conn(ws)
    eagle = _eagle(ws)
    SpotPriceSnapshot.objects.create(metal_type="SILVER", price_usd_per_troy_oz=Decimal("30.0000"))
    server = ShopifyServer()
    _mock_http(monkeypatch, server)

    non_bullion = _item(ws, "Plain coin")
    bad = _post(api_client, "/sync", token, {
        "channel": "SHOPIFY", "item_ids": _ids(non_bullion), "pricing_mode": "SPOT_PLUS_PREMIUM"}, ws.id)
    assert bad.status_code == 400

    resp = _post(api_client, "/sync", token, {
        "channel": "SHOPIFY", "item_ids": _ids(eagle), "pricing_mode": "SPOT_PLUS_PREMIUM",
        "premium_amount": "4.50", "min_price_delta_pct": "0.5"}, ws.id)
    assert resp.status_code == 200, resp.content
    # 0.999 ozt * $30 + $4.50 = $34.47
    assert resp.json()["results"][0]["price"] == "34.47"
    link = ChannelListingLink.objects.get(item=eagle)
    assert link.pricing_mode == "SPOT_PLUS_PREMIUM" and link.last_synced_price == Decimal("34.47")

    server.calls.clear()
    # tiny move (30.00 -> 30.05: +0.15 on ~34.47 = 0.44%) stays below the 0.5% threshold
    stats = service.sync_spot_pegged_prices({"SILVER": Decimal("30.15")})
    assert stats["checked"] == 1 and stats["skipped"] == 1 and stats["updated"] == 0
    assert server.calls == []

    # a 10% move reprices the variant: 0.999 * 33 + 4.50 = 37.467 -> 37.47
    stats = service.sync_spot_pegged_prices({"SILVER": Decimal("33")})
    assert stats["updated"] == 1
    put = next(c for c in server.calls if c[0] == "PUT")
    assert put[1] == "/variants/666.json" and put[2]["variant"]["price"] == "37.47"
    link.refresh_from_db()
    assert link.last_synced_price == Decimal("37.47") and link.asking_price == Decimal("37.47")

    # no spot data -> no-op
    assert service.sync_spot_pegged_prices({}) == {"checked": 0, "updated": 0, "skipped": 0, "errors": 0, "paused": 0}

    # downgraded owner is skipped (no Dealer Pro), sold items are paused, API errors flagged
    _tier(user, PlanTier.PLUS)
    assert service.sync_spot_pegged_prices({"SILVER": Decimal("45")})["skipped"] == 1
    _tier(user, PlanTier.DEALER_PRO)
    failing = ShopifyServer(fail_price=True)
    _mock_http(monkeypatch, failing)
    assert service.sync_spot_pegged_prices({"SILVER": Decimal("45")})["errors"] == 1
    link.refresh_from_db()
    assert link.status == "ERROR"
    link.status = "ACTIVE"
    link.save()
    CollectionItem.objects.filter(id=eagle.id).update(status="SOLD")
    assert service.sync_spot_pegged_prices({"SILVER": Decimal("60")})["paused"] == 1
    link.refresh_from_db()
    assert link.status == "PAUSED"
    # paused links are never touched again
    assert service.sync_spot_pegged_prices({"SILVER": Decimal("90")})["checked"] == 0
    conn.refresh_from_db()


def test_spot_task_uses_latest_snapshot_and_is_scheduled(dealer, monkeypatch, oauth_settings, settings):
    from apps.syndication.tasks import sync_spot_pegged_prices_task

    _, ws, _ = dealer
    _shopify_conn(ws)
    eagle = _eagle(ws)
    conn = ChannelConnection.objects.get(workspace=ws)
    ChannelListingLink.objects.create(
        workspace=ws, item=eagle, connection=conn, channel="SHOPIFY", external_id="555", external_variant_id="666",
        pricing_mode="SPOT_PLUS_PREMIUM", premium_amount=Decimal("2"), last_synced_price=Decimal("1.00"))
    SpotPriceSnapshot.objects.create(metal_type="SILVER", price_usd_per_troy_oz=Decimal("30.0000"))
    server = ShopifyServer()
    _mock_http(monkeypatch, server)
    assert sync_spot_pegged_prices_task() == {"checked": 1, "updated": 1, "skipped": 0, "errors": 0, "paused": 0}
    entry = settings.CELERY_BEAT_SCHEDULE["syndication-spot-pegged-price-sync-every-5-minutes"]
    assert entry["task"] == "apps.syndication.tasks.sync_spot_pegged_prices_task" and entry["schedule"] == 300.0


def test_spot_peg_price_requires_spot_and_weight(unlimited):
    _, ws, _ = unlimited
    eagle = _eagle(ws)
    with pytest.raises(clients.ChannelApiError):
        clients.spot_peg_price(eagle, {}, Decimal("1"))
    with pytest.raises(clients.ChannelApiError):
        clients.spot_peg_price(_item(ws), {"SILVER": Decimal("30")}, Decimal("1"))


def test_link_patch_and_list(api_client, dealer):
    # Note: do not also request `unlimited` — it shares user_a and would downgrade DEALER_PRO → UNLIMITED (402).
    _, ws, token = dealer
    conn = _shopify_conn(ws)
    item = _eagle(ws)
    link = ChannelListingLink.objects.create(workspace=ws, item=item, connection=conn, channel="SHOPIFY", external_id="1")
    ebay_conn = _ebay_conn(ws)
    ebay_link = ChannelListingLink.objects.create(
        workspace=ws, item=_item(ws, "ebay"), connection=ebay_conn, channel="EBAY", external_id="2")
    out = _patch(api_client, f"/links/{link.id}", token, {
        "pricing_mode": "SPOT_PLUS_PREMIUM", "premium_amount": "3.25", "min_price_delta_pct": "1", "status": "PAUSED"}, ws.id)
    assert out.status_code == 200 and out.json()["pricing_mode"] == "SPOT_PLUS_PREMIUM"
    assert Decimal(out.json()["premium_amount"]) == Decimal("3.25") and out.json()["status"] == "PAUSED"
    assert _patch(api_client, f"/links/{link.id}", token, {"pricing_mode": "NOPE"}, ws.id).status_code == 400
    assert _patch(api_client, f"/links/{link.id}", token, {"min_price_delta_pct": "500"}, ws.id).status_code == 400
    assert _patch(api_client, f"/links/{link.id}", token, {"status": "ERROR"}, ws.id).status_code == 400
    assert _patch(api_client, f"/links/{ebay_link.id}", token, {"pricing_mode": "SPOT_PLUS_PREMIUM"}, ws.id).status_code == 400
    assert _patch(api_client, f"/links/{ebay_link.id}", token, {"premium_amount": "1"}, ws.id).status_code == 200
    assert len(_get(api_client, "/links", token, ws.id).json()) == 2


def test_disconnect_removes_links(api_client, dealer):
    _, ws, token = dealer
    conn = _shopify_conn(ws)
    ChannelListingLink.objects.create(workspace=ws, item=_item(ws), connection=conn, channel="SHOPIFY")
    assert _delete(api_client, f"/connections/{conn.id}", token).status_code == 204
    assert ChannelListingLink.objects.count() == 0


# ---------------------------------------------------------------------------
# Misc: models, signing, specifics
# ---------------------------------------------------------------------------


def test_signed_media_url_ttl_extends_expiry():
    from config.media_signing import build_signed_media_url

    now = 1_800_000_000
    default = build_signed_media_url("workspaces/x/a.png", now=now)
    long = build_signed_media_url("workspaces/x/a.png", now=now, ttl_seconds=7 * 86400)
    exp_default = int(default.split("/")[3])
    exp_long = int(long.split("/")[3])
    assert exp_default - now <= 2 * 3600 and exp_long - now >= 7 * 86400


def test_item_specifics_for_ungraded_bullion_and_empty_models(unlimited):
    _, ws, _ = unlimited
    eagle = _eagle(ws, composition="", denomination="$1", country="USA", series="ASE", variety="Type 2")
    specifics = service.build_listing(eagle).specifics
    assert specifics["Certification"] == "Uncertified" and specifics["Composition"] == "Silver"
    assert specifics["Fineness"] == "0.999" and specifics["Fine Weight (ozt)"] == "0.999"
    assert specifics["Denomination"] == "$1" and specifics["Series"] == "ASE" and specifics["Variety"] == "Type 2"
    plain = _item(ws, composition="Copper-nickel", ai_enrichment_pending=False)
    assert service.build_listing(plain).specifics["Composition"] == "Copper-nickel"
    banknote = _item(ws, grading_service=CollectionItem.GradingService.PCGS_BANKNOTE, grade="64")
    assert service.build_listing(banknote).specifics["Certification"] == "PCGS"
    ai = _item(ws, attributes={"ai_description": "AI wrote this."})
    assert service.build_listing(ai).description.startswith("AI wrote this.")
    link = ChannelListingLink(item=eagle)
    assert str(link) and str(ChannelConnection(workspace=ws, channel="EBAY")) and str(ListingExportJob(channel="X"))
    rec = service.build_listing(_item(ws, photos=False))
    assert rec.image_urls == [] and rec.photos == []


def test_photo_selection_prefers_obverse_reverse_and_skips_receipts(unlimited):
    _, ws, _ = unlimited
    item = _item(ws, photos=False)
    receipt = _photo(item, ItemPhoto.Label.RECEIPT)
    prim = _photo(item, ItemPhoto.Label.OTHER, primary=True)
    back = _photo(item, ItemPhoto.Label.SLAB_BACK)
    item = CollectionItem.objects.get(id=item.id)
    rec = service.build_listing(item)
    roles = {p.photo.id: p.role for p in rec.photos}
    assert roles[prim.id] == "obverse" and roles[back.id] == "reverse" and receipt.id not in roles


def test_default_settings_and_app_registered(settings):
    assert "apps.syndication" in settings.INSTALLED_APPS
    assert settings.SHOPIFY_API_VERSION and settings.EBAY_OAUTH_ENV in {"production", "sandbox"}
    assert Workspace._meta.get_field("owner") is not None


@pytest.mark.django_db
def test_ebay_marketplace_account_deletion_challenge_and_webhook(client, unlimited, settings):
    import hashlib

    from apps.accounts.models import PlatformSetting
    from apps.accounts.platform_settings import validate_platform_setting_value

    settings.ALLOWED_HOSTS = ["stackerstash.com", "testserver"]
    _, ws, _ = unlimited
    # Without token configured -> 503
    missing = client.get("/api/v1/syndication/ebay/account-deletion?challenge_code=abc123")
    assert missing.status_code == 503

    token = validate_platform_setting_value(
        "EBAY_MARKETPLACE_VERIFICATION_TOKEN",
        "stackerstash_ebay_verify_token_1234567890",
    )
    ps = PlatformSetting(key="EBAY_MARKETPLACE_VERIFICATION_TOKEN")
    ps.set_value(token)
    ps.save()
    resp = client.get(
        "/api/v1/syndication/ebay/account-deletion?challenge_code=test_challenge_42",
        HTTP_HOST="stackerstash.com",
    )
    assert resp.status_code == 200
    expected = hashlib.sha256(
        f"test_challenge_42{token}https://stackerstash.com/api/v1/syndication/ebay/account-deletion".encode()
    ).hexdigest()
    assert resp.json()["challengeResponse"] == expected

    conn = ChannelConnection.objects.create(
        workspace=ws,
        channel=ChannelConnection.Channel.EBAY,
        shop_domain="ebay_seller_99",
        encrypted_tokens="enc",
    )
    post_resp = client.post(
        "/api/v1/syndication/ebay/account-deletion",
        data={
            "metadata": {"topic": "MARKETPLACE_ACCOUNT_DELETION"},
            "notification": {"data": {"username": "ebay_seller_99", "userId": "12345"}},
        },
        content_type="application/json",
    )
    assert post_resp.status_code == 200
    assert post_resp.json() == {"status": "acknowledged", "removed": 1}
    assert not ChannelConnection.objects.filter(id=conn.id).exists()


@pytest.mark.django_db
def test_ebay_global_settings_fallback_for_comps_and_wantlist(unlimited):
    from apps.accounts.models import PlatformSetting, ProviderCredential
    from apps.accounts.platform_settings import resolve_ebay_app_credentials

    _, ws, _ = unlimited
    cid_row = PlatformSetting(key="EBAY_OAUTH_CLIENT_ID")
    cid_row.set_value("global-ebay-cid")
    cid_row.save()
    sec_row = PlatformSetting(key="EBAY_OAUTH_CLIENT_SECRET")
    sec_row.set_value("global-ebay-sec")
    sec_row.save()

    assert resolve_ebay_app_credentials(ws) == ("global-ebay-cid", "global-ebay-sec")

    byok_id = ProviderCredential(workspace=ws, provider=ProviderCredential.Provider.EBAY_CLIENT_ID)
    byok_id.set_secret("byok-ebay-cid")
    byok_id.save()
    byok_sec = ProviderCredential(workspace=ws, provider=ProviderCredential.Provider.EBAY_CLIENT_SECRET)
    byok_sec.set_secret("byok-ebay-sec")
    byok_sec.save()

    assert resolve_ebay_app_credentials(ws) == ("byok-ebay-cid", "byok-ebay-sec")
