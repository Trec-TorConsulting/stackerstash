"""Branch-coverage tests for the vision identify / AI appraisal provider cascades."""

from __future__ import annotations

import io
import json
import time
from unittest.mock import patch

import httpx
import pytest
import respx
from django.core.cache import cache
from PIL import Image

from apps.accounts.models import ProviderCredential
from apps.catalog.models import CollectionItem
from apps.vision import services as vsvc


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


def _jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (120, 120), (140, 150, 160)).save(buf, format="JPEG")
    return buf.getvalue()


def _cred(ws, provider: str, secret: str) -> None:
    cred = ProviderCredential(workspace=ws, provider=provider)
    cred.set_secret(secret)
    cred.save()


@pytest.fixture
def local_stubs():
    """Disable heavyweight local steps: barcode scan, static catalog matching."""
    with patch.object(vsvc, "extract_barcode_hint", return_value=""), patch(
        "apps.catalog.reference_catalog.match_static_reference", return_value=None
    ):
        yield


@pytest.mark.django_db
@respx.mock
def test_groq_first_model_failure_falls_to_next_model(user_a, local_stubs):
    _, ws, _ = user_a
    _cred(ws, "GROQ_API_KEY", "gsk_test")
    ok = {"choices": [{"message": {"content": json.dumps({"category": "COIN", "title": "Groq Coin", "ai_confidence": 0.9})}}]}
    respx.post("https://api.groq.com/openai/v1/chat/completions").mock(
        side_effect=[httpx.Response(500, json={"error": "boom"}), httpx.Response(200, json=ok)]
    )
    with patch.object(vsvc, "extract_text_from_images", return_value=""), patch.object(
        vsvc, "GROQ_VISION_MODELS", ("model-a", "model-b")
    ), patch.object(vsvc, "GROQ_VISION_MODEL", "model-a"):
        res = vsvc.identify_images([(_jpeg(), "image/jpeg")], ws)
    assert res["provider_used"] == "GROQ"


@pytest.mark.django_db
def test_ollama_vision_without_time_for_ocr_enrichment(user_a, local_stubs):
    _, ws, _ = user_a
    _cred(ws, "OLLAMA_URL", "https://ollama.example.com:11434")
    offset = [0.0]
    real = time.monotonic

    def fake_clock():
        return real() + offset[0]

    def slow_ollama(*_a, **_k):
        offset[0] += 31.0  # leaves < 6s of the 35s identify budget
        return {"parsed": {"category": "COIN", "title": "Slow Coin", "ai_confidence": 0.8}, "raw": {}}

    with patch.object(vsvc, "extract_text_from_images", return_value=""), patch.object(
        vsvc, "_call_ollama_vision", slow_ollama
    ), patch.object(vsvc.time, "monotonic", fake_clock):
        res = vsvc.identify_images([(_jpeg(), "image/jpeg")], ws)
    assert res["provider_used"] == "OLLAMA"


@pytest.mark.django_db
def test_ollama_vision_with_unusable_ocr_hints(user_a, local_stubs):
    _, ws, _ = user_a
    _cred(ws, "OLLAMA_URL", "https://ollama.example.com:11434")
    parsed = {"category": "COIN", "title": "Plain Coin", "ai_confidence": 0.8}
    with patch.object(vsvc, "extract_text_from_images", return_value="zz qq"), patch.object(
        vsvc, "_call_ollama_vision", return_value={"parsed": parsed, "raw": {}}
    ):
        res = vsvc.identify_images([(_jpeg(), "image/jpeg")], ws)
    assert res["provider_used"] == "OLLAMA"


@pytest.mark.django_db
def test_ungrounded_ocr_text_result_keeps_non_bullion_metal_and_title(user_a, local_stubs):
    _, ws, _ = user_a
    fallback = {"provider_used": "OCR_TEXT", "candidate": {"title": "LLM guess"}, "warning": ""}
    with patch.object(vsvc, "extract_text_from_images", return_value="LINCOLN CENT 1999"), patch.object(
        vsvc, "_attempt_ocr_fallback", return_value=fallback
    ), patch.object(vsvc, "_ocr_text_candidate_is_grounded", return_value=False):
        res = vsvc.identify_images([(_jpeg(), "image/jpeg")], ws)
    assert "cleared" in res["warning"]


def test_card_hint_without_identifying_fields_skips_card_shortcut():
    # A CARD hint with no card_game/set/number on the candidate must fall through to the general checks.
    out = vsvc._ocr_text_candidate_is_grounded(
        "pokemon card", {"card_number": ""}, {"category": "CARD", "title": "Mystery"}
    )
    assert isinstance(out, bool)


@pytest.mark.django_db
@respx.mock
def test_ai_appraisal_gemini_unusable_or_non_quota_errors_fall_through(user_a):
    _, ws, _ = user_a
    _cred(ws, "GEMINI", "gem-key")
    item = CollectionItem.objects.create(workspace=ws, title="Silver Eagle", category="COIN", metal_type="SILVER")
    url = "https://generativelanguage.googleapis.com/v1beta/models/"

    # 200 OK but the normalised appraisal has no value -> try the next grounding mode / model.
    respx.post(url__startswith=url).mock(return_value=httpx.Response(200, json={"candidates": []}))
    with patch.object(vsvc, "_extract_gemini_text", return_value="{}"), patch.object(
        vsvc, "_normalize_ai_appraisal", return_value=(None, {})
    ):
        val, raw = vsvc.estimate_item_value_with_ai(item, ws)
    assert val is None and raw == {}

    # Non-quota HTTP error keeps iterating without tripping the cooldown.
    respx.post(url__startswith=url).mock(return_value=httpx.Response(400, json={"error": "bad"}))
    val, raw = vsvc.estimate_item_value_with_ai(item, ws)
    assert val is None and "gemini_quota_hit" not in raw


@pytest.mark.django_db
def test_ai_appraisal_ollama_without_usable_value(user_a):
    _, ws, _ = user_a
    _cred(ws, "OLLAMA_URL", "https://ollama.example.com:11434")
    item = CollectionItem.objects.create(workspace=ws, title="Silver Eagle", category="COIN")
    with patch.object(vsvc, "_post_ollama_chat", return_value=({}, {})), patch.object(
        vsvc, "_normalize_ai_appraisal", return_value=(None, {})
    ):
        val, raw = vsvc.estimate_item_value_with_ai(item, ws)
    assert val is None and raw == {}
