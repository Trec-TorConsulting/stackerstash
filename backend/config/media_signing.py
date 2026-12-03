"""Coarse-bucketed HMAC URL signing and verification for uploaded media assets."""

from __future__ import annotations

import hashlib
import hmac
import re
import time
from pathlib import Path
from urllib.parse import unquote

from django.conf import settings
from django.http import Http404

_BUCKET_SECONDS = 60 * 60
_SIGNED_PATH_RE = re.compile(r"^s/(?P<exp>\d{1,12})/(?P<sig>[0-9a-f]{32})/(?P<rel_path>.+)$")
_WORKSPACE_PATH_RE = re.compile(r"^workspaces/(?P<ws_id>[0-9a-fA-F-]{36})/")
_MEDIA_KEY_CONTEXT = b"stackerstash.media.v2"


class MediaSignatureError(Exception):
    """Raised when a media request lacks a valid, unexpired HMAC signature."""


def _get_media_signing_secrets() -> list[bytes]:
    configured = getattr(settings, "MEDIA_SIGNING_KEYS", None)
    if configured:
        return [
            hmac.new(k.encode("utf-8"), _MEDIA_KEY_CONTEXT, hashlib.sha256).digest()
            for k in configured
        ]
    return [
        hmac.new(
            settings.SECRET_KEY.encode("utf-8"),
            _MEDIA_KEY_CONTEXT,
            hashlib.sha256,
        ).digest()
    ]


def _resolve_path_media_version(rel_path: str) -> int:
    match = _WORKSPACE_PATH_RE.match(rel_path)
    if not match:
        return 1
    from apps.accounts.models import Workspace

    version = (
        Workspace.objects.filter(id=match.group("ws_id"))
        .values_list("media_key_version", flat=True)
        .first()
    )
    if version is None:
        raise Http404("Workspace media not found.")
    return int(version)


def _compute_signature(
    exp: int, rel_path: str, *, version: int = 1, key: bytes | None = None
) -> str:
    msg = f"{exp}:v{version}:{rel_path}".encode()
    signing_key = key if key is not None else _get_media_signing_secrets()[0]
    return hmac.new(signing_key, msg, hashlib.sha256).hexdigest()[:32]


def build_signed_media_url(
    relative_path: str, *, now: int | None = None, ttl_seconds: int | None = None
) -> str:
    """Return a rolling 1-hour-bucket domain-separated HMAC-signed media URL under MEDIA_URL.

    `ttl_seconds` requests a longer-lived URL (e.g. 7 days for marketplace CSV image links); the
    expiry is rounded up to the next hour bucket so the default behavior is unchanged when omitted.
    """
    rel = (relative_path or "").lstrip("/")
    if not rel:
        return ""
    ts = int(now if now is not None else time.time())
    if ttl_seconds is not None and ttl_seconds > 0:
        exp = (((ts + ttl_seconds) // _BUCKET_SECONDS) + 1) * _BUCKET_SECONDS
    else:
        exp = ((ts // _BUCKET_SECONDS) + 2) * _BUCKET_SECONDS
    version = _resolve_path_media_version(rel)
    sig = _compute_signature(exp, rel, version=version)
    prefix = "/" + settings.MEDIA_URL.strip("/")
    return f"{prefix}/s/{exp}/{sig}/{rel}"


def _contains_traversal(raw_path: str) -> bool:
    decoded = unquote(raw_path or "")
    normalized = decoded.replace("\\", "/")
    parts = [part for part in normalized.split("/") if part]
    return ".." in parts or normalized.startswith("/")


def verify_signed_media_path(raw_path: str, *, now: int | None = None) -> str:
    """Validate signature, expiry, and path containment; return safe relative path."""
    if _contains_traversal(raw_path):
        raise Http404("Invalid media path.")

    match = _SIGNED_PATH_RE.match(raw_path)
    if not match:
        raise MediaSignatureError("Signed media URL required.")

    exp = int(match.group("exp"))
    sig = match.group("sig")
    rel_path = match.group("rel_path")

    if _contains_traversal(rel_path):
        raise Http404("Invalid media path.")

    ts = int(now if now is not None else time.time())
    if exp < ts:
        raise MediaSignatureError("Signed media URL has expired.")

    version = _resolve_path_media_version(rel_path)
    if not any(
        hmac.compare_digest(sig, _compute_signature(exp, rel_path, version=version, key=k))
        for k in _get_media_signing_secrets()
    ):
        raise MediaSignatureError("Invalid media signature.")

    media_root = Path(settings.MEDIA_ROOT).resolve()
    candidate = (media_root / rel_path).resolve()
    if not candidate.is_relative_to(media_root):
        raise Http404("Invalid media path.")

    return rel_path
