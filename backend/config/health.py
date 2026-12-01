from __future__ import annotations

import logging
import threading
import time

from django.conf import settings
from django.db import connection
from django.http import HttpRequest, JsonResponse

logger = logging.getLogger(__name__)

_READYZ_CACHE_TTL = 2.0
_readyz_lock = threading.Lock()
_readyz_cached_at = 0.0
_readyz_cached_ok = False
_redis_pools: dict[str, object] = {}


def _get_redis_pool(redis_url: str):
    import redis

    pool = _redis_pools.get(redis_url)
    if pool is None:
        pool = redis.ConnectionPool.from_url(
            redis_url,
            max_connections=5,
            socket_connect_timeout=2,
            socket_timeout=2,
        )
        _redis_pools[redis_url] = pool
    return pool


def check_db_health() -> tuple[bool, str | None]:
    """Return (healthy, error_detail) for the primary database connection."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        return True, None
    except Exception as exc:
        return False, str(exc)


def check_redis_health() -> tuple[bool, str | None]:
    """Return (healthy, error_detail) by pinging the configured Redis instance."""
    redis_url = getattr(settings, "REDIS_URL", "")
    if not redis_url:
        return False, "REDIS_URL is not configured."
    try:
        import redis

        client = redis.Redis(connection_pool=_get_redis_pool(redis_url))
        client.ping()
        return True, None
    except Exception as exc:
        return False, str(exc)


def _no_store(resp: JsonResponse) -> JsonResponse:
    resp["Cache-Control"] = "no-store"
    return resp


def healthz(request: HttpRequest) -> JsonResponse:
    """Liveness probe: confirms the Django process is responsive."""
    return _no_store(JsonResponse({"status": "ok"}))


def readyz(request: HttpRequest) -> JsonResponse:
    """Readiness probe: confirms database and configured Redis connectivity without leaking details."""
    global _readyz_cached_at, _readyz_cached_ok
    now = time.monotonic()
    ttl = float(getattr(settings, "READYZ_CACHE_TTL", 0.0))
    with _readyz_lock:
        if ttl > 0 and now - _readyz_cached_at < ttl and _readyz_cached_ok:
            return _no_store(JsonResponse({"status": "ready"}))

        db_ok, db_err = check_db_health()
        if not db_ok:
            logger.warning("Readiness DB check failed: %s", db_err)
            _readyz_cached_at = 0.0
            _readyz_cached_ok = False
            return _no_store(
                JsonResponse({"status": "error", "detail": "service unavailable"}, status=503)
            )

        if getattr(settings, "READY_CHECK_REDIS", False):
            redis_ok, redis_err = check_redis_health()
            if not redis_ok:
                logger.warning("Readiness Redis check failed: %s", redis_err)
                _readyz_cached_at = 0.0
                _readyz_cached_ok = False
                return _no_store(
                    JsonResponse({"status": "error", "detail": "service unavailable"}, status=503)
                )

        _readyz_cached_at = now
        _readyz_cached_ok = True
    return _no_store(JsonResponse({"status": "ready"}))
