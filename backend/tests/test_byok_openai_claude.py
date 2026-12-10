"""OpenAI and Anthropic Claude BYOK coverage: Messages API helper, 429 cooldowns, vision cascade, OCR text tier, appraisals."""

from __future__ import annotations

import base64
import io
import json
from decimal import Decimal
from unittest.mock import patch

import httpx
import pytest
import respx
from django.core.cache import cache
from PIL import Image

from apps.accounts.models import ProviderCredential
from apps.catalog.models import CollectionItem
from apps.valuation.services import appraise_item
from apps.vision import services as vsvc

OPENAI_URL = "https://api.openai.com/v1/chat/completions"
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
IDENTIFY_OK = {"category": "COIN", "title": "Cascade Coin", "ai_confidence": 0.9}
OCR_TEXT = "FEDERAL RESERVE NOTE\nONE DOLLAR\nSERIES 2017A\nB12345678C"
OCR_IDENTIFY_OK = {"category": "PAPER", "title": "Federal Reserve Note", "denomination": "$1", "ai_confidence": 0.9}
APPRAISAL_OK = {
    "mid_usd": 90,
    "low_usd": 80,
    "high_usd": 100,
    "normalized_title": "Silver Eagle",
    "valuation_drivers": ["Bullion melt"],
    "collectibility_tier": "BULLION",
}


@pytest.fixture(autouse=True)
def _isolate_cache_and_stubs():
    cache.clear()
    with patch.object(vsvc, "extract_barcode_hint", return_value=""), patch(
        "apps.catalog.reference_catalog.match_static_reference", return_value=None
    ):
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


def _openai_ok(parsed: dict) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(parsed)}}]})


def _anthropic_ok(parsed: dict) -> httpx.Response:
    # Thinking blocks are ignored; only the text block carries the JSON payload.
    return httpx.Response(
        200,
        json={
            "content": [
                {"type": "thinking", "thinking": "reasoning"},
                {"type": "text", "text": json.dumps(parsed)},
            ]
        },
    )


def _identify(ws, ocr_text: str = ""):
    with patch.object(vsvc, "extract_text_from_images", return_value=ocr_text):
        return vsvc.identify_images([(_jpeg(), "image/jpeg")], ws)


def _silver_item(ws, title: str = "Silver Eagle") -> CollectionItem:
    return CollectionItem.objects.create(workspace=ws, title=title, category="COIN", metal_type="SILVER")


# --- Anthropic Messages helper -------------------------------------------------


@respx.mock
def test_anthropic_messages_multimodal_payload_and_text_block_extraction():
    route = respx.post(ANTHROPIC_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "content": [
                    {"type": "thinking", "thinking": "ignored"},
                    {"type": "text", "text": '```json\n{"title": "Claude Coin"}\n```'},
                ]
            },
        )
    )
    out = vsvc._call_anthropic_messages(
        "sk-ant-test-key-1234567890",
        "claude-test",
        "Describe",
        images=[(b"abc", "image/png"), (b"def", "")],
        max_tokens=256,
        timeout=5.0,
    )
    assert out["parsed"] == {"title": "Claude Coin"}
    request = route.calls.last.request
    assert request.headers["x-api-key"] == "sk-ant-test-key-1234567890"
    assert request.headers["anthropic-version"] == "2023-06-01"
    body = json.loads(request.content)
    assert body["model"] == "claude-test"
    assert body["max_tokens"] == 256
    content = body["messages"][0]["content"]
    assert content[0] == {
        "type": "image",
        "source": {"type": "base64", "media_type": "image/png", "data": base64.b64encode(b"abc").decode("ascii")},
    }
    # An empty MIME type falls back to JPEG so the image block is always valid.
    assert content[1]["source"]["media_type"] == "image/jpeg"
    assert content[-1] == {"type": "text", "text": "Describe"}


@respx.mock
def test_anthropic_messages_text_only_payload_has_no_image_blocks():
    route = respx.post(ANTHROPIC_URL).mock(return_value=_anthropic_ok({"ok": True}))
    out = vsvc._call_anthropic_messages("sk-ant-key-abcdefghijk", "claude-test", "Plain prompt")
    assert out["parsed"] == {"ok": True}
    content = json.loads(route.calls.last.request.content)["messages"][0]["content"]
    assert content == [{"type": "text", "text": "Plain prompt"}]


@respx.mock
def test_anthropic_messages_http_error_is_sanitized():
    respx.post(ANTHROPIC_URL).mock(
        return_value=httpx.Response(401, text='{"error": "bad key sk-ant-abcdefghijklmnop"}')
    )
    with pytest.raises(RuntimeError, match="HTTP 401") as exc:
        vsvc._call_anthropic_messages("sk-ant-key-abcdefghijk", "claude-test", "x")
    assert "abcdefghijklmnop" not in str(exc.value)


@respx.mock
def test_anthropic_messages_rejects_completion_without_text_blocks():
    respx.post(ANTHROPIC_URL).mock(
        return_value=httpx.Response(200, json={"content": [{"type": "tool_use", "id": "toolu_1"}]})
    )
    with pytest.raises(ValueError, match="empty completion"):
        vsvc._call_anthropic_messages("sk-ant-key-abcdefghijk", "claude-test", "x")


def test_sanitize_error_message_redacts_anthropic_x_api_key_header():
    cleaned = vsvc._sanitize_error_message("request failed with x-api-key: abc123SECRETvalue")
    assert "abc123SECRETvalue" not in cleaned
    assert "x-api-key: ***" in cleaned


# --- 429 cooldowns -------------------------------------------------------------


@pytest.mark.django_db
def test_provider_cooldown_is_scoped_per_provider(user_a):
    _, ws, _ = user_a
    assert vsvc._is_provider_in_cooldown("claude", ws) is False
    vsvc._mark_provider_cooldown("claude", ws)
    assert vsvc._is_provider_in_cooldown("claude", ws) is True
    assert vsvc._is_provider_in_cooldown("openai", ws) is False
    assert vsvc._PROVIDER_COOLDOWN_SECONDS == 120


# --- identify vision cascade ---------------------------------------------------


@pytest.mark.django_db
@respx.mock
def test_identify_openai_success_is_recorded_as_openai(user_a):
    _, ws, _ = user_a
    _cred(ws, "OPENAI_API_KEY", "sk-openai-test-123")
    route = respx.post(OPENAI_URL).mock(return_value=_openai_ok(IDENTIFY_OK))
    res = _identify(ws)
    assert res["provider_used"] == "OPENAI"
    assert res["candidate"]["title"] == "Cascade Coin"
    assert route.call_count == 1


@pytest.mark.django_db
@respx.mock
def test_identify_openai_failure_falls_through_to_claude(user_a):
    _, ws, _ = user_a
    _cred(ws, "OPENAI_API_KEY", "sk-openai-test-123")
    _cred(ws, "ANTHROPIC_API_KEY", "sk-ant-test-123456")
    openai_route = respx.post(OPENAI_URL).mock(return_value=httpx.Response(500, json={"error": "boom"}))
    respx.post(ANTHROPIC_URL).mock(return_value=_anthropic_ok(IDENTIFY_OK))
    with patch.object(vsvc, "OPENAI_VISION_MODELS", ("gpt-a", "gpt-b")), patch.object(
        vsvc, "OPENAI_VISION_MODEL", "gpt-a"
    ):
        res = _identify(ws)
    assert res["provider_used"] == "CLAUDE"
    # Both OpenAI models are attempted before the cascade moves on to Claude.
    assert openai_route.call_count == 2


@pytest.mark.django_db
@respx.mock
def test_identify_claude_second_model_recovers_after_first_model_error(user_a):
    _, ws, _ = user_a
    _cred(ws, "ANTHROPIC_API_KEY", "sk-ant-test-123456")
    route = respx.post(ANTHROPIC_URL).mock(
        side_effect=[httpx.Response(500, json={"error": "boom"}), _anthropic_ok(IDENTIFY_OK)]
    )
    with patch.object(vsvc, "ANTHROPIC_VISION_MODELS", ("claude-a", "claude-b")), patch.object(
        vsvc, "ANTHROPIC_VISION_MODEL", "claude-a"
    ):
        res = _identify(ws)
    assert res["provider_used"] == "CLAUDE"
    assert route.call_count == 2


@pytest.mark.django_db
@respx.mock
def test_identify_quota_sets_cooldown_and_later_runs_skip_both_providers(user_a):
    _, ws, _ = user_a
    _cred(ws, "OPENAI_API_KEY", "sk-openai-test-123")
    _cred(ws, "ANTHROPIC_API_KEY", "sk-ant-test-123456")
    openai_route = respx.post(OPENAI_URL).mock(
        return_value=httpx.Response(429, json={"error": "rate limit exceeded"})
    )
    claude_route = respx.post(ANTHROPIC_URL).mock(
        return_value=httpx.Response(429, json={"error": "rate limit exceeded"})
    )
    with patch.object(vsvc, "OPENAI_VISION_MODELS", ("gpt-a", "gpt-b")), patch.object(
        vsvc, "OPENAI_VISION_MODEL", "gpt-a"
    ), patch.object(vsvc, "ANTHROPIC_VISION_MODELS", ("claude-a", "claude-b")), patch.object(
        vsvc, "ANTHROPIC_VISION_MODEL", "claude-a"
    ):
        first = _identify(ws)
        second = _identify(ws)

    assert first["provider_used"] == "MANUAL"
    # A quota error stops the model loop immediately, so only the first model is spent.
    assert openai_route.call_count == 1
    assert claude_route.call_count == 1
    assert vsvc._is_provider_in_cooldown("openai", ws) is True
    assert vsvc._is_provider_in_cooldown("claude", ws) is True
    # The cooled-down providers are skipped without any network call on the next run.
    assert openai_route.call_count == 1
    assert claude_route.call_count == 1
    assert "OpenAI: Skipped (429 quota cooldown active)" in second["provider_errors"]
    assert "Claude: Skipped (429 quota cooldown active)" in second["provider_errors"]
    assert "rate-limited" in second["warning"]


@pytest.mark.django_db
def test_identify_without_ai_keys_shows_manual_hint_naming_byok_providers(user_a):
    _, ws, _ = user_a
    res = _identify(ws)
    assert res["provider_used"] == "MANUAL"
    assert "configure Gemini/OpenAI/Claude/Groq/OpenRouter/Ollama in Settings" in res["warning"]


# --- OCR text-only tier ---------------------------------------------------------


@pytest.mark.django_db
@respx.mock
def test_ocr_text_tier_tries_openai_then_claude_text_only(user_a):
    _, ws, _ = user_a
    _cred(ws, "OPENAI_API_KEY", "sk-openai-test-123")
    _cred(ws, "ANTHROPIC_API_KEY", "sk-ant-test-123456")
    openai_route = respx.post(OPENAI_URL).mock(return_value=httpx.Response(500, json={"error": "boom"}))
    claude_route = respx.post(ANTHROPIC_URL).mock(return_value=_anthropic_ok(OCR_IDENTIFY_OK))

    res = _identify(ws, ocr_text=OCR_TEXT)

    assert res["provider_used"] == "OCR_TEXT"
    # Both text-tier calls carry no image: OpenAI sends a plain string, Claude a single text block.
    assert isinstance(json.loads(openai_route.calls[0].request.content)["messages"][0]["content"], str)
    claude_content = json.loads(claude_route.calls[0].request.content)["messages"][0]["content"]
    assert [block["type"] for block in claude_content] == ["text"]


@pytest.mark.django_db
@respx.mock
def test_ocr_text_tier_uses_openai_when_it_succeeds(user_a):
    _, ws, _ = user_a
    _cred(ws, "OPENAI_API_KEY", "sk-openai-test-123")
    route = respx.post(OPENAI_URL).mock(return_value=_openai_ok(OCR_IDENTIFY_OK))
    res = _identify(ws, ocr_text=OCR_TEXT)
    assert res["provider_used"] == "OCR_TEXT"
    assert route.call_count == 1


# --- AI appraisal cascade -------------------------------------------------------


@pytest.mark.django_db
@respx.mock
def test_appraisal_openai_text_only_uses_text_model_and_tags_provider(user_a):
    _, ws, _ = user_a
    _cred(ws, "OPENAI_API_KEY", "sk-openai-test-123")
    item = _silver_item(ws)
    route = respx.post(OPENAI_URL).mock(return_value=_openai_ok(APPRAISAL_OK))
    val, raw = vsvc.estimate_item_value_with_ai(item, ws)
    assert val == Decimal("90.00")
    assert raw["ai_provider"] == "OPENAI"
    assert json.loads(route.calls.last.request.content)["model"] == vsvc.OPENAI_TEXT_MODEL


@pytest.mark.django_db
@respx.mock
def test_appraisal_claude_multimodal_uses_vision_model_and_tags_provider(user_a):
    _, ws, _ = user_a
    _cred(ws, "ANTHROPIC_API_KEY", "sk-ant-test-123456")
    item = _silver_item(ws)
    photo_b64 = base64.b64encode(_jpeg()).decode("ascii")
    route = respx.post(ANTHROPIC_URL).mock(return_value=_anthropic_ok(APPRAISAL_OK))
    with patch.object(vsvc, "_collect_item_photo_b64", return_value=[("image/jpeg", photo_b64)]):
        val, raw = vsvc.estimate_item_value_with_ai(item, ws)
    assert val == Decimal("90.00")
    assert raw["ai_provider"] == "CLAUDE"
    body = json.loads(route.calls.last.request.content)
    assert body["model"] == vsvc.ANTHROPIC_VISION_MODEL
    assert body["messages"][0]["content"][0]["type"] == "image"


@pytest.mark.django_db
@respx.mock
def test_appraisal_openai_quota_sets_cooldown_then_claude_answers(user_a):
    _, ws, _ = user_a
    _cred(ws, "OPENAI_API_KEY", "sk-openai-test-123")
    _cred(ws, "ANTHROPIC_API_KEY", "sk-ant-test-123456")
    item = _silver_item(ws)
    openai_route = respx.post(OPENAI_URL).mock(return_value=httpx.Response(429, json={"error": "quota"}))
    respx.post(ANTHROPIC_URL).mock(return_value=_anthropic_ok(APPRAISAL_OK))

    val, raw = vsvc.estimate_item_value_with_ai(item, ws)
    assert val == Decimal("90.00") and raw["ai_provider"] == "CLAUDE"
    assert openai_route.call_count == 1
    assert vsvc._is_provider_in_cooldown("openai", ws) is True

    # With OpenAI cooled down, the next appraisal goes straight to Claude.
    val, raw = vsvc.estimate_item_value_with_ai(item, ws)
    assert raw["ai_provider"] == "CLAUDE"
    assert openai_route.call_count == 1


@pytest.mark.django_db
@respx.mock
def test_appraisal_claude_quota_sets_cooldown_and_skips_next_run(user_a):
    _, ws, _ = user_a
    _cred(ws, "ANTHROPIC_API_KEY", "sk-ant-test-123456")
    item = _silver_item(ws)
    route = respx.post(ANTHROPIC_URL).mock(return_value=httpx.Response(429, json={"error": "rate limit"}))
    val, raw = vsvc.estimate_item_value_with_ai(item, ws)
    assert val is None and raw == {}
    assert route.call_count == 1
    assert vsvc._is_provider_in_cooldown("claude", ws) is True
    # The cooled-down Claude key is not contacted again until the window expires.
    vsvc.estimate_item_value_with_ai(item, ws)
    assert route.call_count == 1


@pytest.mark.django_db
@respx.mock
def test_appraisal_openai_unusable_value_returns_empty(user_a):
    _, ws, _ = user_a
    _cred(ws, "OPENAI_API_KEY", "sk-openai-test-123")
    item = _silver_item(ws)
    respx.post(OPENAI_URL).mock(return_value=_openai_ok({"mid_usd": 0}))
    val, raw = vsvc.estimate_item_value_with_ai(item, ws)
    assert val is None and raw == {}


@pytest.mark.django_db
@respx.mock
def test_appraisal_claude_error_and_unusable_value_return_empty(user_a):
    _, ws, _ = user_a
    _cred(ws, "ANTHROPIC_API_KEY", "sk-ant-test-123456")
    item = _silver_item(ws)
    respx.post(ANTHROPIC_URL).mock(
        side_effect=[httpx.Response(500, json={"error": "boom"}), _anthropic_ok({"mid_usd": 0})]
    )
    # First call: transport-level HTTP failure is logged and the appraisal gives up cleanly.
    val, raw = vsvc.estimate_item_value_with_ai(item, ws)
    assert val is None and raw == {}
    # Second call: a completion without a positive mid value is treated as unusable.
    val, raw = vsvc.estimate_item_value_with_ai(item, ws)
    assert val is None and raw == {}


# --- valuation provenance -------------------------------------------------------


@pytest.mark.django_db
def test_openai_and_claude_appraisals_clear_deferred_gemini_queue(user_a):
    _, ws, _ = user_a
    _, normalized = vsvc._normalize_ai_appraisal(APPRAISAL_OK, True)
    for provider in ("OPENAI", "CLAUDE"):
        item = CollectionItem.objects.create(
            workspace=ws,
            title=f"Silver {provider}",
            category="COIN",
            metal_type="SILVER",
            ai_enrichment_pending=True,
            ai_enrichment_last_error="Gemini quota exceeded (429); queued for deferred upgrade.",
        )
        ai_raw = {**normalized, "ai_provider": provider}
        with patch("apps.valuation.services.lookup_ebay_sold_comps", return_value=None), patch(
            "apps.vision.services.estimate_item_value_with_ai", return_value=(Decimal("90.00"), ai_raw)
        ):
            out = appraise_item(item, ws)
        assert out.ai_enrichment_pending is False
        assert out.ai_enrichment_last_error == ""
