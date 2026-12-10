"""Deterministic tier, drivers, outlook, and catalog title."""

from decimal import Decimal
from unittest.mock import patch

import pytest

from apps.accounts.models import ProviderCredential
from apps.catalog.models import CollectionItem
from apps.valuation.models import SpotPriceSnapshot
from apps.valuation.narrative import rule_collectibility_tier
from apps.valuation.services import appraise_item


def _item(ws, **kwargs):
    defaults = {
        "title": "Sample",
        "category": CollectionItem.Category.COIN,
        "metal_type": CollectionItem.MetalType.SILVER,
        "weight_value": Decimal("0.773400"),
        "purity": Decimal("0.900000"),
    }
    defaults.update(kwargs)
    return CollectionItem.objects.create(workspace=ws, **defaults)


@pytest.mark.django_db
def test_tier_rules_for_key_date_bullion_numismatic_and_card(user_a):
    _, ws, _ = user_a
    key = _item(ws, title="1893-S Morgan", is_key_date=True)
    assert rule_collectibility_tier(key, Decimal("3000"), Decimal("20")) == "KEY_DATE_COLLECTIBLE"

    rnd = _item(
        ws,
        title="American Silver Eagle",
        category=CollectionItem.Category.ROUND,
        series="American Silver Eagle",
    )
    assert rule_collectibility_tier(rnd, Decimal("32"), Decimal("30")) == "BULLION"

    coin = _item(ws, title="Morgan Dollar")
    assert rule_collectibility_tier(coin, Decimal("80"), Decimal("20")) == "NUMISMATIC"

    card = _item(
        ws,
        title="Charizard",
        category=CollectionItem.Category.CARD,
        metal_type=CollectionItem.MetalType.NONE,
        weight_value=Decimal("0"),
        purity=Decimal("0"),
    )
    assert rule_collectibility_tier(card, Decimal("400"), Decimal("0")) == "NUMISMATIC"
    assert rule_collectibility_tier(card, Decimal("10"), Decimal("0")) != "BULLION"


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
def test_skipped_ai_drivers_name_melt_and_greysheet_without_invented_upside(
    mock_ai, _secret_mock, mock_gs, _comps, user_a
):
    _, ws, _ = user_a
    SpotPriceSnapshot.objects.create(
        metal_type=CollectionItem.MetalType.SILVER,
        price_usd_per_troy_oz=Decimal("30.0000"),
    )
    mock_gs.return_value = {"market_value": Decimal("180.00"), "source": "GREYSHEET"}
    item = _item(
        ws,
        title="1881-S Morgan Dollar",
        year="1881",
        mint_mark="S",
        series="Morgan Dollar",
        grading_service=CollectionItem.GradingService.PCGS,
        grade="MS65",
        cert_number="12345678",
        mintage=12_760_000,
        composition="90% silver",
        gross_weight_grams=Decimal("26.7300"),
        diameter_mm=Decimal("38.10"),
        thickness_mm=Decimal("2.40"),
        edge_type="Reeded",
        designer="George T. Morgan",
        collectibility_tier="NUMISMATIC",
        hold_outlook="Already filled.",
        valuation_drivers=["seed"],
    )
    updated = appraise_item(item, ws)
    mock_ai.assert_not_called()
    blob = " ".join(updated.valuation_drivers)
    assert "Greysheet" in blob
    assert "melt" in blob.lower()
    assert "luster" not in blob.lower()
    assert updated.grading_upside_usd is None


@pytest.mark.django_db
@patch("apps.valuation.services.lookup_zero_key_public_comps", return_value=None)
@patch("apps.vision.services.estimate_item_value_with_ai")
def test_title_precedence_user_ai_and_rule(mock_ai, _comps, user_a):
    _, ws, _ = user_a
    SpotPriceSnapshot.objects.create(
        metal_type=CollectionItem.MetalType.SILVER,
        price_usd_per_troy_oz=Decimal("30.0000"),
    )
    mock_ai.return_value = (
        Decimal("40.00"),
        {
            "mid_usd": "40.00",
            "low_usd": "35.00",
            "high_usd": "45.00",
            "normalized_title": "1921 Morgan Dollar",
            "valuation_drivers": ["AI driver"],
            "collectibility_tier": "SEMI_NUMISMATIC",
            "hold_outlook": "AI outlook.",
            "inferred_specs": {
                "mintage": 1,
                "composition": "90% silver",
                "gross_weight_grams": "26.73",
                "diameter_mm": "38.1",
                "thickness_mm": "2.4",
                "edge_type": "Reeded",
                "designer": "Morgan",
            },
        },
    )
    user_item = _item(
        ws,
        title="My Coin",
        specs_provenance={"title": "USER"},
        year="1921",
        series="Morgan Dollar",
    )
    assert appraise_item(user_item, ws).title == "My Coin"

    ai_item = _item(ws, title="messy", year="1921", series="Morgan Dollar")
    ai_updated = appraise_item(ai_item, ws)
    assert ai_updated.title == "1921 Morgan Dollar"
    assert ai_updated.specs_provenance["title"] == "AI"

    mock_ai.return_value = (
        Decimal("40.00"),
        {
            "mid_usd": "40.00",
            "low_usd": "35.00",
            "high_usd": "45.00",
            "valuation_drivers": ["AI driver"],
            "collectibility_tier": "SEMI_NUMISMATIC",
            "hold_outlook": "AI outlook.",
            "inferred_specs": {
                "mintage": 1,
                "composition": "90% silver",
                "gross_weight_grams": "26.73",
                "diameter_mm": "38.1",
                "thickness_mm": "2.4",
                "edge_type": "Reeded",
                "designer": "Morgan",
            },
        },
    )
    rule_item = _item(
        ws,
        title="",
        year="1921",
        mint_mark="D",
        series="Morgan Dollar",
        grade="VF30",
        specs_provenance={"title": "AUTO"},
    )
    rule_updated = appraise_item(rule_item, ws)
    assert rule_updated.title == "1921-D Morgan Dollar VF30"
    assert rule_updated.specs_provenance["title"] == "RULE"
