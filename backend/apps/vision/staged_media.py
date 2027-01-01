"""Short-lived workspace-scoped cache for staged scan images between identify and save."""

from __future__ import annotations

import logging
import re
import uuid

from django.core.cache import cache

logger = logging.getLogger(__name__)

_STAGED_TTL_SECONDS = 900
_VALID_TOKEN_RE = re.compile(r"^[0-9a-f]{32}$")


def _cache_key(workspace_id: str, token: str) -> str:
    return f"vision:staged:{workspace_id}:{token}"


def stage_identify_images(
    workspace_id: str,
    images: list[tuple[bytes, str]],
) -> list[str]:
    """Store raw scan images in cache for up to 15 minutes and return opaque tokens."""
    tokens: list[str] = []
    for raw_bytes, content_type in images:
        if not raw_bytes:
            continue
        token = uuid.uuid4().hex
        try:
            cache.set(
                _cache_key(workspace_id, token),
                (raw_bytes, content_type or "image/jpeg"),
                timeout=_STAGED_TTL_SECONDS,
            )
            tokens.append(token)
        except Exception as exc:
            logger.debug("Skipped staging identify image: %s", exc)
    return tokens


def get_staged_image(workspace_id: str, token: str) -> tuple[bytes, str] | None:
    """Retrieve a staged image for the given workspace, or None if missing/expired."""
    cleaned = str(token or "").strip().lower()
    if not _VALID_TOKEN_RE.match(cleaned):
        return None
    try:
        hit = cache.get(_cache_key(workspace_id, cleaned))
    except Exception:
        return None
    if isinstance(hit, tuple) and len(hit) == 2 and isinstance(hit[0], (bytes, bytearray)):
        return bytes(hit[0]), str(hit[1] or "image/jpeg")
    return None
