from __future__ import annotations

from unittest.mock import patch

import pytest

from apps.accounts.crypto import encrypt_secret
from apps.accounts.models import ProviderCredential
from apps.vision import services
from apps.vision.ocr import parse_ocr_numismatic_hints

MOTTO_ONLY = "2019\nLIBERTY\nE PLURIBUS UNUM\nUNITED STATES OF AMERICA\nIN GOD WE TRUST"
ONE_CENT = "2019\nONE CENT\nUNITED STATES OF AMERICA\nE PLURIBUS UNUM"
SILVER_MEDAL_OCR = "1 OZ FINE SILVER\n.999\nAMERICAN LIBERTY\nMEDAL\n2019"


def test_grounding_rejects_motto_only_silver_medal():
    candidate = {
        "title": "2019 American Liberty Silver Medal",
        "category": "COIN",
        "metal_type": "SILVER",
        "denomination": "",
        "purity": 0.999,
        "weight_value": 1.0,
    }
    assert (
        services._ocr_text_candidate_is_grounded(MOTTO_ONLY, {"has_usable_hints": True}, candidate)
        is False
    )


def test_grounding_rejects_medal_when_one_cent_in_ocr():
    candidate = {
        "title": "American Liberty High Relief Silver Medal",
        "category": "COIN",
        "metal_type": "SILVER",
        "denomination": "Not Applicable",
        "purity": 0.999,
        "weight_value": 1.0,
    }
    hints = parse_ocr_numismatic_hints(ONE_CENT)
    assert services._ocr_text_candidate_is_grounded(ONE_CENT, hints, candidate) is False


def test_grounding_allows_one_cent_candidate():
    hints = parse_ocr_numismatic_hints(ONE_CENT)
    candidate = {
        "title": hints.get("title") or "2019 1 Cent Lincoln Shield Cent",
        "category": "COIN",
        "metal_type": "COPPER",
        "denomination": "1 Cent",
    }
    assert services._ocr_text_candidate_is_grounded(ONE_CENT, hints, candidate) is True


def test_grounding_allows_slab_with_cert():
    hints = {
        "grading_service": "PCGS",
        "cert_number": "12345678",
        "has_usable_hints": True,
    }
    candidate = {"title": "1921 Morgan Dollar", "grading_service": "PCGS", "cert_number": "12345678"}
    assert services._ocr_text_candidate_is_grounded("PCGS MS65 12345678", hints, candidate) is True


def test_grounding_allows_grounded_silver_medal():
    candidate = {
        "title": "2019 American Liberty Silver Medal",
        "category": "COIN",
        "metal_type": "SILVER",
        "denomination": "",
        "purity": 0.999,
        "weight_value": 1.0,
    }
    assert services._ocr_text_candidate_is_grounded(SILVER_MEDAL_OCR, {}, candidate) is True


def test_cached_ocr_text_poison_rejected():
    bad = {
        "title": "American Liberty Silver Medal",
        "metal_type": "SILVER",
        "denomination": "",
    }
    assert services._cached_ocr_text_hit_is_safe("OCR_TEXT", bad) is False
    assert services._cached_ocr_text_hit_is_safe("GEMINI", bad) is True
    # Observed production poison: medal title with metal_type left as NONE
    none_metal = {
        "title": "2019 American Liberty Silver Medal",
        "metal_type": "NONE",
        "denomination": "",
    }
    assert services._cached_ocr_text_hit_is_safe("OCR_TEXT", none_metal) is False
    good = {"title": "2019 Lincoln Cent", "metal_type": "COPPER", "denomination": "1 Cent"}
    assert services._cached_ocr_text_hit_is_safe("OCR_TEXT", good) is True


def test_parse_ocr_one_cent_prefers_circulating_shield_cent():
    h = parse_ocr_numismatic_hints(ONE_CENT)
    assert h["denomination"] == "1 Cent"
    assert h["year"] == "2019"
    assert h["category"] == "COIN"
    assert h["metal_type"] == "COPPER"
    assert "Lincoln" in (h.get("series") or "")
    assert "Shield" in (h.get("series") or "")


@pytest.mark.django_db
def test_identify_images_motto_only_does_not_short_circuit_ocr_text(user_a, monkeypatch):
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

    medal_candidate = {
        "title": "2019 American Liberty Silver Medal",
        "category": "COIN",
        "metal_type": "SILVER",
        "denomination": "",
        "purity": 0.999,
        "weight_value": 1.0,
    }
    called = {"vision": 0, "text": 0}

    def fake_openai_compat(url, key, model, prompt, images=None, **kwargs):
        called["text"] += 1
        return {"parsed": medal_candidate, "raw": {}}

    def fake_gemini(*_a, **_k):
        called["vision"] += 1
        return {
            "parsed": {
                "title": "2019 Lincoln Shield Cent",
                "category": "COIN",
                "metal_type": "COPPER",
                "denomination": "1 Cent",
            },
            "raw": {},
        }

    monkeypatch.setattr(services, "extract_text_from_images", lambda imgs: MOTTO_ONLY)
    monkeypatch.setattr(
        "apps.catalog.reference_catalog.match_static_reference", lambda *a, **kw: None
    )
    monkeypatch.setattr(services, "_call_openai_compat_chat", fake_openai_compat)
    monkeypatch.setattr(services, "_is_gemini_in_cooldown", lambda _ws: False)
    monkeypatch.setattr(services, "_call_gemini_vision", fake_gemini)
    monkeypatch.setattr(services, "_run_image_verification", lambda *a, **k: ("PASS", []))

    with patch("apps.vision.cache.store_image_cache") as store_cache:
        import io

        from PIL import Image

        buf = io.BytesIO()
        Image.new("RGB", (200, 200), (80, 80, 80)).save(buf, format="JPEG")
        jpeg = buf.getvalue()

        result = services.identify_images([(jpeg, "image/jpeg")], ws)

    assert called["text"] >= 1
    assert called["vision"] >= 1
    assert result["provider_used"] == "GEMINI"
    assert "Lincoln" in (result["candidate"].get("title") or "")
    for call in store_cache.call_args_list:
        args = call.args
        if len(args) >= 3:
            assert args[2] != "OCR_TEXT"


@pytest.mark.django_db
def test_identify_images_rejects_poisoned_ocr_text_cache(user_a, monkeypatch):
    _, ws, _ = user_a
    ProviderCredential.objects.create(
        workspace=ws,
        provider=ProviderCredential.Provider.GEMINI,
        encrypted_value=encrypt_secret("fake-gemini"),
    )

    poisoned = {
        "parsed_candidate": {
            "title": "American Liberty Silver Medal",
            "metal_type": "SILVER",
            "denomination": "",
            "category": "COIN",
            "purity": 0.999,
            "weight_value": 1.0,
        },
        "provider_used": "OCR_TEXT",
    }
    called = {"vision": 0}

    def fake_gemini(*_a, **_k):
        called["vision"] += 1
        return {
            "parsed": {
                "title": "2019 Lincoln Cent",
                "metal_type": "COPPER",
                "denomination": "1 Cent",
                "category": "COIN",
            },
            "raw": {},
        }

    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (200, 200), (80, 80, 80)).save(buf, format="JPEG")
    jpeg = buf.getvalue()

    monkeypatch.setattr("apps.vision.cache.lookup_image_cache", lambda *a, **k: poisoned)
    monkeypatch.setattr(services, "extract_text_from_images", lambda imgs: MOTTO_ONLY)
    monkeypatch.setattr(
        "apps.catalog.reference_catalog.match_static_reference", lambda *a, **kw: None
    )
    monkeypatch.setattr(services, "_is_gemini_in_cooldown", lambda _ws: False)
    monkeypatch.setattr(services, "_call_gemini_vision", fake_gemini)
    monkeypatch.setattr(services, "_run_image_verification", lambda *a, **k: ("PASS", []))

    result = services.identify_images([(jpeg, "image/jpeg")], ws)

    assert called["vision"] >= 1
    assert result["provider_used"] == "GEMINI"
    assert "Medal" not in (result["candidate"].get("title") or "")


def test_grounding_and_cache_reject_incomplete_or_invalid_cert_ngc_slabs():
    poisoned_hologram = {
        "title": "US Mint Set Ultra Cameo",
        "category": "SLAB",
        "grading_service": "NGC",
        "cert_number": "35665973",
        "grade": "",
        "year": "",
        "ai_confidence": 0.85,
    }
    assert (
        services._ocr_text_candidate_is_grounded(
            "US MintSet NGC 35665973",
            {"grading_service": "NGC", "cert_number": "35665973", "looks_like_slab": True},
            poisoned_hologram,
        )
        is False
    )
    assert services._cached_ocr_text_hit_is_safe("OCR_TEXT", poisoned_hologram) is False

    poisoned_p70 = {
        "title": "2024 US Mint 50c Clad Proof Set (First Day of Issue)",
        "category": "SLAB",
        "grading_service": "NGC",
        "cert_number": "EA4S9958",
        "grade": "P70",
        "year": "2024",
        "ai_confidence": 0.85,
    }
    assert (
        services._ocr_text_candidate_is_grounded(
            "NGC 2024 50c EA4S9958 P70",
            {"grading_service": "NGC", "looks_like_slab": True},
            poisoned_p70,
        )
        is False
    )
    assert services._cached_ocr_text_hit_is_safe("OCR_TEXT", poisoned_p70) is False

    valid_ngc = {
        "title": "2024-S Clad 50C Kennedy Half Dollar",
        "category": "SLAB",
        "grading_service": "NGC",
        "cert_number": "8166626-027",
        "grade": "PF 70 ULTRA CAMEO",
        "year": "2024",
        "denomination": "50 Cents",
        "ai_confidence": 0.9,
    }
    assert (
        services._ocr_text_candidate_is_grounded(
            "2024SClad50C PF7OULTRACAMEO 8166626-027 NGC",
            {"grading_service": "NGC", "cert_number": "8166626-027", "looks_like_slab": True},
            valid_ngc,
        )
        is True
    )
    assert services._cached_ocr_text_hit_is_safe("OCR_TEXT", valid_ngc) is True


def test_coerce_cert_number_normalizes_and_rejects_ngc_hologram_serial():
    assert services._coerce_cert_number("35665973", grading_service="NGC") == ""
    assert services._coerce_cert_number("EA4S9958", grading_service="NGC") == ""
    assert services._coerce_cert_number("8166626–027", grading_service="NGC") == "8166626-027"
    assert services._coerce_cert_number("9019655.186", grading_service="NGC") == "9019655-186"
    assert services._coerce_cert_number("5875.64/53646429", grading_service="PCGS") == "53646429"
    assert services._coerce_cert_number("12345678", grading_service="PCGS") == "12345678"

    norm = services._normalize_candidate(
        {
            "category": "SLAB",
            "title": "2024-S Clad 50C",
            "grading_service": "NGC",
            "cert_number": "35665973",
            "grade": "PF 70 ULTRA CAMEO",
            "year": "2024",
        },
        barcode_hint="8166626-027",
    )
    assert norm["cert_number"] == "8166626-027"


def test_slab_grade_and_year_helpers_cover_all_branches():
    assert services._is_valid_slab_grade("") is False
    assert services._is_valid_slab_grade("PF 70 ULTRA CAMEO") is True

    assert services._slab_needs_year({"category": "CARD", "title": "Charizard"}) is False
    assert services._slab_needs_year({"category": "SLAB", "title": "1921 Morgan Dollar"}) is False
    assert services._slab_needs_year({"category": "SLAB", "title": "Private Issue Token"}) is False
    assert services._slab_needs_year({"category": "SLAB", "title": "Kennedy Half Dollar"}) is True

    # Missing grade & missing year on SLAB grounding + cache safety
    no_grade_slab = {
        "title": "2024-S Kennedy Half Dollar",
        "category": "SLAB",
        "grading_service": "NGC",
        "cert_number": "8166626-027",
        "grade": "",
        "year": "2024",
        "ai_confidence": 0.9,
    }
    assert (
        services._ocr_text_candidate_is_grounded(
            "2024SClad50C 8166626-027 NGC",
            {"grading_service": "NGC", "cert_number": "8166626-027", "looks_like_slab": True},
            no_grade_slab,
        )
        is False
    )
    assert services._cached_ocr_text_hit_is_safe("OCR_TEXT", no_grade_slab) is False

    no_year_slab = {
        "title": "Kennedy Half Dollar",
        "category": "SLAB",
        "grading_service": "NGC",
        "cert_number": "8166626-027",
        "grade": "PF70 ULTRA CAMEO",
        "year": "",
        "ai_confidence": 0.9,
    }
    assert (
        services._ocr_text_candidate_is_grounded(
            "PF70 8166626-027 NGC",
            {"grading_service": "NGC", "cert_number": "8166626-027", "looks_like_slab": True},
            no_year_slab,
        )
        is False
    )
    assert services._cached_ocr_text_hit_is_safe("OCR_TEXT", no_year_slab) is False
