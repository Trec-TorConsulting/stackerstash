from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from apps.accounts.models import (
    ExternalIdentity,
    User,
    UserMFADevice,
    UserSession,
    WebAuthnCredential,
    Workspace,
)


@pytest.mark.django_db
def test_google_and_apple_oauth_create_link_and_reject(client, settings):
    settings.AUTH_RATE_LIMIT_MAX_ATTEMPTS = 100
    settings.GOOGLE_OAUTH_CLIENT_IDS = ["google-web-client-id"]
    settings.APPLE_OAUTH_CLIENT_IDS = ["com.stackerstash.web"]

    # Providers config exposes client ids
    cfg = client.get("/api/v1/auth/providers").json()
    assert cfg["google_client_id"] == "google-web-client-id"
    assert cfg["apple_client_id"] == "com.stackerstash.web"
    assert cfg["passkeys_enabled"] is True

    # 1. Create new user via verified Google token -> unusable password, verified email, default vault
    google_claims = {
        "iss": "https://accounts.google.com",
        "sub": "google-sub-1001",
        "email": "newcollector@example.com",
        "email_verified": True,
        "name": "New Collector",
    }
    raw_google_token = "fake-google-id-token-secret-xyz"
    with patch("google.oauth2.id_token.verify_oauth2_token", return_value=google_claims):
        r1 = client.post(
            "/api/v1/auth/oauth/google",
            data=json.dumps(
                {
                    "id_token": raw_google_token,
                    "terms_accepted": True,
                    "privacy_accepted": True,
                }
            ),
            content_type="application/json",
        )
    assert r1.status_code == 200
    body1 = r1.json()
    assert body1["access_token"]
    user = User.objects.get(email="newcollector@example.com")
    assert user.email_verified is True
    assert not user.has_usable_password()
    assert Workspace.objects.filter(owner=user).exists()

    ext = ExternalIdentity.objects.get(user=user, provider="google")
    assert ext.subject == "google-sub-1001"
    assert raw_google_token not in str(ext)
    # Verify raw token is not stored anywhere on ExternalIdentity
    for field in ExternalIdentity._meta.fields:
        assert raw_google_token not in str(getattr(ext, field.name))

    # 2. Existing email links via Apple instead of duplicating user
    apple_claims = {
        "sub": "apple-sub-2002",
        "email": "newcollector@example.com",
        "email_verified": "true",
    }
    with patch("apps.accounts.social_webauthn._verify_apple_id_token", return_value=apple_claims):
        r2 = client.post(
            "/api/v1/auth/oauth/apple",
            data=json.dumps({"id_token": "fake-apple-token"}),
            content_type="application/json",
        )
    assert r2.status_code == 200
    assert User.objects.filter(email="newcollector@example.com").count() == 1
    assert ExternalIdentity.objects.filter(user=user, provider="apple", subject="apple-sub-2002").exists()

    # 3. Unverified provider email is rejected with 400
    unverified_claims = {
        "iss": "https://accounts.google.com",
        "sub": "google-sub-9999",
        "email": "unverified@example.com",
        "email_verified": False,
    }
    with patch("google.oauth2.id_token.verify_oauth2_token", return_value=unverified_claims):
        r3 = client.post(
            "/api/v1/auth/oauth/google",
            data=json.dumps({"id_token": "fake-unverified"}),
            content_type="application/json",
        )
    assert r3.status_code == 400
    assert not User.objects.filter(email="unverified@example.com").exists()


@pytest.mark.django_db
def test_webauthn_passkey_ceremony_sign_count_mfa_and_delete(client, settings):
    settings.AUTH_RATE_LIMIT_MAX_ATTEMPTS = 100
    settings.MFA_ENABLED = True

    reg = client.post(
        "/api/v1/auth/register",
        data=json.dumps(
            {
                "email": "passkey@example.com",
                "password": "StrongPassword123!",
                "display_name": "Passkey User",
                "terms_accepted": True,
                "privacy_accepted": True,
            }
        ),
        content_type="application/json",
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    # Register two passkeys via mocked verification
    for idx, (cid, label) in enumerate([(b"cred-bytes-1", "MacBook Touch ID"), (b"cred-bytes-2", "iPhone")]):
        opts_resp = client.post(
            "/api/v1/auth/passkeys/register/options",
            data=json.dumps({"label": label}),
            content_type="application/json",
            **headers,
        )
        assert opts_resp.status_code == 200
        ch_id = opts_resp.json()["challenge_id"]

        fake_reg = SimpleNamespace(
            credential_id=cid,
            credential_public_key=b"pub-key-bytes-" + str(idx).encode(),
            sign_count=1,
        )
        with patch("apps.accounts.social_webauthn.verify_registration_response", return_value=fake_reg):
            ver_resp = client.post(
                "/api/v1/auth/passkeys/register/verify",
                data=json.dumps(
                    {
                        "challenge_id": ch_id,
                        "credential": {"id": "stub"},
                        "label": label,
                    }
                ),
                content_type="application/json",
                **headers,
            )
        assert ver_resp.status_code == 200
        assert ver_resp.json()["label"] == label

    listed = client.get("/api/v1/auth/passkeys", **headers).json()
    assert len(listed) == 2
    cred1 = WebAuthnCredential.objects.get(label="MacBook Touch ID")
    cred2 = WebAuthnCredential.objects.get(label="iPhone")

    # Login with passkey 1 -> sign_count increments from 1 to 5
    login_opts = client.post(
        "/api/v1/auth/passkeys/login/options",
        data=json.dumps({"email": "passkey@example.com"}),
        content_type="application/json",
    )
    assert login_opts.status_code == 200
    with patch(
        "apps.accounts.social_webauthn.verify_authentication_response",
        return_value=SimpleNamespace(new_sign_count=5),
    ):
        login_ver = client.post(
            "/api/v1/auth/passkeys/login/verify",
            data=json.dumps(
                {
                    "challenge_id": login_opts.json()["challenge_id"],
                    "credential": {"id": cred1.credential_id},
                }
            ),
            content_type="application/json",
        )
    assert login_ver.status_code == 200
    assert login_ver.json()["access_token"]
    cred1.refresh_from_db()
    assert cred1.sign_count == 5

    # If user has verified TOTP, passkey login returns MFA challenge
    user = User.objects.get(email="passkey@example.com")
    UserMFADevice.objects.create(user=user, encrypted_secret="JBSWY3DPEHPK3PXP", is_verified=True)
    mfa_opts = client.post(
        "/api/v1/auth/passkeys/login/options",
        data=json.dumps({}),
        content_type="application/json",
    )
    with patch(
        "apps.accounts.social_webauthn.verify_authentication_response",
        return_value=SimpleNamespace(new_sign_count=6),
    ):
        mfa_ver = client.post(
            "/api/v1/auth/passkeys/login/verify",
            data=json.dumps(
                {
                    "challenge_id": mfa_opts.json()["challenge_id"],
                    "credential": {"id": cred1.credential_id},
                }
            ),
            content_type="application/json",
        )
    assert mfa_ver.status_code == 200
    assert mfa_ver.json()["mfa_required"] is True

    # Delete cred1 -> cred2 still exists and works
    del_resp = client.delete(f"/api/v1/auth/passkeys/{cred1.id}", **headers)
    assert del_resp.status_code == 200
    assert not WebAuthnCredential.objects.filter(id=cred1.id).exists()
    assert WebAuthnCredential.objects.filter(id=cred2.id).exists()


@pytest.mark.django_db
def test_step_up_reauth_for_passwordless_delete_and_set_password(client, settings):
    settings.AUTH_RATE_LIMIT_MAX_ATTEMPTS = 100
    settings.GOOGLE_OAUTH_CLIENT_IDS = ["google-web-client-id"]

    google_claims = {
        "iss": "https://accounts.google.com",
        "sub": "google-sub-stepup",
        "email": "socialonly@example.com",
        "email_verified": True,
        "name": "Social Only",
    }
    with patch("google.oauth2.id_token.verify_oauth2_token", return_value=google_claims):
        r = client.post(
            "/api/v1/auth/oauth/google",
            data=json.dumps({"id_token": "tok-1", "terms_accepted": True, "privacy_accepted": True}),
            content_type="application/json",
        )
    assert r.status_code == 200
    token = r.json()["access_token"]
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    user = User.objects.get(email="socialonly@example.com")
    assert not user.has_usable_password()

    # Missing step-up on delete -> 400
    no_step_up = client.delete(
        "/api/v1/auth/me",
        data=json.dumps({}),
        content_type="application/json",
        **headers,
    )
    assert no_step_up.status_code == 400

    # Obtain 5-minute step-up token via linked Google provider
    with patch("google.oauth2.id_token.verify_oauth2_token", return_value=google_claims):
        su = client.post(
            "/api/v1/auth/step-up",
            data=json.dumps({"method": "google", "id_token": "tok-2"}),
            content_type="application/json",
            **headers,
        )
    assert su.status_code == 200
    step_up_token = su.json()["step_up_token"]
    assert su.json()["expires_in"] == 300

    # Set password using step-up token -> rotates token_version and revokes other sessions
    other_session = UserSession.objects.create(
        user=user,
        token_hash="other-session-hash-123",
        expires_at=user.date_joined,
    )
    old_tv = user.token_version
    sp = client.post(
        "/api/v1/auth/set-password",
        data=json.dumps(
            {
                "new_password": "BrandNewPassword123!",
                "step_up_token": step_up_token,
            }
        ),
        content_type="application/json",
        **headers,
    )
    assert sp.status_code == 200
    user.refresh_from_db()
    assert user.has_usable_password()
    assert user.token_version != old_tv
    other_session.refresh_from_db()
    assert other_session.revoked_at is not None

    # Create a second social-only user and delete them with step-up token
    google_claims2 = {
        "iss": "https://accounts.google.com",
        "sub": "google-sub-delete",
        "email": "deletesocial@example.com",
        "email_verified": True,
    }
    with patch("google.oauth2.id_token.verify_oauth2_token", return_value=google_claims2):
        r2 = client.post(
            "/api/v1/auth/oauth/google",
            data=json.dumps({"id_token": "tok-d1", "terms_accepted": True, "privacy_accepted": True}),
            content_type="application/json",
        )
        headers2 = {"HTTP_AUTHORIZATION": f"Bearer {r2.json()['access_token']}"}
        su2 = client.post(
            "/api/v1/auth/step-up",
            data=json.dumps({"method": "google", "id_token": "tok-d2"}),
            content_type="application/json",
            **headers2,
        )
    del_ok = client.delete(
        "/api/v1/auth/me",
        data=json.dumps({"step_up_token": su2.json()["step_up_token"]}),
        content_type="application/json",
        **headers2,
    )
    assert del_ok.status_code == 204
    assert not User.objects.filter(email="deletesocial@example.com").exists()


@pytest.mark.django_db
def test_csp_document_vs_api_headers(client):
    from pathlib import Path

    nginx_conf = (
        Path(__file__).resolve().parents[2] / "frontend" / "nginx-security-headers.conf"
    ).read_text(encoding="utf-8")
    assert "https://accounts.google.com" in nginx_conf
    assert "https://apis.google.com" in nginx_conf
    assert "https://appleid.apple.com" in nginx_conf
    # script-src must NOT contain 'unsafe-inline'
    script_src_part = nginx_conf.split("script-src")[1].split(";")[0]
    assert "unsafe-inline" not in script_src_part

    # API response must NOT contain social sign-in origins
    api_resp = client.get("/api/v1/auth/me")
    api_csp = api_resp.get("Content-Security-Policy", "")
    assert "accounts.google.com" not in api_csp
    assert "apis.google.com" not in api_csp
    assert "appleid.apple.com" not in api_csp

