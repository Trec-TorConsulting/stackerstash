"""Detail-coverage gate: skip AI only when market, specs, grade, and narrative are already filled."""

from decimal import Decimal
from unittest.mock import patch

import pytest

from apps.accounts.models import ProviderCredential
from apps.catalog.models import CollectionItem
from apps.valuation.ai_gate import coverage_gaps, note_platform_vision_use
from apps.valuation.models import SpotPriceSnapshot, ValuationHistory
from apps.valuation.services import appraise_item


def _filled_specs() -> dict:
    return {
        "mintage": 12_760_000,
        "composition": "90% silver",
        "gross_weight_grams": Decimal("26.7300"),
        "diameter_mm": Decimal("38.10"),
        "thickness_mm": Decimal("2.40"),
        "edge_type": "Reeded",
        "designer": "George T. Morgan",
    }


@pytest.mark.django_db
def test_certified_coin_with_guide_and_filled_specs_has_no_gaps(user_a):
    _, ws, _ = user_a
    item = CollectionItem(
        workspace=ws,
        title="1881-S Morgan Dollar",
        category=CollectionItem.Category.COIN,
        grading_service=CollectionItem.GradingService.PCGS,
        grade="MS65",
        cert_number="12345678",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("0.773400"),
        purity=Decimal("0.900000"),
        collectibility_tier=CollectionItem.CollectibilityTier.NUMISMATIC,
        hold_outlook="Long-term numismatic hold.",
        valuation_drivers=["PCGS price guide $180.00"],
        melt_value_unit=Decimal("20.00"),
        **_filled_specs(),
    )
    gaps = coverage_gaps(
        item,
        non_melt_quotes=[{"market_value": Decimal("180.00"), "source": "GREYSHEET"}],
        like_item_anchor={"median_usd": Decimal("30.00"), "count": 2},
    )
    assert gaps == set()


@pytest.mark.django_db
def test_coin_with_only_melt_or_vault_peer_has_market_gap(user_a):
    _, ws, _ = user_a
    item = CollectionItem(
        workspace=ws,
        title="1921 Morgan Dollar",
        category=CollectionItem.Category.COIN,
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("0.773400"),
        purity=Decimal("0.900000"),
        melt_value_unit=Decimal("22.00"),
    )
    gaps = coverage_gaps(
        item,
        non_melt_quotes=[None, {"source": "VAULT"}],
        like_item_anchor={"median_usd": Decimal("40.00"), "count": 3},
    )
    assert "market" in gaps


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
def test_covered_slab_skips_ai_and_keeps_explainability(mock_ai, _secret_mock, mock_gs, _comps, user_a):
    _, ws, _ = user_a
    SpotPriceSnapshot.objects.create(
        metal_type=CollectionItem.MetalType.SILVER,
        price_usd_per_troy_oz=Decimal("30.0000"),
    )
    mock_gs.return_value = {
        "market_value": Decimal("180.00"),
        "source": "GREYSHEET",
    }
    item = CollectionItem.objects.create(
        workspace=ws,
        title="1881-S Morgan Dollar MS65",
        category=CollectionItem.Category.COIN,
        grading_service=CollectionItem.GradingService.PCGS,
        grade="MS65",
        cert_number="12345678",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("0.773400"),
        purity=Decimal("0.900000"),
        collectibility_tier=CollectionItem.CollectibilityTier.NUMISMATIC,
        hold_outlook="Long-term numismatic hold.",
        valuation_drivers=["PCGS price guide already on the item."],
        estimated_grade_rationale="Cartwheel luster across both sides.",
        **_filled_specs(),
    )

    updated = appraise_item(item, ws)

    mock_ai.assert_not_called()
    assert updated.collectibility_tier
    assert updated.hold_outlook
    assert updated.valuation_drivers
    assert updated.estimated_grade_rationale == "Cartwheel luster across both sides."
    hist = ValuationHistory.objects.filter(item=updated).first()
    assert hist is not None
    assert hist.raw_payload["ai_status"] == "SKIPPED_COVERED"
    assert note_platform_vision_use(skipped=True) is False


@pytest.mark.django_db
@patch("apps.valuation.services.lookup_zero_key_public_comps", return_value=None)
@patch("apps.vision.services.estimate_item_value_with_ai")
def test_numismatic_coin_with_only_melt_calls_ai(mock_ai, _comps, user_a):
    _, ws, _ = user_a
    SpotPriceSnapshot.objects.create(
        metal_type=CollectionItem.MetalType.SILVER,
        price_usd_per_troy_oz=Decimal("30.0000"),
    )
    mock_ai.return_value = (
        Decimal("40.00"),
        {
            "low_usd": "35.00",
            "mid_usd": "40.00",
            "high_usd": "48.00",
            "valuation_drivers": ["Common date premium"],
            "collectibility_tier": "SEMI_NUMISMATIC",
            "hold_outlook": "Modest premium over melt.",
            "inferred_specs": {"designer": "George T. Morgan"},
            "photo_inspected": False,
        },
    )
    item = CollectionItem.objects.create(
        workspace=ws,
        title="1921 Morgan Dollar",
        category=CollectionItem.Category.COIN,
        year="1921",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("0.773400"),
        purity=Decimal("0.900000"),
    )

    updated = appraise_item(item, ws)

    mock_ai.assert_called_once()
    hist = ValuationHistory.objects.filter(item=updated).first()
    assert hist is not None
    assert hist.raw_payload["ai_status"] == "CALLED"
    assert updated.market_value_unit == Decimal("40.00")


@pytest.mark.django_db
@patch("apps.valuation.services.lookup_zero_key_public_comps", return_value=None)
@patch("apps.vision.services.estimate_item_value_with_ai")
def test_user_locked_grade_survives_text_only_follow_up(mock_ai, _comps, user_a):
    _, ws, _ = user_a
    SpotPriceSnapshot.objects.create(
        metal_type=CollectionItem.MetalType.SILVER,
        price_usd_per_troy_oz=Decimal("30.0000"),
    )
    mock_ai.return_value = (
        Decimal("55.00"),
        {
            "low_usd": "50.00",
            "mid_usd": "55.00",
            "high_usd": "60.00",
            "estimated_grade": "MS70",
            "estimated_grade_range": "MS69-MS70",
            "estimated_grade_rationale": "Model wanted a higher grade.",
            "valuation_drivers": ["Text-only market fill"],
            "collectibility_tier": "SEMI_NUMISMATIC",
            "hold_outlook": "Hold.",
            "inferred_specs": {"designer": "George T. Morgan"},
        },
    )
    item = CollectionItem.objects.create(
        workspace=ws,
        title="1921 Morgan Dollar",
        category=CollectionItem.Category.COIN,
        year="1921",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("0.773400"),
        purity=Decimal("0.900000"),
        estimated_grade="AU55",
        estimated_grade_rationale="User saw wear on the cheek.",
        specs_provenance={"estimated_grade": "USER"},
    )

    updated = appraise_item(item, ws)

    assert mock_ai.call_args.kwargs["include_photos"] is False
    assert updated.estimated_grade == "AU55"
    assert updated.estimated_grade_rationale == "User saw wear on the cheek."
    assert updated.specs_provenance["estimated_grade"] == "USER"
