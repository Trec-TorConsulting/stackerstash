"""Platform Gemini monthly allowance: reserve/refund, identify, appraisal, billing."""

from __future__ import annotations

import io
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image

from apps.accounts.models import (
    AccountSubscription,
    PlanTier,
    PlatformVisionUsage,
    ProviderCredential,
)
from apps.accounts.platform_vision import (
    PLATFORM_VISION_LIMITS,
    PlatformVisionQuotaExceeded,
    current_utc_period,
    refund_platform_vision_unit,
    reserve_platform_vision_unit,
)
from apps.valuation.ai_gate import note_platform_vision_use


def _jpeg_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(120, 80, 40)).save(buf, format="JPEG")
    return buf.getvalue()


def _auth(user_a):
    user, ws, token = user_a
    return user, ws, {"HTTP_AUTHORIZATION": f"Bearer {token}"}


@pytest.mark.django_db(transaction=True)
@override_settings(PLATFORM_GEMINI_API_KEY="plat-test-key", BILLING_ENFORCE_TIERS=True)
def test_concurrent_reserves_cannot_exceed_free_limit(user_a):
    user, _ws, _token = user_a
    period = current_utc_period()
    PlatformVisionUsage.objects.create(user=user, period=period, used=9)
    results: list[str] = []
    barrier = threading.Barrier(2)

    def _attempt():
        barrier.wait(timeout=5)
        try:
            reserve_platform_vision_unit(user)
            results.append("ok")
        except PlatformVisionQuotaExceeded:
            results.append("quota")

    with ThreadPoolExecutor(max_workers=2) as pool:
        futs = [pool.submit(_attempt), pool.submit(_attempt)]
        for f in futs:
            f.result(timeout=10)

    assert results.count("ok") == 1
    assert results.count("quota") == 1
    row = PlatformVisionUsage.objects.get(user=user, period=period)
    assert row.used == 10


@pytest.mark.django_db
@override_settings(PLATFORM_GEMINI_API_KEY="plat-test-key", BILLING_ENFORCE_TIERS=True)
def test_refund_returns_unit(user_a):
    user, _ws, _token = user_a
    period = current_utc_period()
    PlatformVisionUsage.objects.create(user=user, period=period, used=3)
    assert reserve_platform_vision_unit(user) is True
    assert PlatformVisionUsage.objects.get(user=user, period=period).used == 4
    refund_platform_vision_unit(user)
    assert PlatformVisionUsage.objects.get(user=user, period=period).used == 3


@pytest.mark.django_db
@override_settings(PLATFORM_GEMINI_API_KEY="plat-test-key", BILLING_ENFORCE_TIERS=True)
def test_billing_status_plus_limit_100(api_client, user_a):
    user, _ws, headers = _auth(user_a)
    sub, _ = AccountSubscription.objects.get_or_create(user=user)
    sub.tier = PlanTier.PLUS
    sub.status = AccountSubscription.Status.ACTIVE
    sub.source = AccountSubscription.Source.ADMIN_OVERRIDE
    sub.save()
    resp = api_client.get("/api/v1/billing/status", **headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["platform_vision_limit"] == 100
    assert body["platform_vision_configured"] is True
    assert body["platform_vision_enforced"] is True
    assert body["platform_vision_used"] == 0
    assert body["platform_vision_remaining"] == 100
    assert body["platform_vision_reset_at"]


@pytest.mark.django_db
@override_settings(PLATFORM_GEMINI_API_KEY="plat-test-key", BILLING_ENFORCE_TIERS=True)
def test_identify_platform_success_decrements(user_a):
    from apps.vision.services import identify_images

    user, ws, _token = user_a
    fake = {
        "parsed": {"title": "1921 Morgan Dollar", "category": "COIN", "ai_confidence": 0.9},
        "raw": {},
    }
    with (
        patch("apps.vision.cache.lookup_image_cache", return_value=None),
        patch("apps.vision.services.extract_barcode_hint", return_value=None),
        patch("apps.vision.services.extract_text_from_images", return_value=""),
        patch("apps.vision.services.parse_ocr_numismatic_hints", return_value={}),
        patch("apps.catalog.reference_catalog.match_static_reference", return_value=None),
        patch("apps.vision.services._try_live_cert_identification", return_value=None),
        patch("apps.vision.services._call_gemini_vision", return_value=fake) as mock_call,
        patch("apps.vision.services._run_image_verification", return_value=("OK", [])),
    ):
        res = identify_images([(_jpeg_bytes(), "image/jpeg")], ws)

    assert res["provider_used"] == "PLATFORM_GEMINI"
    mock_call.assert_called_once()
    row = PlatformVisionUsage.objects.get(user=user, period=current_utc_period())
    assert row.used == 1


@pytest.mark.django_db
@override_settings(PLATFORM_GEMINI_API_KEY="plat-test-key", BILLING_ENFORCE_TIERS=True)
def test_identify_platform_429_refunds(user_a):
    from apps.vision.services import identify_images

    user, ws, _token = user_a
    with (
        patch("apps.vision.cache.lookup_image_cache", return_value=None),
        patch("apps.vision.services.extract_barcode_hint", return_value=None),
        patch("apps.vision.services.extract_text_from_images", return_value=""),
        patch("apps.vision.services.parse_ocr_numismatic_hints", return_value={}),
        patch("apps.catalog.reference_catalog.match_static_reference", return_value=None),
        patch("apps.vision.services._try_live_cert_identification", return_value=None),
        patch(
            "apps.vision.services._call_gemini_vision",
            side_effect=RuntimeError("HTTP 429: quota"),
        ),
        patch("apps.vision.services._run_image_verification", return_value=("OK", [])),
        patch("apps.vision.services._attempt_ocr_fallback", return_value=None),
    ):
        res = identify_images([(_jpeg_bytes(), "image/jpeg")], ws)

    assert res["provider_used"] == "MANUAL"
    assert (
        not PlatformVisionUsage.objects.filter(user=user).exists()
        or PlatformVisionUsage.objects.get(user=user, period=current_utc_period()).used == 0
    )


@pytest.mark.django_db
@override_settings(PLATFORM_GEMINI_API_KEY="", BILLING_ENFORCE_TIERS=True)
def test_identify_missing_platform_key_no_fake_match(user_a):
    from apps.vision.services import identify_images

    user, ws, _token = user_a
    with (
        patch("apps.vision.cache.lookup_image_cache", return_value=None),
        patch("apps.vision.services.extract_barcode_hint", return_value=None),
        patch("apps.vision.services.extract_text_from_images", return_value=""),
        patch("apps.vision.services.parse_ocr_numismatic_hints", return_value={}),
        patch("apps.catalog.reference_catalog.match_static_reference", return_value=None),
        patch("apps.vision.services._try_live_cert_identification", return_value=None),
        patch("apps.vision.services._call_gemini_vision") as mock_call,
        patch("apps.vision.services._run_image_verification", return_value=("OK", [])),
        patch("apps.vision.services._attempt_ocr_fallback", return_value=None),
    ):
        res = identify_images([(_jpeg_bytes(), "image/jpeg")], ws)

    mock_call.assert_not_called()
    assert res["provider_used"] == "MANUAL"
    assert not PlatformVisionUsage.objects.filter(user=user).exists()


@pytest.mark.django_db
@override_settings(PLATFORM_GEMINI_API_KEY="plat-test-key", BILLING_ENFORCE_TIERS=True)
def test_byok_openai_bypasses_platform_meter(user_a):
    from apps.vision.services import identify_images

    user, ws, _token = user_a
    cred = ProviderCredential(workspace=ws, provider=ProviderCredential.Provider.OPENAI_API_KEY)
    cred.set_secret("sk-test")
    cred.save()
    fake = {
        "parsed": {"title": "BYOK Coin", "category": "COIN", "ai_confidence": 0.9},
        "raw": {},
    }
    with (
        patch("apps.vision.cache.lookup_image_cache", return_value=None),
        patch("apps.vision.services.extract_barcode_hint", return_value=None),
        patch("apps.vision.services.extract_text_from_images", return_value=""),
        patch("apps.vision.services.parse_ocr_numismatic_hints", return_value={}),
        patch("apps.catalog.reference_catalog.match_static_reference", return_value=None),
        patch("apps.vision.services._try_live_cert_identification", return_value=None),
        patch("apps.vision.services._call_openai_compat_chat", return_value=fake),
        patch("apps.vision.services._call_gemini_vision") as mock_plat,
        patch("apps.vision.services._run_image_verification", return_value=("OK", [])),
    ):
        res = identify_images([(_jpeg_bytes(), "image/jpeg")], ws)

    assert res["provider_used"] == "OPENAI"
    mock_plat.assert_not_called()
    assert not PlatformVisionUsage.objects.filter(user=user).exists()


@pytest.mark.django_db
@override_settings(PLATFORM_GEMINI_API_KEY="plat-test-key", BILLING_ENFORCE_TIERS=True)
def test_byok_anthropic_bypasses_platform_meter(user_a):
    from apps.vision.services import identify_images

    user, ws, _token = user_a
    cred = ProviderCredential(workspace=ws, provider=ProviderCredential.Provider.ANTHROPIC_API_KEY)
    cred.set_secret("claude-test")
    cred.save()
    fake = {
        "parsed": {"title": "Claude Coin", "category": "COIN", "ai_confidence": 0.9},
        "raw": {},
    }
    with (
        patch("apps.vision.cache.lookup_image_cache", return_value=None),
        patch("apps.vision.services.extract_barcode_hint", return_value=None),
        patch("apps.vision.services.extract_text_from_images", return_value=""),
        patch("apps.vision.services.parse_ocr_numismatic_hints", return_value={}),
        patch("apps.catalog.reference_catalog.match_static_reference", return_value=None),
        patch("apps.vision.services._try_live_cert_identification", return_value=None),
        patch("apps.vision.services._call_anthropic_messages", return_value=fake),
        patch("apps.vision.services._call_gemini_vision") as mock_plat,
        patch("apps.vision.services._run_image_verification", return_value=("OK", [])),
    ):
        res = identify_images([(_jpeg_bytes(), "image/jpeg")], ws)

    assert res["provider_used"] == "CLAUDE"
    mock_plat.assert_not_called()
    assert not PlatformVisionUsage.objects.filter(user=user).exists()


@pytest.mark.django_db
@override_settings(PLATFORM_GEMINI_API_KEY="plat-test-key", BILLING_ENFORCE_TIERS=True)
def test_cert_lookup_consumes_zero_units(user_a):
    from apps.vision.services import identify_images

    user, ws, _token = user_a
    cert_payload = {
        "job_id": "x",
        "provider_used": "CERT_LOOKUP",
        "candidate": {"title": "Cert Coin"},
        "warning": "",
    }
    with (
        patch("apps.vision.cache.lookup_image_cache", return_value=None),
        patch("apps.vision.services.extract_barcode_hint", return_value=None),
        patch("apps.vision.services.extract_text_from_images", return_value="PCGS 12345678"),
        patch(
            "apps.vision.services.parse_ocr_numismatic_hints",
            return_value={
                "grading_service": "PCGS",
                "cert_number": "12345678",
                "has_usable_hints": True,
            },
        ),
        patch("apps.catalog.reference_catalog.match_static_reference", return_value=None),
        patch("apps.vision.services._try_live_cert_identification", return_value=cert_payload),
        patch("apps.vision.services._call_gemini_vision") as mock_call,
    ):
        res = identify_images([(_jpeg_bytes(), "image/jpeg")], ws)

    assert res["provider_used"] == "CERT_LOOKUP"
    mock_call.assert_not_called()
    assert not PlatformVisionUsage.objects.filter(user=user).exists()


@pytest.mark.django_db
@override_settings(PLATFORM_GEMINI_API_KEY="plat-test-key", BILLING_ENFORCE_TIERS=True)
def test_eleventh_free_scan_returns_402(api_client, user_a):
    user, ws, headers = _auth(user_a)
    period = current_utc_period()
    PlatformVisionUsage.objects.create(
        user=user, period=period, used=PLATFORM_VISION_LIMITS[PlanTier.FREE]
    )
    img = SimpleUploadedFile("coin.jpg", _jpeg_bytes(), content_type="image/jpeg")
    with (
        patch("apps.vision.cache.lookup_image_cache", return_value=None),
        patch("apps.vision.services.extract_barcode_hint", return_value=None),
        patch("apps.vision.services.extract_text_from_images", return_value=""),
        patch("apps.vision.services.parse_ocr_numismatic_hints", return_value={}),
        patch("apps.catalog.reference_catalog.match_static_reference", return_value=None),
        patch("apps.vision.services._try_live_cert_identification", return_value=None),
        patch("apps.vision.services._call_gemini_vision") as mock_call,
    ):
        resp = api_client.post(
            "/api/v1/vision/identify",
            data={"files": [img]},
            **headers,
        )

    assert resp.status_code == 402
    body = resp.json()
    assert body["code"] == "PLATFORM_VISION_QUOTA"
    assert body["limit"] == 10
    assert body["current_usage"] == 10
    assert "reset_at" in body
    mock_call.assert_not_called()
    del ws  # workspace used via auth default


@pytest.mark.django_db
@override_settings(PLATFORM_GEMINI_API_KEY="plat-test-key", BILLING_ENFORCE_TIERS=False)
def test_self_host_skips_meter(user_a):
    from apps.vision.services import identify_images

    user, ws, _token = user_a
    fake = {
        "parsed": {"title": "Self Host Coin", "category": "COIN", "ai_confidence": 0.9},
        "raw": {},
    }
    with (
        patch("apps.vision.cache.lookup_image_cache", return_value=None),
        patch("apps.vision.services.extract_barcode_hint", return_value=None),
        patch("apps.vision.services.extract_text_from_images", return_value=""),
        patch("apps.vision.services.parse_ocr_numismatic_hints", return_value={}),
        patch("apps.catalog.reference_catalog.match_static_reference", return_value=None),
        patch("apps.vision.services._try_live_cert_identification", return_value=None),
        patch("apps.vision.services._call_gemini_vision", return_value=fake),
        patch("apps.vision.services._run_image_verification", return_value=("OK", [])),
    ):
        res = identify_images([(_jpeg_bytes(), "image/jpeg")], ws)

    assert res["provider_used"] == "PLATFORM_GEMINI"
    assert not PlatformVisionUsage.objects.filter(user=user).exists()


@pytest.mark.django_db
def test_ai_gate_skip_consumes_zero():
    assert note_platform_vision_use(skipped=True) is False
    assert note_platform_vision_use(skipped=False) is True
