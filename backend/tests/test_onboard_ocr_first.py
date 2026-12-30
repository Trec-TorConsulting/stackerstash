from __future__ import annotations

import io
from unittest.mock import patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image, ImageDraw

from apps.accounts.crypto import encrypt_secret
from apps.accounts.models import ProviderCredential
from apps.vision import services


def _make_jpeg(size: tuple[int, int] = (400, 300), color=(40, 40, 42)) -> bytes:
    img = Image.new("RGB", size, color=color)
    draw = ImageDraw.Draw(img)
    draw.rectangle((60, 60, 340, 240), fill=(210, 180, 90))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def test_merge_ocr_texts_sanitizes_deduplicates_and_truncates():
    assert services._merge_ocr_texts(None, None) == ""
    assert services._merge_ocr_texts("  \n\t\x00  ", "") == ""
    merged = services._merge_ocr_texts(
        "PCGS\x07\nMS 65\n\n1921 Morgan Dollar",
        "pcgs\n  ms 65  \n53646429\nUnited States",
    )
    assert merged == "PCGS\nMS 65\n1921 Morgan Dollar\n53646429\nUnited States"
    assert len(services._merge_ocr_texts("A" * 50, "B" * 50, max_chars=25)) == 25


@pytest.mark.django_db
def test_vision_identify_endpoint_passes_sanitized_ocr_text_hint(api_client, user_a):
    _, ws, token = user_a
    auth = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    jpeg_bytes = _make_jpeg()

    with patch("apps.vision.api.identify_images") as mock_identify:
        mock_identify.return_value = {"provider_used": "GEMINI", "candidate": {"title": "Test Coin"}}
        resp = api_client.post(
            "/api/v1/vision/identify",
            data={
                "files": [SimpleUploadedFile("scan.jpg", jpeg_bytes, content_type="image/jpeg")],
                "ocr_text_hint": "  PCGS\x00 MS65\n1921 Morgan  ",
            },
            **auth,
        )
        assert resp.status_code == 200
        assert mock_identify.call_args.kwargs["client_ocr_text"] == "PCGS MS65\n1921 Morgan"

        # Whitespace/control-only hint normalizes to None
        resp_empty = api_client.post(
            "/api/v1/vision/identify",
            data={
                "files": [SimpleUploadedFile("scan.jpg", jpeg_bytes, content_type="image/jpeg")],
                "ocr_text_hint": "  \x07\n  ",
            },
            **auth,
        )
        assert resp_empty.status_code == 200
        assert mock_identify.call_args.kwargs["client_ocr_text"] is None


@pytest.mark.django_db
def test_identify_images_uses_client_ocr_when_server_ocr_fails_or_is_empty(user_a, monkeypatch):
    _, ws, _ = user_a
    ProviderCredential.objects.create(
        workspace=ws,
        provider=ProviderCredential.Provider.GEMINI,
        encrypted_value=encrypt_secret("fake-key"),
    )

    monkeypatch.setattr(
        services,
        "extract_text_from_images",
        lambda *_a, **_kw: (_ for _ in ()).throw(RuntimeError("rapidocr boom")),
    )
    monkeypatch.setattr("apps.catalog.reference_catalog.match_static_reference", lambda *a, **kw: None)
    monkeypatch.setattr(services, "_is_gemini_in_cooldown", lambda _ws: False)

    captured_prompts: list[str] = []

    def fake_gemini(_imgs, _key, prompt, timeout=25.0):
        captured_prompts.append(prompt)
        return {
            "parsed": {
                "category": "COIN",
                "title": "1921 Morgan Dollar",
                "ai_confidence": 0.9,
            },
            "raw": {},
        }

    monkeypatch.setattr(services, "_call_gemini_vision", fake_gemini)
    res = services.identify_images(
        [(_make_jpeg(), "image/jpeg")],
        ws,
        client_ocr_text="ONBOARD_TOKEN_987\n1921 MORGAN DOLLAR",
    )
    assert res["provider_used"] == "GEMINI"
    assert len(captured_prompts) == 1
    assert "Local OCR text extracted from the image(s)" in captured_prompts[0]
    assert "ONBOARD_TOKEN_987" in captured_prompts[0]
    assert "1921 MORGAN DOLLAR" in captured_prompts[0]


@pytest.mark.django_db
def test_identify_images_merges_client_and_server_ocr_without_duplicates_and_supports_longer_context(
    user_a, monkeypatch
):
    _, ws, _ = user_a
    ProviderCredential.objects.create(
        workspace=ws,
        provider=ProviderCredential.Provider.GEMINI,
        encrypted_value=encrypt_secret("fake-key"),
    )
    long_line = "X" * 750
    monkeypatch.setattr(
        services,
        "extract_text_from_images",
        lambda *_a, **_kw: "ONBOARD_DUP\nSERVER_UNIQUE_LINE\nTAIL_MARKER_1200",
    )
    monkeypatch.setattr("apps.catalog.reference_catalog.match_static_reference", lambda *a, **kw: None)
    monkeypatch.setattr(services, "_is_gemini_in_cooldown", lambda _ws: False)

    captured_prompts: list[str] = []

    def fake_gemini(_imgs, _key, prompt, timeout=25.0):
        captured_prompts.append(prompt)
        return {
            "parsed": {"category": "COIN", "title": "Test Coin", "ai_confidence": 0.9},
            "raw": {},
        }

    monkeypatch.setattr(services, "_call_gemini_vision", fake_gemini)
    services.identify_images(
        [(_make_jpeg(), "image/jpeg")],
        ws,
        client_ocr_text=f"ONBOARD_DUP\n{long_line}",
    )
    assert len(captured_prompts) == 1
    ocr_section = captured_prompts[0].split("Local OCR text extracted from the image(s)", 1)[1]
    assert ocr_section.count("ONBOARD_DUP") == 1
    assert "SERVER_UNIQUE_LINE" in ocr_section
    assert "TAIL_MARKER_1200" in ocr_section
