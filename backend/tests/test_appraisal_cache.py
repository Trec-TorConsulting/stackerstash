"""Workspace AI appraisal cache and exact photo-grade cache."""

from decimal import Decimal
from unittest.mock import patch

import pytest

from apps.accounts.models import ProviderCredential
from apps.catalog.models import CollectionItem
from apps.valuation.appraisal_cache import (
    lookup_market_appraisal,
    lookup_photo_grade,
    store_market_appraisal,
    store_photo_grade,
)
from apps.valuation.models import AppraisalAiCache, PhotoGradeCache, SpotPriceSnapshot, ValuationHistory
from apps.valuation.services import appraise_item

_GRADE = {
    "estimated_grade": "AU55",
    "estimated_grade_range": "AU50-AU58",
    "estimated_grade_rationale": "Light wear on the high points.",
}


def _coin(ws, **kwargs):
    defaults = {
        "title": "1921 Morgan Dollar",
        "category": CollectionItem.Category.COIN,
        "year": "1921",
        "metal_type": CollectionItem.MetalType.SILVER,
        "weight_value": Decimal("0.773400"),
        "purity": Decimal("0.900000"),
    }
    defaults.update(kwargs)
    return CollectionItem.objects.create(workspace=ws, **defaults)


@pytest.mark.django_db
def test_tables_exist_and_cache_is_workspace_scoped(user_a, user_b):
    _, ws_a, _ = user_a
    _, ws_b, _ = user_b
    item_a = _coin(ws_a)
    item_b = _coin(ws_b)
    store_market_appraisal(
        item_a,
        ws_a,
        Decimal("40.00"),
        {"mid_usd": "40.00", "valuation_drivers": ["cached"]},
        spots={CollectionItem.MetalType.SILVER: Decimal("30")},
    )
    assert AppraisalAiCache.objects.filter(workspace=ws_a).count() == 1
    assert lookup_market_appraisal(
        item_b, ws_b, spots={CollectionItem.MetalType.SILVER: Decimal("30")}
    ) is None
    store_photo_grade(ws_a, "a" * 64, _GRADE)
    assert PhotoGradeCache.objects.filter(workspace=ws_a).count() == 1
    assert lookup_photo_grade(ws_b, "a" * 64) is None


@pytest.mark.django_db
def test_spot_band_and_exact_photo_bytes(user_a):
    _, ws, _ = user_a
    item = _coin(ws)
    spots_ok = {CollectionItem.MetalType.SILVER: Decimal("30.0000")}
    store_market_appraisal(
        item,
        ws,
        Decimal("40.00"),
        {"mid_usd": "40.00"},
        spots=spots_ok,
    )
    within = lookup_market_appraisal(
        item, ws, spots={CollectionItem.MetalType.SILVER: Decimal("30.2000")}
    )
    outside = lookup_market_appraisal(
        item, ws, spots={CollectionItem.MetalType.SILVER: Decimal("31.0000")}
    )
    assert within is not None
    assert within[0] == Decimal("40.00")
    assert outside is None

    exact = "ab" * 32
    near = "ac" * 32
    store_photo_grade(ws, exact, _GRADE)
    assert lookup_photo_grade(ws, exact)["estimated_grade"] == "AU55"
    assert lookup_photo_grade(ws, near) is None


def _secret(workspace, provider):
    if provider in {
        ProviderCredential.Provider.GREYSHEET_KEY,
        ProviderCredential.Provider.GREYSHEET_TOKEN,
    }:
        return "test-secret"
    return ""


@pytest.mark.django_db
@patch("apps.valuation.services.lookup_zero_key_public_comps", return_value=None)
@patch("apps.valuation.services.lookup_greysheet")
@patch("apps.valuation.services._get_workspace_secret", side_effect=_secret)
@patch("apps.vision.services.estimate_item_value_with_ai")
def test_cache_hit_still_runs_greysheet_and_429_is_not_stored(mock_ai, _secret_mock, mock_gs, _comps, user_a):
    _, ws, _ = user_a
    SpotPriceSnapshot.objects.create(
        metal_type=CollectionItem.MetalType.SILVER,
        price_usd_per_troy_oz=Decimal("30.0000"),
    )
    mock_gs.return_value = {"market_value": Decimal("42.00"), "source": "GREYSHEET"}
    item = _coin(ws)
    store_market_appraisal(
        item,
        ws,
        Decimal("40.00"),
        {
            "mid_usd": "40.00",
            "low_usd": "36.00",
            "high_usd": "44.00",
            "valuation_drivers": ["Cached market"],
            "collectibility_tier": "SEMI_NUMISMATIC",
            "hold_outlook": "Cached outlook.",
            "inferred_specs": {"designer": "George T. Morgan"},
        },
        spots={CollectionItem.MetalType.SILVER: Decimal("30.0000")},
    )

    updated = appraise_item(item, ws)

    mock_ai.assert_not_called()
    mock_gs.assert_called()
    hist = ValuationHistory.objects.filter(item=updated).first()
    assert hist.raw_payload["ai_status"] == "CACHE_HIT"

    AppraisalAiCache.objects.all().delete()
    from django.core.cache import cache

    cache.clear()
    mock_ai.return_value = (None, {"gemini_quota_hit": True})
    bare = _coin(ws, title="1922 Peace Dollar", year="1922")
    appraise_item(bare, ws)
    assert AppraisalAiCache.objects.filter(workspace=ws, cache_key__isnull=False).count() == 0


@pytest.mark.django_db
@patch("apps.valuation.appraisal_cache.item_photo_sha256", return_value="bb" * 32)
@patch("apps.valuation.services.lookup_zero_key_public_comps", return_value=None)
@patch("apps.vision.services.estimate_item_value_with_ai")
def test_user_locked_grade_survives_photo_cache_hit(mock_ai, _comps, _sha, user_a):
    _, ws, _ = user_a
    SpotPriceSnapshot.objects.create(
        metal_type=CollectionItem.MetalType.SILVER,
        price_usd_per_troy_oz=Decimal("30.0000"),
    )
    mock_ai.return_value = (
        Decimal("55.00"),
        {
            "mid_usd": "55.00",
            "low_usd": "50.00",
            "high_usd": "60.00",
            "estimated_grade": "MS70",
            "estimated_grade_range": "MS69-MS70",
            "estimated_grade_rationale": "Cache wanted mint state.",
            "valuation_drivers": ["fill"],
            "collectibility_tier": "SEMI_NUMISMATIC",
            "hold_outlook": "Hold.",
            "inferred_specs": {"designer": "George T. Morgan"},
        },
    )
    store_photo_grade(
        ws,
        "bb" * 32,
        {
            "estimated_grade": "MS70",
            "estimated_grade_range": "MS69-MS70",
            "estimated_grade_rationale": "Cached mint state.",
        },
    )
    item = _coin(
        ws,
        estimated_grade="AU55",
        estimated_grade_rationale="User saw wear on the cheek.",
        specs_provenance={"estimated_grade": "USER"},
    )

    updated = appraise_item(item, ws)

    assert updated.estimated_grade == "AU55"
    assert updated.specs_provenance["estimated_grade"] == "USER"


@pytest.mark.django_db
def test_duplicate_flipper_and_double_purity_share_cache_key(user_a):
    from apps.valuation.appraisal_cache import APPRAISAL_CACHE_VERSION, canonical_cache_key

    assert APPRAISAL_CACHE_VERSION == 4
    _, ws, _ = user_a

    # Identical NGC MS68 St. Helena coins entered via COIN vs FLIPPER scan must share cache key
    coin_item = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.COIN,
        title="2020 St. Helena 10 Pence Spade Guinea",
        series="Spade Guinea",
        year="2020",
        grading_service=CollectionItem.GradingService.NGC,
        grade="MS68",
        metal_type=CollectionItem.MetalType.NONE,
    )
    flipper_item = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.FLIPPER,
        title="2020 St. Helena 10 Pence Spade Guinea",
        series="Spade Guinea",
        year="2020",
        grading_service=CollectionItem.GradingService.NGC,
        grade="MS68",
        metal_type=CollectionItem.MetalType.NONE,
    )
    assert canonical_cache_key(coin_item) == canonical_cache_key(flipper_item)

    # Double-applied Morgan Dollar purity (0.7734 OZ_T with 0.90 purity -> normalized 0.773451)
    # must match standard 26.73g * 0.90 Morgan Dollar in cache key computation
    morgan_double = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.COIN,
        title="1880 Morgan Dollar",
        series="Morgan Dollar",
        year="1880",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("0.7734"),
        weight_unit=CollectionItem.WeightUnit.OZ_T,
        purity=Decimal("0.9000"),
        estimated_grade="VF30",
    )
    morgan_gross = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.COIN,
        title="1880 Morgan Dollar",
        series="Morgan Dollar",
        year="1880",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("26.7300"),
        weight_unit=CollectionItem.WeightUnit.G,
        purity=Decimal("0.9000"),
        estimated_grade="VF30",
    )
    assert canonical_cache_key(morgan_double) == canonical_cache_key(morgan_gross)
