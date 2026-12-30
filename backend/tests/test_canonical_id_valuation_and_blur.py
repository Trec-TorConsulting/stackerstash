"""Regression tests for interior blur gate, canonical ASE standardization, 2026 coins, privies, errors, and valuation."""

from __future__ import annotations

import io
from decimal import Decimal
from unittest.mock import patch

import pytest
from PIL import Image, ImageDraw, ImageFilter

from apps.accounts.models import ProviderCredential
from apps.catalog.canonical_identity import canonicalize_identity_candidate, normalize_grade_code
from apps.catalog.image_processing import analyze_image_quality_and_forensics
from apps.catalog.models import CollectionItem
from apps.catalog.reference_catalog import match_static_reference
from apps.catalog.reference_data.value_drivers import classify_grading_tier, detect_value_drivers
from apps.catalog.reference_sync import seed_static_reference_catalog
from apps.valuation.appraisal_cache import canonical_cache_key
from apps.valuation.models import SpotPriceSnapshot
from apps.valuation.services import appraise_item, reconcile_item_valuation
from apps.vision.services import _normalize_candidate, identify_images


def _make_capsule_coin_bytes(*, blur_interior: bool, size: int = 480) -> bytes:
    """
    Create a realistic capsule coin image: white background, crisp dark plastic
    ring around the coin, and high-frequency engraved coin texture inside.
    When blur_interior=True, the interior coin is Gaussian-blurred (simulating macro bokeh)
    while the outer black capsule rim stays high contrast.
    """
    coin_img = Image.new("RGB", (size, size), (245, 245, 245))
    draw = ImageDraw.Draw(coin_img)
    cx, cy = size // 2, size // 2
    r_coin = int(size * 0.32)

    # Interior metallic field with rich fine geometric relief lines
    draw.ellipse((cx - r_coin, cy - r_coin, cx + r_coin, cy + r_coin), fill=(195, 175, 125))
    for i in range(-r_coin + 12, r_coin - 12, 8):
        draw.line((cx + i, cy - r_coin // 2, cx + i, cy + r_coin // 2), fill=(70, 55, 35), width=2)
        draw.line((cx - r_coin // 2, cy + i, cx + r_coin // 2, cy + i), fill=(235, 220, 175), width=1)

    if blur_interior:
        # Blur coin surface as an out-of-focus close-up, then paste crisp outer capsule border
        coin_img = coin_img.filter(ImageFilter.GaussianBlur(radius=9.0))
        draw = ImageDraw.Draw(coin_img)

    # Crisp dark plastic Air-Tite capsule ring around the outside (excluded from center 40% ROI)
    r_outer = int(size * 0.40)
    draw.ellipse(
        (cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer),
        outline=(15, 15, 15),
        width=18,
    )

    buf = io.BytesIO()
    coin_img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def test_interior_blur_gate_catches_bokeh_inside_crisp_capsule_ring():
    sharp_bytes = _make_capsule_coin_bytes(blur_interior=False)
    blurry_bytes = _make_capsule_coin_bytes(blur_interior=True)

    sharp_res = analyze_image_quality_and_forensics(sharp_bytes, mode="camera")
    blurry_res = analyze_image_quality_and_forensics(blurry_bytes, mode="camera")

    assert sharp_res["metrics"]["is_severely_blurry"] is False
    assert sharp_res["metrics"]["interior_sharpness"] > 80.0

    assert blurry_res["metrics"]["is_severely_blurry"] is True
    assert blurry_res["metrics"]["interior_sharpness"] < 50.0
    assert any("blurry" in w.lower() for w in blurry_res["warnings"])


@pytest.mark.django_db
@patch("apps.vision.services.extract_text_from_images", return_value="")
@patch("apps.vision.services._call_gemini_vision")
def test_identify_images_rejects_all_blurry_bokeh_before_vision(mock_gemini, _mock_ocr, user_a):
    _, ws, _ = user_a
    cred = ProviderCredential(workspace=ws, provider=ProviderCredential.Provider.GEMINI)
    cred.set_secret("fake-gemini-key")
    cred.save()

    blurry = _make_capsule_coin_bytes(blur_interior=True)
    result = identify_images(
        [(blurry, "image/jpeg"), (blurry, "image/jpeg")],
        ws,
        intake_mode="camera",
    )

    assert result["provider_used"] == "MANUAL"
    assert result["verification_status"] == "FLAGGED"
    assert "too blurry" in (result.get("warning") or "").lower()
    assert any("blurry" in w.lower() for w in result["verification_warnings"])
    mock_gemini.assert_not_called()


@pytest.mark.django_db
def test_identical_2026_sgs_ases_standardize_identity_cache_key_and_price(user_a):
    _, ws, _ = user_a
    SpotPriceSnapshot.objects.create(
        metal_type=CollectionItem.MetalType.SILVER,
        price_usd_per_troy_oz=Decimal("43.5100"),
        source="test",
    )
    cred = ProviderCredential(workspace=ws, provider=ProviderCredential.Provider.GEMINI)
    cred.set_secret("fake-key")
    cred.save()

    # Simulate the two differing Vision outputs from prod logs for the two 2026 SGS ASEs
    cand_a = _normalize_candidate(
        {
            "category": "SLAB",
            "title": "2026 Silver Eagle $1",
            "country": "United States",
            "year": "2026",
            "series": "Silver Eagle",
            "denomination": "$1",
            "metal_type": "SILVER",
            "weight_value": 1.0,
            "weight_unit": "OZ_T",
            "purity": 0.999,
            "grading_service": "PCGS",  # hallucinated on SGS holder
            "cert_number": "5832851612930000100",
            "grade": "MS-70",
            "notes": "SGS Star Grading Service slab",
            "ai_confidence": 0.95,
        },
        ocr_text="2026 Silver Eagle $1 MS-70 SGS 5832851612930000100",
    )
    cand_b = _normalize_candidate(
        {
            "category": "SLAB",
            "title": "2026 American Silver Eagle $1",
            "country": "United States",
            "year": "2026",
            "series": "American Silver Eagle",
            "denomination": "$1",
            "metal_type": "SILVER",
            "weight_value": 31.1,
            "weight_unit": "G",
            "purity": 0.999,
            "grading_service": "NGC",  # hallucinated on SGS holder
            "cert_number": "5832201-612930000124",  # hallucinated NGC hyphen
            "grade": "MS70",
            "ai_confidence": 0.95,
        },
        ocr_text="2026 Silvor Eagle S1 MS70 5832201612930000124",
    )

    assert cand_a["title"] == "2026 American Silver Eagle"
    assert cand_b["title"] == "2026 American Silver Eagle"
    assert cand_a["series"] == "American Silver Eagle"
    assert cand_b["series"] == "American Silver Eagle"
    assert cand_a["weight_unit"] == "OZ_T" and cand_b["weight_unit"] == "OZ_T"
    assert cand_a["weight_value"] == 1.0 and cand_b["weight_value"] == 1.0
    assert cand_a["grade"] == "MS70" and cand_b["grade"] == "MS70"
    assert cand_a["grading_service"] == "OTHER"
    assert cand_b["grading_service"] == "OTHER"
    assert cand_b["cert_number"] == "5832201612930000124"

    item_a = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.SLAB,
        title="2026 Silver Eagle $1",
        year="2026",
        series="Silver Eagle",
        denomination="$1",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("1.0"),
        weight_unit="OZ_T",
        purity=Decimal("0.999"),
        grading_service="OTHER",
        grade="MS-70",
        cert_number="5832851612930000100",
    )
    item_b = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.SLAB,
        title="2026 American Silver Eagle $1",
        year="2026",
        series="American Silver Eagle",
        denomination="$1",
        metal_type=CollectionItem.MetalType.SILVER,
        weight_value=Decimal("31.1"),
        weight_unit="G",
        purity=Decimal("0.999"),
        grading_service="OTHER",
        grade="MS70",
        cert_number="5832201612930000124",
    )
    assert canonical_cache_key(item_a) == canonical_cache_key(item_b)

    # Mock AI returning an inconsistent low quote + drifted normalized_title
    with patch(
        "apps.vision.services.estimate_item_value_with_ai",
        return_value=(
            Decimal("45.69"),  # below dealer bullion benchmark
            {
                "low_usd": "44.00",
                "mid_usd": "45.69",
                "high_usd": "48.00",
                "normalized_title": "2026 Silver Eagle $1",  # must NOT de-canonicalize
                "valuation_drivers": ["1 oz .999 silver"],
                "collectibility_tier": "BULLION",
                "ai_confidence": 0.90,
            },
        ),
    ):
        val_a = appraise_item(item_a, ws)
    with patch("apps.vision.services.estimate_item_value_with_ai") as mock_ai_b:
        val_b = appraise_item(item_b, ws)
        mock_ai_b.assert_not_called()  # second identical coin hits deterministic cache

    assert val_a.title == "2026 American Silver Eagle"
    assert val_b.title == "2026 American Silver Eagle"
    assert val_a.grade == "MS70" and val_b.grade == "MS70"
    assert val_a.market_value_unit == val_b.market_value_unit
    # Grounded above raw dealer benchmark low (spot 43.51 * 1.12 = 48.73)
    assert val_a.market_value_unit >= Decimal("48.73")


def test_authentic_tier1_pcgs_and_ngc_slabs_are_preserved():
    pcgs = canonicalize_identity_candidate(
        {
            "category": "SLAB",
            "title": "2026 American Silver Eagle",
            "year": "2026",
            "grading_service": "PCGS",
            "cert_number": "53646429",
            "grade": "MS-70",
        },
        ocr_text="PCGS MS70 53646429 2026 SILVER EAGLE",
    )
    ngc = canonicalize_identity_candidate(
        {
            "category": "SLAB",
            "title": "2026 American Silver Eagle",
            "year": "2026",
            "grading_service": "NGC",
            "cert_number": "6812345-001",
            "grade": "MS 69",
        },
        ocr_text="NGC MS 69 6812345-001 2026",
    )
    assert pcgs["grading_service"] == "PCGS"
    assert pcgs["cert_number"] == "53646429"
    assert pcgs["grade"] == "MS70"
    assert ngc["grading_service"] == "NGC"
    assert ngc["cert_number"] == "6812345-001"
    assert ngc["grade"] == "MS69"


def test_tier1_ms70_bullion_floor_exceeds_raw_and_tier3():
    bench = {"label": "American Silver Eagle", "low_pct": 12.0, "high_pct": 25.0, "low_usd": "48.73", "high_usd": "54.39"}
    tier1_ms70 = CollectionItem(
        title="2026 American Silver Eagle",
        series="American Silver Eagle",
        category="SLAB",
        metal_type="SILVER",
        weight_value=Decimal("1.0"),
        fine_troy_oz=Decimal("1.000000"),
        melt_value_unit=Decimal("43.51"),
        grading_service="PCGS",
        grade="MS70",
    )
    res_t1 = reconcile_item_valuation(
        tier1_ms70,
        ai_val=Decimal("45.00"),
        ai_raw={},
        bullion_bench=bench,
    )
    assert res_t1["market_value_unit"] >= Decimal("54.39")


@pytest.mark.django_db
def test_2026_semiquincentennial_half_dollar_and_native_american_dollar():
    seed_static_reference_catalog()
    half_match = match_static_reference(
        "KNOWLEDGE IS THE ONLY GUARDIAN OF TRUE LIBERTY\nE PLURIBUS UNUM\nHALF DOLLAR\n2026",
        {"year": "2026", "denomination": "50 Cents"},
    )
    assert half_match is not None
    assert "Semiquincentennial Half Dollar" in half_match["candidate"]["title"]
    assert half_match["candidate"]["metal_type"] == "NONE"

    canon_half = _normalize_candidate(half_match["candidate"])
    assert canon_half["denomination"] == "50 Cents"
    assert canon_half["series"] == "Semiquincentennial Half Dollar"
    assert canon_half["metal_type"] == "NONE"
    assert canon_half["weight_value"] == 11.34

    na_cand = _normalize_candidate(
        {
            "category": "SLAB",
            "title": "2026-D CACG Native American $1 Oneida Allies",
            "year": "2026",
            "mint_mark": "D",
            "denomination": "$1",
            "series": "Native American $1",
            "metal_type": "COPPER",  # wrong AI bullion classification
            "purity": 0.885,
            "weight_value": 8.1,
            "weight_unit": "G",
            "grading_service": "CACG",
            "grade": "MS-64",
        }
    )
    assert na_cand["metal_type"] == "NONE"
    assert na_cand["grade"] == "MS64"
    assert na_cand["series"] == "Native American $1 Coin"
    assert "Oneida Allies" in na_cand["title"]


def test_privy_marks_and_errors_detected_in_cache_key_and_unthrottled_in_valuation(user_a):
    _, ws, _ = user_a
    privy_info = detect_value_drivers("2026 American Silver Eagle 250th Anniversary Liberty Bell Privy")
    assert privy_info["privy_code"] == "250_LIBERTY_BELL"
    assert privy_info["has_numismatic_premium_driver"] is True

    privy_911 = detect_value_drivers("2026-D Native American $1 Coin 9/11 Privy")
    assert privy_911["privy_code"] == "9_11_PRIVY"

    err_info = detect_value_drivers("2007-P Presidential $1", error_type="Missing Edge Lettering")
    assert err_info["error_code"] == "MISSING_EDGE_LETTERING"
    assert classify_grading_tier("OTHER", "SGS holder") == "TIER_3"

    std_ase = CollectionItem(
        workspace=ws,
        category="COIN",
        title="2026 American Silver Eagle",
        year="2026",
        series="American Silver Eagle",
        denomination="$1",
        metal_type="SILVER",
        weight_value=Decimal("1.0"),
        weight_unit="OZ_T",
        purity=Decimal("0.999"),
        melt_value_unit=Decimal("43.51"),
    )
    privy_ase = CollectionItem(
        workspace=ws,
        category="COIN",
        title="2026 American Silver Eagle (250th Anniversary Liberty Bell Privy)",
        year="2026",
        series="American Silver Eagle",
        variety="250th Anniversary Liberty Bell Privy",
        denomination="$1",
        metal_type="SILVER",
        weight_value=Decimal("1.0"),
        weight_unit="OZ_T",
        purity=Decimal("0.999"),
        melt_value_unit=Decimal("43.51"),
    )
    assert canonical_cache_key(std_ase) != canonical_cache_key(privy_ase)

    # Privy premium ($95.00) must NOT be capped down to standard bullion dealer ceiling ($54.39)
    bench = {"label": "American Silver Eagle", "low_pct": 12.0, "high_pct": 25.0, "low_usd": "48.73", "high_usd": "54.39"}
    res_privy = reconcile_item_valuation(
        privy_ase,
        ai_val=Decimal("95.00"),
        ai_raw={"valuation_drivers": ["Limited Liberty Bell privy issue"]},
        bullion_bench=bench,
    )
    assert res_privy["market_value_unit"] == Decimal("95.00")
    assert res_privy["collectibility_tier"] in {"SEMI_NUMISMATIC", "KEY_DATE_COLLECTIBLE"}


def test_normalize_grade_code_cases():
    assert normalize_grade_code("MS-70") == "MS70"
    assert normalize_grade_code("ms 69") == "MS69"
    assert normalize_grade_code("PF-70 UCAM") == "PF70 UCAM"
    assert normalize_grade_code("10") == "10"


def test_pre_1986_ase_reroutes_1889_to_morgan_and_rejects_1983_ase():
    morgan = canonicalize_identity_candidate(
        {
            "category": "COIN",
            "title": "1889 American Silver Eagle",
            "country": "United States",
            "year": "1889",
            "series": "American Silver Eagle",
            "denomination": "$1",
            "metal_type": "SILVER",
            "weight_value": 1.0,
            "weight_unit": "OZ_T",
            "purity": 0.999,
        }
    )
    assert morgan["series"] == "Morgan Dollar"
    assert morgan["title"] == "1889 Morgan Silver Dollar"
    assert morgan["purity"] == 0.900
    assert morgan["weight_value"] == 26.73
    assert morgan["weight_unit"] == "G"
    assert morgan["diameter_mm"] == 38.1

    non_ase_1983 = canonicalize_identity_candidate(
        {
            "category": "COIN",
            "title": "1983 American Silver Eagle",
            "country": "United States",
            "year": "1983",
            "series": "American Silver Eagle",
            "denomination": "$1",
            "metal_type": "SILVER",
            "weight_value": 1.0,
            "weight_unit": "OZ_T",
            "purity": 0.999,
        }
    )
    assert "American Silver Eagle" not in non_ase_1983["series"]
    assert "American Silver Eagle" not in non_ase_1983["title"]


def test_raw_capsule_coin_clears_spurious_cert_and_slab_designation():
    cand = _normalize_candidate(
        {
            "category": "COIN",
            "title": "1889 Morgan Silver Dollar",
            "country": "United States",
            "year": "1889",
            "series": "Morgan Dollar",
            "denomination": "$1",
            "metal_type": "SILVER",
            "grading_service": "NONE",
            "cert_number": "99999995",
            "slab_designation": "99999995",
            "notes": "Housed in a round acrylic capsule.",
        },
        barcode_hint="99999995",
    )
    assert cand["category"] == "COIN"
    assert cand["grading_service"] == "NONE"
    assert cand["cert_number"] == ""
    assert cand["slab_designation"] == ""
