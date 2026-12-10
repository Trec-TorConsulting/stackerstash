from __future__ import annotations

import json
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from apps.accounts.models import User, Workspace
from apps.alerts.evaluator import fire_rule
from apps.alerts.models import AlertRule, DevicePushToken


@pytest.mark.django_db
def test_native_push_fanout_and_logout_cleanup(client, settings):
    settings.AUTH_RATE_LIMIT_MAX_ATTEMPTS = 100

    reg = client.post(
        "/api/v1/auth/register",
        data=json.dumps(
            {
                "email": "push@example.com",
                "password": "StrongPassword123!",
                "display_name": "Push Collector",
                "terms_accepted": True,
                "privacy_accepted": True,
            }
        ),
        content_type="application/json",
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    # Register Expo push token
    r_dev = client.post(
        "/api/v1/alerts/push-devices",
        data=json.dumps({"token": "ExponentPushToken[abc123]", "platform": "ios"}),
        content_type="application/json",
        **headers,
    )
    assert r_dev.status_code == 201
    user = User.objects.get(email="push@example.com")
    ws = Workspace.objects.filter(owner=user).first()
    assert DevicePushToken.objects.filter(user=user, token="ExponentPushToken[abc123]").exists()

    # Fire an alert rule -> submits 1 push to Expo API
    rule = AlertRule.objects.create(
        workspace=ws,
        user=user,
        name="Silver dip",
        metric=AlertRule.Metric.SPOT_XAG,
        operator=AlertRule.Operator.LT,
        threshold=Decimal("30.00"),
        channels=["EMAIL"],
    )
    fake_resp = SimpleNamespace(
        status_code=200,
        json=lambda: {"data": [{"status": "ok"}]},
    )
    with patch("httpx.post", return_value=fake_resp) as post_mock:
        fire_rule(rule, Decimal("29.50"))
    assert post_mock.call_count == 1
    sent_payload = post_mock.call_args.kwargs["json"]
    assert len(sent_payload) == 1
    assert sent_payload[0]["to"] == "ExponentPushToken[abc123]"

    # Logout with push_token deletes the device token
    out = client.post(
        "/api/v1/auth/logout",
        data=json.dumps({"push_token": "ExponentPushToken[abc123]"}),
        content_type="application/json",
        **headers,
    )
    assert out.status_code == 200
    assert not DevicePushToken.objects.filter(user=user, token="ExponentPushToken[abc123]").exists()
