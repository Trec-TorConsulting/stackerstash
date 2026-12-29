from __future__ import annotations

import io
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from django.conf import settings
from django.core.management import call_command

from apps.catalog.models import (
    ReferenceSyncLog,
    StaticBanknoteSpec,
    StaticCardSpec,
    StaticGradingReference,
    StaticMarketBaseline,
    StaticNumismaticSpec,
)
from apps.catalog.reference_sync import (
    run_daily_reference_sync,
    run_hourly_market_sync,
    run_weekly_static_sync,
    seed_static_reference_catalog,
)
from apps.catalog.tasks import (
    sync_daily_reference_baselines_task,
    sync_hourly_market_baselines_task,
    sync_weekly_static_catalog_task,
)
from apps.valuation.models import SpotPriceSnapshot
from apps.vision.models import CertLookupCache


@pytest.mark.django_db
def test_seed_static_reference_catalog():
    counts = seed_static_reference_catalog()
    assert counts["numismatics"] >= 4
    assert counts["banknotes"] >= 3
    assert counts["cards"] >= 4
    assert counts["grading"] >= 5

    assert StaticNumismaticSpec.objects.filter(ref_key="us_ase_1oz").exists()
    assert StaticBanknoteSpec.objects.filter(ref_key="us_fr_237_1899_silver_cert").exists()
    assert StaticCardSpec.objects.filter(ref_key="pokemon_base_4_102").exists()
    assert StaticGradingReference.objects.filter(ref_key="fee_pcgs_economy").exists()

    # Re-running seed is idempotent
    re_counts = seed_static_reference_catalog()
    for k in ("numismatics", "banknotes", "cards", "grading", "packs_loaded", "domains"):
        assert re_counts[k] == counts[k]
    assert re_counts["pruned"] == {"numismatics": 0, "banknotes": 0, "cards": 0, "grading": 0}


@pytest.mark.django_db
def test_run_weekly_static_sync_offline():
    res = run_weekly_static_sync(offline=True)
    assert res["status"] == "SUCCESS"
    assert res["records_upserted"] > 0
    assert ReferenceSyncLog.objects.filter(sync_tier="WEEKLY").exists()


@pytest.mark.django_db
def test_run_weekly_static_sync_mocked_http():
    mock_client = MagicMock()

    # Mock Scryfall
    mock_resp_scryfall = MagicMock()
    mock_resp_scryfall.status_code = 200
    mock_resp_scryfall.json.return_value = {
        "data": [{"code": "dmu", "name": "Dominaria United", "released_at": "2022-09-09", "id": "uuid-123"}]
    }

    # Mock Pokemon
    mock_resp_pokemon = MagicMock()
    mock_resp_pokemon.status_code = 200
    mock_resp_pokemon.json.return_value = {
        "data": [{"id": "sv1", "name": "Scarlet & Violet", "ptcgoCode": "SVI", "releaseDate": "2023/03/31"}]
    }

    # Mock Yugioh
    mock_resp_yugioh = MagicMock()
    mock_resp_yugioh.status_code = 200
    mock_resp_yugioh.json.return_value = [{"set_code": "RA01", "set_name": "25th Anniversary Rarity Collection"}]

    mock_resp_empty = MagicMock()
    mock_resp_empty.status_code = 200
    mock_resp_empty.json.return_value = {"data": [], "totalCount": 0, "has_more": False}

    def get_router(url, **kwargs):
        if "api.scryfall.com/sets" in url:
            return mock_resp_scryfall
        if "api.scryfall.com/cards" in url:
            return mock_resp_empty
        if "pokemontcg.io/v2/sets" in url:
            return mock_resp_pokemon
        if "pokemontcg.io/v2/cards" in url:
            return mock_resp_empty
        if "ygoprodeck" in url:
            return mock_resp_yugioh
        raise ValueError(f"Unexpected url: {url}")

    mock_client.get.side_effect = get_router

    res = run_weekly_static_sync(offline=False, client=mock_client)
    assert res["status"] == "SUCCESS"
    assert StaticCardSpec.objects.filter(ref_key="mtg_set_dmu").exists()
    assert StaticCardSpec.objects.filter(ref_key="pokemon_set_sv1").exists()
    assert StaticCardSpec.objects.filter(ref_key="yugioh_set_ra01").exists()


@pytest.mark.django_db
def test_run_weekly_static_sync_upstream_error_resilience():
    mock_client = MagicMock()
    mock_client.get.side_effect = RuntimeError("Upstream API down")

    res = run_weekly_static_sync(offline=False, client=mock_client)
    # Even if HTTP failed, seeded fixtures succeeded, so status is PARTIAL
    assert res["status"] == "PARTIAL"
    assert len(res["errors"]) >= 3
    # Existing rows preserved
    assert StaticNumismaticSpec.objects.filter(ref_key="us_ase_1oz").exists()


@pytest.mark.django_db
def test_flagship_pokemon_500_soft_when_base_seeded():
    """Upstream Pokémon 500 must not PARTIAL weekly sync when Base checklist is local."""
    import httpx

    from apps.catalog.reference_sync import seed_static_reference_catalog, sync_flagship_card_checklists

    seed_static_reference_catalog()
    assert StaticCardSpec.objects.filter(ref_key="pokemon_base1_4").exists()

    mock_client = MagicMock()

    def get_router(url, **kwargs):
        resp = MagicMock()
        if "pokemontcg.io/v2/cards" in url:
            resp.status_code = 500
            resp.content = b'{"error":"boom"}'
            resp.raise_for_status.side_effect = httpx.HTTPStatusError(
                "500",
                request=MagicMock(),
                response=resp,
            )
            return resp
        if "api.scryfall.com/cards" in url:
            resp.status_code = 200
            resp.content = b'{"data":[],"has_more":false}'
            resp.json.return_value = {"data": [], "has_more": False}
            return resp
        raise ValueError(url)

    mock_client.get.side_effect = get_router
    result = sync_flagship_card_checklists(mock_client)
    assert any("pokemon:base1" in w for w in result["soft_warnings"])
    # base2/base3 have no local pack → hard errors are OK; base1 must be soft
    assert not any("pokemon:base1" in e for e in result["hard_errors"])

    # Weekly: seed + set-index mocks succeed; flagship base1 soft → no FlagshipCards:base1 hard error
    mock_weekly = MagicMock()

    def weekly_router(url, **kwargs):
        resp = MagicMock()
        resp.content = b"{}"
        if "api.scryfall.com/sets" in url:
            resp.status_code = 200
            resp.json.return_value = {"data": []}
            return resp
        if "pokemontcg.io/v2/sets" in url:
            resp.status_code = 200
            resp.json.return_value = {"data": []}
            return resp
        if "ygoprodeck" in url:
            resp.status_code = 200
            resp.json.return_value = []
            return resp
        if "pokemontcg.io/v2/cards" in url:
            resp.status_code = 500
            resp.raise_for_status.side_effect = httpx.HTTPStatusError(
                "500", request=MagicMock(), response=resp
            )
            return resp
        if "api.scryfall.com/cards" in url:
            resp.status_code = 200
            resp.json.return_value = {"data": [], "has_more": False}
            return resp
        raise ValueError(url)

    mock_weekly.get.side_effect = weekly_router
    res = run_weekly_static_sync(offline=False, client=mock_weekly)
    assert not any("FlagshipCards" in e for e in res["errors"])
    assert res["status"] == "SUCCESS"
    assert StaticCardSpec.objects.filter(ref_key="pokemon_base1_4").exists()


@pytest.mark.django_db
def test_fetch_sync_json_retries_http_500():
    import httpx

    from apps.catalog.reference_sync import _fetch_sync_json

    mock_client = MagicMock()
    fail = MagicMock()
    fail.status_code = 500
    fail.content = b"err"
    fail.raise_for_status.side_effect = httpx.HTTPStatusError("500", request=MagicMock(), response=fail)
    ok = MagicMock()
    ok.status_code = 200
    ok.content = b'{"data":[]}'
    ok.json.return_value = {"data": []}
    mock_client.get.side_effect = [fail, fail, ok]
    with patch("time.sleep", return_value=None):
        payload = _fetch_sync_json(mock_client, "https://api.pokemontcg.io/v2/cards?q=set.id:base1")
    assert payload == {"data": []}
    assert mock_client.get.call_count == 3


@pytest.mark.django_db
def test_run_daily_reference_sync_mocked_http():
    # Setup Spot snapshots and CertLookupCache for rollups
    from django.contrib.auth import get_user_model

    from apps.accounts.models import Workspace

    u = get_user_model().objects.create_user(email="sync1@example.com", password="pw")
    ws = Workspace.objects.create(name="Sync WS 1", slug="sync-ws-1", owner=u)
    SpotPriceSnapshot.objects.create(metal_type="GOLD", price_usd_per_troy_oz=Decimal("2600.00"))
    SpotPriceSnapshot.objects.create(metal_type="SILVER", price_usd_per_troy_oz=Decimal("31.00"))
    CertLookupCache.objects.create(
        workspace=ws,
        grading_service="PSA",
        cert_number="12345678",
        payload={"TotalPopulation": 42},
    )

    mock_client = MagicMock()
    mock_resp_fx = MagicMock()
    mock_resp_fx.status_code = 200
    mock_resp_fx.json.return_value = {"rates": {"EUR": 0.95, "GBP": 0.79, "CAD": 1.40}}
    mock_client.get.return_value = mock_resp_fx

    res = run_daily_reference_sync(offline=False, client=mock_client)
    assert res["status"] == "SUCCESS"
    assert StaticMarketBaseline.objects.filter(symbol="EUR").exists()
    assert StaticMarketBaseline.objects.filter(symbol="GSR").exists()
    assert StaticGradingReference.objects.filter(catalog_ref_key="12345678").exists()


@pytest.mark.django_db
def test_run_daily_reference_sync_offline_and_error():
    res = run_daily_reference_sync(offline=True)
    assert res["status"] in ("SUCCESS", "PARTIAL")

    # Error path
    mock_client = MagicMock()
    mock_client.get.side_effect = RuntimeError("FX service unavailable")
    res_err = run_daily_reference_sync(offline=False, client=mock_client)
    assert "FX" in res_err["errors"][0]


@pytest.mark.django_db
def test_run_hourly_market_sync():
    SpotPriceSnapshot.objects.create(metal_type="GOLD", price_usd_per_troy_oz=Decimal("2700.00"))
    SpotPriceSnapshot.objects.create(metal_type="SILVER", price_usd_per_troy_oz=Decimal("30.00"))
    SpotPriceSnapshot.objects.create(metal_type="COPPER", price_usd_per_troy_oz=Decimal("4.20"))

    res = run_hourly_market_sync()
    assert res["status"] == "SUCCESS"
    assert res["benchmarks"]["GSR"] == "90.00"
    assert StaticMarketBaseline.objects.filter(metric_kind="HOURLY_BENCHMARK").exists()


@pytest.mark.django_db
def test_catalog_celery_tasks():
    with patch("apps.catalog.tasks.run_weekly_static_sync") as mock_w:
        mock_w.return_value = {"status": "SUCCESS"}
        res = sync_weekly_static_catalog_task(offline=True)
        assert res["status"] == "SUCCESS"
        mock_w.assert_called_once_with(offline=True)

    with patch("apps.catalog.tasks.run_daily_reference_sync") as mock_d:
        mock_d.return_value = {"status": "SUCCESS"}
        res = sync_daily_reference_baselines_task(offline=True)
        assert res["status"] == "SUCCESS"
        mock_d.assert_called_once_with(offline=True)

    with patch("apps.catalog.tasks.run_hourly_market_sync") as mock_h:
        mock_h.return_value = {"status": "SUCCESS"}
        res = sync_hourly_market_baselines_task()
        assert res["status"] == "SUCCESS"
        mock_h.assert_called_once()


@pytest.mark.django_db
def test_management_command_seed_static_reference():
    out = io.StringIO()
    call_command("seed_static_reference", "--tier=seed", stdout=out)
    assert "Successfully seeded fixtures" in out.getvalue()

    out_w = io.StringIO()
    call_command("seed_static_reference", "--tier=weekly", "--offline", stdout=out_w)
    assert "Weekly sync complete" in out_w.getvalue()

    out_d = io.StringIO()
    call_command("seed_static_reference", "--tier=daily", "--offline", stdout=out_d)
    assert "Daily baselines sync complete" in out_d.getvalue()

    out_h = io.StringIO()
    call_command("seed_static_reference", "--tier=hourly", stdout=out_h)
    assert "Hourly benchmark complete" in out_h.getvalue()


def test_celery_beat_schedule_registered():
    sched = settings.CELERY_BEAT_SCHEDULE
    assert "sync-weekly-static-catalog" in sched
    assert "sync-daily-reference-baselines" in sched
    assert "sync-hourly-market-baselines" in sched
    assert sched["sync-weekly-static-catalog"]["task"] == "apps.catalog.tasks.sync_weekly_static_catalog_task"


@pytest.mark.django_db
def test_run_weekly_static_sync_client_none_and_cache_exception():
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"data": []}

    with patch("httpx.Client") as mock_client_cls, patch("django.core.cache.cache.delete_many", side_effect=Exception("Redis fail")):
        instance = MagicMock()
        instance.get.return_value = mock_resp
        mock_client_cls.return_value = instance

        res = run_weekly_static_sync(offline=False, client=None)
        assert res["status"] == "SUCCESS"
        instance.close.assert_called_once()


@pytest.mark.django_db
def test_run_weekly_static_sync_fixture_exception():
    with patch("apps.catalog.reference_sync.seed_static_reference_catalog", side_effect=RuntimeError("Corrupt JSON")):
        res = run_weekly_static_sync(offline=True)
        assert res["status"] == "FAILED"
        assert "Fixture seed: Corrupt JSON" in res["errors"]


@pytest.mark.django_db
def test_run_daily_reference_sync_client_none_and_exceptions():
    # Test client=None close_client branch and pop invalid int + outer pop exception + spot exception
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"rates": {"EUR": 0.95}}

    with patch("httpx.Client") as mock_client_cls:
        instance = MagicMock()
        instance.get.return_value = mock_resp
        mock_client_cls.return_value = instance

        res = run_daily_reference_sync(offline=False, client=None)
        assert res["status"] in ("SUCCESS", "PARTIAL")
        instance.close.assert_called_once()

    from django.contrib.auth import get_user_model

    from apps.accounts.models import Workspace

    u2 = get_user_model().objects.create_user(email="sync2@example.com", password="pw")
    ws2 = Workspace.objects.create(name="Sync WS 2", slug="sync-ws-2", owner=u2)
    # Test pop ValueError and outer pop exception
    CertLookupCache.objects.create(
        workspace=ws2,
        grading_service="NGC",
        cert_number="8888888",
        payload={"TotalPopulation": "invalid_integer"},
    )
    res_val = run_daily_reference_sync(offline=True)
    assert res_val["status"] in ("SUCCESS", "PARTIAL")

    # Outer pop exception
    with patch("apps.vision.models.CertLookupCache.objects.exclude", side_effect=RuntimeError("DB query failed")):
        res_pop_err = run_daily_reference_sync(offline=True)
        assert any("Pop Rollup" in e for e in res_pop_err["errors"])

    # Outer spot exception
    with patch("apps.valuation.models.SpotPriceSnapshot.objects.filter", side_effect=RuntimeError("DB down")):
        res_spot_err = run_daily_reference_sync(offline=True)
        assert any("EOD Spot" in e for e in res_spot_err["errors"])


@pytest.mark.django_db
def test_run_hourly_market_sync_exception():
    with patch("apps.valuation.models.SpotPriceSnapshot.objects.filter", side_effect=RuntimeError("Snapshot fail")):
        res = run_hourly_market_sync()
        assert res["status"] == "FAILED"
        assert "Snapshot fail" in res["error"]
