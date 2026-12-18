from __future__ import annotations

import json
import logging
import time
from typing import Any

from django.conf import settings
from django.http import HttpResponse
from django.utils import timezone

logger = logging.getLogger(__name__)

DURATION_BUCKETS: tuple[float, ...] = (0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)
GAUGE_CACHE_TTL_SECONDS = 15
JOBS_HEARTBEAT_KEY = "metrics:jobs_heartbeat"
JOBS_HEARTBEAT_TTL_SECONDS = 300

_metrics_redis_pool: dict[str, Any] = {}
_local_gauge_cache: tuple[float, tuple[int, int, int]] | None = None


def _get_metrics_redis():
    url = (getattr(settings, "REDIS_URL", "") or "").strip()
    if not url:
        return None
    try:
        import redis

        pool = _metrics_redis_pool.get(url)
        if pool is None:
            pool = redis.ConnectionPool.from_url(
                url,
                socket_connect_timeout=0.5,
                socket_timeout=0.5,
                max_connections=4,
            )
            _metrics_redis_pool[url] = pool
        return redis.Redis(connection_pool=pool, decode_responses=True)
    except Exception:
        return None


def record_http_request(status_code: int, duration_seconds: float) -> None:
    client = _get_metrics_redis()
    if client is None:
        return
    status_class = f"{int(status_code) // 100}xx"
    try:
        pipe = client.pipeline(transaction=False)
        pipe.hincrby("metrics:http:requests", status_class, 1)
        if status_code >= 500:
            pipe.incr("metrics:http:5xx", 1)
        for bound in DURATION_BUCKETS:
            if duration_seconds <= bound:
                pipe.hincrby("metrics:http:duration_bucket", str(bound), 1)
        pipe.hincrby("metrics:http:duration_bucket", "+Inf", 1)
        pipe.execute()
    except Exception:
        return


def record_celery_failure(task_name: str) -> None:
    client = _get_metrics_redis()
    if client is None:
        return
    safe_name = (task_name or "unknown").replace('"', "").replace("\n", "")[:120]
    try:
        client.hincrby("metrics:celery:failures", safe_name, 1)
    except Exception:
        return


def record_vision_outcome(outcome: str) -> None:
    client = _get_metrics_redis()
    if client is None:
        return
    safe_outcome = (outcome or "unknown").replace('"', "").replace("\n", "")[:64]
    try:
        client.hincrby("metrics:vision:outcomes", safe_outcome, 1)
    except Exception:
        return


def record_image_event(event: str, amount: int = 1) -> None:
    """Increment an image-pipeline counter (variant generation, media serves by tier, 304s)."""
    client = _get_metrics_redis()
    if client is None:
        return
    safe = (event or "unknown").replace('"', "").replace("\n", "")[:64]
    try:
        client.hincrby("metrics:image:events", safe, int(amount))
    except Exception:
        return


def record_variant_result(ok: bool) -> None:
    record_image_event("variant_generation_ok" if ok else "variant_generation_failed")


def record_jobs_heartbeat(now_ts: float | None = None) -> None:
    client = _get_metrics_redis()
    if client is None:
        return
    ts = time.time() if now_ts is None else float(now_ts)
    try:
        client.set(JOBS_HEARTBEAT_KEY, f"{ts:.3f}", ex=JOBS_HEARTBEAT_TTL_SECONDS)
    except Exception:
        return


def get_jobs_heartbeat_age() -> float | None:
    client = _get_metrics_redis()
    if client is None:
        return None
    try:
        raw = client.get(JOBS_HEARTBEAT_KEY)
        if not raw:
            return None
        return max(0.0, time.time() - float(raw))
    except Exception:
        return None


def get_latest_spot_age_seconds() -> float | None:
    from apps.valuation.models import SpotPriceSnapshot

    latest_fetched_at = (
        SpotPriceSnapshot.objects.order_by("-fetched_at").values_list("fetched_at", flat=True).first()
    )
    if latest_fetched_at is None:
        return None
    return max(0.0, (timezone.now() - latest_fetched_at).total_seconds())


def get_cached_inventory_gauges() -> tuple[int, int, int]:
    global _local_gauge_cache
    now_mono = time.monotonic()
    client = _get_metrics_redis()
    if client is not None:
        try:
            cached = client.get("metrics:inventory_gauges")
            if cached:
                parsed = json.loads(cached)
                return int(parsed[0]), int(parsed[1]), int(parsed[2])
        except Exception as exc:
            logger.debug("Redis gauge cache read skipped: %s", exc)
    if _local_gauge_cache is not None and (now_mono - _local_gauge_cache[0]) < GAUGE_CACHE_TTL_SECONDS:
        return _local_gauge_cache[1]

    from apps.accounts.models import User, Workspace
    from apps.catalog.models import CollectionItem

    counts = (User.objects.count(), Workspace.objects.count(), CollectionItem.objects.count())
    _local_gauge_cache = (now_mono, counts)
    if client is not None:
        try:
            client.set("metrics:inventory_gauges", json.dumps(list(counts)), ex=GAUGE_CACHE_TTL_SECONDS)
        except Exception as exc:
            logger.debug("Redis gauge cache write skipped: %s", exc)
    return counts


def metrics_view(request):
    """Internal Prometheus text exposition endpoint (excluded from public HTTPRoute ingress)."""
    users_count, workspaces_count, items_count = get_cached_inventory_gauges()
    spot_age = get_latest_spot_age_seconds()

    lines = [
        "# HELP stackerstash_up Service availability gauge",
        "# TYPE stackerstash_up gauge",
        "stackerstash_up 1",
        "# HELP stackerstash_users_total Total registered users",
        "# TYPE stackerstash_users_total gauge",
        f"stackerstash_users_total {users_count}",
        "# HELP stackerstash_workspaces_total Total collector workspaces",
        "# TYPE stackerstash_workspaces_total gauge",
        f"stackerstash_workspaces_total {workspaces_count}",
        "# HELP stackerstash_items_total Total catalog items",
        "# TYPE stackerstash_items_total gauge",
        f"stackerstash_items_total {items_count}",
    ]

    if spot_age is not None:
        lines.extend(
            [
                "# HELP stackerstash_spot_age_seconds Age in seconds of newest spot price snapshot",
                "# TYPE stackerstash_spot_age_seconds gauge",
                f"stackerstash_spot_age_seconds {spot_age:.2f}",
            ]
        )

    client = _get_metrics_redis()
    redis_ok = False
    http_requests: dict[str, str] = {}
    http_5xx = 0
    duration_buckets: dict[str, str] = {}
    celery_failures: dict[str, str] = {}
    vision_outcomes: dict[str, str] = {}
    image_events: dict[str, str] = {}
    if client is not None:
        try:
            http_requests = client.hgetall("metrics:http:requests") or {}
            http_5xx = int(client.get("metrics:http:5xx") or 0)
            duration_buckets = client.hgetall("metrics:http:duration_bucket") or {}
            celery_failures = client.hgetall("metrics:celery:failures") or {}
            vision_outcomes = client.hgetall("metrics:vision:outcomes") or {}
            image_events = client.hgetall("metrics:image:events") or {}
            redis_ok = True
        except Exception:
            redis_ok = False

    if not redis_ok:
        lines.append("# Redis counters unavailable")
    else:
        lines.extend(
            [
                "# HELP stackerstash_http_requests_total HTTP requests by status class",
                "# TYPE stackerstash_http_requests_total counter",
            ]
        )
        for status_class, val in sorted(http_requests.items()):
            lines.append(
                f'stackerstash_http_requests_total{{status_class="{status_class}"}} {int(val)}'
            )
        lines.extend(
            [
                "# HELP stackerstash_http_5xx_total Total HTTP 5xx responses",
                "# TYPE stackerstash_http_5xx_total counter",
                f"stackerstash_http_5xx_total {http_5xx}",
                "# HELP stackerstash_http_request_duration_seconds_bucket HTTP request latency buckets",
                "# TYPE stackerstash_http_request_duration_seconds_bucket counter",
            ]
        )
        for bound in [*(str(b) for b in DURATION_BUCKETS), "+Inf"]:
            lines.append(
                f'stackerstash_http_request_duration_seconds_bucket{{le="{bound}"}} '
                f"{int(duration_buckets.get(bound, 0))}"
            )
        lines.extend(
            [
                "# HELP stackerstash_celery_task_failures_total Failed Celery tasks by task name",
                "# TYPE stackerstash_celery_task_failures_total counter",
            ]
        )
        for task_name, val in sorted(celery_failures.items()):
            lines.append(
                f'stackerstash_celery_task_failures_total{{task="{task_name}"}} {int(val)}'
            )
        lines.extend(
            [
                "# HELP stackerstash_vision_outcomes_total Vision identification outcomes",
                "# TYPE stackerstash_vision_outcomes_total counter",
            ]
        )
        for outcome, val in sorted(vision_outcomes.items()):
            lines.append(
                f'stackerstash_vision_outcomes_total{{outcome="{outcome}"}} {int(val)}'
            )
        lines.extend(
            [
                "# HELP stackerstash_image_events_total Image pipeline events (variant generation, media serves by tier, 304 cache validations, variant bytes)",
                "# TYPE stackerstash_image_events_total counter",
            ]
        )
        for event, val in sorted(image_events.items()):
            lines.append(f'stackerstash_image_events_total{{event="{event}"}} {int(val)}')

    return HttpResponse(
        "\n".join(lines) + "\n",
        content_type="text/plain; version=0.0.4; charset=utf-8",
    )
