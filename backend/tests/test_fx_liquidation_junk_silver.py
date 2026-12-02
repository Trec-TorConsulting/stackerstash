"""FX conversion, retail vs liquidation math, and constitutional silver calculator tests."""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace

import httpx
import pytest
import respx
from django.core.cache import cache

from apps.catalog.models import CollectionItem
from apps.valuation import fx as fx_mod
from apps.valuation.models import FxRateSnapshot, SpotPriceSnapshot
from apps.valuation.services import compute_portfolio_summary
from apps.valuation.tasks import refresh_fx_rates_task
from apps.valuation.valuation_math import (
    CONSTITUTIONAL_SILVER_FACTORS,
    DEFAULT_BUYBACK_SPREADS,
    SUPPORTED_CURRENCIES,
    apply_spread,
    constitutional_fine_oz,
    constitutional_x_face,
    effective_spread_pct,
    liquidation_value_unit,
    valuation_unit_usd,
)


def _h(token, ws=None):
    h = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if ws is not None:
        h["HTTP_X_WORKSPACE_ID"] = str(ws)
    return h


FRANKFURTER_BODY = {
    "amount": 1.0,
    "base": "USD",
    "date": "2026-12-01",
    "rates": {
        "CAD": 1.4,
        "EUR": 0.9,
        "GBP": 0.8,
        "AUD": 1.5,
        "CHF": 0.88,
        "JPY": 150.0,
        "SGD": 1.3,
        "MXN": 17.0,
        "NZD": 1.6,
        "HKD": 7.8,
        "NOK": 10.5,
        "SEK": 10.4,
        "INR": 83.0,
        "ZAR": 18.0,
    },
}


def _bullion(**kw):
    base = dict(
        metal_type="SILVER",
        collectibility_tier="",
        valuation_source="SPOT_MELT",
        melt_value_unit=Decimal("100.00"),
        market_value_unit=Decimal("110.00"),
        buyback_spread_pct=None,
    )
    base.update(kw)
    return SimpleNamespace(**base)


# --------------------------------------------------------------------------- math


def test_apply_spread_and_floor():
    assert apply_spread(Decimal("100"), "-3.0") == Decimal("97.00")
    assert apply_spread(Decimal("100"), "1.0") == Decimal("101.00")
    assert apply_spread(Decimal("100"), "-150") == Decimal("0.00")


def test_retail_vs_liquidation_bullion_uses_melt():
    item = _bullion()
    assert valuation_unit_usd(item, "RETAIL") == Decimal("110.00")
    # silver default -3% applied to melt (not the 110 retail market value)
    assert valuation_unit_usd(item, "LIQUIDATION") == Decimal("97.00")


def test_liquidation_non_bullion_uses_market_value_and_numismatic_spread():
    slab = _bullion(
        metal_type="NONE",
        valuation_source="PCGS",
        melt_value_unit=Decimal("0.00"),
        market_value_unit=Decimal("1000.00"),
    )
    assert liquidation_value_unit(slab) == Decimal("850.00")  # -15%


def test_semi_numismatic_metal_item_is_not_bullion_priced():
    coin = _bullion(
        collectibility_tier="SEMI_NUMISMATIC",
        valuation_source="GREYSHEET",
        market_value_unit=Decimal("200.00"),
    )
    assert liquidation_value_unit(coin) == Decimal("170.00")


def test_workspace_spread_override_and_item_override_precedence():
    item = _bullion()
    ws_spreads = {"SILVER": "-5.0"}
    assert effective_spread_pct(item, ws_spreads) == Decimal("-5.0")
    assert liquidation_value_unit(item, ws_spreads) == Decimal("95.00")
    item.buyback_spread_pct = Decimal("1.00")
    assert effective_spread_pct(item, ws_spreads) == Decimal("1.00")
    assert liquidation_value_unit(item, ws_spreads) == Decimal("101.00")


def test_default_spreads_cover_all_metals():
    assert {"GOLD", "SILVER", "PLATINUM", "PALLADIUM", "COPPER", "NUMISMATIC"} <= set(DEFAULT_BUYBACK_SPREADS)


# ------------------------------------------------------------- constitutional silver


def test_constitutional_constants_exact():
    assert CONSTITUTIONAL_SILVER_FACTORS["US_90_CIRC"] == Decimal("0.715")
    assert CONSTITUTIONAL_SILVER_FACTORS["US_90_UNC"] == Decimal("0.7234")
    assert CONSTITUTIONAL_SILVER_FACTORS["US_40_KENNEDY"] == Decimal("0.295")
    assert CONSTITUTIONAL_SILVER_FACTORS["US_35_WAR_NICKEL"] == Decimal("0.05626")
    assert CONSTITUTIONAL_SILVER_FACTORS["CA_80_SILVER"] == Decimal("0.60")


def test_fifty_dollars_90_circ_is_35_75_oz():
    assert constitutional_fine_oz("50.00", "US_90_CIRC") == Decimal("35.7500")
    assert constitutional_x_face("30", "US_90_CIRC") == Decimal("21.45")
    with pytest.raises(KeyError):
        constitutional_fine_oz("1", "NOPE")


@pytest.mark.django_db
def test_constitutional_silver_endpoint(api_client, user_a):
    _, _, token = user_a
    SpotPriceSnapshot.objects.create(metal_type="SILVER", price_usd_per_troy_oz=Decimal("30.0000"))
    resp = api_client.get(
        "/api/v1/valuation/constitutional-silver?face_value=50&preset=US_90_CIRC", **_h(token)
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["factors"]["US_40_KENNEDY"] == "0.295"
    assert {p["key"] for p in body["presets"]} == set(CONSTITUTIONAL_SILVER_FACTORS)
    assert body["calculation"]["fine_troy_oz"] == "35.7500"
    assert body["calculation"]["x_face"] == "21.45"
    assert body["calculation"]["melt_value_usd"] == "1072.50"

    assert api_client.get("/api/v1/valuation/constitutional-silver", **_h(token)).status_code == 200
    bad = api_client.get("/api/v1/valuation/constitutional-silver?face_value=5&preset=X", **_h(token))
    assert bad.status_code == 400
    neg = api_client.get(
        "/api/v1/valuation/constitutional-silver?face_value=-5&preset=US_90_CIRC", **_h(token)
    )
    assert neg.status_code == 400


# ------------------------------------------------------------------------------- FX


@pytest.mark.django_db
@respx.mock
def test_refresh_fx_rates_persists_and_caches_all_currencies():
    respx.get("https://api.frankfurter.app/latest").mock(
        return_value=httpx.Response(200, json=FRANKFURTER_BODY)
    )
    result = refresh_fx_rates_task()
    assert result == {"updated": 14, "stale": False}
    assert FxRateSnapshot.objects.count() == 14
    payload = fx_mod.get_fx_payload()
    assert set(payload["rates"]) == set(SUPPORTED_CURRENCIES)
    assert payload["stale"] is False
    assert fx_mod.get_fx_rate("eur") == Decimal("0.9")
    assert fx_mod.get_fx_rate("USD") == Decimal("1")
    assert fx_mod.get_fx_rate("XXX") == Decimal("1")


@pytest.mark.django_db
@respx.mock
def test_fx_failure_falls_back_to_last_known_snapshot():
    FxRateSnapshot.objects.create(base="USD", quote="EUR", rate=Decimal("0.5"))
    respx.get("https://api.frankfurter.app/latest").mock(return_value=httpx.Response(503))
    assert refresh_fx_rates_task() == {"updated": 0, "stale": True}
    cache.clear()
    payload = fx_mod.get_fx_payload()
    assert payload["stale"] is True
    assert payload["source"] == "last-known"
    assert fx_mod.get_fx_rate("EUR") == Decimal("0.5")
    # Missing currencies fall back to static rates
    assert fx_mod.get_fx_rate("CAD") == fx_mod.STATIC_FALLBACK_RATES["CAD"]


@pytest.mark.django_db
def test_fx_static_fallback_when_nothing_stored():
    cache.clear()
    payload = fx_mod.get_fx_payload()
    assert payload["source"] == "static-fallback"
    assert set(payload["rates"]) == set(SUPPORTED_CURRENCIES)


@pytest.mark.django_db
@respx.mock
def test_fx_empty_rates_response_is_treated_as_failure():
    respx.get("https://api.frankfurter.app/latest").mock(
        return_value=httpx.Response(200, json={"rates": {}})
    )
    assert fx_mod.refresh_fx_rates() == {"updated": 0, "stale": True}


@pytest.mark.django_db
def test_fx_task_lock_skips():
    cache.add("lock:valuation:refresh_fx_rates", True, timeout=60)
    assert refresh_fx_rates_task() == {"skipped": "locked"}


@pytest.mark.django_db
def test_fx_endpoint(api_client, user_a):
    _, _, token = user_a
    FxRateSnapshot.objects.create(base="USD", quote="EUR", rate=Decimal("0.9"))
    resp = api_client.get("/api/v1/valuation/fx", **_h(token))
    assert resp.status_code == 200
    body = resp.json()
    assert body["base"] == "USD"
    assert Decimal(body["rates"]["EUR"]) == Decimal("0.9")
    assert body["supported_currencies"] == list(SUPPORTED_CURRENCIES)
    assert body["stale"] is True
    assert api_client.get("/api/v1/valuation/fx").status_code == 401


def test_beat_schedule_has_hourly_fx_refresh(settings):
    entry = settings.CELERY_BEAT_SCHEDULE["refresh-fx-rates-hourly"]
    assert entry["task"] == "apps.valuation.tasks.refresh_fx_rates_task"


# ----------------------------------------------------- summary currency/mode + item


def _seed_portfolio(ws):
    SpotPriceSnapshot.objects.create(metal_type="SILVER", price_usd_per_troy_oz=Decimal("30.0000"))
    SpotPriceSnapshot.objects.create(metal_type="GOLD", price_usd_per_troy_oz=Decimal("2400.0000"))
    bullion = CollectionItem.objects.create(
        workspace=ws,
        title="Silver bars",
        metal_type="SILVER",
        weight_value=Decimal("10"),
        weight_unit="OZ_T",
        purity=Decimal("1.0"),
        quantity=2,
        purchase_price=Decimal("500.00"),
        melt_value_unit=Decimal("300.00"),
        market_value_unit=Decimal("330.00"),
        valuation_source="SPOT_MELT",
    )
    slab = CollectionItem.objects.create(
        workspace=ws,
        title="Graded slab",
        category="SLAB",
        melt_value_unit=Decimal("0.00"),
        market_value_unit=Decimal("1000.00"),
        valuation_source="PCGS",
    )
    return bullion, slab


@pytest.mark.django_db
def test_summary_retail_usd_defaults_unchanged(api_client, user_a):
    _, ws, token = user_a
    _seed_portfolio(ws)
    s = api_client.get("/api/v1/analytics/summary", **_h(token)).json()
    assert s["currency"] == "USD"
    assert s["valuation_mode"] == "RETAIL"
    assert s["total_market_value"] == "1660.00"
    assert s["total_retail_value"] == "1660.00"
    # bullion: 300*2*0.97 = 582.00 ; slab: 1000*0.85 = 850.00
    assert s["total_liquidation_value"] == "1432.00"


@pytest.mark.django_db
def test_summary_liquidation_mode_relabels_and_recomputes(api_client, user_a):
    _, ws, token = user_a
    _seed_portfolio(ws)
    s = api_client.get(
        "/api/v1/analytics/summary?valuation_mode=LIQUIDATION", **_h(token)
    ).json()
    assert s["valuation_label"] == "Liquidation Bid"
    assert s["total_market_value"] == "1432.00"
    assert s["total_melt_value"] == "600.00"
    # unrealized PnL uses costed items in liquidation mode: 582 - 500
    assert s["unrealized_pnl"] == "82.00"
    top = s["top_valuable_items"][0]
    assert top["title"] == "Graded slab"
    assert top["total_market_value"] == "850.00"
    silver = next(m for m in s["metal_breakdown"] if m["metal_type"] == "SILVER")
    assert silver["market_value"] == "582.00"


@pytest.mark.django_db
def test_summary_currency_conversion_and_workspace_spread(api_client, user_a):
    _, ws, token = user_a
    _seed_portfolio(ws)
    FxRateSnapshot.objects.create(base="USD", quote="EUR", rate=Decimal("0.5"))
    ws.buyback_spreads = {"SILVER": "-10.0"}
    ws.save(update_fields=["buyback_spreads"])
    s = api_client.get(
        "/api/v1/analytics/summary?currency=EUR&valuation_mode=LIQUIDATION", **_h(token)
    ).json()
    assert s["currency"] == "EUR"
    assert s["fx_rate"] == "0.50000000"
    assert s["fx_stale"] is True
    # bullion 300*2*0.90=540 + slab 850 = 1390 USD -> 695.00 EUR
    assert s["total_market_value"] == "695.00"
    assert s["spot_prices"]["SILVER"] == "15.0000"
    assert s["top_valuable_items"][0]["display_currency"] == "EUR"
    assert s["total_cost_basis"] == "250.00"


@pytest.mark.django_db
def test_summary_rejects_bad_currency_or_mode(api_client, user_a):
    _, _, token = user_a
    assert api_client.get("/api/v1/analytics/summary?currency=XXX", **_h(token)).status_code == 400
    assert api_client.get("/api/v1/analytics/summary?valuation_mode=NOPE", **_h(token)).status_code == 400


@pytest.mark.django_db
def test_compute_portfolio_summary_unknown_mode_falls_back(user_a):
    _, ws, _ = user_a
    s = compute_portfolio_summary(ws, currency="zzz", valuation_mode="bad")
    assert s["currency"] == "USD" and s["valuation_mode"] == "RETAIL"


@pytest.mark.django_db
def test_item_value_endpoint_and_item_spread_override(api_client, user_a):
    _, ws, token = user_a
    bullion, _ = _seed_portfolio(ws)
    FxRateSnapshot.objects.create(base="USD", quote="CAD", rate=Decimal("2"))
    url = f"/api/v1/valuation/items/{bullion.id}/value?currency=CAD&valuation_mode=LIQUIDATION"
    body = api_client.get(url, **_h(token)).json()
    assert body["buyback_spread_pct"] == "-3.0"
    assert body["value_unit"] == "582.00"  # 300 * 0.97 * 2
    assert body["total_value"] == "1164.00"

    patched = api_client.patch(
        f"/api/v1/catalog/items/{bullion.id}",
        data={"buyback_spread_pct": "1.00"},
        content_type="application/json",
        **_h(token),
    )
    assert patched.status_code == 200
    assert patched.json()["buyback_spread_pct"] == "1.00"
    assert patched.json()["liquidation_value_unit"] == "303.00"
    body = api_client.get(url, **_h(token)).json()
    assert body["value_unit"] == "606.00"
    retail = api_client.get(
        f"/api/v1/valuation/items/{bullion.id}/value?currency=CAD", **_h(token)
    ).json()
    assert retail["valuation_mode"] == "RETAIL"
    assert retail["value_unit"] == "600.00"  # market refreshed to melt ($300/unit) x 2 CAD
    bad = api_client.patch(
        f"/api/v1/catalog/items/{bullion.id}",
        data={"buyback_spread_pct": "500"},
        content_type="application/json",
        **_h(token),
    )
    assert bad.status_code == 400
    assert (
        api_client.get(f"/api/v1/valuation/items/{bullion.id}/value?currency=XXX", **_h(token)).status_code
        == 400
    )


@pytest.mark.django_db
def test_workspace_settings_buyback_spreads(api_client, user_a):
    _, ws, token = user_a
    got = api_client.get("/api/v1/settings/workspace", **_h(token)).json()
    assert got["buyback_spreads"]["SILVER"] == "-3.0"
    resp = api_client.patch(
        "/api/v1/settings/workspace",
        data={"buyback_spreads": {"silver": "-2.0"}},
        content_type="application/json",
        **_h(token),
    )
    assert resp.status_code == 200
    assert resp.json()["buyback_spreads"]["SILVER"] == "-2.0"
    assert resp.json()["buyback_spreads"]["GOLD"] == "-1.5"
    ws.refresh_from_db()
    assert ws.buyback_spreads == {"SILVER": "-2.0"}
    unknown = api_client.patch(
        "/api/v1/settings/workspace",
        data={"buyback_spreads": {"UNOBTANIUM": "-2.0"}},
        content_type="application/json",
        **_h(token),
    )
    assert unknown.status_code == 400
    oob = api_client.patch(
        "/api/v1/settings/workspace",
        data={"buyback_spreads": {"GOLD": "-200"}},
        content_type="application/json",
        **_h(token),
    )
    assert oob.status_code == 400

