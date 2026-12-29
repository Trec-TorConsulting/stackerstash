"""Regression tests for Dec 17 production misidentifications and precision guards."""

from __future__ import annotations

import io
import re

import pytest
from django.core.cache import cache
from PIL import Image

from apps.accounts.crypto import encrypt_secret
from apps.accounts.models import ProviderCredential
from apps.catalog.collection_learning import lookup_identity_from_learnings, write_set_learning
from apps.catalog.models import StaticNumismaticSpec
from apps.catalog.reference_catalog import (
    CATALOG_MATCHER_VERSION,
    _is_distinctive_keyword,
    match_static_reference,
)
from apps.catalog.reference_sync import seed_static_reference_catalog
from apps.vision import services
from apps.vision.models import ImageIdentificationCache
from apps.vision.ocr import parse_ocr_numismatic_hints


def _make_jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (240, 240), (90, 90, 95)).save(buf, format="JPEG", quality=88)
    return buf.getvalue()


PROD_FAILED_OCRS = [
    (
        "job_1_aus_wedge_tailed_eagle",
        "2021PAustrallaSS2\nWedge-TalledEagle\nUitra HlghRele\nREVERSEPE69\nNGC",
    ),
    (
        "job_2_george_washington_first_president",
        "FIRSTPRESIDENT\nGEORGEWASHINGTON\n2007DS1\nBRILLIANT UNCIRCULATED\n1564398-074\nNUMISMATIC GUARANTY CORPORATION\nGBOF\nZONG\nCOUAN",
    ),
    (
        "job_3_2026_silver_eagle_ms69",
        "2026 Silvor Eagle S1\nMS-69\n5832201612930000124",
    ),
    (
        "job_4_2026_silver_eagle_ms70",
        "2026Silver Eagle S1\nMS-70\n5832851612930000100",
    ),
    (
        "job_5_mexico_peso_1957_1967",
        "(1957-1967)MEXICOPESO\nGENUINE\n8866809-275\nMEXICO\nCNGC",
    ),
    (
        "job_7_2026_d_native_american_oneida",
        "2026-D\nS1\nCACMS64\nNative American\nGneida Allies at ValleyForge",
    ),
    (
        "job_13_undated_private_issue_gold_bald_eagle",
        "(Undated)Gold\nAmerican Bald Eagle\nPrivatelssu",
    ),
]


@pytest.mark.django_db
@pytest.mark.parametrize("label,ocr_text", PROD_FAILED_OCRS)
def test_prod_failed_ocrs_never_false_match_static_catalog(label: str, ocr_text: str):
    cache.clear()
    seed_static_reference_catalog()
    hints = parse_ocr_numismatic_hints(ocr_text)
    res = match_static_reference(ocr_text, hints)
    assert res is None, f"{label} unexpectedly matched {res and res.get('key')}: {res}"


@pytest.mark.django_db
@pytest.mark.parametrize("label,ocr_text", PROD_FAILED_OCRS)
def test_prod_failed_ocrs_escalate_to_vision_ai(user_a, monkeypatch, label: str, ocr_text: str):
    cache.clear()
    seed_static_reference_catalog()
    _, ws, _ = user_a
    ProviderCredential.objects.create(
        workspace=ws,
        provider=ProviderCredential.Provider.GEMINI,
        encrypted_value=encrypt_secret("fake-gemini-key"),
    )

    vision_calls = {"count": 0}

    def fake_gemini(*_args, **_kwargs):
        vision_calls["count"] += 1
        return {
            "parsed": {
                "category": "SLAB",
                "title": f"Verified {label}",
                "country": "United States",
                "metal_type": "SILVER",
                "ai_confidence": 0.96,
            },
            "raw": {},
        }

    monkeypatch.setattr(services, "extract_text_from_images", lambda *_a, **_k: ocr_text)
    monkeypatch.setattr(services, "_call_gemini_vision", fake_gemini)
    monkeypatch.setattr(services, "_is_gemini_in_cooldown", lambda _ws: False)
    monkeypatch.setattr(services, "_run_image_verification", lambda *_a, **_k: ("VERIFIED", []))

    res = services.identify_images([(_make_jpeg(), "image/jpeg")], ws)
    assert vision_calls["count"] == 1, f"{label} short-circuited via {res.get('provider_used')}"
    assert res["provider_used"] == "GEMINI"


@pytest.mark.django_db
def test_job_12_generic_low_conf_ocr_text_rejected_and_escalates_to_vision(user_a, monkeypatch):
    cache.clear()
    seed_static_reference_catalog()
    _, ws, _ = user_a
    ProviderCredential.objects.create(
        workspace=ws,
        provider=ProviderCredential.Provider.GROQ_API_KEY,
        encrypted_value=encrypt_secret("fake-groq-key"),
    )
    ProviderCredential.objects.create(
        workspace=ws,
        provider=ProviderCredential.Provider.GEMINI,
        encrypted_value=encrypt_secret("fake-gemini-key"),
    )

    ocr_text = "MS70 AANGC NGCcoin.com/verify"
    called = {"text": 0, "vision": 0}

    def fake_text(*_args, **_kwargs):
        called["text"] += 1
        return {
            "parsed": {
                "category": "SLAB",
                "title": "NGC MS70 Coin",
                "grading_service": "NGC",
                "grade": "MS70",
                "metal_type": "NONE",
                "ai_confidence": 0.3,
            },
            "raw": {},
        }

    def fake_vision(*_args, **_kwargs):
        called["vision"] += 1
        return {
            "parsed": {
                "category": "SLAB",
                "title": "2024 American Gold Eagle",
                "grading_service": "NGC",
                "grade": "MS70",
                "metal_type": "GOLD",
                "ai_confidence": 0.98,
            },
            "raw": {},
        }

    monkeypatch.setattr(services, "extract_text_from_images", lambda *_a, **_k: ocr_text)
    monkeypatch.setattr(services, "_call_openai_compat_chat", fake_text)
    monkeypatch.setattr(services, "_call_gemini_vision", fake_vision)
    monkeypatch.setattr(services, "_is_gemini_in_cooldown", lambda _ws: False)
    monkeypatch.setattr(services, "_run_image_verification", lambda *_a, **_k: ("VERIFIED", []))

    res = services.identify_images([(_make_jpeg(), "image/jpeg")], ws)
    assert called["vision"] == 1
    assert res["provider_used"] == "GEMINI"


@pytest.mark.django_db
def test_job_6_stale_pre_v2_local_catalog_image_cache_is_bypassed(user_a, monkeypatch):
    cache.clear()
    seed_static_reference_catalog()
    _, ws, _ = user_a
    ProviderCredential.objects.create(
        workspace=ws,
        provider=ProviderCredential.Provider.GEMINI,
        encrypted_value=encrypt_secret("fake-gemini-key"),
    )

    img = _make_jpeg()
    from apps.vision.cache import compute_images_fingerprint

    sha256, dhashes = compute_images_fingerprint([(img, "image/jpeg")])
    ImageIdentificationCache.objects.create(
        workspace=ws,
        sha256=sha256,
        dhash=dhashes[0],
        dhashes=dhashes,
        image_count=1,
        provider_used="LOCAL_CATALOG",
        parsed_candidate={
            "title": "2026-D Jefferson Nickel",
            "category": "COIN",
            "series": "Jefferson Nickel",
            "ai_confidence": 0.9,
        },
    )

    monkeypatch.setattr(
        services,
        "extract_text_from_images",
        lambda *_a, **_k: "2026-D\nS1\nCACMS64\nNative American\nGneida Allies at ValleyForge",
    )
    monkeypatch.setattr(
        services,
        "_call_gemini_vision",
        lambda *_a, **_k: {
            "parsed": {
                "category": "SLAB",
                "title": "2026-D Native American Dollar Oneida Allies",
                "grading_service": "CACG",
                "grade": "MS64",
                "denomination": "$1",
                "ai_confidence": 0.97,
            },
            "raw": {},
        },
    )
    monkeypatch.setattr(services, "_is_gemini_in_cooldown", lambda _ws: False)
    monkeypatch.setattr(services, "_run_image_verification", lambda *_a, **_k: ("VERIFIED", []))

    res = services.identify_images([(img, "image/jpeg")], ws)
    assert res["provider_used"] == "GEMINI"
    assert "Native American" in res["candidate"]["title"]


@pytest.mark.django_db
def test_seeded_numismatic_keywords_have_zero_bare_years_or_generic_tokens():
    seed_static_reference_catalog()
    bare_re = re.compile(r"^(?:17|18|19|20)\d{2}(?:[- ]?[A-Z]{1,2})?$")
    bad: list[tuple[str, str]] = []
    for spec in StaticNumismaticSpec.objects.all().iterator():
        for kw in spec.keywords or []:
            ku = str(kw).strip().upper()
            if len(ku) < 4 or bare_re.fullmatch(ku) or not _is_distinctive_keyword(ku):
                bad.append((spec.ref_key, ku))
    assert bad == []


@pytest.mark.django_db
def test_collection_learning_safety_guards(user_a):
    _, ws, _ = user_a
    # 1. Sparse/empty identity must never query or collide globally
    write_set_learning(
        "empty-test",
        [{"slot_key": "x", "label": "X", "match_criteria": {"year": "2026"}}],
        confidence=0.95,
    )
    assert lookup_identity_from_learnings({"category": "COIN", "year": "2026"}) is None
    assert lookup_identity_from_learnings({"category": "COIN", "series": "Morgan Dollar"}) is None

    # 2. Low-confidence learning never resolves
    write_set_learning(
        "low-conf-series",
        [{"slot_key": "a", "label": "A", "match_criteria": {"year": "1921"}}],
        confidence=0.5,
    )
    assert (
        lookup_identity_from_learnings(
            {"category": "COIN", "series": "low-conf-series", "year": "1921"}
        )
        is None
    )


@pytest.mark.django_db
def test_cert_lookup_runs_before_static_catalog(user_a, monkeypatch):
    cache.clear()
    seed_static_reference_catalog()
    _, ws, _ = user_a

    monkeypatch.setattr(
        services,
        "extract_text_from_images",
        lambda *_a, **_k: "PCGS MS65 1893-S MORGAN DOLLAR CERT 44556677",
    )
    monkeypatch.setattr(
        "apps.catalog.reference_catalog.match_static_reference",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("static match should run after cert lookup")),
    )
    monkeypatch.setattr(
        "apps.valuation.providers.lookup_cert_metadata",
        lambda *_a, **_k: {
            "grade": "MS65",
            "year": "1893",
            "title": "1893-S Morgan Dollar",
            "raw": {"Grade": "MS65", "Year": "1893", "Name": "1893-S Morgan Dollar"},
            "specs": {"mint_mark": "S"},
        },
    )
    monkeypatch.setattr(services, "_run_image_verification", lambda *_a, **_k: ("VERIFIED", []))

    res = services.identify_images([(_make_jpeg(), "image/jpeg")], ws)
    assert res["provider_used"] == "CERT_LOOKUP"
    assert res["candidate"]["grade"] == "MS65"
    assert res["candidate"]["cert_number"] == "44556677"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "ocr_text,hints,expected_key",
    [
        ("1893-S MORGAN SILVER DOLLAR", {"year": "1893"}, "us_morgan_1893_s"),
        ("1909-S VDB LINCOLN CENT", {"year": "1909"}, "us_lincoln_1909_s_vdb"),
        ("1916-D MERCURY DIME", {"year": "1916"}, "us_mercury_1916_d"),
        ("1955 DOUBLED DIE OBVERSE LINCOLN CENT", {"year": "1955"}, "us_variety_lincoln_1955_ddo"),
        ("1960-D LINCOLN MEMORIAL CENT", {"year": "1960"}, "us_lincoln_mem_1960_d"),
        ("2020 CANADIAN SILVER MAPLE LEAF 1 OZ", {"year": "2020"}, "ca_maple_ag_2020"),
        ("2026 AMERICAN SILVER EAGLE 1 OZ", {"year": "2026"}, "us_ase_2026"),
        ("2007-D GEORGE WASHINGTON PRESIDENTIAL DOLLAR", {"year": "2007"}, "us_pres_2007_washington_d"),
        ("2007-D WASHINGTON STATE QUARTER", {"year": "2007"}, "us_state_q_wa_2007_d"),
        ("2026-D JEFFERSON NICKEL", {"year": "2026"}, "us_jefferson_2026_d"),
        ("UTAH 1/4 GOLDBACK 2023", {"year": "2023"}, "goldback_utah_1/4"),
        (
            "ENGELHARD 1 OZ SILVER POURED BAR (P-SERIES)",
            {},
            "vintage_engelhard_1oz_p_series",
        ),
    ],
)
def test_positive_static_precision_preserved(ocr_text: str, hints: dict, expected_key: str):
    cache.clear()
    seed_static_reference_catalog()
    res = match_static_reference(ocr_text, hints)
    assert res is not None
    assert res["key"] == expected_key
    assert res["candidate"]["catalog_matcher_version"] == CATALOG_MATCHER_VERSION


@pytest.mark.django_db
def test_ngc_degraded_ocr_escalates_to_vision_and_does_not_keep_hologram_serial(user_a, monkeypatch):
    cache.clear()
    _, ws, _ = user_a
    ProviderCredential.objects.create(
        workspace=ws,
        provider=ProviderCredential.Provider.GROQ_API_KEY,
        encrypted_value=encrypt_secret("fake-groq"),
    )
    ProviderCredential.objects.create(
        workspace=ws,
        provider=ProviderCredential.Provider.GEMINI,
        encrypted_value=encrypt_secret("fake-gemini"),
    )

    degraded_ocr = (
        "US MintSet\nPI7OULTRACAMEO\nFIRSTDAY OFISSUE\nNGC\n"
        "INGOD\nLONGC\nNumismaticGuaranty Company\nNGCcoin.com/verify\n35665973"
    )
    called = {"text": 0, "vision": 0}

    def fake_text_llm(*_a, **_k):
        called["text"] += 1
        return {
            "parsed": {
                "category": "SLAB",
                "title": "US Mint Set Ultra Cameo",
                "country": "United States",
                "year": "",
                "grading_service": "NGC",
                "cert_number": "35665973",
                "grade": "",
                "ai_confidence": 0.85,
            },
            "raw": {},
        }

    def fake_gemini(*_a, **_k):
        called["vision"] += 1
        return {
            "parsed": {
                "category": "SLAB",
                "title": "2024-S Clad 50C Kennedy Half Dollar",
                "country": "United States",
                "year": "2024",
                "mint_mark": "S",
                "denomination": "50 Cents",
                "grading_service": "NGC",
                "cert_number": "8166626-027",
                "grade": "PF 70 ULTRA CAMEO",
                "ai_confidence": 0.96,
            },
            "raw": {},
        }

    monkeypatch.setattr(services, "extract_text_from_images", lambda *_a, **_k: degraded_ocr)
    monkeypatch.setattr(
        "apps.catalog.reference_catalog.match_static_reference", lambda *_a, **_k: None
    )
    monkeypatch.setattr(services, "_call_openai_compat_chat", fake_text_llm)
    monkeypatch.setattr(services, "_is_gemini_in_cooldown", lambda _ws: False)
    monkeypatch.setattr(services, "_call_gemini_vision", fake_gemini)
    monkeypatch.setattr(services, "_run_image_verification", lambda *_a, **_k: ("PASS", []))

    res = services.identify_images([(_make_jpeg(), "image/jpeg")], ws)
    assert called["vision"] >= 1
    assert res["provider_used"] == "GEMINI"
    assert res["candidate"]["year"] == "2024"
    assert res["candidate"]["cert_number"] == "8166626-027"
    assert res["candidate"]["grade"] == "PF70 ULTRA CAMEO"


@pytest.mark.django_db
def test_ngc_barcode_and_opaque_qr_override_ocr_cert_guess(user_a, monkeypatch):
    import zxingcpp
    from PIL import ImageOps

    def _barcode_jpeg(payload: str, fmt_name: str) -> bytes:
        bc = zxingcpp.create_barcode(payload, getattr(zxingcpp.BarcodeFormat, fmt_name))
        arr = zxingcpp.write_barcode_to_image(bc, scale=4)
        img = ImageOps.expand(Image.fromarray(arr).convert("RGB"), border=32, fill=(255, 255, 255))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=95)
        return buf.getvalue()

    cache.clear()
    _, ws, _ = user_a
    ProviderCredential.objects.create(
        workspace=ws,
        provider=ProviderCredential.Provider.GEMINI,
        encrypted_value=encrypt_secret("fake-gemini"),
    )

    obv = _barcode_jpeg("83478470008166626027", "Code128")
    rev = _barcode_jpeg("https://www.ngccoin.com/certlookup/G47234NRJ8DCMRXD", "QRCode")

    monkeypatch.setattr(
        services,
        "extract_text_from_images",
        lambda *_a, **_k: "NGC Numismatic Guaranty Company 35665973",
    )
    monkeypatch.setattr(
        "apps.catalog.reference_catalog.match_static_reference", lambda *_a, **_k: None
    )
    monkeypatch.setattr(services, "_is_gemini_in_cooldown", lambda _ws: False)
    monkeypatch.setattr(
        services,
        "_call_gemini_vision",
        lambda *_a, **_k: {
            "parsed": {
                "category": "SLAB",
                "title": "2024-S Clad 50C Kennedy Half Dollar",
                "country": "United States",
                "year": "2024",
                "mint_mark": "S",
                "denomination": "50 Cents",
                "grading_service": "NGC",
                "cert_number": "35665973",
                "grade": "PF 70 ULTRA CAMEO",
                "ai_confidence": 0.95,
            },
            "raw": {},
        },
    )
    monkeypatch.setattr(services, "_run_image_verification", lambda *_a, **_k: ("PASS", []))

    res = services.identify_images([(obv, "image/jpeg"), (rev, "image/jpeg")], ws)
    assert res["provider_used"] == "GEMINI"
    assert res["candidate"]["grading_service"] == "NGC"
    assert res["candidate"]["cert_number"] == "8166626-027"
