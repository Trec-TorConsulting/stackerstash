"""Tests for curated pricing seed packs and daily internet pricing sync adapters."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from unittest.mock import patch

import httpx
import pytest
from django.core.cache import cache

from apps.accounts.models import ProviderCredential
from apps.catalog.models import CollectionItem, ReferenceSyncLog, StaticCardSpec, StaticNumismaticSpec
from apps.valuation.models import LocalPriceEntry, LocalPriceHistory, SpotPriceSnapshot
from apps.valuation.pricing_sync import (
    CuratedPacksAdapter,
    GroundedConsensusAdapter,
    NumistaSyncAdapter,
    ScryfallAdapter,
    StakTrakrAdapter,
    TcgCsvAdapter,
    run_daily_local_pricing_sync,
)


@pytest.mark.django_db
def test_curated_packs_offline_load_is_idempotent():
    cache.clear()
    res1 = run_daily_local_pricing_sync(offline=True)
    assert res1["status"] == ReferenceSyncLog.Status.SUCCESS
    assert res1["total_upserted"] >= 50
    first_count = LocalPriceEntry.objects.count()
    assert first_count >= 50
    assert LocalPriceHistory.objects.count() == first_count

    # Second run is idempotent (no duplicate LocalPriceEntry or LocalPriceHistory rows)
    res2 = run_daily_local_pricing_sync(offline=True)
    assert res2["status"] == ReferenceSyncLog.Status.SUCCESS
    assert LocalPriceEntry.objects.count() == first_count
    assert LocalPriceHistory.objects.count() == first_count

    # Verify copper round fixed retail band and Valcambi 0.5g refinery curve exist
    copper = LocalPriceEntry.objects.get(canonical_key="bullion:cu:generic_round:1oz_avdp")
    assert copper.mid_usd == Decimal("2.50")
    valcambi = LocalPriceEntry.objects.get(canonical_key="bullion:au:valcambi_bar:0.5g")
    assert valcambi.spot_multiplier == Decimal("1.2800")


@pytest.mark.django_db
def test_staktrakr_sync_and_upstream_failure_retention():
    cache.clear()
    SpotPriceSnapshot.objects.create(metal_type="GOLD", price_usd_per_troy_oz=Decimal("3600.00"))
    SpotPriceSnapshot.objects.create(metal_type="SILVER", price_usd_per_troy_oz=Decimal("42.00"))

    def _handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/spot/latest.json"):
            return httpx.Response(200, json={"data": {"xau": {"price": 3648.0}, "xag": {"price": 42.50}}})
        if path.endswith("/goldback/latest.json"):
            return httpx.Response(200, json={"data": {"g1": 7.48}})
        if path.endswith("/retail/latest.json"):
            return httpx.Response(
                200,
                json={
                    "data": {
                        "ase": {"low": 46.50, "median": 49.50, "high": 53.00, "vendor_count": 6},
                        "copper-round": {"low": 1.80, "median": 2.40, "high": 3.25, "vendor_count": 4},
                    }
                },
            )
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(_handler)) as client:
        res = StakTrakrAdapter().run(client=client, as_of_date=date(2026, 12, 18))

    assert res["status"] == "SUCCESS"
    assert res["upserted"] >= 11
    gb1 = LocalPriceEntry.objects.get(canonical_key="goldback:1", source_name="STAKTRAKR_V2")
    assert gb1.mid_usd == Decimal("7.48")
    ase = LocalPriceEntry.objects.get(canonical_key="bullion:ag:ase:1ozt", source_name="STAKTRAKR_V2")
    assert ase.pricing_basis == LocalPriceEntry.PricingBasis.SPOT_PLUS_PREMIUM
    assert ase.sample_count == 6

    # Upstream 503 failure retains prior STAKTRAKR_V2 entries
    def _fail_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="Service Unavailable")

    with httpx.Client(transport=httpx.MockTransport(_fail_handler)) as fail_client:
        res_fail = StakTrakrAdapter().run(client=fail_client, as_of_date=date(2026, 12, 19))

    assert res_fail["status"] == "FAILED"
    assert LocalPriceEntry.objects.filter(source_name="STAKTRAKR_V2").exists()


@pytest.mark.django_db
def test_tcgcsv_and_scryfall_finish_mapping_and_byte_cap(settings):
    cache.clear()
    StaticCardSpec.objects.create(
        ref_key="pkmn_swsh7_166",
        card_game="Pokémon",
        set_name="Evolving Skies",
        set_code="EVS",
        card_number="166",
        card_name="Umbreon VMAX",
    )
    StaticCardSpec.objects.create(
        ref_key="mtg_mh3_1",
        card_game="Magic: The Gathering",
        set_name="Modern Horizons 3",
        set_code="mh3",
        card_number="1",
        card_name="Guide of Souls",
    )

    def _tcg_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "/3/groups" in url:
            return httpx.Response(200, json={"results": [{"groupId": 2848, "name": "Evolving Skies", "abbreviation": "EVS"}]})
        if "/3/2848/products" in url:
            return httpx.Response(
                200,
                json={"results": [{"productId": 999, "name": "Umbreon VMAX", "extendedData": [{"name": "Number", "value": "166/203"}]}]},
            )
        if "/3/2848/prices" in url:
            return httpx.Response(
                200,
                json={
                    "results": [
                        {"productId": 999, "subTypeName": "Holofoil", "lowPrice": 700, "midPrice": 750, "highPrice": 820, "marketPrice": 745.50},
                        {"productId": 999, "subTypeName": "Reverse Holofoil", "lowPrice": 20, "midPrice": 25, "highPrice": 30, "marketPrice": 24.00},
                    ]
                },
            )
        return httpx.Response(200, json={"results": []})

    with httpx.Client(transport=httpx.MockTransport(_tcg_handler)) as client:
        tcg_res = TcgCsvAdapter().run(client=client, as_of_date=date(2026, 12, 18))

    assert tcg_res["status"] == "SUCCESS"
    assert tcg_res["upserted"] == 2
    holo = LocalPriceEntry.objects.get(
        canonical_key="card:pokemon:evs:166", finish_or_designation="Holofoil", source_name="TCGCSV"
    )
    assert holo.mid_usd == Decimal("745.50")

    def _scry_handler(request: httpx.Request) -> httpx.Response:
        if "bulk-data" in request.url.path:
            return httpx.Response(
                200,
                json={"data": [{"type": "oracle_cards", "download_uri": "https://data.scryfall.io/oracle.json"}]},
            )
        return httpx.Response(
            200,
            content=json.dumps(
                [
                    {"set": "mh3", "collector_number": "1", "prices": {"usd": "4.50", "usd_foil": "12.00", "usd_etched": "15.50"}},
                    {"set": "lea", "collector_number": "999", "prices": {"usd": "500.00"}},
                ]
            ).encode("utf-8"),
        )

    with httpx.Client(transport=httpx.MockTransport(_scry_handler)) as client:
        scry_res = ScryfallAdapter().run(client=client, as_of_date=date(2026, 12, 18))

    assert scry_res["status"] == "SUCCESS"
    assert scry_res["upserted"] == 3
    foil = LocalPriceEntry.objects.get(canonical_key="card:mtg:mh3:1", finish_or_designation="Foil", source_name="SCRYFALL")
    assert foil.mid_usd == Decimal("12.00")

    # Byte-cap rejection protects against oversized feed
    settings.LOCAL_PRICING_MAX_SYNC_BYTES = 50
    with httpx.Client(transport=httpx.MockTransport(_scry_handler)) as client:
        cap_res = ScryfallAdapter().run(client=client, as_of_date=date(2026, 12, 18))
    assert cap_res["status"] == "FAILED"
    assert LocalPriceEntry.objects.filter(source_name="SCRYFALL").count() == 3


@pytest.mark.django_db
def test_numista_budget_and_byok_isolation(user_a, settings):
    cache.clear()
    _, ws_a, _ = user_a
    # Workspace BYOK key must NEVER be used for global LocalPriceEntry sync
    ProviderCredential.objects.create(
        workspace=ws_a,
        provider=ProviderCredential.Provider.NUMISTA_KEY,
        encrypted_value="enc",
        masked_hint="****",
    )
    settings.NUMISTA_SYNC_API_KEY = ""
    with patch("apps.valuation.pricing_sync.os.getenv", return_value=""):
        skip_res = NumistaSyncAdapter().run(as_of_date=date(2026, 12, 18))
    assert skip_res["status"] == "SKIPPED"

    # Configure operator sync key with budget=2 (1 type uses 1 issue + 1 prices request)
    settings.NUMISTA_SYNC_API_KEY = "operator-sync-key"
    settings.LOCAL_PRICING_NUMISTA_DAILY_BUDGET = 2
    StaticNumismaticSpec.objects.create(
        ref_key="us_morgan_1881_s",
        title="1881-S Morgan Dollar",
        country="United States",
        series="Morgan Dollar",
        year_start=1881,
        metal_type="SILVER",
        fine_troy_oz=Decimal("0.773451"),
        catalog_numbers={"numista_type_id": 1492, "numista_issue_id": 9001},
    )
    StaticNumismaticSpec.objects.create(
        ref_key="us_morgan_1882_s",
        title="1882-S Morgan Dollar",
        country="United States",
        series="Morgan Dollar",
        year_start=1882,
        metal_type="SILVER",
        fine_troy_oz=Decimal("0.773451"),
        catalog_numbers={"numista_type_id": 1493, "numista_issue_id": 9002},
    )
    StaticNumismaticSpec.objects.create(
        ref_key="us_morgan_1883_s",
        title="1883-S Morgan Dollar",
        country="United States",
        series="Morgan Dollar",
        year_start=1883,
        metal_type="SILVER",
        fine_troy_oz=Decimal("0.773451"),
        catalog_numbers={"numista_type_id": 1494, "numista_issue_id": 9003},
    )

    def _numista_handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("Numista-API-Key") == "operator-sync-key"
        return httpx.Response(
            200,
            json={"currency": "USD", "prices": [{"grade": "VF", "price": 42.0}, {"grade": "AU", "price": 58.0}]},
        )

    with httpx.Client(transport=httpx.MockTransport(_numista_handler)) as client:
        res = NumistaSyncAdapter().run(client=client, as_of_date=date(2026, 12, 18))

    assert res["status"] == "SUCCESS"
    assert res["requests_used"] == 2
    assert res["upserted"] == 4
    # Daily budget exhausted on second run same day
    with httpx.Client(transport=httpx.MockTransport(_numista_handler)) as client:
        res2 = NumistaSyncAdapter().run(client=client, as_of_date=date(2026, 12, 18))
    assert res2["status"] == "SKIPPED"
    # CuratedPacksAdapter runs cleanly even without network
    assert CuratedPacksAdapter().run(dry_run=True)["upserted"] >= 50


@pytest.mark.django_db
def test_grounded_consensus_respects_daily_cap_and_requires_citations(user_a, settings):
    cache.clear()
    _, ws_a, _ = user_a
    settings.LOCAL_PRICING_GROUNDED_DAILY_CAP = 1
    CollectionItem.objects.create(
        workspace=ws_a,
        title="2024 Practical Peacock Proof Coin (NGC Gem)",
        category=CollectionItem.Category.SLAB,
        year="2024",
        grading_service=CollectionItem.GradingService.NGC,
        grade="GEM PROOF",
        metal_type=CollectionItem.MetalType.NONE,
    )
    CollectionItem.objects.create(
        workspace=ws_a,
        title="2026 VeeFriends Scribble Sommelier Medal",
        category=CollectionItem.Category.SLAB,
        year="2026",
        grading_service=CollectionItem.GradingService.NGC,
        grade="GEM PROOF",
        metal_type=CollectionItem.MetalType.NONE,
    )

    def _gemini_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "low_usd": 35,
                                            "mid_usd": 45,
                                            "high_usd": 55,
                                            "note": "Sold comps $42.00 and $48.00",
                                        }
                                    )
                                }
                            ]
                        },
                        "groundingMetadata": {
                            "groundingChunks": [
                                {"web": {"title": "Dealer A $42.00", "uri": "https://example.com/a"}},
                                {"web": {"title": "Auction B $48.00", "uri": "https://example.com/b"}},
                            ]
                        },
                    }
                ]
            },
        )

    with (
        patch("apps.accounts.platform_vision.platform_gemini_api_key", return_value="platform-key"),
        httpx.Client(transport=httpx.MockTransport(_gemini_handler)) as client,
    ):
        res = GroundedConsensusAdapter().run(client=client, as_of_date=date(2026, 12, 18))

    assert res["status"] == "SUCCESS"
    assert res["upserted"] == 1
    assert LocalPriceEntry.objects.filter(source_name="GROUNDED_CONSENSUS").count() == 1


@pytest.mark.django_db
def test_numista_sync_adapter_reads_db_platform_setting(settings):
    from apps.accounts.models import PlatformSetting
    from apps.catalog.models import StaticNumismaticSpec
    from apps.valuation.pricing_sync import NumistaSyncAdapter

    cache.clear()
    settings.NUMISTA_SYNC_API_KEY = ""
    settings.LOCAL_PRICING_NUMISTA_DAILY_BUDGET = 2
    ps = PlatformSetting(key="NUMISTA_SYNC_API_KEY")
    ps.set_value("db-numista-sync-key")
    ps.save()

    StaticNumismaticSpec.objects.create(
        ref_key="us_peace_1922",
        title="1922 Peace Dollar",
        country="United States",
        series="Peace Dollar",
        year_start=1922,
        metal_type="SILVER",
        fine_troy_oz=Decimal("0.773451"),
        catalog_numbers={"numista_type_id": 5580, "numista_issue_id": 9100},
    )

    def _handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("Numista-API-Key") == "db-numista-sync-key"
        return httpx.Response(
            200,
            json={"currency": "USD", "prices": [{"grade": "AU", "price": 38.0}]},
        )

    with httpx.Client(transport=httpx.MockTransport(_handler)) as client:
        res = NumistaSyncAdapter().run(client=client, as_of_date=date(2026, 12, 19))

    assert res["status"] == "SUCCESS"
    assert res["upserted"] == 1

