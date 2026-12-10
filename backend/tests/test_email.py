import json

import pytest
import respx
from httpx import Response

from apps.accounts.email import (
    RESEND_API_URL,
    build_invite_url,
    build_reset_password_url,
    build_verify_email_url,
    send_email,
    send_password_reset_email,
    send_verification_email,
    send_workspace_invite_email,
)


@pytest.mark.django_db
def test_send_email_skips_when_api_key_missing(settings, caplog):
    settings.DEBUG = True
    settings.RESEND_API_KEY = ""
    with respx.mock(assert_all_called=False) as router:
        route = router.post(RESEND_API_URL).mock(return_value=Response(200, json={"id": "x"}))
        assert send_email(to="a@example.com", subject="Hi", html="<p>Hi</p>", text="Hi") is False
        assert not route.called


@pytest.mark.django_db
def test_send_email_posts_to_resend(settings):
    settings.RESEND_API_KEY = "re_test_key"
    settings.EMAIL_FROM = "Stacker Stash <noreply@stackerstash.com>"
    with respx.mock:
        route = respx.post(RESEND_API_URL).mock(return_value=Response(200, json={"id": "email_1"}))
        assert send_email(to="a@example.com", subject="Hello", html="<b>Hi</b>", text="Hi") is True
        assert route.called
        body = json.loads(route.calls.last.request.content.decode())
        assert body["from"] == "Stacker Stash <noreply@stackerstash.com>"
        assert body["to"] == ["a@example.com"]
        assert body["subject"] == "Hello"
        assert body["html"] == "<b>Hi</b>"
        assert body["text"] == "Hi"
        assert route.calls.last.request.headers["Authorization"] == "Bearer re_test_key"


@pytest.mark.django_db
def test_send_email_returns_false_on_resend_error(settings):
    settings.RESEND_API_KEY = "re_test_key"
    with respx.mock:
        respx.post(RESEND_API_URL).mock(return_value=Response(401, json={"message": "bad key"}))
        assert send_email(to="a@example.com", subject="Hello", html="x", text="x") is False


@pytest.mark.django_db
def test_send_email_logs_error_when_key_missing_in_production(settings, caplog):
    settings.DEBUG = False
    settings.RESEND_API_KEY = ""
    with caplog.at_level("ERROR"):
        assert send_email(to="a@example.com", subject="Hi", html="x", text="x") is False
    assert "RESEND_API_KEY is not configured" in caplog.text


@pytest.mark.django_db
def test_send_email_returns_false_on_transport_exception(settings, monkeypatch):
    settings.RESEND_API_KEY = "re_test_key"

    class BoomClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, *args, **kwargs):
            raise RuntimeError("network down")

    monkeypatch.setattr("apps.accounts.email.httpx.Client", BoomClient)
    assert send_email(to="a@example.com", subject="Hi", html="x", text="x") is False


@pytest.mark.django_db
def test_transactional_helpers_include_app_links(settings):
    settings.APP_BASE_URL = "https://stackerstash.com"
    settings.RESEND_API_KEY = "re_test_key"
    assert build_verify_email_url("tok").endswith("/verify-email?token=tok")
    assert build_reset_password_url("tok").endswith("/reset-password?token=tok")
    assert build_invite_url("tok").endswith("/invite/tok")
    with respx.mock:
        route = respx.post(RESEND_API_URL).mock(return_value=Response(200, json={"id": "1"}))
        assert send_verification_email(to="a@example.com", raw_token="vtok") is True
        assert send_password_reset_email(to="a@example.com", raw_token="rtok") is True
        assert (
            send_workspace_invite_email(
                to="b@example.com",
                raw_token="itok",
                workspace_name="Home Vault",
                invited_by_email="owner@example.com",
                role="EDITOR",
            )
            is True
        )
        assert route.call_count == 3
        payloads = [json.loads(c.request.content.decode()) for c in route.calls]
        assert any("verify-email?token=vtok" in p["text"] for p in payloads)
        assert any("reset-password?token=rtok" in p["text"] for p in payloads)
        assert any("/invite/itok" in p["text"] for p in payloads)


@pytest.mark.django_db
def test_register_forgot_and_invite_call_resend(api_client, user_a, settings):
    from apps.accounts.auth import issue_access_token

    settings.RESEND_API_KEY = "re_test_key"
    settings.AUTH_RATE_LIMIT_MAX_ATTEMPTS = 100
    alice, alice_ws, _ = user_a
    with respx.mock:
        route = respx.post(RESEND_API_URL).mock(return_value=Response(200, json={"id": "ok"}))

        reg = api_client.post(
            "/api/v1/auth/register",
            data=json.dumps(
                {
                    "email": "newmail@example.com",
                    "password": "StrongPass123!",
                    "display_name": "New",
                    "terms_accepted": True,
                    "privacy_accepted": True,
                }
            ),
            content_type="application/json",
        )
        assert reg.status_code == 201

        forgot = api_client.post(
            "/api/v1/auth/forgot-password",
            data=json.dumps({"email": alice.email}),
            content_type="application/json",
        )
        assert forgot.status_code == 200

        tok = issue_access_token(alice)
        invite = api_client.post(
            f"/api/v1/auth/workspaces/{alice_ws.id}/invites",
            data=json.dumps({"email": "friend@example.com", "role": "VIEWER"}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {tok}",
        )
        assert invite.status_code == 201
        assert route.call_count == 3
