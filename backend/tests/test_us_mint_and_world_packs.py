from __future__ import annotations

import pytest

from apps.catalog.models import StaticNumismaticSpec
from apps.catalog.reference_catalog import match_static_reference
from apps.catalog.reference_sync import get_reference_coverage_status, seed_static_reference_catalog


@pytest.mark.django_db
def test_new_us_mint_and_world_packs_seed_and_match():
    seed_static_reference_catalog()

    # Early copper, early silver, seated, trade dollar, pre-1933 gold, modern quarters, world LMU
    assert StaticNumismaticSpec.objects.filter(ref_key="us_large_cent_1793").exists()
    assert StaticNumismaticSpec.objects.filter(ref_key="us_trade_dollar_1877_CC").exists()
    assert StaticNumismaticSpec.objects.filter(ref_key="us_gold_3_dollar_1854").exists()
    assert StaticNumismaticSpec.objects.filter(ref_key="us_gold_20_saint_1907").exists()
    assert StaticNumismaticSpec.objects.filter(ref_key="us_awq_2024_1").exists()
    assert StaticNumismaticSpec.objects.filter(ref_key="us_silver_proof_2019_plus_quarter").exists()
    assert StaticNumismaticSpec.objects.filter(ref_key="lmu_gold_20_francs").exists()

    # Offline match checks
    m_gold = match_static_reference("1907 $20 SAINT-GAUDENS DOUBLE EAGLE", {"year": "1907"})
    assert m_gold is not None and m_gold["matched"] is True

    m_sov = match_static_reference("BRITISH GOLD SOVEREIGN", {})
    assert m_sov is not None and m_sov["matched"] is True

    status = get_reference_coverage_status()
    assert status["domains"]["us_coins"]["complete"] is True
    assert status["domains"]["bullion"]["complete"] is True
