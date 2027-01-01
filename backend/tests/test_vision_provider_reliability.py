"""Regression tests for vision provider reliability, timeouts, cooldowns, and CPU deduplication."""

from __future__ import annotations

import io
import json
from unittest.mock import patch

import httpx
import pytest
import respx
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.accounts.crypto import encrypt_secret
from apps.accounts.models import PlatformSetting, ProviderCredential
from apps.vision import services


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


def _jpeg(size: tuple[int, int] = (200, 200)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (140, 150, 160)).save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def _cred(ws, provider: str, secret: str) -> None:
    ProviderCredential.objects.create(
        workspace=ws,
        provider=provider,
        encrypted_value=encrypt_secret(secret),
    )


@respx.mock
def test_openai_compat_disables_reasoning_and_retries_400():
    groq_route = respx.post(services.GROQ_CHAT_URL).mock(
        side_effect=[
            httpx.Response(
                200,
                json={"choices": [{"message": {"content": '{"title":"Groq Vision"}'}}]},
            ),
            httpx.Response(
                200,
                json={"choices": [{"message": {"content": '{"title":"Groq Text"}'}}]},
            ),
        ]
    )
    out_qwen = services._call_openai_compat_chat(
        services.GROQ_CHAT_URL,
        "gsk_test",
        "qwen/qwen3.8-27b",
        "Identify",
        images=[(_jpeg(), "image/jpeg")],
    )
    assert out_qwen["parsed"]["title"] == "Groq Vision"
    assert json.loads(groq_route.calls[0].request.content)["reasoning_effort"] == "none"

    out_oss = services._call_openai_compat_chat(
        services.GROQ_CHAT_URL,
        "gsk_test",
        "openai/gpt-oss-120b",
        "Parse OCR",
    )
    assert out_oss["parsed"]["title"] == "Groq Text"
    assert json.loads(groq_route.calls[1].request.content)["reasoning_effort"] == "low"

    or_route = respx.post(services.OPENROUTER_CHAT_URL).mock(
        side_effect=[
            httpx.Response(400, json={"error": {"message": "unsupported parameter: reasoning"}}),
            httpx.Response(
                200,
                json={"choices": [{"message": {"content": '{"title":"OR OK"}'}}]},
            ),
        ]
    )
    out_or = services._call_openai_compat_chat(
        services.OPENROUTER_CHAT_URL,
        "or_test",
        "nvidia/nemotron-3.5-super-vl:free",
        "Identify",
        images=[(_jpeg(), "image/jpeg")],
    )
    assert out_or["parsed"]["title"] == "OR OK"
    assert json.loads(or_route.calls[0].request.content)["reasoning"] == {"effort": "none"}
    assert "reasoning" not in json.loads(or_route.calls[1].request.content)


@respx.mock
def test_openai_compat_handles_list_message_content():
    respx.post(services.OPENROUTER_CHAT_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": [
                                {"type": "reasoning", "text": "thinking..."},
                                {"type": "text", "text": '{"title": "List Block Coin"}'},
                            ]
                        }
                    }
                ]
            },
        )
    )
    out = services._call_openai_compat_chat(
        services.OPENROUTER_CHAT_URL,
        "or_test",
        "openrouter/free",
        "Identify",
    )
    assert out["parsed"]["title"] == "List Block Coin"


@pytest.mark.django_db
@respx.mock
def test_platform_gemini_cascades_to_lite_on_quota_or_timeout(user_a, settings):
    settings.PLATFORM_GEMINI_API_KEY = "plat-test-key"
    settings.PLATFORM_GEMINI_MODEL = "gemini-2.5-flash"
    settings.BILLING_ENFORCE_TIERS = False
    _, ws, _ = user_a

    flash_route = respx.post(
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
    ).mock(side_effect=httpx.ReadTimeout("timed out"))
    lite_route = respx.post(
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-lite:generateContent"
    ).mock(
        return_value=httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "category": "COIN",
                                            "title": "1921 Morgan Dollar",
                                            "ai_confidence": 0.9,
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ]
            },
        )
    )

    res = services._identify_with_platform_gemini(
        workspace=ws,
        images=[(_jpeg(), "image/jpeg")],
        compact_vision_images=[(_jpeg(), "image/jpeg")],
        prompt="Identify",
        barcode_hint=None,
        intake_mode="camera",
        deadline=services.time.monotonic() + 30.0,
        provider_errors=[],
    )
    assert res is not None
    assert res["provider_used"] == "PLATFORM_GEMINI"
    assert flash_route.call_count == 1
    assert lite_route.call_count == 1


@pytest.mark.django_db
def test_platform_ollama_reads_db_platform_settings(user_a, settings):
    settings.PLATFORM_OLLAMA_URL = ""
    settings.PLATFORM_GEMINI_API_KEY = ""
    _, ws, _ = user_a

    ps_url = PlatformSetting(key="PLATFORM_OLLAMA_URL")
    ps_url.set_value("http://db-ollama.local:11434")
    ps_url.save()

    ps_model = PlatformSetting(key="PLATFORM_OLLAMA_VISION_MODEL")
    ps_model.set_value("qwen3-vl:8b")
    ps_model.save()

    captured: dict = {}

    def fake_ollama(_imgs, url, model, _prompt, timeout=18.0):
        captured["url"] = url
        captured["model"] = model
        return {
            "parsed": {"category": "COIN", "title": "DB Setting Coin", "ai_confidence": 0.9},
            "raw": {},
        }

    with patch("apps.vision.services._call_ollama_vision", side_effect=fake_ollama):
        res = services._identify_with_platform_ollama(
            workspace=ws,
            images=[(_jpeg(), "image/jpeg")],
            prompt="Identify",
            barcode_hint=None,
            intake_mode="camera",
            deadline=services.time.monotonic() + 30.0,
            provider_errors=[],
        )

    assert res is not None
    assert res["provider_used"] == "PLATFORM_OLLAMA"
    assert captured == {"url": "http://db-ollama.local:11434", "model": "qwen3-vl:8b"}


@pytest.mark.django_db
def test_groq_and_openrouter_429_cooldowns_and_openrouter_model_fallback(user_a, monkeypatch):
    _, ws, _ = user_a
    _cred(ws, "GROQ_API_KEY", "gsk_test")
    _cred(ws, "OPENROUTER_API_KEY", "or_test")
    monkeypatch.setattr("apps.vision.cache.lookup_image_cache", lambda *a, **kw: None)
    monkeypatch.setattr(services, "extract_text_from_images", lambda *a, **kw: "")
    monkeypatch.setattr("apps.catalog.reference_catalog.match_static_reference", lambda *a, **kw: None)

    calls: list[tuple[str, str]] = []

    def fake_compat(endpoint, _key, model, _prompt, images=None, **_kw):
        calls.append((endpoint, model))
        if endpoint == services.GROQ_CHAT_URL:
            raise RuntimeError("HTTP 429: rate limit exceeded")
        if model == services.OPENROUTER_VISION_MODELS[0]:
            raise RuntimeError("HTTP 429: free tier rate limit")
        return {
            "parsed": {"category": "COIN", "title": "OpenRouter Fallback Coin", "ai_confidence": 0.88},
            "raw": {},
        }

    monkeypatch.setattr(services, "_call_openai_compat_chat", fake_compat)

    res1 = services.identify_images([(_jpeg(), "image/jpeg")], ws)
    assert res1["provider_used"] == "OPENROUTER"
    assert (services.GROQ_CHAT_URL, services.GROQ_VISION_MODEL) in calls
    assert (services.OPENROUTER_CHAT_URL, services.OPENROUTER_VISION_MODELS[0]) in calls
    assert (services.OPENROUTER_CHAT_URL, services.OPENROUTER_VISION_MODELS[1]) in calls

    # Second scan skips rate-limited Groq and rate-limited OpenRouter free model immediately.
    calls.clear()
    res2 = services.identify_images([(_jpeg(), "image/jpeg")], ws)
    assert res2["provider_used"] == "OPENROUTER"
    assert all(ep != services.GROQ_CHAT_URL for ep, _ in calls)
    assert (services.OPENROUTER_CHAT_URL, services.OPENROUTER_VISION_MODELS[0]) not in calls
    assert (services.OPENROUTER_CHAT_URL, services.OPENROUTER_VISION_MODELS[1]) in calls


@pytest.mark.django_db
def test_identify_deduplicates_barcode_and_quality_passes_and_caps_text_llm(user_a, monkeypatch):
    _, ws, _ = user_a
    _cred(ws, "GEMINI", "gem_test")
    monkeypatch.setattr("apps.vision.cache.lookup_image_cache", lambda *a, **kw: None)
    monkeypatch.setattr(
        services,
        "extract_text_from_images",
        lambda *a, **kw: "2024 LIBERTY UNITED STATES OF AMERICA ONE DOLLAR FINE SILVER",
    )
    monkeypatch.setattr("apps.catalog.reference_catalog.match_static_reference", lambda *a, **kw: None)

    barcode_calls = 0
    quality_calls = 0
    text_llm_timeouts: list[float] = []

    def fake_barcode_payloads(*_a, **_kw):
        nonlocal barcode_calls
        barcode_calls += 1
        return {}

    def fake_quality(*_a, **_kw):
        nonlocal quality_calls
        quality_calls += 1
        return {"status": "VERIFIED", "warnings": [], "metrics": {"is_severely_blurry": False}}

    def fake_gemini_model(images, _key, _prompt, _model, timeout=45.0):
        if not images:
            text_llm_timeouts.append(timeout)
            raise RuntimeError("text llm failed")
        return {
            "parsed": {"category": "COIN", "title": "2024 Silver Eagle", "ai_confidence": 0.94},
            "raw": {},
        }

    # Only patch extract_barcode_payloads so the unpatched extract_barcode_hint path runs once.
    monkeypatch.setattr(services, "extract_barcode_payloads", fake_barcode_payloads)
    monkeypatch.setattr(
        "apps.catalog.image_processing.analyze_image_quality_and_forensics",
        fake_quality,
    )
    monkeypatch.setattr(services, "_call_gemini_vision_model", fake_gemini_model)

    res = services.identify_images([(_jpeg(), "image/jpeg")], ws)
    assert res["provider_used"] == "GEMINI"
    assert barcode_calls == 1
    assert quality_calls == 1
    assert text_llm_timeouts and all(t <= 5.0 for t in text_llm_timeouts)


@pytest.mark.django_db
def test_vision_api_records_identified_metric_using_provider_used(api_client, user_a):
    _, _, token = user_a
    auth = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    def _jpeg_file():
        return SimpleUploadedFile("coin.jpg", _jpeg(), content_type="image/jpeg")

    with (
        patch("apps.vision.api.identify_images") as mock_id,
        patch("config.metrics.record_vision_outcome") as mock_metric,
    ):
        mock_id.return_value = {"provider_used": "GEMINI", "candidate": {"title": "Coin"}}
        resp1 = api_client.post("/api/v1/vision/identify", data={"files": [_jpeg_file()]}, **auth)
        assert resp1.status_code == 200
        mock_metric.assert_called_with("identified")

        mock_id.return_value = {"provider_used": "MANUAL", "candidate": {}}
        resp2 = api_client.post("/api/v1/vision/identify", data={"files": [_jpeg_file()]}, **auth)
        assert resp2.status_code == 200
        mock_metric.assert_called_with("fallback")


@pytest.mark.django_db
def test_identify_returns_ocr_catalog_on_first_pass_when_ollama_times_out_near_deadline(
    user_a, settings, monkeypatch
):
    settings.PLATFORM_OLLAMA_URL = "http://ollama.local:11434"
    settings.PLATFORM_OLLAMA_VISION_MODEL = "qwen3-vl:4b"
    settings.PLATFORM_GEMINI_API_KEY = ""
    _, ws, _ = user_a

    now = [1000.0]
    monkeypatch.setattr(services.time, "monotonic", lambda: now[0])
    monkeypatch.setattr("apps.vision.cache.lookup_image_cache", lambda *a, **kw: None)
    monkeypatch.setattr(
        services,
        "extract_text_from_images",
        lambda *a, **kw: "2024 NGC MS69 AMERICAN SILVER EAGLE 8166626-027",
    )
    monkeypatch.setattr("apps.catalog.reference_catalog.match_static_reference", lambda *a, **kw: None)
    monkeypatch.setattr(
        services,
        "_try_live_cert_identification",
        lambda **_kw: None,
    )

    def timeout_ollama(*_a, **_kw):
        now[0] += 40.0  # Leave only ~2s before the 42s deadline.
        raise RuntimeError("Ollama provider unavailable")

    monkeypatch.setattr(services, "_call_ollama_vision", timeout_ollama)

    res = services.identify_images([(_jpeg(), "image/jpeg")], ws)
    assert res["provider_used"] == "OCR_CATALOG"
    cand = res["candidate"]
    assert cand["grading_service"] == "NGC"
    assert cand["cert_number"] == "8166626-027"
    assert cand["grade"] == "MS69"
    assert str(cand["year"]) == "2024"
    assert all("OCR fallback skipped" not in e for e in res.get("provider_errors", []))


@pytest.mark.django_db
def test_identify_falls_back_to_best_local_candidate_when_vision_fails_near_deadline(
    user_a, settings, monkeypatch
):
    settings.PLATFORM_OLLAMA_URL = "http://ollama.local:11434"
    settings.PLATFORM_GEMINI_API_KEY = ""
    _, ws, _ = user_a

    now = [2000.0]
    monkeypatch.setattr(services.time, "monotonic", lambda: now[0])
    monkeypatch.setattr("apps.vision.cache.lookup_image_cache", lambda *a, **kw: None)
    monkeypatch.setattr(services, "extract_text_from_images", lambda *a, **kw: "")
    monkeypatch.setattr(
        "apps.catalog.reference_catalog.match_static_reference",
        lambda *_a, **_kw: {
            "key": "us:morgan:1921",
            "confidence": 0.78,
            "candidate": {
                "category": "COIN",
                "title": "1921 Morgan Silver Dollar",
                "series": "Morgan Dollar",
                "year": "1921",
                "country": "United States",
                "denomination": "$1",
                "metal_type": "SILVER",
                "weight_value": "0.859",
                "weight_unit": "OZ_T",
                "purity": "0.9000",
                "ai_confidence": 0.78,
            },
            "specs": {},
        },
    )

    def timeout_ollama(*_a, **_kw):
        now[0] += 40.0
        raise RuntimeError("Ollama provider unavailable")

    monkeypatch.setattr(services, "_call_ollama_vision", timeout_ollama)

    res = services.identify_images([(_jpeg(), "image/jpeg")], ws)
    assert res["provider_used"] == "OCR_CATALOG"
    assert res["candidate"]["title"] == "1921 Morgan Silver Dollar"
    assert res["candidate"]["series"] == "Morgan Dollar"


def test_build_vision_composite_downscales_oversized_single_image():
    small_bytes = _jpeg((200, 200))
    assert services._build_vision_composite([(small_bytes, "image/jpeg")], max_side=768) == [
        (small_bytes, "image/jpeg")
    ]

    large_bytes = _jpeg((1600, 1200))
    out = services._build_vision_composite([(large_bytes, "image/jpeg")], max_side=768)
    assert len(out) == 1
    assert out[0][1] == "image/jpeg"
    with Image.open(io.BytesIO(out[0][0])) as im:
        assert max(im.size) <= 768


@pytest.mark.django_db
def test_client_ocr_text_caps_server_ocr_budget(user_a, monkeypatch):
    _, ws, _ = user_a
    now = 3000.0
    monkeypatch.setattr(services.time, "monotonic", lambda: now)
    monkeypatch.setattr("apps.vision.cache.lookup_image_cache", lambda *a, **kw: None)
    monkeypatch.setattr("apps.catalog.reference_catalog.match_static_reference", lambda *a, **kw: None)

    captured_deadline: list[float | None] = []

    def fake_ocr(_imgs, deadline=None):
        captured_deadline.append(deadline)
        return ""

    monkeypatch.setattr(services, "extract_text_from_images", fake_ocr)
    services.identify_images(
        [(_jpeg(), "image/jpeg")],
        ws,
        identify_mode="fast_local",
        client_ocr_text="NGC MS69 2024",
    )
    assert len(captured_deadline) == 1
    assert captured_deadline[0] is not None
    assert (captured_deadline[0] - now) <= 2.6


@pytest.mark.django_db
def test_estimate_item_value_with_ai_uses_platform_ollama_when_no_byok_or_gemini(
    user_a, settings, monkeypatch
):
    from decimal import Decimal

    from apps.catalog.models import CollectionItem

    settings.PLATFORM_GEMINI_API_KEY = ""
    settings.PLATFORM_OLLAMA_URL = "http://ollama.local:11434"
    settings.PLATFORM_OLLAMA_TEXT_URL = "http://ollama-cpu.local:11434"
    settings.PLATFORM_OLLAMA_VISION_MODEL = "qwen3-vl:8b"
    settings.PLATFORM_OLLAMA_TEXT_MODEL = "qwen3:8b"
    _, ws, _ = user_a

    item = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.SLAB,
        title="1979 P Wide Rim $1",
        year="1979",
        denomination="$1",
        grading_service=CollectionItem.GradingService.NGC,
        grade="MS65",
    )

    called_targets = []

    def _fake_ollama(url, model_name, *_a, **_kw):
        called_targets.append((url, model_name))
        return (
            {
                "low_usd": 18.0,
                "mid_usd": 24.0,
                "high_usd": 32.0,
                "normalized_title": "1979-P Susan B. Anthony Wide Rim Dollar",
                "valuation_drivers": ["Wide Rim (Near Date) variety"],
                "collectibility_tier": "NUMISMATIC",
                "hold_outlook": "Hold",
            },
            {},
        )

    monkeypatch.setattr(services, "_post_ollama_chat", _fake_ollama)

    val, payload = services.estimate_item_value_with_ai(item, ws, include_photos=False)
    assert val == Decimal("24.00")
    assert payload["ai_provider"] == "PLATFORM_OLLAMA"
    assert called_targets == [("http://ollama-cpu.local:11434", "qwen3:8b")]

    # Failure marks Platform Ollama cooldown and returns (None, {}) cleanly
    monkeypatch.setattr(
        services,
        "_post_ollama_chat",
        lambda *_a, **_kw: (_ for _ in ()).throw(RuntimeError("Ollama timeout")),
    )
    val_fail, payload_fail = services.estimate_item_value_with_ai(item, ws, include_photos=False)
    assert val_fail is None
    assert payload_fail == {}
    assert services._is_platform_ollama_in_cooldown() is True


@pytest.mark.django_db
@respx.mock
def test_estimate_item_value_with_ai_falls_back_from_grounding_429_to_ungrounded_and_lite(
    user_a, settings
):
    from decimal import Decimal

    from apps.catalog.models import CollectionItem

    settings.PLATFORM_GEMINI_API_KEY = "plat-test-key"
    settings.PLATFORM_GEMINI_MODEL = "gemini-2.5-flash"
    settings.GEMINI_SEARCH_GROUNDING_ENABLED = True
    settings.BILLING_ENFORCE_TIERS = False
    _, ws, _ = user_a

    item = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.SLAB,
        title="Namco Arcade",
        year="2000",
        grading_service=CollectionItem.GradingService.NGC,
        grade="GENUINE",
    )

    # First call (grounding=True on flash) returns 429; cascades to gemini-2.5-flash-lite (ungrounded) -> 200.
    flash_route = respx.post(
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
    ).mock(
        return_value=httpx.Response(429, json={"error": {"message": "Search grounding quota exceeded"}})
    )
    lite_route = respx.post(
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-lite:generateContent"
    ).mock(
        return_value=httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "low_usd": 4.0,
                                            "mid_usd": 7.5,
                                            "high_usd": 12.0,
                                            "normalized_title": "Namco Arcade Token",
                                            "valuation_drivers": ["Exonumia arcade token"],
                                            "collectibility_tier": "NUMISMATIC",
                                            "hold_outlook": "Collectible token",
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ]
            },
        )
    )

    val, payload = services.estimate_item_value_with_ai(item, ws, include_photos=False)
    assert val == Decimal("7.50")
    assert payload["ai_provider"] == "PLATFORM_GEMINI"
    assert flash_route.call_count == 1
    assert lite_route.call_count == 1
