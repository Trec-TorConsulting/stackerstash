from __future__ import annotations

import json
import re
from decimal import Decimal
from unittest.mock import patch

import pytest

from apps.accounts.models import NewsletterSubscriber
from apps.valuation.models import SpotPriceSnapshot


@pytest.mark.django_db
def test_public_spots_and_junk_silver(client):
    SpotPriceSnapshot.objects.all().delete()
    SpotPriceSnapshot.objects.create(
        metal_type="GOLD", price_usd_per_troy_oz=Decimal("3000.00"), source="test"
    )
    SpotPriceSnapshot.objects.create(
        metal_type="SILVER", price_usd_per_troy_oz=Decimal("40.00"), source="test"
    )

    spots_resp = client.get("/api/v1/public/spots")
    assert spots_resp.status_code == 200
    assert spots_resp["Cache-Control"] == "public, max-age=60"
    spots_data = spots_resp.json()
    assert spots_data["spots"]["GOLD"] == "3000.0000"
    assert spots_data["spots"]["SILVER"] == "40.0000"
    raw = spots_resp.content.decode("utf-8").lower()
    assert "workspace" not in raw
    assert "item_id" not in raw

    junk_resp = client.get("/api/v1/public/junk-silver?preset=US_90_CIRC&face=10")
    assert junk_resp.status_code == 200
    junk_data = junk_resp.json()
    assert Decimal(junk_data["fine_oz"]) == Decimal("7.15")
    assert junk_data["melt_value_usd"] == "286.00"
    assert junk_data["is_estimate"] is True

    # Invalid preset / face
    assert client.get("/api/v1/public/junk-silver?preset=BAD&face=10").status_code == 400
    assert client.get("/api/v1/public/junk-silver?preset=US_90_CIRC&face=abc").status_code == 400
    assert client.get("/api/v1/public/junk-silver?preset=US_90_CIRC&face=0").status_code == 400


@pytest.mark.django_db
def test_newsletter_double_opt_in_and_unsubscribe(client, settings):
    settings.AUTH_RATE_LIMIT_MAX_ATTEMPTS = 100

    # 503 when RESEND_API_KEY is empty
    settings.RESEND_API_KEY = ""
    unavail = client.post(
        "/api/v1/public/newsletter/subscribe",
        data=json.dumps({"email": "fan@example.com"}),
        content_type="application/json",
    )
    assert unavail.status_code == 503

    settings.RESEND_API_KEY = "re_test_key"

    # Invalid email -> 400
    assert (
        client.post(
            "/api/v1/public/newsletter/subscribe",
            data=json.dumps({"email": "not-an-email"}),
            content_type="application/json",
        ).status_code
        == 400
    )

    # Resend failure -> 503 and does NOT subscribe
    with patch("config.public_tools.send_email", return_value=False):
        fail_resp = client.post(
            "/api/v1/public/newsletter/subscribe",
            data=json.dumps({"email": "fan@example.com"}),
            content_type="application/json",
        )
        assert fail_resp.status_code == 503
        assert not NewsletterSubscriber.objects.filter(email="fan@example.com").exists()

    sent_texts: list[str] = []

    def _capture_email(*, to, subject, text, **kwargs):
        sent_texts.append(text)
        return True

    with patch("config.public_tools.send_email", side_effect=_capture_email):
        r1 = client.post(
            "/api/v1/public/newsletter/subscribe",
            data=json.dumps({"email": "FAN@example.com"}),
            content_type="application/json",
        )
        assert r1.status_code == 200
        sub = NewsletterSubscriber.objects.get(email="fan@example.com")
        assert sub.status == "pending"
        assert str(sub)

        # Duplicate within 1 hour returns identical generic response without sending again
        r2 = client.post(
            "/api/v1/public/newsletter/subscribe",
            data=json.dumps({"email": "fan@example.com"}),
            content_type="application/json",
        )
        assert r2.status_code == 200
        assert r2.json() == r1.json()
        assert len(sent_texts) == 1

    confirm_match = re.search(r"/newsletter/confirm\?token=([^\s]+)", sent_texts[0])
    unsub_match = re.search(r"/newsletter/unsubscribe\?token=([^\s]+)", sent_texts[0])
    assert confirm_match and unsub_match
    confirm_tok = confirm_match.group(1)
    unsub_tok = unsub_match.group(1)

    # Confirm transitions pending -> subscribed, repeat says already confirmed
    c1 = client.get(f"/api/v1/public/newsletter/confirm?token={confirm_tok}")
    assert c1.status_code == 200
    assert c1.json()["already_confirmed"] is False
    sub.refresh_from_db()
    assert sub.status == "subscribed"

    c2 = client.get(f"/api/v1/public/newsletter/confirm?token={confirm_tok}")
    assert c2.status_code == 200
    assert c2.json()["already_confirmed"] is True

    # Duplicate subscribe while subscribed returns identical generic response
    with patch("config.public_tools.send_email", side_effect=_capture_email):
        r3 = client.post(
            "/api/v1/public/newsletter/subscribe",
            data=json.dumps({"email": "fan@example.com"}),
            content_type="application/json",
        )
        assert r3.status_code == 200
        assert r3.json() == r1.json()

    # Unsubscribe works without auth
    u1 = client.get(f"/api/v1/public/newsletter/unsubscribe?token={unsub_tok}")
    assert u1.status_code == 200
    assert u1.json()["status"] == "unsubscribed"
    sub.refresh_from_db()
    assert sub.status == "unsubscribed"

    # Re-subscribe after unsubscribe (resetting throttle) updates existing row back to pending
    sub.last_confirm_sent_at = None
    sub.save(update_fields=["last_confirm_sent_at"])
    with patch("config.public_tools.send_email", side_effect=_capture_email):
        r4 = client.post(
            "/api/v1/public/newsletter/subscribe",
            data=json.dumps({"email": "fan@example.com"}),
            content_type="application/json",
        )
        assert r4.status_code == 200
    sub.refresh_from_db()
    assert sub.status == "pending"

    # Bad/missing tokens -> 400
    assert client.get("/api/v1/public/newsletter/confirm").status_code == 400
    assert client.get("/api/v1/public/newsletter/confirm?token=invalid").status_code == 400
    assert client.get("/api/v1/public/newsletter/unsubscribe").status_code == 400
    assert client.get("/api/v1/public/newsletter/unsubscribe?token=invalid").status_code == 400
