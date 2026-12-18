from __future__ import annotations

from decimal import Decimal

from apps.catalog.reference_data.storage_fit import (
    GRADED_SLAB_DIMENSIONS,
    recommend_storage_fit,
)


def test_flip_2x2_cardboard_and_pvc_vs_mylar():
    res_pvc = recommend_storage_fit(
        category="COIN",
        diameter_mm=24.26,
        holder_type="PLASTIC_2X2_PVC",
        holder_material="PVC",
    )
    assert res_pvc["pvc_risk"] is True
    assert res_pvc["flip_fit"]["window_fit"]["window_mm"] == 25.0
    assert "PVC" in res_pvc["flip_fit"]["preservation_alert"]

    res_mylar = recommend_storage_fit(
        category="COIN",
        diameter_mm=38.1,
        holder_type="PLASTIC_2X2_MYLAR",
        holder_material="MYLAR",
    )
    assert res_mylar["pvc_risk"] is False
    assert res_mylar["flip_fit"]["window_fit"]["window_mm"] == 40.0
    assert res_mylar["flip_fit"]["preservation_alert"] is None


def test_thickness_aware_deep_well_and_multi_brand_capsules():
    res_2oz = recommend_storage_fit(
        category="COIN",
        diameter_mm=38.61,
        thickness_mm=6.0,
        series="2 oz Queen's Beast Silver",
    )
    assert res_2oz["air_tite_capsule"]["is_deep_well"] is True
    assert "Deep-Well" in res_2oz["recommended_capsule_code"]
    assert res_2oz["multi_brand_capsules"]["lighthouse_caps"]["series"] == "CAPS 36–41"

    res_ase = recommend_storage_fit(
        category="COIN",
        diameter_mm=40.6,
        thickness_mm=2.98,
        series="American Silver Eagle",
    )
    assert res_ase["air_tite_capsule"]["model"] == "H40.6"
    assert res_ase["tube_od_family"]["tube_model"] == "Model H Tube"
    assert res_ase["multi_brand_capsules"]["quadrum_intercept"]["model"].startswith("Quadrum")


def test_bar_capsules_and_bar_holders():
    res_1oz = recommend_storage_fit(
        category="BAR",
        weight_value=Decimal("1.0"),
        weight_unit="OZ_T",
        metal_type="SILVER",
    )
    assert "50.3x29.2mm" in res_1oz["recommended_capsule_code"]
    assert res_1oz["bar_holder"]["holder_type"] == "BAR_TUBE"

    res_geiger = recommend_storage_fit(
        category="BAR",
        series="Geiger Original Square",
        weight_value=Decimal("1.0"),
        weight_unit="OZ_T",
        metal_type="SILVER",
    )
    assert "Geiger 1 oz Square" in res_geiger["recommended_capsule_code"]

    res_stacker = recommend_storage_fit(
        category="BAR",
        series="Scottsdale 10 oz Stacker",
        weight_value=Decimal("10.0"),
        weight_unit="OZ_T",
        metal_type="SILVER",
        thickness_mm=14.0,
    )
    assert res_stacker["bar_capsule_fit"] is None
    assert res_stacker["bar_holder"]["holder_type"] == "STACKER_POUCH"

    res_assay = recommend_storage_fit(
        category="BAR",
        series="PAMP Suisse Fortuna",
        is_sealed_assay=True,
    )
    assert res_assay["is_sealed_assay"] is True
    assert res_assay["bar_holder"]["do_not_open"] is True


def test_expanded_slab_dimensions():
    for key in ("CACG", "ANACS", "ANACS_SOAPBOX", "ICG", "PCGS_BANKNOTE", "HGA", "CSG", "PCGS_OVERSIZED", "NGC_OVERSIZED"):
        assert key in GRADED_SLAB_DIMENSIONS

    res_atb = recommend_storage_fit(
        category="SLAB",
        grading_service="PCGS",
        diameter_mm=76.2,
        series="5 oz ATB Quarter",
    )
    assert res_atb["slab_dimensions"]["width_mm"] == 115.0
