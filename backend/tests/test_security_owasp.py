from __future__ import annotations

import csv
import io
import json
import secrets
import socket
import time
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import httpx
import jwt
import pytest
import respx
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command

from apps.accounts.models import (
    AccountSubscription,
    PlanTier,
    ProviderCredential,
)
from apps.catalog.importer import MAX_PHOTO_BYTES, _download_and_validate_photo, _validate_public_http_url
from apps.catalog.models import CollectionItem, Container, ItemPhoto


def _headers(token: str, ws_id=None) -> dict[str, str]:
    out = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if ws_id is not None:
        out["HTTP_X_WORKSPACE_ID"] = str(ws_id)
    return out


@pytest.mark.django_db
def test_a01_broken_access_control_and_media_signatures(api_client, user_a, user_b, settings):
    alice, alice_ws, alice_token = user_a
    _, _, bob_token = user_b

    container = Container.objects.create(workspace=alice_ws, name="Alice Safe")
    item = CollectionItem.objects.create(workspace=alice_ws, container=container, title="Private Gold")

    # Unauthenticated access -> 401
    assert api_client.get("/api/v1/catalog/items").status_code == 401

    # Bob IDOR attempts on Alice's resources -> 404/403
    assert api_client.get(f"/api/v1/catalog/items/{item.id}", **_headers(bob_token)).status_code == 404
    assert (
        api_client.patch(
            f"/api/v1/catalog/items/{item.id}",
            data=json.dumps({"title": "Hacked"}),
            content_type="application/json",
            **_headers(bob_token),
        ).status_code
        == 404
    )
    assert api_client.delete(f"/api/v1/catalog/items/{item.id}", **_headers(bob_token)).status_code == 404
    assert api_client.delete(f"/api/v1/catalog/containers/{container.id}", **_headers(bob_token)).status_code == 404
    assert api_client.get("/api/v1/admin/overview", **_headers(bob_token)).status_code == 403

    # Signed media verification & private security headers + revocation on workspace deletion
    from config.media_signing import build_signed_media_url

    media_root = Path(settings.MEDIA_ROOT)
    media_root.mkdir(parents=True, exist_ok=True)
    (media_root / "secret.jpg").write_bytes(b"imgdata")
    assert api_client.get("/media/secret.jpg").status_code == 403
    assert api_client.get("/media/secret.jpg?exp=9999999999&sig=bad").status_code == 403
    assert api_client.get("/media/secret.jpg?exp=1&sig=bad").status_code == 403

    ws_rel = f"workspaces/{alice_ws.id}/items/{item.id}/coin.jpg"
    ws_file = media_root / ws_rel
    ws_file.parent.mkdir(parents=True, exist_ok=True)
    ws_file.write_bytes(b"imgdata")
    signed_ws_url = build_signed_media_url(ws_rel)
    ok_media = api_client.get(signed_ws_url)
    assert ok_media.status_code == 200
    assert ok_media["Cache-Control"] == "private, max-age=31536000, immutable, no-transform"
    assert ok_media["X-Content-Type-Options"] == "nosniff"
    assert ok_media["Content-Security-Policy"] == "default-src 'none'; img-src 'self'"
    assert ok_media["Referrer-Policy"] == "same-origin"

    # Advancing workspace media_key_version invalidates previously issued signed URLs
    alice_ws.media_key_version += 1
    alice_ws.save(update_fields=["media_key_version"])
    assert api_client.get(signed_ws_url).status_code == 403


@pytest.mark.django_db
def test_a02_cryptographic_failures_hashing_and_byok(user_a, settings):
    alice, alice_ws, _ = user_a
    assert alice.password != "StrongPassword123!"
    assert "$" in alice.password

    cred = ProviderCredential.objects.create(workspace=alice_ws, provider=ProviderCredential.Provider.GEMINI)
    cred.set_secret("AIzaSecretToken9876")
    cred.save()
    assert "AIzaSecretToken9876" not in cred.encrypted_value
    assert cred.masked_hint.endswith("9876")
    assert cred.get_secret() == "AIzaSecretToken9876"

    # Django deploy checks pass when strict production flags are set
    settings.DEBUG = False
    settings.SECRET_KEY = "x" * 64
    settings.ALLOWED_HOSTS = ["stackerstash.com"]
    settings.SECURE_HSTS_SECONDS = 31536000
    settings.SECURE_SSL_REDIRECT = True
    settings.SESSION_COOKIE_SECURE = True
    settings.CSRF_COOKIE_SECURE = True
    call_command("check", deploy=True)


@pytest.mark.django_db
def test_a03_csv_formula_injection_sql_and_xss_neutralization(api_client, user_a):
    _, alice_ws, alice_token = user_a

    payloads = [
        "=CMD|'/C calc'!A0",
        "+SUM(1,2)",
        "-1+1",
        "@SUM(1,1)",
        "\t=cmd",
        "\r+cmd",
        "<script>alert(1)</script>",
    ]
    for title in payloads:
        CollectionItem.objects.create(
            workspace=alice_ws,
            title=title,
            category=CollectionItem.Category.COIN,
            purchase_price=Decimal("-12.50"),
            market_value_unit=Decimal("25.00"),
            notes="-12.50",
        )

    csv_resp = api_client.get("/api/v1/catalog/items/export/csv", **_headers(alice_token))
    assert csv_resp.status_code == 200
    rows = list(csv.reader(io.StringIO(b"".join(csv_resp.streaming_content).decode("utf-8"))))
    headers = rows[0]
    title_idx = headers.index("title")
    price_idx = headers.index("purchase_price")

    exported_titles = [r[title_idx] for r in rows[1:]]
    assert "'=CMD|'/C calc'!A0" in exported_titles
    assert "'+SUM(1,2)" in exported_titles
    assert "'-1+1" in exported_titles
    assert "'@SUM(1,1)" in exported_titles
    assert "'\t=cmd" in exported_titles
    assert "'\r+cmd" in exported_titles
    # Valid signed decimals are NOT escaped
    assert rows[1][price_idx] == "-12.50"

    # ORM SQL injection search safety
    sqli_resp = api_client.get(
        "/api/v1/catalog/items?q=' OR 1=1;--",
        **_headers(alice_token),
    )
    assert sqli_resp.status_code == 200
    assert sqli_resp.json() == []


@pytest.mark.django_db
def test_a04_a05_strict_photo_upload_validation(api_client, user_a, settings):
    _, alice_ws, alice_token = user_a
    item = CollectionItem.objects.create(workspace=alice_ws, title="Proof Target")
    headers = _headers(alice_token, alice_ws.id)

    bad_uploads = [
        SimpleUploadedFile("empty.jpg", b"", content_type="image/jpeg"),
        SimpleUploadedFile("xss.svg", b"<svg onload=alert(1)></svg>", content_type="image/svg+xml"),
        SimpleUploadedFile("fake.jpg", b"<html><body>not an image</body></html>", content_type="image/jpeg"),
        SimpleUploadedFile("oversized.jpg", b"0" * (10 * 1024 * 1024 + 10), content_type="image/jpeg"),
    ]
    for f in bad_uploads:
        resp = api_client.post(
            f"/api/v1/catalog/items/{item.id}/photos",
            data={"label": "OBVERSE", "file": f},
            **headers,
        )
        assert resp.status_code == 400

    assert ItemPhoto.objects.filter(item=item).count() == 0


@pytest.mark.django_db
def test_a07_a08_a09_auth_integrity_and_secret_non_disclosure(api_client, user_a, settings):
    alice, _, alice_token = user_a

    # Weak password rejected
    weak = api_client.post(
        "/api/v1/auth/register",
        data=json.dumps({"email": "weak@example.com", "password": "short"}),
        content_type="application/json",
    )
    assert weak.status_code == 400

    # Expired & tampered JWTs rejected
    expired_tok = jwt.encode(
        {"sub": str(alice.id), "email": alice.email, "iat": 1, "exp": int(time.time()) - 10},
        settings.SECRET_KEY,
        algorithm="HS256",
    )
    assert api_client.get("/api/v1/auth/me", HTTP_AUTHORIZATION=f"Bearer {expired_tok}").status_code == 401
    assert api_client.get("/api/v1/auth/me", HTTP_AUTHORIZATION="Bearer bad.jwt.token").status_code == 401

    # Password change immediately invalidates prior JWT tokens
    pw_change = api_client.post(
        "/api/v1/auth/change-password",
        data=json.dumps({"current_password": "StrongPassword123!", "new_password": "RotatedPassword123!"}),
        content_type="application/json",
        **_headers(alice_token),
    )
    assert pw_change.status_code == 200
    assert api_client.get("/api/v1/auth/me", **_headers(alice_token)).status_code == 401
    rotated_token = pw_change.json()["access_token"]
    assert api_client.get("/api/v1/auth/me", **_headers(rotated_token)).status_code == 200

    # Inactive user rejected
    alice.is_active = False
    alice.save(update_fields=["is_active"])
    assert api_client.get("/api/v1/auth/me", **_headers(rotated_token)).status_code == 401

    # Brute-force rate limiting returns 429 on repeated auth / invite attempts
    settings.AUTH_RATE_LIMIT_MAX_ATTEMPTS = 2
    for _ in range(2):
        assert (
            api_client.post(
                "/api/v1/auth/login",
                data=json.dumps({"email": "brute@example.com", "password": "WrongPassword123!"}),
                content_type="application/json",
                HTTP_X_FORWARDED_FOR="203.0.113.55",
            ).status_code
            == 401
        )
    throttled_login = api_client.post(
        "/api/v1/auth/login",
        data=json.dumps({"email": "brute@example.com", "password": "WrongPassword123!"}),
        content_type="application/json",
        HTTP_X_FORWARDED_FOR="203.0.113.55",
    )
    assert throttled_login.status_code == 429

    for _ in range(2):
        assert (
            api_client.get(
                "/api/v1/auth/invites/guess-token",
                HTTP_X_FORWARDED_FOR="203.0.113.56",
            ).status_code
            == 404
        )
    throttled_invite = api_client.get(
        "/api/v1/auth/invites/guess-token",
        HTTP_X_FORWARDED_FOR="203.0.113.56",
    )
    assert throttled_invite.status_code == 429

    # Stripe webhook tampering -> 400 without tier upgrade
    settings.STRIPE_WEBHOOK_SECRET = "whsec_test"
    AccountSubscription.objects.update_or_create(user=alice, defaults={"tier": PlanTier.FREE})
    with patch("apps.accounts.billing_api.stripe.Webhook.construct_event", side_effect=ValueError("bad sig")):
        bad_wh = api_client.post(
            "/api/v1/billing/webhook",
            data=json.dumps({"type": "checkout.session.completed"}),
            content_type="application/json",
            HTTP_STRIPE_SIGNATURE="tampered",
        )
        assert bad_wh.status_code == 400
    assert AccountSubscription.objects.get(user=alice).tier == PlanTier.FREE

    # Provider exception strings scrubbed in ValuationHistory, AppraisalJob, and deferred AI enrichment
    from apps.valuation.models import SpotPriceSnapshot, ValuationHistory
    from apps.valuation.services import appraise_item, start_appraisal_job
    from apps.valuation.tasks import process_deferred_ai_enrichment_task

    SpotPriceSnapshot.objects.create(metal_type="GOLD", price_usd_per_troy_oz=Decimal("2500.00"))
    alice.is_active = True
    alice.save(update_fields=["is_active"])
    alice_ws = alice.owned_workspaces.first()
    cred = ProviderCredential.objects.create(workspace=alice_ws, provider=ProviderCredential.Provider.GEMINI)
    cred.set_secret("AIzaSecretLeakTest999999")
    cred.save()
    coin = CollectionItem.objects.create(
        workspace=alice_ws,
        title="Redaction Coin",
        metal_type="GOLD",
        weight_value=Decimal("1"),
        market_value_unit=Decimal("2500.00"),
        ai_enrichment_pending=True,
    )
    leaked_msg = "Upstream failed: https://api.example/v1?key=AIzaSecretLeakTest999999 Authorization: Bearer secretBearerToken123"
    with patch("apps.vision.services.estimate_item_value_with_ai", side_effect=RuntimeError(leaked_msg)):
        appraise_item(coin, alice_ws)
    vh = ValuationHistory.objects.filter(item=coin).first()
    assert vh is not None
    assert "AIzaSecretLeakTest999999" not in json.dumps(vh.raw_payload)
    assert "secretBearerToken123" not in json.dumps(vh.raw_payload)

    with patch("apps.valuation.services.appraise_item", side_effect=RuntimeError(leaked_msg)):
        failed_job = start_appraisal_job(coin, alice_ws, sync=True)
    assert "AIzaSecretLeakTest999999" not in failed_job.error_message
    assert "secretBearerToken123" not in failed_job.error_message

    with patch("apps.valuation.tasks.appraise_item", side_effect=RuntimeError(leaked_msg)):
        process_deferred_ai_enrichment_task(batch_size=5)
    coin.refresh_from_db()
    assert "AIzaSecretLeakTest999999" not in coin.ai_enrichment_last_error
    assert "secretBearerToken123" not in coin.ai_enrichment_last_error


@pytest.mark.django_db
def test_a10_ssrf_url_validation_redirect_and_stream_cap(api_client, user_a, monkeypatch, settings):
    from apps.accounts.models import validate_ollama_url

    _, alice_ws, alice_token = user_a

    # OLLAMA_URL SSRF checks: cloud metadata, cluster services, credentials, link-local, non-allowlisted IPs/locals
    bad_ollama_urls = [
        "file:///etc/passwd",
        "ftp://ollama.example.com:11434",
        "http://user:pass@ollama.example.com:11434",
        "http://169.254.169.254/latest/meta-data",
        "http://169.254.1.1:11434",
        "http://0.0.0.0:11434",
        "http://postgresql.postgresql.svc.cluster.local:5432",
        "http://redis.redis.svc:6379",
        "http://10.0.0.8:11434",
        "http://unlisted.local:11434",
        "http://100.64.0.1:11434",
        "http://[::ffff:169.254.169.254]:11434",
        "http://[fd00:ec2::254]:11434",
        "http://2130706433:11434",
        "http://0x7f000001:11434",
        "http://0177.0.0.1:11434",
        "https://ollama.example.com:11434/extra?foo=bar#frag",
        "https://ollama.example.com:9200",
        "http://ollama.ollama.svc.cluster.local:11434",
    ]
    for bad_ol in bad_ollama_urls:
        with pytest.raises(ValueError):
            validate_ollama_url(bad_ol)

    assert validate_ollama_url("https://ollama.example.com:11434/") == "https://ollama.example.com:11434"
    settings.OLLAMA_ALLOWED_HOSTS = []
    with pytest.raises(ValueError):
        validate_ollama_url("http://127.0.0.1.:11434")

    settings.OLLAMA_ALLOWED_HOSTS = ["ollama.ollama.svc.cluster.local"]
    assert validate_ollama_url("http://ollama.ollama.svc.cluster.local:11434") == "http://ollama.ollama.svc.cluster.local:11434"
    assert (
        api_client.put(
            "/api/v1/settings/credentials/OLLAMA_URL",
            data=json.dumps({"value": "http://169.254.169.254/latest/meta-data"}),
            content_type="application/json",
            **_headers(alice_token, alice_ws.id),
        ).status_code
        == 400
    )
    assert (
        api_client.put(
            "/api/v1/settings/credentials/OLLAMA_URL",
            data=json.dumps({"value": "https://ollama.example.com:11434"}),
            content_type="application/json",
            **_headers(alice_token, alice_ws.id),
        ).status_code
        == 200
    )

    # Direct private / loopback / metadata / non-HTTP schemes rejected
    blocked_urls = [
        "file:///etc/passwd",
        "ftp://example.com/coin.jpg",
        "http://127.0.0.1/secret.jpg",
        "http://localhost/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/internal.png",
        "http://[::1]/loop.jpg",
    ]
    for bad_url in blocked_urls:
        with pytest.raises(ValueError):
            _validate_public_http_url(bad_url)

    # Hostname resolving to private DNS IP blocked
    monkeypatch.setattr(
        "config.safe_http.socket.getaddrinfo",
        lambda host, port, *a, **kw: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", port))
        ],
    )
    with pytest.raises(ValueError, match="Blocked non-global IP"):
        _validate_public_http_url("https://rebind.attacker.example/photo.jpg")

    # Public DNS resolves cleanly
    monkeypatch.setattr(
        "config.safe_http.socket.getaddrinfo",
        lambda host, port, *a, **kw: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.215.14", port))
        ]
        if "public.example" in host
        else [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))],
    )

    with httpx.Client() as client:
        # Redirect from public host to loopback IP is caught pre-request
        with respx.mock as mock_http:
            mock_http.get("https://public.example/redirect.jpg").mock(
                return_value=httpx.Response(
                    302, headers={"location": "http://127.0.0.1/secret.jpg"}
                )
            )
            res, warn = _download_and_validate_photo(client, "id-1", "Test Coin", "https://public.example/redirect.jpg")
            assert res is None
            assert warn is not None and "Skipped unsafe" in warn

        # Oversized stream (> 10 MB) aborted safely
        with respx.mock as mock_http:
            mock_http.get("https://public.example/huge.jpg").mock(
                return_value=httpx.Response(
                    200,
                    content=b"a" * (MAX_PHOTO_BYTES + 128),
                )
            )
            res, warn = _download_and_validate_photo(client, "id-2", "Huge Coin", "https://public.example/huge.jpg")
            assert res is None
            assert warn is not None and "oversized" in warn.lower()

        # SVG Content-Type rejected before body decode
        with respx.mock as mock_http:
            mock_http.get("https://public.example/vector.svg").mock(
                return_value=httpx.Response(
                    200,
                    headers={"content-type": "image/svg+xml"},
                    content=b"<svg xmlns='http://www.w3.org/2000/svg'/>",
                )
            )
            res, warn = _download_and_validate_photo(client, "id-3", "SVG", "https://public.example/vector.svg")
            assert res is None
            assert warn is not None and "Content-Type" in warn


def test_a10_pinned_ssrf_transport_and_cert_encoding(monkeypatch):
    import socket

    import httpcore
    import httpx

    from apps.catalog.reference_data.cert_patterns import build_cert_verification_url
    from apps.valuation.providers import lookup_pcgs_cert, lookup_psa_cert
    from apps.vision.services import _normalize_candidate
    from config.safe_http import (
        PinnedSSRFSafeBackend,
        SSRFBlockedError,
        encode_cert_number,
        is_global_ip,
        read_bounded_response,
        validate_and_resolve_host,
    )

    assert is_global_ip("8.8.8.8") is True
    assert is_global_ip("::ffff:169.254.169.254") is False
    assert is_global_ip("100.64.0.1") is False
    assert is_global_ip("not-an-ip") is False

    with pytest.raises(SSRFBlockedError):
        validate_and_resolve_host("", 80)
    with pytest.raises(SSRFBlockedError):
        validate_and_resolve_host("example.com", 9200, allowed_ports={80, 443})

    # Cover OSError and empty sockaddr edge cases in validate_and_resolve_host
    monkeypatch.setattr(
        "config.safe_http.socket.getaddrinfo",
        lambda *a, **kw: (_ for _ in ()).throw(OSError("dns fail")),
    )
    with pytest.raises(SSRFBlockedError, match="Could not resolve"):
        validate_and_resolve_host("fail.example.com", 443)
    monkeypatch.setattr(
        "config.safe_http.socket.getaddrinfo",
        lambda *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", None)],
    )
    with pytest.raises(SSRFBlockedError, match="No usable socket address"):
        validate_and_resolve_host("empty-sock.example.com", 443)

    monkeypatch.setattr(
        "config.safe_http.socket.getaddrinfo",
        lambda host, port, *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.215.14", port))],
    )
    assert validate_and_resolve_host("example.com", 443) == "93.184.215.14"

    # PinnedSSRFSafeBackend connects directly to pinned IP and blocks SSRF at TCP connect
    captured = {}

    def fake_connect(self, host, port, timeout=None, local_address=None, socket_options=None):
        captured["host"] = host
        captured["port"] = port
        return "stream"

    monkeypatch.setattr(httpcore.SyncBackend, "connect_tcp", fake_connect)
    backend = PinnedSSRFSafeBackend(allowed_ports={80, 443})
    assert backend.connect_tcp("example.com", 443) == "stream"
    assert captured == {"host": "93.184.215.14", "port": 443}

    monkeypatch.setattr(
        "config.safe_http.socket.getaddrinfo",
        lambda host, port, *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))],
    )
    with pytest.raises(httpcore.ConnectError):
        backend.connect_tcp("rebind.example.com", 443)

    # read_bounded_response rejects oversized Content-Length and chunked streams
    resp_big_hdr = httpx.Response(200, headers={"content-length": "9999"}, content=b"ok")
    with pytest.raises(ValueError, match="exceeds"):
        read_bounded_response(resp_big_hdr, 100)
    resp_big_body = httpx.Response(200, stream=httpx.ByteStream(b"x" * 200))
    with pytest.raises(ValueError, match="exceeds"):
        read_bounded_response(resp_big_body, 100)
    resp_ok = httpx.Response(200, headers={"content-length": "bad"}, content=b"ok")
    assert read_bounded_response(resp_ok, 100) == b"ok"

    # Cert number validation & encoding
    assert encode_cert_number("1234567-001") == "1234567-001"
    with pytest.raises(ValueError):
        encode_cert_number("../etc/passwd")
    assert build_cert_verification_url("PCGS", "../evil") is None
    assert lookup_pcgs_cert("../evil", "tok") is None
    assert lookup_psa_cert("123?admin=1", "tok") is None
    assert _normalize_candidate({"cert_number": "../../etc/passwd"})["cert_number"] == ""


# ---------------------------------------------------------------------------
# Expanded OWASP regression coverage (A01-A10): trusted-proxy rate limiting,
# RBAC / X-Workspace-Id isolation, signed media expiry/traversal, XSS, EXIF
# GPS stripping, real Stripe HMAC verification, CORS/CSRF/OpenAPI gating,
# mass assignment, DNS-rebinding/TOCTOU SSRF, and `check --deploy` at WARNING.
# ---------------------------------------------------------------------------


def _json_body(payload) -> str:
    return json.dumps(payload)


@pytest.mark.django_db
def test_a01_rbac_viewer_editor_and_workspace_header_isolation(
    api_client, user_a, user_b, editor_user, viewer_user, global_admin
):
    _, alice_ws, alice_token = user_a
    _, bob_ws, bob_token = user_b
    _, _, editor_token = editor_user
    _, _, viewer_token = viewer_user
    _, _, admin_token = global_admin
    item = CollectionItem.objects.create(workspace=alice_ws, title="Shared Eagle")

    # VIEWER: read-only. Every write verb is a 403, never a silent success.
    viewer_hdr = _headers(viewer_token, alice_ws.id)
    assert api_client.get(f"/api/v1/catalog/items/{item.id}", **viewer_hdr).status_code == 200
    assert (
        api_client.post(
            "/api/v1/catalog/items",
            data=_json_body({"title": "Nope"}),
            content_type="application/json",
            **viewer_hdr,
        ).status_code
        == 403
    )
    assert (
        api_client.patch(
            f"/api/v1/catalog/items/{item.id}",
            data=_json_body({"title": "Nope"}),
            content_type="application/json",
            **viewer_hdr,
        ).status_code
        == 403
    )
    assert api_client.delete(f"/api/v1/catalog/items/{item.id}", **viewer_hdr).status_code == 403

    # EDITOR: can write items but cannot perform owner-only vault/credential administration.
    editor_hdr = _headers(editor_token, alice_ws.id)
    created = api_client.post(
        "/api/v1/catalog/items",
        data=_json_body({"title": "Editor Added"}),
        content_type="application/json",
        **editor_hdr,
    )
    assert created.status_code == 201
    assert (
        api_client.put(
            "/api/v1/settings/credentials/GEMINI",
            data=_json_body({"value": "AIzaEditorTriesToSetKey"}),
            content_type="application/json",
            **editor_hdr,
        ).status_code
        == 403
    )
    assert ProviderCredential.objects.filter(workspace=alice_ws).count() == 0

    # X-Workspace-Id tampering: non-members, malformed IDs, and unknown vaults never leak data.
    assert api_client.get("/api/v1/catalog/items", **_headers(bob_token, alice_ws.id)).status_code == 403
    assert api_client.get("/api/v1/catalog/items", **_headers(bob_token, "not-a-uuid")).status_code == 400
    assert (
        api_client.get(
            "/api/v1/catalog/items",
            **_headers(bob_token, "00000000-0000-0000-0000-000000000000"),
        ).status_code
        == 403
    )
    # Alice cannot address Bob's vault either, and Bob's default vault never lists Alice's rows.
    assert api_client.get("/api/v1/catalog/items", **_headers(alice_token, bob_ws.id)).status_code == 403
    assert all(row["id"] != str(item.id) for row in api_client.get("/api/v1/catalog/items", **_headers(bob_token)).json())

    # A Global Admin (staff API) is not an implicit member of other users' vaults.
    assert api_client.get("/api/v1/admin/overview", **_headers(admin_token)).status_code == 200
    assert (
        api_client.get(f"/api/v1/catalog/items/{item.id}", **_headers(admin_token, alice_ws.id)).status_code == 403
    )
    # ...and regular users never reach the admin API.
    assert api_client.get("/api/v1/admin/users", **_headers(viewer_token)).status_code == 403


@pytest.mark.django_db
def test_a01_signed_media_expiry_tampering_and_traversal(api_client, user_a, settings):
    from config.media_signing import _compute_signature, build_signed_media_url

    _, alice_ws, _ = user_a
    media_root = Path(settings.MEDIA_ROOT)
    rel = f"workspaces/{alice_ws.id}/items/abc/coin.jpg"
    target = media_root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"imgdata")
    (media_root / "outside-secret.txt").write_bytes(b"top secret")

    good = build_signed_media_url(rel)
    assert good.startswith("/media/s/")
    assert api_client.get(good).status_code == 200

    _, _, _, exp, sig, _tail = good.split("/", 5)

    # Expired signature (valid HMAC, but exp is in the past) -> 403
    past_exp = int(time.time()) - 7200
    expired_sig = _compute_signature(past_exp, rel, version=alice_ws.media_key_version)
    assert api_client.get(f"/media/s/{past_exp}/{expired_sig}/{rel}").status_code == 403

    # Tampered signature / path swap / signature re-used for a different file -> 403
    assert api_client.get(f"/media/s/{exp}/{'0' * 32}/{rel}").status_code == 403
    other_rel = f"workspaces/{alice_ws.id}/items/abc/other.jpg"
    (media_root / other_rel).write_bytes(b"other")
    assert api_client.get(f"/media/s/{exp}/{sig}/{other_rel}").status_code == 403

    # Legacy unsigned and query-string signatures are no longer accepted.
    assert api_client.get(f"/media/{rel}").status_code == 403
    assert api_client.get(f"/media/{rel}?exp={exp}&sig={sig}").status_code == 403

    # Path traversal (plain, encoded, backslash, absolute) never escapes MEDIA_ROOT.
    for evil in (
        f"/media/s/{exp}/{sig}/../outside-secret.txt",
        f"/media/s/{exp}/{sig}/workspaces/..%2f..%2foutside-secret.txt",
        f"/media/s/{exp}/{sig}/..%5coutside-secret.txt",
        "/media/../outside-secret.txt",
        f"/media/s/{exp}/{sig}//etc/passwd",
    ):
        resp = api_client.get(evil)
        assert resp.status_code in {403, 404}, evil
        assert b"top secret" not in resp.content

    # Signature for a non-existent workspace id is rejected without disclosing existence.
    ghost = "workspaces/11111111-1111-1111-1111-111111111111/items/x/a.jpg"
    assert api_client.get(f"/media/s/{exp}/{sig}/{ghost}").status_code == 404


@pytest.mark.django_db
def test_a04_rate_limit_not_spoofable_via_x_forwarded_for(api_client, settings):
    from django.test import RequestFactory

    from apps.accounts.auth import get_client_ip

    rf = RequestFactory()

    # Direct (untrusted) peer: X-Forwarded-For is ignored entirely.
    req = rf.get("/", REMOTE_ADDR="198.51.100.7", HTTP_X_FORWARDED_FOR="1.2.3.4")
    assert get_client_ip(req) == "198.51.100.7"

    # Trusted proxy: the right-most *untrusted* hop is the client; attacker-supplied left hops are ignored.
    req = rf.get("/", REMOTE_ADDR="10.1.2.3", HTTP_X_FORWARDED_FOR="6.6.6.6, 203.0.113.9, 10.0.0.5")
    assert get_client_ip(req) == "203.0.113.9"
    req = rf.get("/", REMOTE_ADDR="10.1.2.3", HTTP_X_FORWARDED_FOR="garbage, 10.0.0.9")
    assert get_client_ip(req) == "garbage"
    req = rf.get("/", REMOTE_ADDR="10.1.2.3")
    assert get_client_ip(req) == "10.1.2.3"
    assert get_client_ip(rf.get("/", REMOTE_ADDR="")) == "unknown"

    # End to end: an untrusted peer rotating XFF values cannot dodge the per-IP bucket.
    settings.AUTH_RATE_LIMIT_MAX_ATTEMPTS = 3
    statuses = []
    for i in range(5):
        statuses.append(
            api_client.post(
                "/api/v1/auth/login",
                data=_json_body({"email": f"rotating{i}@example.com", "password": "WrongPassword123!"}),
                content_type="application/json",
                REMOTE_ADDR="198.51.100.77",
                HTTP_X_FORWARDED_FOR=f"203.0.113.{i}",
            ).status_code
        )
    assert statuses[:3] == [401, 401, 401]
    assert statuses[3:] == [429, 429]

    # A single account being hammered from many IPs is throttled by the account bucket.
    statuses = []
    for i in range(5):
        statuses.append(
            api_client.post(
                "/api/v1/auth/login",
                data=_json_body({"email": "victim@example.com", "password": "WrongPassword123!"}),
                content_type="application/json",
                REMOTE_ADDR=f"198.51.100.{100 + i}",
            ).status_code
        )
    assert statuses[:3] == [401, 401, 401]
    assert 429 in statuses[3:]


@pytest.mark.django_db
def test_a05_check_deploy_fail_level_warning(settings, monkeypatch):
    from django.core import checks
    from django.core.management.base import SystemCheckError

    settings.DEBUG = False
    settings.SECRET_KEY = secrets.token_urlsafe(50)
    settings.ALLOWED_HOSTS = ["stackerstash.com"]
    settings.SECURE_HSTS_SECONDS = 31536000
    settings.SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    settings.SECURE_HSTS_PRELOAD = True
    settings.SECURE_SSL_REDIRECT = True
    settings.SESSION_COOKIE_SECURE = True
    settings.CSRF_COOKIE_SECURE = True
    settings.SECURE_CONTENT_TYPE_NOSNIFF = True
    settings.X_FRAME_OPTIONS = "DENY"
    call_command("check", deploy=True, fail_level="WARNING")

    # Regressions must flip the gate: weak SECRET_KEY / missing HTTPS cookies fail at WARNING level.
    settings.SECRET_KEY = "short"
    with pytest.raises(SystemCheckError):
        call_command("check", deploy=True, fail_level="WARNING")
    settings.SECRET_KEY = secrets.token_urlsafe(50)
    settings.SESSION_COOKIE_SECURE = False
    with pytest.raises(SystemCheckError):
        call_command("check", deploy=True, fail_level="WARNING")
    assert checks.WARNING == 30


@pytest.mark.django_db
def test_a03_xss_payloads_are_stored_inertly_and_served_as_json(api_client, user_a):
    _, alice_ws, alice_token = user_a
    xss = "<script>alert(1)</script>"
    created = api_client.post(
        "/api/v1/catalog/items",
        data=_json_body({"title": xss, "notes": '"><img src=x onerror=alert(1)>'}),
        content_type="application/json",
        **_headers(alice_token, alice_ws.id),
    )
    assert created.status_code == 201
    item_id = created.json()["id"]
    resp = api_client.get(f"/api/v1/catalog/items/{item_id}", **_headers(alice_token, alice_ws.id))
    assert resp.status_code == 200
    # Data round-trips verbatim as a JSON string (clients render as text) and is never served as HTML.
    assert resp["Content-Type"].startswith("application/json")
    assert resp["X-Content-Type-Options"] == "nosniff"
    assert resp["Content-Security-Policy"] == "default-src 'none'; frame-ancestors 'none'"
    assert resp["Cache-Control"] == "no-store"
    assert resp.json()["title"] == xss
    assert "text/html" not in resp["Content-Type"]

    csv_resp = api_client.get("/api/v1/catalog/items/export/csv", **_headers(alice_token, alice_ws.id))
    assert csv_resp["Content-Type"].startswith("text/csv")
    assert csv_resp["X-Content-Type-Options"] == "nosniff"


@pytest.mark.django_db
def test_a04_exif_gps_metadata_stripped_from_uploaded_photos(api_client, user_a, settings):
    from PIL import Image

    _, alice_ws, alice_token = user_a
    item = CollectionItem.objects.create(workspace=alice_ws, title="Geo Coin", category="COIN")

    exif = Image.Exif()
    exif[0x010F] = "SecretCam"  # Make
    exif[0x0131] = "AI Generator 1.0"  # Software (does not block upload)
    gps = {1: "N", 2: (40.0, 26.0, 46.0), 3: "W", 4: (79.0, 58.0, 56.0)}
    exif[0x8825] = gps
    img = Image.new("RGB", (640, 640), (120, 90, 60))
    for x in range(0, 640, 8):
        for y in range(0, 640, 8):
            img.putpixel((x, y), ((x * 3) % 255, (y * 5) % 255, ((x + y) * 7) % 255))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif)
    raw = buf.getvalue()
    assert b"Exif" in raw and Image.open(io.BytesIO(raw)).getexif().get_ifd(0x8825)

    resp = api_client.post(
        f"/api/v1/catalog/items/{item.id}/photos",
        data={"label": "OBVERSE", "file": SimpleUploadedFile("geo.jpg", raw, content_type="image/jpeg")},
        **_headers(alice_token, alice_ws.id),
    )
    assert resp.status_code == 201, resp.content

    photo = ItemPhoto.objects.get(item=item)
    for field in (photo.image, photo.thumbnail):
        if not field:
            continue
        with field.storage.open(field.name, "rb") as fh:
            stored = fh.read()
        assert b"SecretCam" not in stored and b"Exif" not in stored and b"GPS" not in stored
        opened = Image.open(io.BytesIO(stored))
        assert not opened.getexif().get_ifd(0x8825)
        assert not opened.getexif()
        assert "exif" not in opened.info and "icc_profile" not in opened.info


@pytest.mark.django_db
def test_a08_stripe_webhook_real_hmac_verification(api_client, user_a, settings):
    import hashlib
    import hmac as _hmac

    alice, _, _ = user_a
    settings.STRIPE_WEBHOOK_SECRET = "whsec_real_hmac_secret"
    AccountSubscription.objects.update_or_create(user=alice, defaults={"tier": PlanTier.FREE})

    body = json.dumps(
        {
            "id": "evt_owasp_1",
            "object": "event",
            "type": "checkout.session.completed",
            "created": int(time.time()),
            "data": {
                "object": {
                    "id": "cs_test_1",
                    "object": "checkout.session",
                    "payment_status": "paid",
                    "customer": "cus_1",
                    "subscription": "sub_1",
                    "metadata": {"user_id": str(alice.id), "tier": "PLUS"},
                }
            },
        }
    ).encode()

    def sign(payload: bytes, secret: str, ts: int | None = None) -> str:
        ts = int(time.time()) if ts is None else ts
        digest = _hmac.new(secret.encode(), f"{ts}.".encode() + payload, hashlib.sha256).hexdigest()
        return f"t={ts},v1={digest}"

    def post(payload: bytes, sig: str | None):
        extra = {"HTTP_STRIPE_SIGNATURE": sig} if sig is not None else {}
        return api_client.post("/api/v1/billing/webhook", data=payload, content_type="application/json", **extra)

    # Missing / forged / wrong-secret / tampered-body / replayed-stale signatures are all rejected.
    assert post(body, None).status_code == 400
    assert post(body, "t=1,v1=deadbeef").status_code == 400
    assert post(body, sign(body, "whsec_wrong")).status_code == 400
    assert post(body + b" ", sign(body, settings.STRIPE_WEBHOOK_SECRET)).status_code == 400
    assert post(body, sign(body, settings.STRIPE_WEBHOOK_SECRET, ts=int(time.time()) - 3600)).status_code == 400
    assert AccountSubscription.objects.get(user=alice).tier == PlanTier.FREE

    # Valid signature is accepted exactly once (idempotent replay).
    good_sig = sign(body, settings.STRIPE_WEBHOOK_SECRET)
    assert post(body, good_sig).status_code == 200
    assert AccountSubscription.objects.get(user=alice).tier == PlanTier.PLUS
    replay = post(body, good_sig)
    assert replay.status_code == 200 and replay.json().get("duplicate") is True

    # An unconfigured secret fails closed.
    settings.STRIPE_WEBHOOK_SECRET = ""
    assert post(body, good_sig).status_code == 503


def test_a05_cors_csrf_and_openapi_gating(api_client, settings):
    from django.test import Client

    # CORS: only configured origins are echoed; credentials allowed only for them.
    allowed = settings.CORS_ALLOWED_ORIGINS[0]
    ok = api_client.get("/healthz", HTTP_ORIGIN=allowed)
    assert ok.get("Access-Control-Allow-Origin") == allowed
    assert ok.get("Access-Control-Allow-Credentials") == "true"
    evil = api_client.get("/healthz", HTTP_ORIGIN="https://evil.example")
    assert evil.get("Access-Control-Allow-Origin") is None
    preflight = api_client.options(
        "/api/v1/catalog/items",
        HTTP_ORIGIN="https://evil.example",
        HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
        HTTP_ACCESS_CONTROL_REQUEST_HEADERS="authorization,x-workspace-id",
    )
    assert preflight.get("Access-Control-Allow-Origin") is None
    assert "x-workspace-id" in settings.CORS_ALLOW_HEADERS
    assert not any("*" in o for o in [*settings.CORS_ALLOWED_ORIGINS, *settings.CSRF_TRUSTED_ORIGINS])

    # CSRF: session-cookie surfaces (Django admin) enforce CSRF tokens; cookies are hardened.
    strict = Client(enforce_csrf_checks=True)
    assert strict.post("/super-admin/login/", {"username": "x", "password": "y"}).status_code == 403
    assert settings.CSRF_COOKIE_HTTPONLY is True
    assert settings.SESSION_COOKIE_HTTPONLY is True
    assert settings.SESSION_COOKIE_SAMESITE == "Strict"
    assert settings.X_FRAME_OPTIONS == "DENY"



def test_a05_openapi_docs_are_gated_in_production(api_client, settings):
    from django.http import HttpResponse
    from django.test import RequestFactory

    from config.api import api_security_headers_middleware

    rf = RequestFactory()
    mw = api_security_headers_middleware(lambda request: HttpResponse("schema"))

    # OpenAPI/Swagger are reachable in DEBUG only and 404 in production (before reaching the router).
    settings.DEBUG = False
    for path in ("/api/v1/openapi.json", "/api/v1/docs", "/api/v1/docs/"):
        assert mw(rf.get(path)).status_code == 404
        assert api_client.get(path).status_code == 404
    prod_api = mw(rf.get("/api/v1/catalog/items"))
    assert prod_api["Cache-Control"] == "no-store"
    assert prod_api["Content-Security-Policy"] == "default-src 'none'; frame-ancestors 'none'"

    settings.DEBUG = True
    assert mw(rf.get("/api/v1/openapi.json")).status_code == 200
    swagger = mw(rf.get("/api/v1/docs"))
    assert swagger.status_code == 200 and "Content-Security-Policy" not in swagger


@pytest.mark.django_db
def test_a04_mass_assignment_is_ignored(api_client, user_a, user_b):
    alice, alice_ws, alice_token = user_a
    _, bob_ws, _ = user_b
    hdr = _headers(alice_token, alice_ws.id)

    created = api_client.post(
        "/api/v1/catalog/items",
        data=_json_body(
            {
                "title": "Mass Assign",
                "workspace_id": str(bob_ws.id),
                "workspace": str(bob_ws.id),
                "id": "00000000-0000-0000-0000-000000000001",
                "created_at": "1999-01-01T00:00:00Z",
                "is_staff": True,
            }
        ),
        content_type="application/json",
        **hdr,
    )
    assert created.status_code == 201
    item = CollectionItem.objects.get(title="Mass Assign")
    assert item.workspace_id == alice_ws.id
    assert str(item.id) != "00000000-0000-0000-0000-000000000001"
    assert item.created_at.year >= 2024

    patched = api_client.patch(
        f"/api/v1/catalog/items/{item.id}",
        data=_json_body({"workspace_id": str(bob_ws.id), "title": "Renamed", "id": "00000000-0000-0000-0000-000000000002"}),
        content_type="application/json",
        **hdr,
    )
    assert patched.status_code == 200
    item.refresh_from_db()
    assert item.workspace_id == alice_ws.id and item.title == "Renamed"

    # Registration cannot self-grant staff/superuser/active flags or custom workspace ownership.
    reg = api_client.post(
        "/api/v1/auth/register",
        data=_json_body(
            {
                "email": "mallory@example.com",
                "password": "StrongPassword123!",
                "terms_accepted": True,
                "privacy_accepted": True,
                "is_staff": True,
                "is_superuser": True,
                "token_version": 99,
            }
        ),
        content_type="application/json",
    )
    assert reg.status_code in {200, 201}
    from apps.accounts.models import User

    mallory = User.objects.get(email="mallory@example.com")
    assert not mallory.is_staff and not mallory.is_superuser
    assert api_client.get("/api/v1/admin/overview", **_headers(reg.json()["access_token"])).status_code == 403


@pytest.mark.django_db
def test_a10_dns_rebinding_toctou_and_ipv6_ssrf(monkeypatch):
    import httpcore

    from config.safe_http import (
        PinnedSSRFSafeBackend,
        SSRFBlockedError,
        is_global_ip,
        validate_and_resolve_host,
    )

    # IPv6 loopback / link-local / ULA / mapped-metadata / 6to4 hostnames never validate.
    for ip in ("::1", "fe80::1", "fd00:ec2::254", "::ffff:127.0.0.1", "::ffff:169.254.169.254", "fc00::1"):
        assert is_global_ip(ip) is False

    def v6_only(host, port, *a, **kw):
        return [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("::1", port, 0, 0))]

    monkeypatch.setattr("config.safe_http.socket.getaddrinfo", v6_only)
    with pytest.raises(SSRFBlockedError):
        validate_and_resolve_host("ipv6-loop.example.com", 443)

    # TOCTOU: the hostname resolves to a public IP at validation time and a private IP at connect time.
    answers = iter(
        [
            [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.215.14", 443))],
            [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", 443))],
        ]
    )
    monkeypatch.setattr("config.safe_http.socket.getaddrinfo", lambda *a, **kw: next(answers))
    assert validate_and_resolve_host("rebind.example.com", 443) == "93.184.215.14"
    connected: list[str] = []
    monkeypatch.setattr(
        httpcore.SyncBackend, "connect_tcp", lambda self, host, port, **kw: connected.append(host) or "stream"
    )
    with pytest.raises(httpcore.ConnectError):
        PinnedSSRFSafeBackend(allowed_ports={443}).connect_tcp("rebind.example.com", 443)
    assert connected == []  # The socket to the metadata IP was never opened.

    # A mixed public+private answer set is rejected wholesale (no "pick the public one" bypass).
    monkeypatch.setattr(
        "config.safe_http.socket.getaddrinfo",
        lambda host, port, *a, **kw: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.215.14", port)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", port)),
        ],
    )
    with pytest.raises(SSRFBlockedError):
        validate_and_resolve_host("mixed.example.com", 443)
