from __future__ import annotations

import hashlib
import logging
from datetime import timedelta
from typing import Any

from django.core.cache import cache
from django.db.models import F, Q
from django.utils import timezone
from PIL import Image

from apps.accounts.models import Workspace
from apps.catalog.image_io import safe_open_image
from apps.vision.models import CertLookupCache, ImageIdentificationCache, PublicCertIdentity

logger = logging.getLogger(__name__)

_CACHE_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 days in Redis hot cache
_DB_CACHE_TTL_DAYS = 30
_DHASH_MAX_HAMMING = 3


def compute_dhash(img_bytes: bytes) -> str:
    """Compute a 64-bit difference hash (16 hex chars) for an image."""
    try:
        img, _ = safe_open_image(img_bytes, draft_max_dimension=256)
        img = img.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
        pixels = list(
            img.get_flattened_data() if hasattr(img, "get_flattened_data") else img.getdata()
        )
        bits = 0
        for row in range(8):
            offset = row * 9
            for col in range(8):
                bits = (bits << 1) | int(pixels[offset + col] > pixels[offset + col + 1])
        return f"{bits:016x}"
    except Exception:
        return ""


def dhash_hamming_distance(a: str, b: str) -> int:
    if not a or not b or len(a) != len(b):
        return 64
    try:
        return (int(a, 16) ^ int(b, 16)).bit_count()
    except ValueError:
        return 64


def compute_images_fingerprint(images: list[tuple[bytes, str]]) -> tuple[str, list[str]]:
    """Return (combined_sha256, per_image_dhashes) for an ordered list of image bytes."""
    h = hashlib.sha256()
    dhashes: list[str] = []
    for raw, _ in images:
        h.update(hashlib.sha256(raw).digest())
        dhashes.append(compute_dhash(raw))
    return h.hexdigest(), dhashes


def lookup_image_cache(
    workspace: Workspace, images: list[tuple[bytes, str]]
) -> dict[str, Any] | None:
    """Look up cached candidate by exact SHA-256 or per-image perceptual dHash tuple."""
    if not images:
        return None
    sha256, dhashes = compute_images_fingerprint(images)
    primary_dhash = dhashes[0] if dhashes else ""
    redis_key = f"vision:idcache:{workspace.id}:{sha256}"
    try:
        cached = cache.get(redis_key)
        if isinstance(cached, dict) and cached.get("parsed_candidate"):
            return cached
    except Exception as exc:
        logger.debug("Redis image cache read skipped: %s", exc)

    now = timezone.now()
    active_q = Q(expires_at__isnull=True) | Q(expires_at__gt=now)
    exact = ImageIdentificationCache.objects.filter(
        active_q, workspace=workspace, sha256=sha256
    ).first()
    if exact and exact.parsed_candidate:
        ImageIdentificationCache.objects.filter(id=exact.id).update(hit_count=F("hit_count") + 1)
        data = {
            "provider_used": exact.provider_used,
            "parsed_candidate": exact.parsed_candidate,
        }
        try:
            cache.set(redis_key, data, _CACHE_TTL_SECONDS)
        except Exception as exc:
            logger.debug("Redis image cache write skipped: %s", exc)
        return data

    if primary_dhash and all(dhashes):
        recent = (
            ImageIdentificationCache.objects.filter(
                active_q, workspace=workspace, image_count=len(images)
            )
            .exclude(dhash="")
            .order_by("-updated_at")[:50]
        )
        for entry in recent:
            cand = entry.parsed_candidate or {}
            if cand.get("category") in {"PAPER", "SLAB"}:
                continue
            entry_dhashes = entry.dhashes if isinstance(entry.dhashes, list) and entry.dhashes else []
            if entry_dhashes:
                if len(entry_dhashes) != len(dhashes):
                    continue
                if all(
                    dhash_hamming_distance(a, b) <= _DHASH_MAX_HAMMING
                    for a, b in zip(dhashes, entry_dhashes, strict=True)
                ):
                    ImageIdentificationCache.objects.filter(id=entry.id).update(
                        hit_count=F("hit_count") + 1
                    )
                    return {
                        "provider_used": entry.provider_used,
                        "parsed_candidate": entry.parsed_candidate,
                    }
            elif len(images) == 1 and dhash_hamming_distance(primary_dhash, entry.dhash) <= _DHASH_MAX_HAMMING:
                ImageIdentificationCache.objects.filter(id=entry.id).update(
                    hit_count=F("hit_count") + 1
                )
                return {
                    "provider_used": entry.provider_used,
                    "parsed_candidate": entry.parsed_candidate,
                }
    return None


def store_image_cache(
    workspace: Workspace,
    images: list[tuple[bytes, str]],
    provider_used: str,
    parsed_candidate: dict[str, Any],
) -> None:
    if not images or not parsed_candidate:
        return
    sha256, dhashes = compute_images_fingerprint(images)
    primary_dhash = dhashes[0] if dhashes else ""
    expires_at = timezone.now() + timedelta(days=_DB_CACHE_TTL_DAYS)
    ImageIdentificationCache.objects.update_or_create(
        workspace=workspace,
        sha256=sha256,
        defaults={
            "dhash": primary_dhash,
            "dhashes": dhashes,
            "image_count": len(images),
            "provider_used": provider_used,
            "parsed_candidate": parsed_candidate,
            "expires_at": expires_at,
        },
    )
    redis_key = f"vision:idcache:{workspace.id}:{sha256}"
    try:
        cache.set(
            redis_key,
            {"provider_used": provider_used, "parsed_candidate": parsed_candidate},
            _CACHE_TTL_SECONDS,
        )
    except Exception as exc:
        logger.debug("Redis image cache store skipped: %s", exc)


def _cert_redis_key(svc: str, num: str, workspace_id: Any = None) -> str:
    ws_part = str(workspace_id) if workspace_id else "global"
    digest = hashlib.sha256(f"{ws_part}:{svc}:{num}".encode()).hexdigest()[:32]
    return f"vision:certcache:{ws_part}:{svc}:{digest}"


def lookup_cert_cache(
    grading_service: str,
    cert_number: str,
    workspace: Workspace | None = None,
) -> dict[str, Any] | None:
    svc = (grading_service or "").strip().upper()
    num = (cert_number or "").strip()
    if workspace is None or not svc or svc == "NONE" or not num:
        return None
    ws_id = workspace.id
    redis_key = _cert_redis_key(svc, num, ws_id)
    try:
        cached = cache.get(redis_key)
        if isinstance(cached, dict) and cached:
            return cached
    except Exception as exc:
        logger.debug("Redis cert cache read skipped: %s", exc)

    try:
        now = timezone.now()
        row = CertLookupCache.objects.filter(
            Q(expires_at__isnull=True) | Q(expires_at__gt=now),
            workspace=workspace,
            grading_service=svc,
            cert_number=num,
        ).first()
    except Exception:
        row = None
    vault_payload = row.payload if row and row.payload else None
    if vault_payload:
        try:
            cache.set(redis_key, vault_payload, _CACHE_TTL_SECONDS)
        except Exception as exc:
            logger.debug("Redis cert cache fill skipped: %s", exc)
    public_payload = lookup_public_cert_identity(svc, num)
    if vault_payload and public_payload:
        merged = dict(public_payload)
        merged.update(vault_payload)
        return merged
    return vault_payload or public_payload


def store_cert_cache(
    grading_service: str,
    cert_number: str,
    payload: dict[str, Any],
    source: str = "CERT_LOOKUP",
    workspace: Workspace | None = None,
) -> None:
    svc = (grading_service or "").strip().upper()
    num = (cert_number or "").strip()
    if workspace is None or not svc or svc == "NONE" or not num or not payload:
        return
    ws_id = workspace.id
    try:
        CertLookupCache.objects.update_or_create(
            workspace=workspace,
            grading_service=svc,
            cert_number=num,
            defaults={
                "payload": payload,
                "source": source,
                "expires_at": timezone.now() + timedelta(days=_DB_CACHE_TTL_DAYS),
            },
        )
    except Exception as exc:
        logger.debug("DB cert cache write skipped: %s", exc)
    redis_key = _cert_redis_key(svc, num, ws_id)
    try:
        cache.set(redis_key, payload, _CACHE_TTL_SECONDS)
    except Exception as exc:
        logger.debug("Redis cert cache store skipped: %s", exc)
    if svc != "NUMISTA":
        store_public_cert_identity(svc, num, payload)


def extract_public_cert_identity(payload: dict[str, Any]) -> dict[str, Any] | None:
    """Copy only public identity fields. Prices and raw provider bodies stay out."""
    if not isinstance(payload, dict):
        return None
    specs = payload.get("specs") if isinstance(payload.get("specs"), dict) else {}
    raw = payload.get("raw") if isinstance(payload.get("raw"), dict) else {}
    catalog = specs.get("catalog_numbers") if isinstance(specs.get("catalog_numbers"), dict) else {}
    identity = {
        "grade": str(payload.get("grade") or raw.get("Grade") or raw.get("GradeName") or "")[:32],
        "designation": str(payload.get("designation") or raw.get("Designation") or "")[:64],
        "year": str(payload.get("year") or raw.get("Year") or "")[:16],
        "denomination": str(payload.get("denomination") or raw.get("Denomination") or "")[:64],
        "title": str(payload.get("title") or raw.get("Name") or raw.get("Title") or raw.get("CoinName") or "")[:200],
        "mint_mark": str(specs.get("mint_mark") or raw.get("MintMark") or "")[:16],
        "catalog_numbers": {str(k): str(v) for k, v in catalog.items() if v not in (None, "")},
    }
    identity = {key: value for key, value in identity.items() if value not in ("", {}, None)}
    if not identity.get("grade") and not identity.get("title"):
        return None
    return identity


def store_public_cert_identity(grading_service: str, cert_number: str, payload: dict[str, Any]) -> None:
    identity = extract_public_cert_identity(payload)
    if not identity:
        return
    PublicCertIdentity.objects.update_or_create(
        grading_service=grading_service,
        cert_number=cert_number,
        defaults={
            "grade": identity.get("grade", ""),
            "designation": identity.get("designation", ""),
            "year": identity.get("year", ""),
            "denomination": identity.get("denomination", ""),
            "title": identity.get("title", ""),
            "mint_mark": identity.get("mint_mark", ""),
            "catalog_numbers": identity.get("catalog_numbers") or {},
            "expires_at": timezone.now() + timedelta(days=30),
        },
    )
    try:
        cache.set(
            f"vision:certidentity:{grading_service}:{cert_number}",
            identity,
            _CACHE_TTL_SECONDS,
        )
    except Exception as exc:
        logger.debug("Redis public cert identity store skipped: %s", exc)


def lookup_public_cert_identity(grading_service: str, cert_number: str) -> dict[str, Any] | None:
    redis_key = f"vision:certidentity:{grading_service}:{cert_number}"
    try:
        cached = cache.get(redis_key)
        if isinstance(cached, dict) and cached:
            return cached
    except Exception as exc:
        logger.debug("Redis public cert identity read skipped: %s", exc)
    row = (
        PublicCertIdentity.objects.filter(
            grading_service=grading_service,
            cert_number=cert_number,
            expires_at__gt=timezone.now(),
        )
        .first()
    )
    if row is None:
        return None
    identity = {
        "grade": row.grade,
        "designation": row.designation,
        "year": row.year,
        "denomination": row.denomination,
        "title": row.title,
        "mint_mark": row.mint_mark,
        "catalog_numbers": row.catalog_numbers or {},
    }
    identity = {key: value for key, value in identity.items() if value not in ("", {}, None)}
    try:
        cache.set(redis_key, identity, _CACHE_TTL_SECONDS)
    except Exception as exc:
        logger.debug("Redis public cert identity fill skipped: %s", exc)
    return identity or None
