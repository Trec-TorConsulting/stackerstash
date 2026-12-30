import json
import re
from datetime import UTC, datetime, timedelta

import pytest
import respx
from httpx import Response

from apps.accounts.email import (
    DEFAULT_REPLY_TO,
    RESEND_API_URL,
    build_invite_url,
    build_reset_password_url,
    build_verify_email_url,
    send_dealer_alert_digest_email,
    send_email,
    send_emergency_access_midpoint_email,
    send_emergency_access_requested_email,
    send_newsletter_confirm_email,
    send_password_reset_email,
    send_price_alert_email,
    send_product_feedback_email,
    send_showcase_inquiry_email,
    send_verification_email,
    send_wantlist_match_email,
    send_workspace_invite_email,
)


def _assert_branded_html_and_plain_text(payload: dict) -> None:
    html = payload["html"]
    text = payload["text"]
    assert "<!DOCTYPE html>" in html
    assert "Stacker Stash" in html
    assert "/icon-192.png" in html
    assert "DoNotReply@stackerstash.com" in html
    assert "@media" in html
    assert "STACKER STASH" in text
    assert "DoNotReply@stackerstash.com" in text
    # Plain-text fallback must not contain HTML markup or escaped HTML entities.
    assert "<table" not in text
    assert "<p>" not in text
    assert "<a " not in text
    assert "&amp;" not in text
    assert "&#x27;" not in text
    assert payload["reply_to"] == DEFAULT_REPLY_TO


@pytest.mark.django_db
def test_send_email_skips_when_api_key_missing(settings, caplog):
    settings.DEBUG = True
    settings.RESEND_API_KEY = ""
    with respx.mock(assert_all_called=False) as router:
        route = router.post(RESEND_API_URL).mock(return_value=Response(200, json={"id": "x"}))
        assert send_email(to="a@example.com", subject="Hi", html="<p>Hi</p>", text="Hi") is False
        assert not route.called


@pytest.mark.django_db
def test_send_email_posts_to_resend_with_default_reply_to(settings):
    settings.RESEND_API_KEY = "re_test_key"
    settings.EMAIL_FROM = "Stacker Stash <noreply@stackerstash.com>"
    with respx.mock:
        route = respx.post(RESEND_API_URL).mock(return_value=Response(200, json={"id": "email_1"}))
        assert send_email(to="a@example.com", subject="Hello", html="<b>Hi</b>", text="Hi") is True
        assert route.called
        body = json.loads(route.calls.last.request.content.decode())
        assert body["from"] == "Stacker Stash <noreply@stackerstash.com>"
        assert body["to"] == ["a@example.com"]
        assert body["reply_to"] == "DoNotReply@stackerstash.com"
        assert body["subject"] == "Hello"
        assert body["html"] == "<b>Hi</b>"
        assert body["text"] == "Hi"
        assert route.calls.last.request.headers["Authorization"] == "Bearer re_test_key"


@pytest.mark.django_db
def test_send_email_respects_custom_reply_to_and_strips_header_newlines(settings):
    settings.RESEND_API_KEY = "re_test_key"
    settings.EMAIL_REPLY_TO = "custom-noreply@stackerstash.com"
    with respx.mock:
        route = respx.post(RESEND_API_URL).mock(return_value=Response(200, json={"id": "email_2"}))
        assert (
            send_email(
                to="a@example.com",
                subject="Line1\r\nBcc: evil@example.com",
                html="<p>Hi</p>",
                text="Hi",
            )
            is True
        )
        body = json.loads(route.calls.last.request.content.decode())
        assert body["reply_to"] == "custom-noreply@stackerstash.com"
        assert "\r" not in body["subject"]
        assert "\n" not in body["subject"]

        assert (
            send_email(
                to="a@example.com",
                subject="Override",
                html="<p>Hi</p>",
                text="Hi",
                reply_to="override@stackerstash.com",
            )
            is True
        )
        body2 = json.loads(route.calls.last.request.content.decode())
        assert body2["reply_to"] == "override@stackerstash.com"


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
        for p in payloads:
            _assert_branded_html_and_plain_text(p)
        assert any("verify-email?token=vtok" in p["text"] for p in payloads)
        assert any("reset-password?token=rtok" in p["text"] for p in payloads)
        assert any("/invite/itok" in p["text"] for p in payloads)


@pytest.mark.django_db
def test_all_11_templates_render_branded_escaped_and_safe(settings):
    settings.APP_BASE_URL = "https://stackerstash.com"
    settings.RESEND_API_KEY = "re_test_key"
    settings.EMAIL_REPLY_TO = DEFAULT_REPLY_TO
    xss = "O'Brien & Co <script>alert(1)</script>"
    expires = datetime(2027, 1, 13, 6, 20, tzinfo=UTC)

    with respx.mock:
        route = respx.post(RESEND_API_URL).mock(return_value=Response(200, json={"id": "ok"}))
        assert send_verification_email(to="u@example.com", raw_token="vt")
        assert send_password_reset_email(to="u@example.com", raw_token="rt")
        assert send_workspace_invite_email(
            to="u@example.com",
            raw_token="it",
            workspace_name=xss,
            invited_by_email="owner@example.com",
            role="VIEWER",
        )
        assert send_newsletter_confirm_email(
            to="u@example.com",
            confirm_url="https://stackerstash.com/newsletter/confirm?token=ctok",
            unsubscribe_url="https://stackerstash.com/newsletter/unsubscribe?token=utok",
        )
        assert send_product_feedback_email(
            to="support@stackerstash.com",
            user_email="u@example.com",
            reply_email="reply@example.com",
            route="/alerts",
            message=xss,
        )
        assert send_price_alert_email(
            to="u@example.com",
            title=f"Stacker Stash alert: Silver spot crossed above 35 USD ({xss})",
            body=f"Silver spot is now 35.42 USD ({xss}).",
            metric_label="Silver spot",
            operator_label="crossed above",
            observed_value="35.42",
            threshold_value="35",
            unit=" USD",
        )
        assert send_wantlist_match_email(
            to="u@example.com",
            title_query=xss,
            listing_title=f"Morgan {xss}",
            match_price="85.00",
            target_price="95.00",
            listing_url="javascript:alert(1)",
        )
        assert send_showcase_inquiry_email(
            to="owner@example.com",
            showcase_title=xss,
            showcase_slug="my-showcase",
            sender_name=xss,
            sender_email="buyer@example.com",
            message=xss,
            item_title=f"Coin {xss}",
        )
        assert send_dealer_alert_digest_email(
            to="dealer@example.com",
            workspace_name=xss,
            alerts=[
                {"code": "MEMO_OVERDUE", "severity": "high", "message": f"Memo {xss}"},
                {"code": "EXEMPT_CERT_EXPIRING", "severity": "medium", "message": "Cert expiring"},
            ],
        )
        assert send_emergency_access_requested_email(
            to="owner@example.com",
            workspace_name=xss,
            beneficiary_name=xss,
            beneficiary_email="heir@example.com",
            expires_at=expires,
            waiting_period_days=14,
        )
        assert send_emergency_access_midpoint_email(
            to="owner@example.com",
            workspace_name=xss,
            beneficiary_name=xss,
            beneficiary_email="heir@example.com",
            expires_at=expires,
        )

        assert route.call_count == 11
        payloads = [json.loads(c.request.content.decode()) for c in route.calls]
        for p in payloads:
            _assert_branded_html_and_plain_text(p)
            assert "<script>" not in p["html"]

        # Verify XSS strings are properly escaped in HTML and unescaped in plain text.
        invite_p = payloads[2]
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in invite_p["html"]
        assert "O'Brien & Co <script>alert(1)</script>" in invite_p["text"]

        # Newsletter URLs must be standalone with no trailing punctuation for regex extractors.
        newsletter_p = payloads[3]
        assert re.search(r"/newsletter/confirm\?token=ctok(?:\s|$)", newsletter_p["text"])
        assert re.search(r"/newsletter/unsubscribe\?token=utok(?:\s|$)", newsletter_p["text"])

        # Dangerous javascript: scheme rejected on want-list match button.
        want_p = payloads[6]
        assert "javascript:" not in want_p["html"]
        assert "javascript:" not in want_p["text"]

        # Emergency emails format deadline nicely instead of raw ISO timestamp.
        emerg_req_p = payloads[9]
        emerg_mid_p = payloads[10]
        assert "January 13, 2027 at 06:20 UTC" in emerg_req_p["html"]
        assert "January 13, 2027 at 06:20 UTC" in emerg_mid_p["html"]
        assert "2027-01-13T06:20:00" not in emerg_req_p["text"]
        assert "#f43f5e" in emerg_req_p["html"]
        assert "#f43f5e" in emerg_mid_p["html"]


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


@pytest.mark.django_db
def test_previously_broken_prod_email_paths_send_via_resend(api_client, user_a, settings):
    from apps.accounts.auth import issue_access_token
    from apps.emergency.models import EmergencyAccessRequest, EmergencyBeneficiary
    from apps.emergency.tasks import process_emergency_access_requests

    settings.RESEND_API_KEY = "re_test_key"
    settings.AUTH_RATE_LIMIT_MAX_ATTEMPTS = 100
    alice, alice_ws, _ = user_a
    tok = issue_access_token(alice)
    hdr = {"HTTP_AUTHORIZATION": f"Bearer {tok}", "HTTP_X_WORKSPACE_ID": str(alice_ws.id)}

    ben = EmergencyBeneficiary.objects.create(
        workspace=alice_ws,
        name="Heir Apparent",
        email="heir@example.com",
        waiting_period_days=10,
    )

    with respx.mock:
        route = respx.post(RESEND_API_URL).mock(return_value=Response(200, json={"id": "ok"}))

        # 1. Newsletter confirmation (previously crashed on missing html=)
        r_news = api_client.post(
            "/api/v1/public/newsletter/subscribe",
            data=json.dumps({"email": "newsfan@example.com"}),
            content_type="application/json",
        )
        assert r_news.status_code == 200

        # 2. Product feedback (previously failed silently on missing html=)
        r_fb = api_client.post(
            "/api/v1/feedback",
            data=json.dumps({"message": "Great app!", "route": "/alerts", "reply_email": "me@example.com"}),
            content_type="application/json",
            **hdr,
        )
        assert r_fb.status_code == 201

        # 3. Emergency access request (previously bypassed Resend via django.core.mail)
        r_em = api_client.post(f"/api/v1/public/emergency/request/{ben.invite_token}")
        assert r_em.status_code == 200
        req = EmergencyAccessRequest.objects.get(id=r_em.json()["id"])

        # 4. Emergency access midpoint reminder (previously bypassed Resend via django.core.mail)
        mid = req.requested_at + timedelta(days=6)
        stats = process_emergency_access_requests(now=mid)
        assert stats["midpoints"] == 1

        assert route.call_count == 4
        payloads = [json.loads(c.request.content.decode()) for c in route.calls]
        for p in payloads:
            _assert_branded_html_and_plain_text(p)
        assert "newsletter" in payloads[0]["subject"].lower()
        assert "Feedback" in payloads[1]["subject"]
        assert "Emergency vault access requested" in payloads[2]["subject"]
        assert "halfway to auto-grant" in payloads[3]["subject"]


@pytest.mark.django_db
def test_email_helpers_edge_cases_and_emergency_requested_error_handling(user_a):
    from unittest.mock import patch

    from apps.accounts.email import (
        _clean_header_value,
        _format_utc_datetime,
        _safe_http_url,
    )
    from apps.emergency.models import EmergencyAccessRequest, EmergencyBeneficiary
    from apps.emergency.tasks import notify_owner_access_requested

    assert len(_clean_header_value("x" * 20, max_len=10)) == 10
    assert _safe_http_url("") == ""
    assert _format_utc_datetime(datetime(2027, 1, 13, 6, 20)) == "January 13, 2027 at 06:20 UTC"
    assert _format_utc_datetime("custom-deadline") == "custom-deadline"

    _, ws, _ = user_a
    ben = EmergencyBeneficiary.objects.create(
        workspace=ws,
        name="Edge Heir",
        email="edge-heir@example.com",
        waiting_period_days=7,
    )
    req = EmergencyAccessRequest.objects.create(
        beneficiary=ben,
        workspace=ws,
        expires_at=datetime(2027, 1, 20, 6, 20, tzinfo=UTC),
    )
    with patch("apps.emergency.tasks.send_email", side_effect=RuntimeError("resend down")):
        notify_owner_access_requested(req)
    req.refresh_from_db()
    assert req.owner_notified_at is not None
