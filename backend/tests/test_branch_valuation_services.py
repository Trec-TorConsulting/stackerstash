"""Branch-coverage tests for apps.valuation.services helpers and appraisal orchestration."""

from __future__ import annotations

import threading
import time
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.utils import timezone

from apps.catalog.models import CollectionItem, StaticGradingReference
from apps.valuation import services
from apps.valuation.models import SpotPriceSnapshot


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.mark.django_db
def test_refresh_spot_prices_respects_cooldown_and_global_scope():
    SpotPriceSnapshot.objects.create(metal_type="SILVER", price_usd_per_troy_oz=Decimal("30"))
    cache.set(services._SPOT_FETCH_COOLDOWN_KEY, True, timeout=60)
    with patch.object(services, "fetch_spot_prices_from_gold_api") as fetch:
        spots = services.refresh_spot_prices()  # workspace=None -> every bullion item
    fetch.assert_not_called()
    assert spots["SILVER"] == Decimal("30.0000")


@pytest.mark.django_db
def test_grading_roi_with_partial_fee_schedule_rows():
    StaticGradingReference.objects.create(
        ref_key="fee_pcgs_economy",
        record_kind=StaticGradingReference.RecordKind.FEE_SCHEDULE,
        grading_service="PCGS",
        fee_usd=None,
        shipping_buffer_usd=Decimal("15.00"),
    )
    assert services.compute_grading_roi_usd(10, 100, service="PCGS", tier="ECONOMY") == Decimal("50.00")


@pytest.mark.django_db
def test_merge_specs_does_not_override_other_non_ai_provenance(user_a):
    _, ws, _ = user_a
    item = CollectionItem.objects.create(
        workspace=ws, title="Coin", mint_mark="D", specs_provenance={"mint_mark": "PCGS"}
    )
    services._merge_enriched_specs(item, [("NUMISTA", {"mint_mark": "S"})])
    assert item.mint_mark == "D"


@pytest.mark.django_db
def test_reconcile_with_results_dict_and_goldback_grounding_boundaries(user_a):
    _, ws, _ = user_a
    item = CollectionItem.objects.create(
        workspace=ws, title="Goldback", category="PAPER", melt_value_unit=Decimal("10.00")
    )
    bench = {"low_usd": "19.50", "mid_usd": "20.25", "high_usd": "21.00", "denomination": "1"}

    # results dict without an "ai" key leaves ai_val untouched.
    out = services.reconcile_item_valuation(item, results={"cert": None}, goldback_bench=bench)
    assert out["sources_payload"]["GOLDBACK_EXCHANGE"]["value"] == "20.25"

    # AI quote already inside 1.5x-3x of melt is retained.
    out = services.reconcile_item_valuation(
        item, ai_val=Decimal("20.00"), ai_raw={"valuation_drivers": ["dup", "dup"]}, goldback_bench=bench
    )
    assert out["market_value_unit"] == Decimal("20.00")
    assert out["valuation_drivers"].count("dup") == 1

    # No melt value -> AI quote is never re-grounded.
    item.melt_value_unit = Decimal("0.00")
    out = services.reconcile_item_valuation(item, ai_val=Decimal("500.00"), ai_raw={}, goldback_bench=bench)
    assert out["market_value_unit"] == Decimal("500.00")


@pytest.mark.django_db
def test_appraise_item_provider_timeout_card_guide_and_ai_bookkeeping(user_a):
    _, ws, _ = user_a
    SpotPriceSnapshot.objects.create(metal_type="SILVER", price_usd_per_troy_oz=Decimal("30"))
    item = CollectionItem.objects.create(
        workspace=ws,
        title="Lightning Bolt",
        category="CARD",
        attributes={"card_game": "magic", "raw_condition": "NM"},
        ai_enqueued_at=timezone.now(),
    )
    gate = threading.Event()

    def slow_ai(*_a, **_k):
        gate.wait(1.0)
        return None

    def fast_timeout(fs, timeout=None):  # noqa: ARG001
        time.sleep(0.3)
        yield from (f for f in list(fs) if f.done())
        raise TimeoutError

    card_guide = {
        "source": "SCRYFALL",
        "market_value": "1.00",
        "catalog_numbers": {"empty": "", "set": "LEA"},
        "specs": {"set_name": "Alpha"},
    }
    with patch("apps.vision.services.estimate_item_value_with_ai", slow_ai), patch.object(
        services, "as_completed", fast_timeout
    ), patch.object(services, "lookup_scryfall_card", return_value=card_guide):
        out = services.appraise_item(item, ws)
    gate.set()
    assert out.catalog_numbers.get("set") == "LEA" and "empty" not in out.catalog_numbers

    # Raw coin: existing raw_condition is preserved and repeated quota hits keep the original enqueue time.
    coin = CollectionItem.objects.create(
        workspace=ws,
        title="Morgan",
        category="COIN",
        metal_type="SILVER",
        attributes={"raw_condition": "AU"},
        ai_enqueued_at=timezone.now(),
    )
    ai_raw = {"raw_condition": "MS", "gemini_quota_hit": True, "ai_provider": "OLLAMA", "estimated_grade": "MS63"}
    with patch("apps.vision.services.estimate_item_value_with_ai", return_value=(Decimal("40.00"), ai_raw)):
        out = services.appraise_item(coin, ws)
    assert out.attributes["raw_condition"] == "AU"
