from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pytest
from django.conf import settings as django_settings
from django.test import override_settings
from django.utils import timezone

from apps.valuation.models import SpotPriceSnapshot
from config import metrics
from config.celery import _on_celery_task_failure, record_heartbeat_task
from config.public_status import _classify_jobs_status, _classify_spot_status, _combine_status


class _FakeRedis:
    def __init__(self):
        self.kv: dict[str, str] = {}
        self.hashes: dict[str, dict[str, str]] = {}

    def get(self, key: str):
        return self.kv.get(key)

    def set(self, key: str, value: str, ex: int | None = None):
        self.kv[key] = str(value)

    def incr(self, key: str, amount: int = 1):
        self.kv[key] = str(int(self.kv.get(key, 0)) + amount)

    def hincrby(self, name: str, key: str, amount: int = 1):
        bucket = self.hashes.setdefault(name, {})
        bucket[key] = str(int(bucket.get(key, 0)) + amount)

    def hgetall(self, name: str):
        return dict(self.hashes.get(name, {}))

    def pipeline(self, transaction: bool = False):
        return _FakePipe(self)


class _FakePipe:
    def __init__(self, parent: _FakeRedis):
        self.parent = parent
        self.ops: list = []

    def hincrby(self, name: str, key: str, amount: int = 1):
        self.ops.append(("hincrby", name, key, amount))

    def incr(self, key: str, amount: int = 1):
        self.ops.append(("incr", key, amount))

    def execute(self):
        for op in self.ops:
            if op[0] == "hincrby":
                self.parent.hincrby(op[1], op[2], op[3])
            elif op[0] == "incr":
                self.parent.incr(op[1], op[2])


@pytest.mark.django_db
def test_redis_metrics_scrape_and_resilience(client):
    fake = _FakeRedis()
    metrics._local_gauge_cache = None
    SpotPriceSnapshot.objects.create(
        metal_type="GOLD",
        price_usd_per_troy_oz=Decimal("2700.00"),
        source="test",
    )

    with patch("config.metrics._get_metrics_redis", return_value=fake):
        metrics.record_http_request(200, 0.04)
        metrics.record_http_request(503, 1.2)
        metrics.record_celery_failure("apps.valuation.tasks.refresh_spot_prices_task")
        metrics.record_vision_outcome("identified")
        assert record_heartbeat_task() == "ok"
        _on_celery_task_failure(sender=type("T", (), {"name": "demo.task"})())

        resp = client.get("/metrics")
        assert resp.status_code == 200
        body = resp.content.decode("utf-8")
        assert "stackerstash_up 1" in body
        assert "stackerstash_spot_age_seconds" in body
        assert 'stackerstash_http_requests_total{status_class="2xx"} 1' in body
        assert "stackerstash_http_5xx_total 1" in body
        assert 'stackerstash_http_request_duration_seconds_bucket{le="+Inf"} 2' in body
        assert 'stackerstash_celery_task_failures_total{task="demo.task"} 1' in body
        assert 'stackerstash_vision_outcomes_total{outcome="identified"} 1' in body

        # Second call hits Redis cached gauges
        resp2 = client.get("/metrics")
        assert resp2.status_code == 200

    # Redis down -> /metrics still returns 200 and includes fallback comment
    class _BrokenRedis:
        def get(self, *a, **k):
            raise RuntimeError("redis down")

        def set(self, *a, **k):
            raise RuntimeError("redis down")

        def hgetall(self, *a, **k):
            raise RuntimeError("redis down")

        def hincrby(self, *a, **k):
            raise RuntimeError("redis down")

        def pipeline(self, *a, **k):
            raise RuntimeError("redis down")

    with patch("config.metrics._get_metrics_redis", return_value=_BrokenRedis()):
        metrics.record_http_request(200, 0.1)
        metrics.record_celery_failure("x")
        metrics.record_vision_outcome("y")
        metrics.record_jobs_heartbeat()
        assert metrics.get_jobs_heartbeat_age() is None
        down_resp = client.get("/metrics")
        assert down_resp.status_code == 200
        assert "# Redis counters unavailable" in down_resp.content.decode("utf-8")

    # No REDIS_URL -> safe no-ops
    with override_settings(REDIS_URL=""):
        assert metrics._get_metrics_redis() is None
        metrics.record_http_request(200, 0.1)
        metrics.record_celery_failure("x")
        metrics.record_vision_outcome("y")
        metrics.record_jobs_heartbeat()
        assert metrics.get_jobs_heartbeat_age() is None


@pytest.mark.django_db
def test_public_status_endpoint_and_runbook_drill_log(client):
    fake = _FakeRedis()
    SpotPriceSnapshot.objects.all().delete()
    snap = SpotPriceSnapshot.objects.create(
        metal_type="SILVER",
        price_usd_per_troy_oz=Decimal("32.50"),
        source="test",
    )
    SpotPriceSnapshot.objects.filter(id=snap.id).update(
        fetched_at=timezone.now() - timedelta(minutes=5)
    )

    with patch("config.metrics._get_metrics_redis", return_value=fake):
        metrics.record_jobs_heartbeat()
        ok_resp = client.get("/api/v1/public/status")
        assert ok_resp.status_code == 200
        data = ok_resp.json()
        assert data["status"] == "operational"
        assert {c["id"]: c["status"] for c in data["components"]} == {
            "api": "operational",
            "spot_prices": "operational",
            "background_jobs": "operational",
        }
        # Strictly no tenant or user counts
        raw = ok_resp.content.decode("utf-8").lower()
        assert "users_total" not in raw
        assert "items_total" not in raw
        assert "workspaces_total" not in raw

    # Degraded spot age (20 minutes old)
    SpotPriceSnapshot.objects.all().update(fetched_at=timezone.now() - timedelta(minutes=20))
    with patch("config.metrics._get_metrics_redis", return_value=fake):
        deg_resp = client.get("/api/v1/public/status")
        assert deg_resp.status_code == 200
        deg_data = deg_resp.json()
        assert deg_data["status"] == "degraded"
        spot_comp = next(c for c in deg_data["components"] if c["id"] == "spot_prices")
        assert spot_comp["status"] == "degraded"

    # Classification boundary checks
    assert _classify_spot_status(None)[0] == "outage"
    assert _classify_spot_status(100)[0] == "operational"
    assert _classify_spot_status(1200)[0] == "degraded"
    assert _classify_spot_status(4000)[0] == "outage"
    assert _classify_jobs_status(None)[0] == "outage"
    assert _classify_jobs_status(30)[0] == "operational"
    assert _classify_jobs_status(180)[0] == "degraded"
    assert _classify_jobs_status(600)[0] == "outage"
    assert _combine_status(["operational", "outage"]) == "outage"
    assert _combine_status(["operational", "degraded"]) == "degraded"
    assert _combine_status(["operational"]) == "operational"

    # Restore drill log exists in OPERATIONS_RUNBOOK.md with empty table (no fabricated row)
    runbook = (
        Path(django_settings.BASE_DIR).parent / "docs" / "OPERATIONS_RUNBOOK.md"
    ).read_text(encoding="utf-8")
    assert "| Date | Operator | Scope | Result |" in runbook
    assert "pg_restore" in runbook
    table_lines = [
        line.strip()
        for line in runbook.splitlines()
        if line.strip().startswith("|")
    ]
    assert len(table_lines) == 2  # header + separator only, no fabricated success row
