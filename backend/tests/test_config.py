from __future__ import annotations

import importlib
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.http import Http404
from django.test import override_settings
from django.utils import timezone

from apps.accounts.auth import WorkspaceAuth, get_request_workspace_role, issue_access_token
from apps.accounts.crypto import decrypt_secret, mask_secret
from apps.accounts.models import (
    AccountSubscription,
    PlanTier,
    ProviderCredential,
    User,
    WorkspaceInvitation,
    WorkspaceMembership,
    _resolve_effective_tier,
    assert_can_add_active_items,
    assert_can_create_vault,
    create_default_workspace_for_user,
    ensure_dedicated_instance,
    get_remaining_active_item_slots,
)
from config import health
from config.media_signing import (
    MediaSignatureError,
    build_signed_media_url,
    verify_signed_media_path,
)


@pytest.mark.django_db
def test_health_error_and_unconfigured_redis(client):
    health._readyz_cached_at = 0.0
    health._readyz_cached_ok = False
    with patch("config.health.connection.cursor", side_effect=RuntimeError("db down")):
        ok, err = health.check_db_health()
        assert ok is False
        assert "db down" in (err or "")
        resp = client.get("/readyz")
        assert resp.status_code == 503
        assert resp.json() == {"status": "error", "detail": "service unavailable"}
        assert resp["Cache-Control"] == "no-store"

    with override_settings(REDIS_URL=""):
        ok, err = health.check_redis_health()
        assert ok is False
        assert "REDIS_URL" in (err or "")

    health._redis_pools.clear()
    with override_settings(REDIS_URL="redis://localhost:6379/0"):
        with patch("redis.ConnectionPool.from_url", return_value=object()):
            with patch("redis.Redis", return_value=SimpleNamespace(ping=lambda: True)):
                assert health.check_redis_health() == (True, None)
            with patch("redis.Redis", return_value=SimpleNamespace(ping=lambda: (_ for _ in ()).throw(RuntimeError("redis down")))):
                ok, err = health.check_redis_health()
                assert ok is False and "redis down" in (err or "")

    with override_settings(READY_CHECK_REDIS=True):
        with patch("config.health.check_db_health", return_value=(True, None)):
            with patch("config.health.check_redis_health", return_value=(False, "redis secret leak")):
                resp = client.get("/readyz")
                assert resp.status_code == 503
                assert resp.json() == {"status": "error", "detail": "service unavailable"}

    assert client.get("/healthz")["Cache-Control"] == "no-store"
    with override_settings(READYZ_CACHE_TTL=2.0):
        assert client.get("/readyz").status_code == 200
        assert client.get("/readyz").status_code == 200  # memoized hit

    api_resp = client.get("/api/v1/billing/plans")
    assert api_resp.status_code == 200
    assert api_resp["Cache-Control"] == "no-store"
    assert api_resp["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert api_resp["X-Content-Type-Options"] == "nosniff"
    assert api_resp["X-Frame-Options"] == "DENY"
    assert "frame-ancestors 'none'" in api_resp["Content-Security-Policy"]

    with override_settings(DEBUG=False):
        assert client.get("/api/v1/docs").status_code == 404
        assert client.get("/api/v1/openapi.json").status_code == 404


def test_media_signing_edge_cases(tmp_path):
    assert build_signed_media_url("") == ""

    with override_settings(MEDIA_ROOT=tmp_path):
        with pytest.raises(Http404):
            # rel_path begins with '/' even though outer path does not start with '/'
            verify_signed_media_path("s/9999999999/0123456789abcdef0123456789abcdef//etc/passwd")

        outside = tmp_path.parent / "outside-secret.txt"
        outside.write_text("secret")
        link_path = tmp_path / "escape.png"
        link_path.symlink_to(outside)
        signed = build_signed_media_url("escape.png")
        raw_signed = signed.split("/media/", 1)[1]
        with pytest.raises(Http404):
            verify_signed_media_path(raw_signed)

        with pytest.raises(MediaSignatureError):
            verify_signed_media_path("not-signed.png")


def test_settings_production_branches_and_database_url(monkeypatch):
    import config.settings as settings_mod

    long_secret = "p" * 60
    try:
        monkeypatch.setenv("DJANGO_DEBUG", "false")
        monkeypatch.delenv("DJANGO_SECRET_KEY", raising=False)
        with pytest.raises(RuntimeError, match="DJANGO_SECRET_KEY"):
            importlib.reload(settings_mod)

        monkeypatch.setenv("DJANGO_SECRET_KEY", "short-secret")
        with pytest.raises(RuntimeError, match="50 characters"):
            importlib.reload(settings_mod)

        monkeypatch.setenv("DJANGO_SECRET_KEY", long_secret)
        monkeypatch.delenv("FIELD_ENCRYPTION_KEY", raising=False)
        monkeypatch.delenv("FIELD_ENCRYPTION_KEYS", raising=False)
        with pytest.raises(RuntimeError, match="FIELD_ENCRYPTION_KEY"):
            importlib.reload(settings_mod)

        monkeypatch.setenv("FIELD_ENCRYPTION_KEY", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=")
        monkeypatch.setenv("DJANGO_ALLOWED_HOSTS", "*")
        with pytest.raises(RuntimeError, match="DJANGO_ALLOWED_HOSTS"):
            importlib.reload(settings_mod)

        monkeypatch.setenv("DJANGO_ALLOWED_HOSTS", "stackerstash.com")
        monkeypatch.delenv("DATABASE_URL", raising=False)
        with pytest.raises(RuntimeError, match="DATABASE_URL"):
            importlib.reload(settings_mod)

        monkeypatch.setenv("DATABASE_URL", "postgres://stackuser:stackpass@dbhost:5433/stackdb?sslmode=require")
        monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "http://insecure.example.com")
        with pytest.raises(RuntimeError, match="https://"):
            importlib.reload(settings_mod)

        monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "https://stackerstash.com")
        monkeypatch.setenv("CSRF_TRUSTED_ORIGINS", "https://stackerstash.com")
        monkeypatch.setenv("APP_BASE_URL", "http://insecure.example.com")
        with pytest.raises(RuntimeError, match="APP_BASE_URL"):
            importlib.reload(settings_mod)

        monkeypatch.setenv("APP_BASE_URL", "https://stackerstash.com")
        monkeypatch.delenv("MEDIA_STORAGE_BACKEND", raising=False)
        monkeypatch.delenv("USE_X_ACCEL_REDIRECT", raising=False)
        monkeypatch.delenv("MEDIA_ACCEL_VOLUME", raising=False)
        with pytest.raises(RuntimeError, match="django.views.static.serve"):
            importlib.reload(settings_mod)

        monkeypatch.setenv("USE_X_ACCEL_REDIRECT", "true")
        with pytest.raises(RuntimeError, match="MEDIA_ACCEL_VOLUME"):
            importlib.reload(settings_mod)

        monkeypatch.setenv("MEDIA_ACCEL_VOLUME", "true")
        importlib.reload(settings_mod)
        assert settings_mod.USE_X_ACCEL_REDIRECT is True
        assert settings_mod.MEDIA_ACCEL_VOLUME is True

        monkeypatch.setenv("USE_X_ACCEL_REDIRECT", "false")
        monkeypatch.setenv("MEDIA_ACCEL_VOLUME", "false")
        monkeypatch.setenv("MEDIA_STORAGE_BACKEND", "s3")
        monkeypatch.setenv("AWS_STORAGE_BUCKET_NAME", "prod-media")
        importlib.reload(settings_mod)
        assert settings_mod.MEDIA_STORAGE_BACKEND == "s3"
        assert settings_mod.STORAGES["default"]["BACKEND"].endswith("S3Storage")

        assert settings_mod.DATABASES["default"]["ENGINE"] == "django.db.backends.postgresql"
        assert settings_mod.DATABASES["default"]["HOST"] == "dbhost"
        assert settings_mod.DATABASES["default"]["OPTIONS"] == {"sslmode": "require"}
        assert settings_mod.DATABASES["default"]["CONN_HEALTH_CHECKS"] is True
        assert settings_mod.SESSION_COOKIE_SECURE is True

        monkeypatch.setenv("DATABASE_URL", "postgres://stackuser:stackpass@dbhost:5433/stackdb")
        assert settings_mod._build_databases()["default"]["OPTIONS"] == {"sslmode": "require"}

        monkeypatch.setenv("DATABASE_URL", "mysql://bad/db")
        with pytest.raises(ValueError, match="Unsupported DATABASE_URL scheme"):
            settings_mod._build_databases()
    finally:
        monkeypatch.setenv("DJANGO_DEBUG", "true")
        monkeypatch.delenv("DJANGO_SECRET_KEY", raising=False)
        monkeypatch.delenv("FIELD_ENCRYPTION_KEY", raising=False)
        monkeypatch.delenv("FIELD_ENCRYPTION_KEYS", raising=False)
        monkeypatch.delenv("DJANGO_ALLOWED_HOSTS", raising=False)
        monkeypatch.delenv("CORS_ALLOWED_ORIGINS", raising=False)
        monkeypatch.delenv("CSRF_TRUSTED_ORIGINS", raising=False)
        monkeypatch.delenv("APP_BASE_URL", raising=False)
        monkeypatch.delenv("DATABASE_URL", raising=False)
        monkeypatch.delenv("MEDIA_STORAGE_BACKEND", raising=False)
        monkeypatch.delenv("USE_X_ACCEL_REDIRECT", raising=False)
        monkeypatch.delenv("MEDIA_ACCEL_VOLUME", raising=False)
        monkeypatch.delenv("AWS_STORAGE_BUCKET_NAME", raising=False)
        importlib.reload(settings_mod)


@pytest.mark.django_db
def test_crypto_auth_and_account_model_helpers():
    assert decrypt_secret("") == ""
    assert mask_secret("abcd") == "••••"
    assert mask_secret("sk-12345678") == "••••5678"

    with pytest.raises(ValueError, match="email address is required"):
        User.objects.create_user(email="")
    with pytest.raises(ValueError, match="is_staff=True"):
        User.objects.create_superuser(email="badstaff@example.com", password="pw", is_staff=False)
    with pytest.raises(ValueError, match="is_superuser=True"):
        User.objects.create_superuser(email="badsu@example.com", password="pw", is_superuser=False)

    owner = User.objects.create_user(email="owner-m@example.com", password="Password123!")
    editor = User.objects.create_user(email="editor-m@example.com", password="Password123!")
    stranger = User.objects.create_user(email="stranger-m@example.com", password="Password123!")
    ws = create_default_workspace_for_user(owner, name="Primary")
    membership = WorkspaceMembership.objects.create(
        workspace=ws, user=editor, role=WorkspaceMembership.Role.EDITOR
    )
    invite = WorkspaceInvitation.objects.create(
        workspace=ws,
        invited_by=owner,
        email="invitee@example.com",
        role=WorkspaceInvitation.Role.VIEWER,
        expires_at=timezone.now() + timedelta(days=3),
    )
    cred = ProviderCredential.objects.create(workspace=ws, provider=ProviderCredential.Provider.GEMINI)
    sub = AccountSubscription.objects.create(
        user=owner,
        tier=PlanTier.PLUS,
        source=AccountSubscription.Source.STRIPE,
        status=AccountSubscription.Status.CANCELED,
    )
    inst = ensure_dedicated_instance(owner, "")
    updated_inst = ensure_dedicated_instance(owner, "custom-node")

    assert str(owner) == "owner-m@example.com"
    assert "Primary (" in str(ws)
    assert "EDITOR" in str(membership)
    assert "invitee@example.com" in str(invite)
    assert "GEMINI" in str(cred)
    assert "PLUS" in str(sub)
    assert "pending" in str(inst)
    assert updated_inst.requested_subdomain == "custom-node"
    assert _resolve_effective_tier(sub) == PlanTier.FREE

    # Role lookup paths when request lacks cached workspace_role
    assert get_request_workspace_role(SimpleNamespace(workspace=ws, user=owner)) == "OWNER"
    assert get_request_workspace_role(SimpleNamespace(workspace=ws, user=editor)) == "EDITOR"
    assert get_request_workspace_role(SimpleNamespace(workspace=ws, user=stranger)) == "VIEWER"

    # WorkspaceAuth with a user belonging to no workspace returns None
    stranger_token = issue_access_token(stranger)
    assert WorkspaceAuth().authenticate(SimpleNamespace(headers={}), stranger_token) is None

    # No-op quota checks & unlimited slot checks
    assert_can_create_vault(owner, adding=0)
    assert_can_add_active_items(owner, adding=0)
    sub.tier = PlanTier.UNLIMITED
    sub.source = AccountSubscription.Source.ADMIN_OVERRIDE
    sub.save()
    assert get_remaining_active_item_slots(owner) is None


@pytest.mark.django_db
def test_multifernet_rotation_log_redaction_and_media_signing_bounds():
    import logging
    import uuid

    from cryptography.fernet import Fernet
    from django.core.management import call_command

    from apps.accounts.crypto import encrypt_secret, rotate_ciphertext
    from config.logging_filters import SecretRedactionFilter

    k1 = Fernet.generate_key()
    k2 = Fernet.generate_key()
    with override_settings(FIELD_ENCRYPTION_KEYS=[], FIELD_ENCRYPTION_KEY=k1):
        old_ct = encrypt_secret("AIzaSySuperSecret1234567890")
        assert rotate_ciphertext("") == ""

    owner = User.objects.create_user(email="rot-owner@example.com", password="Password123!")
    ws = create_default_workspace_for_user(owner, name="RotVault")
    cred = ProviderCredential.objects.create(
        workspace=ws,
        provider=ProviderCredential.Provider.GEMINI,
        encrypted_value=old_ct,
    )
    with override_settings(FIELD_ENCRYPTION_KEYS=[k2, k1]):
        call_command("rotate_provider_credentials")
        cred.refresh_from_db()
        assert cred.encrypted_value != old_ct
        with override_settings(FIELD_ENCRYPTION_KEYS=[k2]):
            assert decrypt_secret(cred.encrypted_value) == "AIzaSySuperSecret1234567890"

    filt = SecretRedactionFilter()
    rec1 = logging.LogRecord("t", logging.INFO, "", 1, "url=https://x?key=AIzaSecret1234567890", ("Bearer tok123",), None)
    assert filt.filter(rec1) is True
    assert "AIzaSecret1234567890" not in rec1.msg
    assert "tok123" not in rec1.args[0]
    rec2 = logging.LogRecord("t", logging.INFO, "", 1, "msg", ({"k": "https://p?t=secret999"},), None)
    assert filt.filter(rec2) is True
    assert "secret999" not in rec2.args["k"]

    # Media signing exp bound (>12 digits rejected), traversal 404, expiry, missing workspace 404, invalid sig, and rotated key
    with pytest.raises(Http404):
        verify_signed_media_path("../evil.png")
    with pytest.raises(MediaSignatureError):
        verify_signed_media_path("s/9999999999999/0123456789abcdef0123456789abcdef/a.jpg")
    missing_ws = uuid.uuid4()
    with pytest.raises(Http404):
        build_signed_media_url(f"workspaces/{missing_ws}/items/a.jpg")

    with override_settings(MEDIA_SIGNING_KEYS=["new-media-key", "old-media-key"]):
        url_new = build_signed_media_url("static-test.png")
        assert "/media/s/" in url_new
        raw_new = url_new.split("/media/", 1)[1]
        with pytest.raises(MediaSignatureError, match="expired"):
            verify_signed_media_path(raw_new, now=10**11)
        with override_settings(MEDIA_SIGNING_KEYS=["old-media-key", "new-media-key"]):
            assert verify_signed_media_path(raw_new) == "static-test.png"
        with override_settings(MEDIA_SIGNING_KEYS=["wrong-key"]):
            with pytest.raises(MediaSignatureError, match="Invalid media signature"):
                verify_signed_media_path(raw_new)


@pytest.mark.django_db
def test_observability_correlation_json_logs_and_metrics(client):
    import json as _json
    import logging

    from config.correlation import CorrelationContextFilter, JsonFormatter, get_request_id

    # 1. X-Request-ID propagation (valid preserved, invalid replaced)
    resp_ok = client.get("/healthz", HTTP_X_REQUEST_ID="req-abc-123")
    assert resp_ok.status_code == 200
    assert resp_ok["X-Request-ID"] == "req-abc-123"

    resp_bad = client.get("/healthz", HTTP_X_REQUEST_ID="bad\nheader")
    assert resp_bad.status_code == 200
    assert resp_bad["X-Request-ID"] != "bad\nheader"
    assert len(resp_bad["X-Request-ID"]) == 32
    assert get_request_id() == ""

    # 2. CorrelationContextFilter + JsonFormatter
    filt = CorrelationContextFilter()
    fmt = JsonFormatter()
    rec = logging.LogRecord("test.obs", logging.INFO, __file__, 1, "hello", (), None)
    assert filt.filter(rec) is True
    parsed = _json.loads(fmt.format(rec))
    assert parsed["level"] == "INFO"
    assert parsed["message"] == "hello"
    assert parsed["request_id"] == "-"

    # 3. /metrics Prometheus exposition
    m_resp = client.get("/metrics")
    assert m_resp.status_code == 200
    body = m_resp.content.decode("utf-8")
    assert "stackerstash_up 1" in body
    assert "stackerstash_items_total" in body

    # 4. JsonFormatter exception branch + DEBUG /api/v1/docs header branch + empty DNS + serve_media backends
    try:
        raise ZeroDivisionError("boom")
    except ZeroDivisionError:
        import sys

        exc_rec = logging.LogRecord("test.obs", logging.ERROR, __file__, 1, "boom", (), sys.exc_info())
        exc_parsed = _json.loads(fmt.format(exc_rec))
        assert "ZeroDivisionError" in exc_parsed["exception"]

    with override_settings(DEBUG=True):
        docs_resp = client.get("/api/v1/docs")
        assert docs_resp.status_code in (200, 404)

    from config.safe_http import SSRFBlockedError, validate_and_resolve_host

    with patch("config.safe_http.socket.getaddrinfo", return_value=[]):
        with pytest.raises(SSRFBlockedError, match="No IP addresses resolved"):
            validate_and_resolve_host("empty.example.com", 443)

    signed_media = build_signed_media_url("test-photo.jpg")
    with override_settings(MEDIA_STORAGE_BACKEND="s3"):
        with patch("config.urls.default_storage.url", return_value="https://cdn.example.com/test-photo.jpg"):
            s3_resp = client.get(signed_media)
            assert s3_resp.status_code == 302
    with override_settings(MEDIA_STORAGE_BACKEND="local", USE_X_ACCEL_REDIRECT=True):
        accel_resp = client.get(signed_media)
        assert accel_resp.status_code == 200
        assert accel_resp["X-Accel-Redirect"] == "/_internal_media/test-photo.jpg"


@pytest.mark.django_db
def test_serve_media_returns_image_webp_content_type(client, tmp_path):
    webp_file = tmp_path / "sample.webp"
    webp_file.write_bytes(b"RIFF\x00\x00\x00\x00WEBP")
    signed_webp = build_signed_media_url("sample.webp")
    with override_settings(MEDIA_ROOT=str(tmp_path), MEDIA_STORAGE_BACKEND="local", USE_X_ACCEL_REDIRECT=False):
        resp = client.get(signed_webp)
        assert resp.status_code == 200
        assert resp["Content-Type"] == "image/webp"
        assert resp["X-Content-Type-Options"] == "nosniff"
