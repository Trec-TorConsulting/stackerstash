"""Ninja authentication for Bearer `ss_live_…` API keys + per-key RPM limiting."""

from __future__ import annotations

import hashlib
import time
from typing import Any

from django.core.cache import cache
from django.http import HttpRequest
from ninja.errors import HttpError
from ninja.security import HttpBearer

from apps.accounts.models import PlanTier, require_tier, tier_includes

from .models import ALL_SCOPES, WRITE_SCOPES, ApiKey, hash_api_key_secret

CACHE_PREFIX = "apikey_rpm:"


def parse_bearer_key(raw: str) -> tuple[str, str] | None:
    """Split `ss_live_<prefix>_<secret>` → (prefix, secret)."""
    token = (raw or "").strip()
    if not token.startswith("ss_live_"):
        return None
    rest = token[len("ss_live_") :]
    if "_" not in rest:
        return None
    prefix, secret = rest.split("_", 1)
    if len(prefix) != 8 or not secret:
        return None
    return prefix, secret


def enforce_api_key_rate_limit(key: ApiKey) -> None:
    bucket = int(time.time() // 60)
    cache_key = f"{CACHE_PREFIX}{key.id}:{bucket}"
    count = cache.get(cache_key)
    if count is None:
        cache.set(cache_key, 1, timeout=120)
        return
    if int(count) >= int(key.rate_limit_rpm or 60):
        raise HttpError(429, "API key rate limit exceeded.")
    try:
        cache.incr(cache_key)
    except ValueError:
        cache.set(cache_key, int(count) + 1, timeout=120)


def require_api_scope(request: HttpRequest, scope: str) -> ApiKey:
    key: ApiKey | None = getattr(request, "api_key", None)
    if key is None:
        raise HttpError(401, "API key required.")
    if scope not in ALL_SCOPES:
        raise HttpError(400, f"Unknown scope '{scope}'.")
    if not key.has_scope(scope):
        raise HttpError(403, "INSUFFICIENT_SCOPE")
    if scope in WRITE_SCOPES:
        owner = key.workspace.owner
        ent = require_tier(owner, PlanTier.DEALER_PRO, feature="API write scopes")
        if not tier_includes(ent["tier"], PlanTier.DEALER_PRO):
            raise HttpError(402, "Write API scopes require Dealer Pro.")
    return key


class ApiKeyAuth(HttpBearer):
    """Authenticate `Authorization: Bearer ss_live_…` and bind workspace + ApiKey on the request."""

    def authenticate(self, request: HttpRequest, token: str) -> Any:
        parsed = parse_bearer_key(token)
        if parsed is None:
            return None
        prefix, secret = parsed
        digest = hash_api_key_secret(secret)
        key = (
            ApiKey.objects.select_related("workspace", "workspace__owner")
            .filter(key_prefix=prefix, key_hash=digest, revoked_at__isnull=True)
            .first()
        )
        if key is None:
            # Constant-time-ish compare against a dummy hash to avoid prefix oracle timing.
            hashlib.sha256(secret.encode()).hexdigest()
            return None
        enforce_api_key_rate_limit(key)
        key.touch_used()
        request.api_key = key  # type: ignore[attr-defined]
        request.workspace = key.workspace  # type: ignore[attr-defined]
        request.user = key.workspace.owner  # type: ignore[attr-defined]
        return key
