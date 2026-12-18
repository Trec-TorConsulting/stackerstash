from __future__ import annotations

import json
from pathlib import Path

from apps.catalog.fractional_metal import (
    detect_fractional_manufacturer,
    normalize_fractional_metal_candidate,
    resolve_panda_weight_standard,
)


def test_fractional_manufacturer_detection_and_normalization():
    mfg_valcambi = detect_fractional_manufacturer("Valcambi Suisse 50x1g Gold CombiBar")
    assert mfg_valcambi is not None
    assert mfg_valcambi["key"] == "VALCAMBI_COMBIBAR"
    assert mfg_valcambi["premium_tier"] == "HIGH_LIQUIDITY_ASSAY"

    mfg_monarch = detect_fractional_manufacturer("Monarch Precious Metals 1/4 oz Silver Round")
    assert mfg_monarch is not None
    assert mfg_monarch["key"] == "MONARCH_POURED"

    cand = normalize_fractional_metal_candidate(
        {
            "title": "Geiger Edelmetalle 1g Gold Square",
            "metal_type": "GOLD",
            "category": "BAR",
        }
    )
    assert cand["fractional_metal_key"] == "1_G"
    assert cand["fractional_manufacturer"] == "GEIGER_SQUARE"
    assert cand["weight_value"] == 1.0
    assert cand["weight_unit"] == "G"


def test_chinese_panda_gram_vs_troy_oz_standard():
    pre_2016 = resolve_panda_weight_standard(2014, "Chinese Gold Panda")
    assert pre_2016 is not None
    assert pre_2016["weight_unit"] == "OZ_T"

    post_2016 = resolve_panda_weight_standard(2022, "Chinese Gold Panda 30g")
    assert post_2016 is not None
    assert post_2016["weight_unit"] == "G"


def test_bullion_and_hallmarks_sovereign_fractionals_present():
    path = Path(__file__).resolve().parents[1] / "apps/catalog/fixtures/reference/packs/numismatics/bullion_and_hallmarks.json"
    rows = json.loads(path.read_text())
    keys = {r["ref_key"] for r in rows}
    for expected in (
        "cn_gold_panda_30g",
        "cn_gold_panda_8g",
        "au_gold_kangaroo_1_10oz",
        "au_silver_kookaburra_10oz",
        "at_gold_philharmonic_1_25oz",
        "us_gold_buffalo_1_10oz_2008",
    ):
        assert expected in keys
