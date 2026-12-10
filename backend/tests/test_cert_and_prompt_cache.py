"""Live cert identification, shared cert identity, and provider prompt prefixes."""

import io
import json
from unittest.mock import patch

import pytest
from PIL import Image

from apps.accounts.models import Workspace
from apps.vision import services
from apps.vision.cache import lookup_cert_cache, store_cert_cache
from apps.vision.models import PublicCertIdentity
from apps.vision.prompt_prefix import split_instruction_prefix


def _jpeg() -> bytes:
    img = Image.new("RGB", (80, 80), (20, 20, 20))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


class _Resp:
    def __init__(self, status: int, body: dict | str):
        self.status_code = status
        self._body = body
        self.text = body if isinstance(body, str) else json.dumps(body)

    def raise_for_status(self):
        if self.status_code >= 400:
            import httpx

            request = httpx.Request("POST", "https://example.test")
            response = httpx.Response(self.status_code, text=self.text, request=request)
            raise httpx.HTTPStatusError("bad", request=request, response=response)

    def json(self):
        return self._body if isinstance(self._body, dict) else {}


class _Client:
    posts: list[dict] = []

    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def post(self, url, headers=None, json=None):
        _Client.posts.append({"url": url, "json": json, "headers": headers or {}})
        body = _Client.posts[-1]
        script = _Client.script
        step = script.pop(0)
        return step


@pytest.fixture
def http(monkeypatch):
    _Client.posts = []
    _Client.script = []
    monkeypatch.setattr(services.httpx, "Client", _Client)
    return _Client


@pytest.mark.django_db
def test_pcgs_lookup_skips_vision_and_keeps_authenticity(user_a, monkeypatch):
    _, ws, _ = user_a
    monkeypatch.setattr(services, "extract_text_from_images", lambda *a, **k: "PCGS MS65 CERT 44556677")
    monkeypatch.setattr(
        "apps.catalog.reference_catalog.match_static_reference",
        lambda *a, **k: None,
    )

    def _lookup(*args, **kwargs):
        return {
            "grade": "MS65",
            "year": "1921",
            "title": "Morgan Dollar",
            "raw": {"Grade": "MS65", "Year": "1921", "Name": "Morgan Dollar"},
            "specs": {},
        }

    monkeypatch.setattr("apps.valuation.providers.lookup_cert_metadata", _lookup)

    def _boom(*args, **kwargs):
        raise AssertionError("vision model should not run")

    monkeypatch.setattr(services, "_call_gemini_vision", _boom)
    monkeypatch.setattr(services, "_call_openai_compat_chat", _boom)
    monkeypatch.setattr(services, "_call_anthropic_messages", _boom)

    result = services.identify_images([(_jpeg(), "image/jpeg")], ws)
    assert result["provider_used"] == "CERT_LOOKUP"
    assert result["candidate"]["grade"] == "MS65"
    assert "verification_status" in result


@pytest.mark.django_db
def test_url_only_and_ngc_and_deadline_continue(user_a, monkeypatch):
    _, ws, _ = user_a
    calls = {"n": 0}

    def _lookup(service, cert, **kwargs):
        calls["n"] += 1
        return {"verification_url": "https://www.ngccoin.com/certlookup/1/1/", "market_value": None, "raw": {}}

    monkeypatch.setattr("apps.valuation.providers.lookup_cert_metadata", _lookup)
    monkeypatch.setattr(services, "extract_text_from_images", lambda *a, **k: "NGC CERT 1234567-001")
    monkeypatch.setattr("apps.catalog.reference_catalog.match_static_reference", lambda *a, **k: None)
    monkeypatch.setattr(services, "_call_gemini_vision", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no vision")))
    monkeypatch.setattr(services, "_call_openai_compat_chat", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no")))
    monkeypatch.setattr(services, "_call_anthropic_messages", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no")))

    result = services.identify_images([(_jpeg(), "image/jpeg")], ws)
    assert result["provider_used"] != "CERT_LOOKUP"
    assert calls["n"] == 1
    assert PublicCertIdentity.objects.count() == 0

    monkeypatch.setattr(services.time, "monotonic", lambda: 10**9)
    calls["n"] = 0
    services._try_live_cert_identification(
        workspace=ws,
        hints={"grading_service": "NGC", "cert_number": "1234567-001"},
        images=[(_jpeg(), "image/jpeg")],
        barcode_hint=None,
        intake_mode="camera",
        deadline=10**9,
    )
    assert calls["n"] == 0


@pytest.mark.django_db
def test_public_identity_hides_price_and_serves_other_vault(user_a, user_b, monkeypatch):
    _, ws_a, _ = user_a
    _, ws_b, _ = user_b
    store_cert_cache(
        "PCGS",
        "44556677",
        {
            "market_value": "180.00",
            "raw": {"Grade": "MS65", "Year": "1881", "Name": "Morgan Dollar", "PriceGuideValue": 180},
            "specs": {"mint_mark": "S", "catalog_numbers": {"PCGS": "7176"}},
        },
        workspace=ws_a,
    )
    row = PublicCertIdentity.objects.get(grading_service="PCGS", cert_number="44556677")
    assert row.grade == "MS65"
    assert row.title == "Morgan Dollar"
    assert not hasattr(row, "market_value") or "market_value" not in row.__dict__
    blob = json.dumps(
        {
            "grade": row.grade,
            "title": row.title,
            "year": row.year,
            "catalog_numbers": row.catalog_numbers,
        }
    )
    assert "180" not in blob
    assert "PriceGuide" not in blob

    other = lookup_cert_cache("PCGS", "44556677", workspace=ws_b)
    assert other["grade"] == "MS65"
    assert other["title"] == "Morgan Dollar"
    assert "market_value" not in other

    numista_payload = {"specs": {"diameter_mm": "38.1"}, "raw": {"secret": "vault-a"}}
    store_cert_cache("NUMISTA", "abc", numista_payload, workspace=ws_a)
    assert lookup_cert_cache("NUMISTA", "abc", workspace=ws_b) is None

    monkeypatch.setattr(services, "extract_text_from_images", lambda *a, **k: "PCGS CERT 44556677")
    monkeypatch.setattr("apps.catalog.reference_catalog.match_static_reference", lambda *a, **k: None)
    monkeypatch.setattr(
        "apps.valuation.providers.lookup_cert_metadata",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("live lookup")),
    )
    result = services.identify_images([(_jpeg(), "image/jpeg")], ws_b)
    assert result["provider_used"] == "CERT_LOOKUP"
    assert result["candidate"]["grade"] == "MS65"
    assert "180" not in json.dumps(result["candidate"])


def test_provider_prefixes_and_anthropic_retry(http):
    http.script = [
        _Resp(200, {"choices": [{"message": {"content": "{\"title\":\"A\"}"}}], "usage": {"prompt_tokens_details": {"cached_tokens": 3}}}),
    ]
    services._call_openai_compat_chat(
        "https://api.openai.com/v1/chat/completions",
        "sk-test",
        "gpt-4o-mini",
        services.IDENTIFICATION_PROMPT + "\nItem one",
    )
    http.script = [
        _Resp(200, {"choices": [{"message": {"content": "{\"title\":\"B\"}"}}], "usage": {}}),
    ]
    services._call_openai_compat_chat(
        "https://api.openai.com/v1/chat/completions",
        "sk-test",
        "gpt-4o-mini",
        services.IDENTIFICATION_PROMPT + "\nItem two",
    )
    first, second = http.posts[0]["json"], http.posts[1]["json"]
    assert first["messages"][0]["content"] == second["messages"][0]["content"]
    assert first["messages"][1]["content"] != second["messages"][1]["content"]
    assert "prompt_cache_options" not in first
    assert "cache_control" not in json.dumps(first)

    http.posts.clear()
    http.script = [
        _Resp(200, {"choices": [{"message": {"content": "{\"title\":\"G\"}"}}], "usage": {}}),
    ]
    services._call_openai_compat_chat(
        "https://api.groq.com/openai/v1/chat/completions",
        "g",
        "qwen/qwen3.8-27b",
        "Hello",
    )
    assert "cache_control" not in json.dumps(http.posts[-1]["json"])

    http.script = [
        _Resp(400, "cache_control is unsupported"),
        _Resp(200, {"content": [{"type": "text", "text": "{\"title\":\"C\"}"}], "usage": {"cache_read_input_tokens": 0}}),
    ]
    services._call_anthropic_messages("sk-ant", "claude-sonnet-4-20250514", services.IDENTIFICATION_PROMPT + "\ncoin")
    cached = [p for p in http.posts if "api.anthropic.com" in p["url"]]
    assert len(cached) == 2
    assert cached[0]["json"]["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert "ttl" not in cached[0]["json"]["system"][0]["cache_control"]
    assert "cache_control" not in json.dumps(cached[1]["json"]["system"])
    assert "sk-ant" not in json.dumps(cached[0]["json"])

    system, user = split_instruction_prefix("Instructions\nTitle: 1921 Morgan")
    assert user.startswith("Title:")
    assert "1921" not in system

    http.posts.clear()
    http.script = [
        _Resp(200, {"choices": [{"message": {"content": "{\"title\":\"OR\"}"}}], "usage": {}}),
    ]
    services._call_openai_compat_chat(
        "https://openrouter.ai/api/v1/chat/completions",
        "or",
        "anthropic/claude-sonnet",
        services.IDENTIFICATION_PROMPT + "\nslab",
    )
    openrouter_body = http.posts[-1]["json"]
    assert openrouter_body["messages"][0]["content"][0]["cache_control"]["type"] == "ephemeral"
    assert "prompt_cache_options" not in openrouter_body

    http.posts.clear()
    http.script = [
        _Resp(200, {"candidates": [{"content": {"parts": [{"text": "{\"title\":\"Gem\"}"}]}}]}),
    ]
    services._call_gemini_vision_model(
        [(_jpeg(), "image/jpeg")],
        "gem-key",
        services.IDENTIFICATION_PROMPT + "\ncoin",
        "gemini-2.5-flash",
    )
    gemini_body = http.posts[-1]["json"]
    assert gemini_body["systemInstruction"]["parts"][0]["text"] == services.IDENTIFICATION_PROMPT
    assert "cachedContent" not in gemini_body
    assert "gem-key" not in json.dumps(gemini_body)


def test_user_guide_mentions_cert_lookup_before_vision():
    text = open("docs/USER_GUIDE.md", encoding="utf-8").read() if False else ""
    from pathlib import Path

    guide = Path(__file__).resolve().parents[2].joinpath("docs", "USER_GUIDE.md").read_text(encoding="utf-8")
    assert "looks the cert up at the grading service before any vision model" in guide
    assert "every slab photo is sent" not in guide.lower()
