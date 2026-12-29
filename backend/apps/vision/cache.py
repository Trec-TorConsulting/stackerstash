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
_NOT_FOUND_REDIS_TTL_SECONDS = 60 * 60 * 6  # 6 hours in Redis for NOT_FOUND
_DB_CACHE_TTL_DAYS = 30
_NOT_FOUND_DB_TTL_HOURS = 24
_PRICE_FRESHNESS_DAYS = 7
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
    from apps.catalog.corpus_views import get_current_corpus_bundle_version

    bundle_ver = get_current_corpus_bundle_version()
    sha256, dhashes = compute_images_fingerprint(images)
    primary_dhash = dhashes[0] if dhashes else ""
    redis_key = f"vision:idcache:{bundle_ver}:{workspace.id}:{sha256}"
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
    if exact and exact.parsed_candidate and exact.parsed_candidate.get("_corpus_bundle_version") == bundle_ver:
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
            if cand.get("_corpus_bundle_version") != bundle_ver:
                continue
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
    from apps.catalog.corpus_views import get_current_corpus_bundle_version

    bundle_ver = get_current_corpus_bundle_version()
    stamped_candidate = {**parsed_candidate, "_corpus_bundle_version": bundle_ver}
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
            "parsed_candidate": stamped_candidate,
            "expires_at": expires_at,
        },
    )
    redis_key = f"vision:idcache:{bundle_ver}:{workspace.id}:{sha256}"
    try:
        cache.set(
            redis_key,
            {"provider_used": provider_used, "parsed_candidate": stamped_candidate},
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
    public_identity: dict[str, Any] | None = None,
) -> None:
    svc = (grading_service or "").strip().upper()
    num = (cert_number or "").strip()
    if not svc or svc == "NONE" or not num or not payload:
        return
    status = str(payload.get("cert_verification_status") or payload.get("verification_status") or "VERIFIED").upper()
    if status == "UNVERIFIED":
        return
    if workspace is not None:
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
        store_public_cert_identity(svc, num, public_identity or payload)


def extract_public_cert_identity(payload: dict[str, Any]) -> dict[str, Any] | None:
    """Copy only public identity fields. Prices and raw provider bodies stay out."""
    if not isinstance(payload, dict):
        return None
    status = str(payload.get("verification_status") or payload.get("cert_verification_status") or "VERIFIED").upper()
    if status == "UNVERIFIED":
        return None
    specs = payload.get("specs") if isinstance(payload.get("specs"), dict) else {}
    raw = payload.get("raw") if isinstance(payload.get("raw"), dict) else {}
    catalog = (
        payload.get("catalog_numbers")
        if isinstance(payload.get("catalog_numbers"), dict)
        else specs.get("catalog_numbers") if isinstance(specs.get("catalog_numbers"), dict) else {}
    )
    pop_raw = payload.get("population") if payload.get("population") is not None else specs.get("total_population")
    pop_hi_raw = (
        payload.get("population_higher")
        if payload.get("population_higher") is not None
        else specs.get("population_higher")
    )
    images_raw = payload.get("official_images") or specs.get("official_images") or []
    identity = {
        "grade": str(payload.get("grade") or raw.get("Grade") or raw.get("GradeName") or "")[:32],
        "designation": str(payload.get("designation") or specs.get("designation") or raw.get("Designation") or "")[:64],
        "year": str(payload.get("year") or specs.get("year") or raw.get("Year") or "")[:16],
        "denomination": str(payload.get("denomination") or raw.get("Denomination") or "")[:64],
        "title": str(payload.get("title") or specs.get("title") or raw.get("Name") or raw.get("Title") or raw.get("CoinName") or "")[:200],
        "mint_mark": str(payload.get("mint_mark") or specs.get("mint_mark") or raw.get("MintMark") or "")[:16],
        "series": str(payload.get("series") or specs.get("series") or "")[:120],
        "variety": str(payload.get("variety") or specs.get("variety") or "")[:120],
        "country": str(payload.get("country") or specs.get("country") or "")[:100],
        "composition": str(payload.get("composition") or specs.get("composition") or "")[:120],
        "metal_type": str(payload.get("metal_type") or specs.get("metal_type") or "")[:16],
        "weight": str(payload.get("weight") or specs.get("weight") or "")[:64],
        "population": int(pop_raw) if isinstance(pop_raw, int) or (isinstance(pop_raw, str) and pop_raw.isdigit()) else None,
        "population_higher": (
            int(pop_hi_raw)
            if isinstance(pop_hi_raw, int) or (isinstance(pop_hi_raw, str) and pop_hi_raw.isdigit())
            else None
        ),
        "official_images": [str(u) for u in images_raw if isinstance(u, str) and u.startswith("https://")],
        "verification_status": status if status == "NOT_FOUND" else "VERIFIED",
        "verification_source": str(payload.get("verification_source") or payload.get("source") or "")[:64],
        "verification_url": str(payload.get("verification_url") or "")[:512],
        "catalog_numbers": {str(k): str(v) for k, v in catalog.items() if v not in (None, "")},
    }
    identity = {key: value for key, value in identity.items() if value not in ("", {}, [], None)}
    if status != "NOT_FOUND" and not identity.get("grade") and not identity.get("title"):
        return None
    return identity


def store_cert_not_found(
    grading_service: str,
    cert_number: str,
    *,
    source: str = "",
    verification_url: str = "",
) -> None:
    """Persist a short-TTL NOT_FOUND record in PublicCertIdentity and Redis."""
    svc = (grading_service or "").strip().upper()
    num = (cert_number or "").strip()
    if not svc or svc == "NONE" or not num:
        return
    identity = {
        "verification_status": "NOT_FOUND",
        "verification_source": (source or svc)[:64],
        "verification_url": (verification_url or "")[:512],
    }
    try:
        PublicCertIdentity.objects.update_or_create(
            grading_service=svc,
            cert_number=num,
            defaults={
                "grade": "",
                "title": "",
                "verification_status": "NOT_FOUND",
                "verification_source": identity["verification_source"],
                "verification_url": identity["verification_url"],
                "expires_at": timezone.now() + timedelta(hours=_NOT_FOUND_DB_TTL_HOURS),
            },
        )
    except Exception as exc:
        logger.debug("DB public cert NOT_FOUND write skipped: %s", exc)
    try:
        cache.set(
            f"vision:certidentity:{svc}:{num}",
            identity,
            _NOT_FOUND_REDIS_TTL_SECONDS,
        )
    except Exception as exc:
        logger.debug("Redis public cert NOT_FOUND store skipped: %s", exc)


def store_public_cert_identity(grading_service: str, cert_number: str, payload: dict[str, Any]) -> None:
    identity = extract_public_cert_identity(payload)
    if not identity:
        return
    is_not_found = identity.get("verification_status") == "NOT_FOUND"
    ttl = timedelta(hours=_NOT_FOUND_DB_TTL_HOURS) if is_not_found else timedelta(days=_DB_CACHE_TTL_DAYS)
    redis_ttl = _NOT_FOUND_REDIS_TTL_SECONDS if is_not_found else _CACHE_TTL_SECONDS
    try:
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
                "series": identity.get("series", ""),
                "variety": identity.get("variety", ""),
                "country": identity.get("country", ""),
                "composition": identity.get("composition", ""),
                "metal_type": identity.get("metal_type", ""),
                "weight": identity.get("weight", ""),
                "population": identity.get("population"),
                "population_higher": identity.get("population_higher"),
                "official_images": identity.get("official_images") or [],
                "verification_status": identity.get("verification_status", "VERIFIED"),
                "verification_source": identity.get("verification_source", ""),
                "verification_url": identity.get("verification_url", ""),
                "catalog_numbers": identity.get("catalog_numbers") or {},
                "expires_at": timezone.now() + ttl,
            },
        )
    except Exception as exc:
        logger.debug("DB public cert identity write skipped: %s", exc)
    try:
        cache.set(
            f"vision:certidentity:{grading_service}:{cert_number}",
            identity,
            redis_ttl,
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
    try:
        row = (
            PublicCertIdentity.objects.filter(
                grading_service=grading_service,
                cert_number=cert_number,
                expires_at__gt=timezone.now(),
            )
            .first()
        )
    except Exception as exc:
        logger.debug("DB public cert identity read skipped: %s", exc)
        return None
    if row is None:
        return None
    identity = {
        "grade": row.grade,
        "designation": row.designation,
        "year": row.year,
        "denomination": row.denomination,
        "title": row.title,
        "mint_mark": row.mint_mark,
        "series": row.series,
        "variety": row.variety,
        "country": row.country,
        "composition": row.composition,
        "metal_type": row.metal_type,
        "weight": row.weight,
        "population": row.population,
        "population_higher": row.population_higher,
        "official_images": row.official_images or [],
        "verification_status": row.verification_status or "VERIFIED",
        "verification_source": row.verification_source,
        "verification_url": row.verification_url,
        "catalog_numbers": row.catalog_numbers or {},
    }
    identity = {key: value for key, value in identity.items() if value not in ("", {}, [], None)}
    redis_ttl = (
        _NOT_FOUND_REDIS_TTL_SECONDS
        if identity.get("verification_status") == "NOT_FOUND"
        else _CACHE_TTL_SECONDS
    )
    try:
        cache.set(redis_key, identity, redis_ttl)
    except Exception as exc:
        logger.debug("Redis public cert identity fill skipped: %s", exc)
    return identity or None


def invalidate_legacy_identification_cache(workspace: Workspace | None = None) -> int:
    """Delete cached image identifications written by the pre-grounding pipeline."""
    qs = ImageIdentificationCache.objects.all()
    if workspace is not None:
        qs = qs.filter(workspace=workspace)
    deleted = 0
    for row in qs:
        cand = row.parsed_candidate if isinstance(row.parsed_candidate, dict) else {}
        if not cand.get("_corpus_grounded"):
            row.delete()
            deleted += 1
    return deleted
