"""Spot/GSR alert rules: CRUD, tier quota, SSRF, evaluator cooldown/edge detection, dispatchers."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch

import httpx
import pytest
import respx
from django.utils import timezone

from apps.accounts.models import AccountSubscription, PlanTier
from apps.alerts import dispatchers
from apps.alerts.evaluator import (
    condition_met,
    evaluate_alert_rules,
    metric_value_usd,
    portfolio_value_usd,
)
from apps.alerts.models import AlertDeliveryLog, AlertRule, PushSubscription
from apps.catalog.models import CollectionItem
from apps.valuation.models import FxRateSnapshot, SpotPriceSnapshot
from apps.valuation.tasks import refresh_spot_prices_task

PUBLIC_ADDRINFO = [(2, 1, 6, "", ("93.184.215.14", 443))]


def _h(token, ws=None):
    h = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if ws is not None:
        h["HTTP_X_WORKSPACE_ID"] = str(ws)
    return h


def _post(client, url, token, body):
    return client.post(url, data=body, content_type="application/json", **_h(token))


def _rule_body(**kw):
    body = {
        "metric": "GSR",
        "operator": "CROSSES_ABOVE",
        "threshold": "85.0",
        "channels": ["EMAIL", "PUSH"],
    }
    body.update(kw)
    return body


def _make_rule(user, ws, **kw):
    defaults = dict(
        workspace=ws,
        user=user,
        metric="SPOT_XAG",
        operator="CROSSES_BELOW",
        threshold=Decimal("28.00"),
        currency="USD",
        channels=["EMAIL"],
        cooldown_minutes=360,
    )
    defaults.update(kw)
    return AlertRule.objects.create(**defaults)


def _upgrade(user, tier=PlanTier.PLUS):
    AccountSubscription.objects.update_or_create(
        user=user,
        defaults={
            "tier": tier,
            "source": AccountSubscription.Source.STRIPE,
            "status": AccountSubscription.Status.ACTIVE,
        },
    )


# ------------------------------------------------------------------------- CRUD


@pytest.mark.django_db
def test_create_gsr_rule_and_list_update_delete(api_client, user_a):
    _, _, token = user_a
    resp = _post(api_client, "/api/v1/alerts/rules", token, _rule_body(name="Rebalance"))
    assert resp.status_code == 201
    rule = resp.json()
    assert rule["metric"] == "GSR" and rule["is_active"] is True
    assert rule["cooldown_minutes"] == 360

    listing = api_client.get("/api/v1/alerts/rules", **_h(token)).json()
    assert [r["id"] for r in listing] == [rule["id"]]

    patched = api_client.patch(
        f"/api/v1/alerts/rules/{rule['id']}",
        data={"threshold": "90", "is_active": False, "name": "  New  "},
        content_type="application/json",
        **_h(token),
    )
    assert patched.status_code == 200
    assert patched.json()["is_active"] is False and patched.json()["name"] == "New"

    assert api_client.delete(f"/api/v1/alerts/rules/{rule['id']}", **_h(token)).status_code == 204
    assert api_client.get("/api/v1/alerts/rules", **_h(token)).json() == []


@pytest.mark.django_db
@pytest.mark.parametrize(
    "override",
    [
        {"metric": "SPOT_XYZ"},
        {"operator": "EQ"},
        {"currency": "XXX"},
        {"threshold": "-1"},
        {"cooldown_minutes": 10**9},
        {"channels": []},
        {"channels": ["SMS"]},
        {"webhook_format": "SLACK"},
    ],
)
def test_rule_validation_errors(api_client, user_a, override):
    _, _, token = user_a
    assert _post(api_client, "/api/v1/alerts/rules", token, _rule_body(**override)).status_code == 400


@pytest.mark.django_db
def test_rules_are_isolated_per_user(api_client, user_a, user_b):
    _, _, token_a = user_a
    _, _, token_b = user_b
    rid = _post(api_client, "/api/v1/alerts/rules", token_a, _rule_body()).json()["id"]
    assert api_client.get("/api/v1/alerts/rules", **_h(token_b)).json() == []
    assert (
        api_client.patch(
            f"/api/v1/alerts/rules/{rid}",
            data={"threshold": "1"},
            content_type="application/json",
            **_h(token_b),
        ).status_code
        == 404
    )
    assert api_client.delete(f"/api/v1/alerts/rules/{rid}", **_h(token_b)).status_code == 404
    assert api_client.get("/api/v1/alerts/rules").status_code == 401


# ------------------------------------------------------------------------ quota


@pytest.mark.django_db
def test_free_tier_third_active_rule_returns_402(api_client, user_a):
    _, _, token = user_a
    for _ in range(2):
        assert _post(api_client, "/api/v1/alerts/rules", token, _rule_body()).status_code == 201
    third = _post(api_client, "/api/v1/alerts/rules", token, _rule_body())
    assert third.status_code == 402
    body = third.json()
    assert body["code"] == "PLAN_LIMIT_REACHED"
    assert body["limit_type"] == "alert_rules"
    assert body["limit"] == 2 and body["current_usage"] == 2

    # Paused rules do not count; creating inactive is allowed
    assert (
        _post(api_client, "/api/v1/alerts/rules", token, _rule_body(is_active=False)).status_code == 201
    )
    paused = AlertRule.objects.filter(is_active=False).first()
    # Re-activating beyond the quota is blocked
    reactivate = api_client.patch(
        f"/api/v1/alerts/rules/{paused.id}",
        data={"is_active": True},
        content_type="application/json",
        **_h(token),
    )
    assert reactivate.status_code == 402


@pytest.mark.django_db
def test_free_quota_waived_when_billing_not_enforced(api_client, user_a, settings):
    settings.BILLING_ENFORCE_TIERS = False
    _, _, token = user_a
    for _ in range(3):
        assert _post(api_client, "/api/v1/alerts/rules", token, _rule_body()).status_code == 201


@pytest.mark.django_db
def test_plus_tier_unlimited_rules(api_client, user_a):
    user, _, token = user_a
    _upgrade(user)
    for _ in range(4):
        assert _post(api_client, "/api/v1/alerts/rules", token, _rule_body()).status_code == 201


@pytest.mark.django_db
def test_free_tier_webhook_requires_upgrade(api_client, user_a):
    _, _, token = user_a
    with patch("config.safe_http.socket.getaddrinfo", return_value=PUBLIC_ADDRINFO):
        resp = _post(
            api_client,
            "/api/v1/alerts/rules",
            token,
            _rule_body(channels=["WEBHOOK"], webhook_url="https://hooks.example.com/x"),
        )
    assert resp.status_code == 402
    assert resp.json()["limit_type"] == "alert_webhooks"


# ------------------------------------------------------------------------ SSRF


@pytest.mark.django_db
@pytest.mark.parametrize(
    "url",
    [
        "http://169.254.169.254/latest",
        "http://127.0.0.1",
        "https://127.0.0.1/hook",
        "https://localhost/hook",
        "https://10.0.0.5/hook",
        "ftp://example.com/x",
        "https://user:pw@hooks.example.com/x",
    ],
)
def test_webhook_ssrf_targets_rejected(api_client, user_a, url):
    user, _, token = user_a
    _upgrade(user)
    resp = _post(
        api_client,
        "/api/v1/alerts/rules",
        token,
        _rule_body(channels=["WEBHOOK"], webhook_url=url),
    )
    assert resp.status_code == 400
    assert AlertRule.objects.count() == 0


@pytest.mark.django_db
def test_webhook_requires_url_and_accepts_public_host(api_client, user_a):
    user, _, token = user_a
    _upgrade(user)
    missing = _post(api_client, "/api/v1/alerts/rules", token, _rule_body(channels=["WEBHOOK"]))
    assert missing.status_code == 400
    with patch("config.safe_http.socket.getaddrinfo", return_value=PUBLIC_ADDRINFO):
        ok = _post(
            api_client,
            "/api/v1/alerts/rules",
            token,
            _rule_body(channels=["WEBHOOK"], webhook_url="https://hooks.example.com/x"),
        )
        assert ok.status_code == 201
        rid = ok.json()["id"]
        # PATCH to a private target is rejected too
    bad = api_client.patch(
        f"/api/v1/alerts/rules/{rid}",
        data={"webhook_url": "http://169.254.169.254/latest"},
        content_type="application/json",
        **_h(token),
    )
    assert bad.status_code == 400


@pytest.mark.django_db
def test_webhook_https_required_in_production(settings):
    settings.DEBUG = False
    with pytest.raises(dispatchers.WebhookTargetError, match="HTTPS"):
        dispatchers.validate_webhook_url("http://example.com/x")
    with pytest.raises(dispatchers.WebhookTargetError, match="hostname"):
        dispatchers.validate_webhook_url("https:///x")


# ------------------------------------------------------------------ push subscribe


@pytest.mark.django_db
def test_push_subscribe_lifecycle_and_ssrf(api_client, user_a, settings):
    user, _, token = user_a
    settings.VAPID_PUBLIC_KEY = "pubkey"
    settings.VAPID_PRIVATE_KEY = "privkey"
    key = api_client.get("/api/v1/alerts/push-public-key", **_h(token)).json()
    assert key == {"public_key": "pubkey", "enabled": True}

    body = {"endpoint": "https://push.example.com/abc", "p256dh": "k", "auth": "a"}
    with patch("config.safe_http.socket.getaddrinfo", return_value=PUBLIC_ADDRINFO):
        assert _post(api_client, "/api/v1/alerts/push-subscribe", token, body).status_code == 201
        # idempotent upsert
        assert _post(api_client, "/api/v1/alerts/push-subscribe", token, body).status_code == 201
        assert PushSubscription.objects.filter(user=user).count() == 1
        assert (
            _post(api_client, "/api/v1/alerts/push-subscribe", token, {**body, "p256dh": " "}).status_code
            == 400
        )
    assert (
        _post(
            api_client,
            "/api/v1/alerts/push-subscribe",
            token,
            {**body, "endpoint": "https://127.0.0.1/x"},
        ).status_code
        == 400
    )
    assert (
        _post(
            api_client,
            "/api/v1/alerts/push-subscribe",
            token,
            {**body, "endpoint": "http://push.example.com/x"},
        ).status_code
        == 400
    )
    deleted = api_client.delete(
        "/api/v1/alerts/push-subscribe",
        data={"endpoint": body["endpoint"]},
        content_type="application/json",
        **_h(token),
    )
    assert deleted.status_code == 204
    assert PushSubscription.objects.count() == 0


# --------------------------------------------------------------------- evaluator


def test_condition_met_edge_detection():
    t = Decimal("28")
    assert condition_met("GT", t, Decimal("29"), None)
    assert not condition_met("GT", t, Decimal("27"), None)
    assert condition_met("LT", t, Decimal("27"), None)
    assert condition_met("CROSSES_BELOW", t, Decimal("27.9"), Decimal("28.5"))
    assert not condition_met("CROSSES_BELOW", t, Decimal("27.9"), Decimal("27.95"))  # already below
    assert not condition_met("CROSSES_BELOW", t, Decimal("27.9"), None)
    assert condition_met("CROSSES_ABOVE", t, Decimal("28.1"), Decimal("28"))
    assert not condition_met("CROSSES_ABOVE", t, Decimal("29"), Decimal("28.5"))
    assert not condition_met("BOGUS", t, Decimal("29"), Decimal("1"))


def test_metric_value_usd():
    spots = {"GOLD": Decimal("2400"), "SILVER": Decimal("30"), "COPPER": Decimal("4")}
    assert metric_value_usd("GSR", spots) == Decimal("80.00")
    assert metric_value_usd("SPOT_XAG", spots) == Decimal("30")
    assert metric_value_usd("SPOT_XCU", spots) == Decimal("4")
    assert metric_value_usd("SPOT_XPT", spots) is None
    assert metric_value_usd("GSR", {"GOLD": Decimal("1")}) is None
    assert metric_value_usd("GSR", None) is None


@pytest.mark.django_db
def test_alert_fires_once_and_respects_cooldown(user_a):
    user, ws, _ = user_a
    rule = _make_rule(user, ws)
    t0 = timezone.now()
    with patch("apps.alerts.dispatchers.send_email", return_value=True) as send:
        # Silver crosses below $28.00
        stats = evaluate_alert_rules(
            {"SILVER": Decimal("28.50")}, {"SILVER": Decimal("27.90")}, now=t0
        )
        assert stats["triggered"] == 1
        assert send.call_count == 1
        # Next 5-minute poll remains at 27.90 -> no new crossing, and cooldown holds
        stats = evaluate_alert_rules(
            {"SILVER": Decimal("27.90")}, {"SILVER": Decimal("27.90")}, now=t0 + timedelta(minutes=5)
        )
        assert stats["triggered"] == 0
        assert send.call_count == 1
        # Re-cross within cooldown is suppressed
        evaluate_alert_rules({"SILVER": Decimal("27.90")}, {"SILVER": Decimal("28.60")}, now=t0 + timedelta(minutes=10))
        stats = evaluate_alert_rules(
            {"SILVER": Decimal("28.60")}, {"SILVER": Decimal("27.80")}, now=t0 + timedelta(minutes=15)
        )
        assert stats == {"evaluated": 1, "triggered": 0, "suppressed": 1}
        assert send.call_count == 1
        # After the cooldown the crossing fires again
        evaluate_alert_rules({"SILVER": Decimal("27.80")}, {"SILVER": Decimal("28.60")}, now=t0 + timedelta(minutes=20))
        stats = evaluate_alert_rules(
            {"SILVER": Decimal("28.60")}, {"SILVER": Decimal("27.70")}, now=t0 + timedelta(minutes=400)
        )
        assert stats["triggered"] == 1
        assert send.call_count == 2
    rule.refresh_from_db()
    assert rule.last_triggered_at == t0 + timedelta(minutes=400)
    logs = AlertDeliveryLog.objects.filter(rule=rule)
    assert logs.count() == 2 and set(logs.values_list("status", flat=True)) == {"SENT"}


@pytest.mark.django_db
def test_gt_rule_level_triggered_with_cooldown_and_inactive_ignored(user_a):
    user, ws, _ = user_a
    _make_rule(user, ws, metric="SPOT_XAU", operator="GT", threshold=Decimal("2000"))
    _make_rule(user, ws, metric="SPOT_XAU", operator="GT", threshold=Decimal("2000"), is_active=False)
    with patch("apps.alerts.dispatchers.send_email", return_value=True) as send:
        now = timezone.now()
        assert evaluate_alert_rules(None, {"GOLD": Decimal("2100")}, now=now)["triggered"] == 1
        assert evaluate_alert_rules(None, {"GOLD": Decimal("2100")}, now=now + timedelta(minutes=5))[
            "suppressed"
        ] == 1
        assert send.call_count == 1
    # Missing metric in spot map is skipped
    stats = evaluate_alert_rules(None, {}, now=now)
    assert stats["evaluated"] == 0


@pytest.mark.django_db
def test_gsr_rule_crosses_above_and_currency_conversion(user_a):
    user, ws, _ = user_a
    _make_rule(user, ws, metric="GSR", operator="CROSSES_ABOVE", threshold=Decimal("85"))
    prev = {"GOLD": Decimal("2500"), "SILVER": Decimal("30")}  # 83.33
    cur = {"GOLD": Decimal("2600"), "SILVER": Decimal("30")}  # 86.67
    with patch("apps.alerts.dispatchers.send_email", return_value=True):
        assert evaluate_alert_rules(prev, cur)["triggered"] == 1

    # EUR-denominated spot rule: $30 * 0.5 = EUR 15 crossing below EUR 16
    FxRateSnapshot.objects.create(base="USD", quote="EUR", rate=Decimal("0.5"))
    rule = _make_rule(
        user,
        ws,
        metric="SPOT_XAG",
        operator="CROSSES_BELOW",
        threshold=Decimal("16"),
        currency="EUR",
    )
    with patch("apps.alerts.dispatchers.send_email", return_value=True):
        stats = evaluate_alert_rules({"SILVER": Decimal("33")}, {"SILVER": Decimal("30")})
    assert stats["triggered"] == 1
    rule.refresh_from_db()
    assert rule.last_value == Decimal("15.0000")


@pytest.mark.django_db
def test_portfolio_value_rule_uses_last_value_for_crossing(user_a):
    user, ws, _ = user_a
    CollectionItem.objects.create(
        workspace=ws, title="Bar", quantity=2, market_value_unit=Decimal("400.00")
    )
    CollectionItem.objects.create(
        workspace=ws, title="Sold", quantity=1, market_value_unit=Decimal("9999"), status="SOLD"
    )
    assert portfolio_value_usd(ws.id) == Decimal("800.00")
    rule = _make_rule(
        user,
        ws,
        metric="PORTFOLIO_VALUE",
        operator="CROSSES_ABOVE",
        threshold=Decimal("1000"),
        last_value=Decimal("900"),
    )
    with patch("apps.alerts.dispatchers.send_email", return_value=True):
        assert evaluate_alert_rules(None, {})["triggered"] == 0
        CollectionItem.objects.filter(title="Bar").update(market_value_unit=Decimal("600.00"))
        assert evaluate_alert_rules(None, {})["triggered"] == 1
    rule.refresh_from_db()
    assert rule.last_value == Decimal("1200.0000")


@pytest.mark.django_db
def test_refresh_spot_prices_task_hooks_evaluator(user_a):
    user, ws, _ = user_a
    SpotPriceSnapshot.objects.create(metal_type="SILVER", price_usd_per_troy_oz=Decimal("28.50"))
    rule = _make_rule(user, ws)

    def fake_refresh(*a, **k):
        SpotPriceSnapshot.objects.create(metal_type="SILVER", price_usd_per_troy_oz=Decimal("27.90"))
        return {"SILVER": Decimal("27.90")}

    with (
        patch("apps.valuation.tasks.refresh_spot_prices", side_effect=fake_refresh),
        patch("apps.alerts.dispatchers.send_email", return_value=True) as send,
    ):
        result = refresh_spot_prices_task()
    assert result == {"SILVER": "27.90"}
    assert send.call_count == 1
    rule.refresh_from_db()
    assert rule.last_triggered_at is not None


@pytest.mark.django_db
def test_evaluator_failure_never_breaks_spot_refresh(user_a):
    with (
        patch("apps.valuation.tasks.refresh_spot_prices", return_value={"SILVER": Decimal("30")}),
        patch("apps.alerts.evaluator.evaluate_alert_rules", side_effect=RuntimeError("boom")),
    ):
        assert refresh_spot_prices_task() == {"SILVER": "30"}


@pytest.mark.django_db
def test_free_tier_webhook_channel_skipped_at_dispatch(user_a):
    user, ws, _ = user_a
    rule = _make_rule(user, ws, channels=["EMAIL", "WEBHOOK"], webhook_url="https://hooks.example.com/x")
    with (
        patch("apps.alerts.dispatchers.send_email", return_value=True),
        patch("apps.alerts.dispatchers.dispatch_webhook") as hook,
    ):
        evaluate_alert_rules({"SILVER": Decimal("30")}, {"SILVER": Decimal("20")})
        hook.assert_not_called()
    skipped = AlertDeliveryLog.objects.get(rule=rule, channel="WEBHOOK")
    assert skipped.status == "SKIPPED"


@pytest.mark.django_db
def test_dispatcher_crash_is_logged_as_failed(user_a):
    user, ws, _ = user_a
    rule = _make_rule(user, ws)
    with patch.dict("apps.alerts.evaluator.DISPATCHERS", {"EMAIL": MagicMock(side_effect=RuntimeError("x"))}):
        evaluate_alert_rules({"SILVER": Decimal("30")}, {"SILVER": Decimal("20")})
    log = AlertDeliveryLog.objects.get(rule=rule)
    assert log.status == "FAILED" and "Dispatcher error" in log.detail


# ------------------------------------------------------------------ dispatchers


@pytest.mark.django_db
def test_email_dispatch_success_failure_and_logging(user_a):
    user, ws, _ = user_a
    rule = _make_rule(user, ws)
    msg = dispatchers.build_alert_message(rule, Decimal("27.9"))
    assert "Silver spot crossed below 28" in msg["title"]
    with patch("apps.alerts.dispatchers.send_email", return_value=False):
        assert dispatchers.dispatch_email(rule, Decimal("27.9"), msg).status == "FAILED"
    with patch("apps.alerts.dispatchers.send_email", return_value=True) as send:
        log = dispatchers.dispatch_email(rule, Decimal("27.9"), msg)
        assert log.status == "SENT"
        assert send.call_args.kwargs["to"] == user.email
    user.email = ""
    assert dispatchers.dispatch_email(rule, Decimal("27.9"), msg).status == "SKIPPED"


@pytest.mark.django_db
@respx.mock
def test_webhook_dispatch_formats_and_errors(user_a):
    user, ws, _ = user_a
    rule = _make_rule(user, ws, channels=["WEBHOOK"], webhook_url="https://hooks.example.com/x")
    msg = dispatchers.build_alert_message(rule, Decimal("27.9"))
    route = respx.post("https://hooks.example.com/x").mock(return_value=httpx.Response(204))

    class FakeClient:
        def __enter__(self):
            self.c = httpx.Client()
            return self.c

        def __exit__(self, *a):
            self.c.close()

    with (
        patch("config.safe_http.socket.getaddrinfo", return_value=PUBLIC_ADDRINFO),
        patch("apps.alerts.dispatchers.create_safe_httpx_client", lambda **k: FakeClient()),
    ):
        assert dispatchers.dispatch_webhook(rule, Decimal("27.9"), msg).status == "SENT"
        assert route.calls.last.request.read().startswith(b'{"event":"alert.triggered"')
        rule.webhook_format = "DISCORD"
        dispatchers.dispatch_webhook(rule, Decimal("27.9"), msg)
        assert b'"content"' in route.calls.last.request.read()
        rule.webhook_format = "TELEGRAM"
        rule.webhook_url = "https://hooks.example.com/y?chat_id=42"
        respx.post("https://hooks.example.com/y").mock(return_value=httpx.Response(500))
        failed = dispatchers.dispatch_webhook(rule, Decimal("27.9"), msg)
        assert failed.status == "FAILED" and "500" in failed.detail

    # SSRF re-validated at dispatch time (DNS rebinding / stale rule)
    rule.webhook_url = "https://169.254.169.254/latest"
    blocked = dispatchers.dispatch_webhook(rule, Decimal("27.9"), msg)
    assert blocked.status == "FAILED" and "rejected" in blocked.detail

    # Telegram payload carries chat_id from the URL
    payload = dispatchers._webhook_payload(rule, Decimal("1"), msg, "https://t.example/x?chat_id=7")
    assert payload["chat_id"] == "7"
    assert "chat_id" not in dispatchers._webhook_payload(rule, Decimal("1"), msg, "https://t.example/x")


@pytest.mark.django_db
def test_webhook_transport_error_is_logged(user_a):
    user, ws, _ = user_a
    rule = _make_rule(user, ws, channels=["WEBHOOK"], webhook_url="https://hooks.example.com/x")
    msg = dispatchers.build_alert_message(rule, Decimal("27.9"))
    with (
        patch("config.safe_http.socket.getaddrinfo", return_value=PUBLIC_ADDRINFO),
        patch("apps.alerts.dispatchers.create_safe_httpx_client", side_effect=httpx.ConnectError("down")),
    ):
        log = dispatchers.dispatch_webhook(rule, Decimal("27.9"), msg)
    assert log.status == "FAILED" and "Delivery error" in log.detail


@pytest.mark.django_db
def test_push_dispatch_paths(user_a, settings):
    user, ws, _ = user_a
    rule = _make_rule(user, ws, channels=["PUSH"])
    msg = dispatchers.build_alert_message(rule, Decimal("27.9"))
    settings.VAPID_PRIVATE_KEY = ""
    assert dispatchers.dispatch_push(rule, Decimal("27.9"), msg).status == "SKIPPED"
    settings.VAPID_PRIVATE_KEY = "priv"
    assert dispatchers.dispatch_push(rule, Decimal("27.9"), msg).status == "SKIPPED"

    for n in range(3):
        PushSubscription.objects.create(
            user=user, endpoint=f"https://push.example.com/{n}", p256dh="k", auth="a"
        )
    from pywebpush import WebPushException

    gone = WebPushException("gone", response=MagicMock(status_code=410))
    calls = {"n": 0}

    def fake_webpush(**kw):
        calls["n"] += 1
        if kw["subscription_info"]["endpoint"].endswith("/1"):
            raise gone
        if kw["subscription_info"]["endpoint"].endswith("/2"):
            raise RuntimeError("network")

    with (
        patch("config.safe_http.socket.getaddrinfo", return_value=PUBLIC_ADDRINFO),
        patch("pywebpush.webpush", side_effect=fake_webpush),
    ):
        log = dispatchers.dispatch_push(rule, Decimal("27.9"), msg)
    assert log.status == "SENT" and "Delivered to 1" in log.detail
    # 410 Gone subscription is pruned
    assert not PushSubscription.objects.filter(endpoint="https://push.example.com/1").exists()
    assert PushSubscription.objects.count() == 2

    with (
        patch("config.safe_http.socket.getaddrinfo", return_value=PUBLIC_ADDRINFO),
        patch("pywebpush.webpush", side_effect=RuntimeError("down")),
    ):
        assert dispatchers.dispatch_push(rule, Decimal("27.9"), msg).status == "FAILED"

    # Private push endpoint is blocked and the subscription removed
    PushSubscription.objects.all().delete()
    PushSubscription.objects.create(user=user, endpoint="https://127.0.0.1/x", p256dh="k", auth="a")
    blocked = dispatchers.dispatch_push(rule, Decimal("27.9"), msg)
    assert blocked.status == "FAILED" and "blocked endpoint" in blocked.detail
    assert PushSubscription.objects.count() == 0


@pytest.mark.django_db
def test_delivery_log_endpoint(api_client, user_a):
    user, ws, token = user_a
    rule = _make_rule(user, ws)
    AlertDeliveryLog.objects.create(rule=rule, channel="EMAIL", status="SENT", detail="ok")
    rows = api_client.get(f"/api/v1/alerts/rules/{rule.id}/deliveries", **_h(token)).json()
    assert len(rows) == 1 and rows[0]["status"] == "SENT"
