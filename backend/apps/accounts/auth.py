from __future__ import annotations

import hashlib
import hmac
import ipaddress
import logging
import time
import uuid
from typing import Any

import jwt
from django.conf import settings
from django.core.cache import cache
from django.db.models import Case, IntegerField, Value, When
from django.http import HttpRequest
from ninja.errors import HttpError
from ninja.security import HttpBearer

from .models import User, Workspace, WorkspaceMembership

_REDIS_INCR_LUA = """
local current = redis.call('INCR', KEYS[1])
if current == 1 then
    redis.call('EXPIRE', KEYS[1], tonumber(ARGV[1]))
end
return current
"""


class RateLimitExceeded(Exception):
    """Raised when a client exceeds a rate-limit bucket; carries Retry-After seconds."""

    def __init__(self, retry_after: int, detail: str = "Too many attempts. Please wait and try again.") -> None:
        super().__init__(detail)
        self.retry_after = max(1, int(retry_after))
        self.detail = detail


def _is_trusted_proxy(raw_ip: str) -> bool:
    try:
        ip = ipaddress.ip_address((raw_ip or "").strip())
    except ValueError:
        return False
    cidrs = getattr(settings, "TRUSTED_PROXY_CIDRS", ())
    return any(ip in net for net in cidrs)


def get_client_ip(request: HttpRequest) -> str:
    """Extract the rightmost untrusted client IP using TRUSTED_PROXY_CIDRS."""
    meta = getattr(request, "META", None) or {}
    remote_addr = (meta.get("REMOTE_ADDR") or "").strip()
    if not remote_addr or not _is_trusted_proxy(remote_addr):
        return remote_addr or "unknown"

    forwarded = meta.get("HTTP_X_FORWARDED_FOR") or ""
    if not forwarded:
        return remote_addr

    hops = [h.strip() for h in forwarded.split(",") if h.strip()]
    for hop in reversed(hops):
        try:
            ipaddress.ip_address(hop)
        except ValueError:
            continue
        if not _is_trusted_proxy(hop):
            return hop
    return hops[0] if hops else remote_addr


def _atomic_incr(cache_key: str, window: int) -> int:
    # Use native Redis Lua script when django RedisCache client is available
    raw_client = getattr(cache, "_cache", None)
    if raw_client is not None and hasattr(raw_client, "get_client"):
        try:
            client = raw_client.get_client(write=True)
            if hasattr(client, "eval"):
                return int(client.eval(_REDIS_INCR_LUA, 1, cache_key, int(window)))
        except Exception as exc:
            logging.getLogger(__name__).debug("Redis Lua rate limit fallback: %s", exc)
    if cache.add(cache_key, 1, timeout=window):
        return 1
    try:
        return int(cache.incr(cache_key))
    except ValueError:
        cache.set(cache_key, 1, timeout=window)
        return 1


def enforce_rate_limit(
    request: HttpRequest,
    scope: str,
    *,
    identifier: str = "",
    limit: int | None = None,
    window_seconds: int | None = None,
) -> None:
    """Enforce atomic dual-bucket (IP + account identifier) rate limits with Retry-After."""
    max_attempts = (
        limit
        if limit is not None
        else int(getattr(settings, "AUTH_RATE_LIMIT_MAX_ATTEMPTS", 20))
    )
    window = (
        window_seconds
        if window_seconds is not None
        else int(getattr(settings, "AUTH_RATE_LIMIT_WINDOW_SECONDS", 60))
    )
    client_ip = get_client_ip(request)
    ip_digest = hashlib.sha256(f"{scope}:ip:{client_ip}".encode()).hexdigest()[:32]
    if _atomic_incr(f"ratelimit:{scope}:ip:{ip_digest}", window) > max_attempts:
        raise RateLimitExceeded(window)

    ident = (identifier or "").strip().lower()
    if ident:
        acct_digest = hashlib.sha256(f"{scope}:acct:{ident}".encode()).hexdigest()[:32]
        if _atomic_incr(f"ratelimit:{scope}:acct:{acct_digest}", window) > max_attempts:
            raise RateLimitExceeded(window)


def _get_jwt_signing_keys() -> list[tuple[str, str]]:
    keys = getattr(settings, "JWT_SIGNING_KEYS", None)
    if keys:
        return list(keys)
    return [("default", settings.SECRET_KEY)]


def issue_access_token(
    user: User,
    *,
    amr: list[str] | None = None,
    sid: str | None = None,
) -> str:
    """Issue a short-lived HS256 access JWT bound to user.token_version."""
    now = int(time.time())
    kid, signing_key = _get_jwt_signing_keys()[0]
    payload: dict[str, Any] = {
        "sub": str(user.id),
        "email": user.email,
        "jti": str(uuid.uuid4()),
        "iss": getattr(settings, "JWT_ISSUER", "stackerstash"),
        "aud": getattr(settings, "JWT_AUDIENCE", "stackerstash-api"),
        "nbf": now,
        "iat": now,
        "exp": now + settings.JWT_ACCESS_TTL_SECONDS,
        "typ": "access",
        "ver": str(user.token_version),
        "amr": amr or ["pwd"],
    }
    if sid:
        payload["sid"] = str(sid)
    return jwt.encode(payload, signing_key, algorithm="HS256", headers={"kid": kid})


def issue_mfa_pending_token(user: User) -> str:
    """Issue a 5-minute MFA challenge token prior to full session issuance."""
    now = int(time.time())
    kid, signing_key = _get_jwt_signing_keys()[0]
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "jti": str(uuid.uuid4()),
        "iss": getattr(settings, "JWT_ISSUER", "stackerstash"),
        "aud": getattr(settings, "JWT_AUDIENCE", "stackerstash-api"),
        "nbf": now,
        "iat": now,
        "exp": now + 300,
        "typ": "mfa_pending",
        "ver": str(user.token_version),
        "amr": ["pwd"],
    }
    return jwt.encode(payload, signing_key, algorithm="HS256", headers={"kid": kid})


def issue_step_up_token(user: User, *, method: str = "pwd") -> str:
    """Issue a 5-minute step-up reauthentication token for sensitive account actions."""
    now = int(time.time())
    ttl = int(getattr(settings, "STEP_UP_TTL_SECONDS", 300))
    kid, signing_key = _get_jwt_signing_keys()[0]
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "jti": str(uuid.uuid4()),
        "iss": getattr(settings, "JWT_ISSUER", "stackerstash"),
        "aud": getattr(settings, "JWT_AUDIENCE", "stackerstash-api"),
        "nbf": now,
        "iat": now,
        "exp": now + ttl,
        "typ": "step_up",
        "ver": str(user.token_version),
        "amr": [method],
    }
    return jwt.encode(payload, signing_key, algorithm="HS256", headers={"kid": kid})


def verify_step_up_token(user: User, token: str) -> bool:
    """Verify a short-lived step-up token belongs to `user` and matches their token_version."""
    if not token:
        return False
    claims = decode_access_token(token, expected_typ="step_up")
    if not claims:
        return False
    return str(claims.get("sub", "")) == str(user.id) and str(claims.get("ver", "")) == str(
        user.token_version
    )


def decode_access_token(token: str, *, expected_typ: str = "access") -> dict[str, Any] | None:
    """Decode and validate an HS256 JWT against configured signing keys and strict claims."""
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError:
        return None
    kid = header.get("kid")
    keys = _get_jwt_signing_keys()
    candidate_keys = [sec for k, sec in keys if k == kid] if kid else []
    if not candidate_keys:
        candidate_keys = [sec for _, sec in keys]

    issuer = getattr(settings, "JWT_ISSUER", "stackerstash")
    audience = getattr(settings, "JWT_AUDIENCE", "stackerstash-api")
    for signing_key in candidate_keys:
        try:
            payload = jwt.decode(
                token,
                signing_key,
                algorithms=["HS256"],
                issuer=issuer,
                audience=audience,
                options={
                    "require": ["exp", "iat", "sub", "jti", "iss", "aud", "nbf", "typ", "ver"],
                },
            )
            if payload.get("typ") != expected_typ:
                return None
            return payload
        except jwt.PyJWTError:
            continue
    return None


def resolve_user_membership(
    user: User, workspace_id: str | None = None
) -> WorkspaceMembership | None:
    """Return the matching WorkspaceMembership for `user`, preferring owned default vaults."""
    memberships = WorkspaceMembership.objects.select_related(
        "workspace", "workspace__owner"
    ).filter(user=user)
    if workspace_id:
        return memberships.filter(workspace_id=workspace_id).first()
    return (
        memberships.annotate(
            is_owner_priority=Case(
                When(workspace__owner=user, then=Value(0)),
                default=Value(1),
                output_field=IntegerField(),
            )
        )
        .order_by("is_owner_priority", "-workspace__is_default", "created_at")
        .first()
    )


def resolve_user_workspace(user: User, workspace_id: str | None = None) -> Workspace | None:
    """Return the requested workspace if the user is a member, else their default workspace."""
    membership = resolve_user_membership(user, workspace_id)
    return membership.workspace if membership else None


def get_request_workspace_role(request: HttpRequest) -> str:
    """Resolve the active workspace role from the request context or membership lookup."""
    cached = getattr(request, "workspace_role", None)
    if cached:
        return cached
    workspace = getattr(request, "workspace", None)
    user = getattr(request, "user", None)
    if workspace is not None and user is not None:
        if getattr(workspace, "owner_id", None) == getattr(user, "id", None):
            return WorkspaceMembership.Role.OWNER
        membership = WorkspaceMembership.objects.filter(
            workspace=workspace, user=user
        ).first()
        if membership:
            return membership.role
    return WorkspaceMembership.Role.VIEWER


def require_editor(request: HttpRequest) -> str:
    """Ensure the caller holds OWNER or EDITOR permission in the active workspace."""
    role = get_request_workspace_role(request)
    if role not in {WorkspaceMembership.Role.OWNER, WorkspaceMembership.Role.EDITOR}:
        raise HttpError(403, "Editor or Owner access required in this vault.")
    return role


def require_owner(request: HttpRequest) -> str:
    """Ensure the caller is the OWNER of the active workspace."""
    role = get_request_workspace_role(request)
    if role != WorkspaceMembership.Role.OWNER:
        raise HttpError(403, "Owner access required for this vault.")
    return role


class JWTUserAuth(HttpBearer):
    """Bearer JWT authentication that binds `request.user` and `request.token_amr` without requiring a workspace."""

    def authenticate(self, request: HttpRequest, token: str) -> User | None:
        payload = decode_access_token(token, expected_typ="access")
        if not payload or "sub" not in payload:
            return None
        user = User.objects.filter(id=payload["sub"], is_active=True).first()
        if not user:
            return None
        token_ver = str(payload.get("ver") or "")
        if not token_ver or not hmac.compare_digest(token_ver, str(user.token_version)):
            return None
        request.user = user
        request.token_amr = list(payload.get("amr") or ["pwd"])  # type: ignore[attr-defined]
        request.token_sid = str(payload.get("sid") or "")  # type: ignore[attr-defined]
        return user


class WorkspaceAuth(JWTUserAuth):
    """Bearer JWT authentication that binds `request.user`, `request.workspace`, and role."""

    def authenticate(self, request: HttpRequest, token: str) -> User | None:
        user = super().authenticate(request, token)
        if user is None:
            return None

        requested_ws_id = (request.headers.get("X-Workspace-Id") or "").strip()
        if requested_ws_id:
            try:
                parsed_ws_id = str(uuid.UUID(requested_ws_id))
            except ValueError as exc:
                raise HttpError(400, "Invalid X-Workspace-Id header.") from exc
            membership = resolve_user_membership(user, parsed_ws_id)
            if membership is None:
                raise HttpError(403, "Workspace access denied or vault unavailable.")
        else:
            membership = resolve_user_membership(user, None)
            if membership is None:
                return None

        workspace = membership.workspace
        effective_role = (
            WorkspaceMembership.Role.OWNER
            if workspace.owner_id == user.id
            else membership.role
        )
        request.workspace = workspace  # type: ignore[attr-defined]
        request.workspace_membership = membership  # type: ignore[attr-defined]
        request.workspace_role = effective_role  # type: ignore[attr-defined]
        return user
