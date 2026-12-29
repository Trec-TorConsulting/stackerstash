"""Visual reference library: licensed manifest validation, coverage, and atomic releases."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from django.conf import settings
from django.db import transaction
from django.db.models import Count
from django.utils import timezone

ALLOWED_VISUAL_LICENSES: frozenset[str] = frozenset(
    {"CC0-1.0", "CC0", "PUBLIC_DOMAIN", "PDM-1.0", "ORIGINAL_PHOTO"}
)
FORBIDDEN_VISUAL_CATEGORIES: frozenset[str] = frozenset({"CARD", "TCG"})
REQUIRED_MANIFEST_FIELDS: tuple[str, ...] = (
    "reference_key",
    "title",
    "side",
    "source",
    "license",
    "attribution",
    "image_path",
)


def validate_visual_manifest(
    entries: list[dict[str, Any]],
    *,
    known_types: set[str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Validate manifest entries against license, category, and canonical type rules.

    Returns ``(accepted_entries, rejected_entries)``.
    """
    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, str]] = []
    for idx, raw in enumerate(entries):
        if not isinstance(raw, dict):
            rejected.append({"index": str(idx), "reference_key": "", "reason": "not_an_object"})
            continue
        ref_key = str(raw.get("reference_key") or "").strip()
        missing = [f for f in REQUIRED_MANIFEST_FIELDS if not str(raw.get(f) or "").strip()]
        if missing:
            rejected.append(
                {
                    "index": str(idx),
                    "reference_key": ref_key,
                    "reason": f"missing_fields:{','.join(missing)}",
                }
            )
            continue
        cat = str(raw.get("category") or "COIN").strip().upper()
        if cat in FORBIDDEN_VISUAL_CATEGORIES:
            rejected.append(
                {
                    "index": str(idx),
                    "reference_key": ref_key,
                    "reason": "card_artwork_disallowed",
                }
            )
            continue
        lic = str(raw.get("license") or "").strip().upper()
        if lic not in ALLOWED_VISUAL_LICENSES:
            rejected.append(
                {
                    "index": str(idx),
                    "reference_key": ref_key,
                    "reason": f"disallowed_license:{lic}",
                }
            )
            continue
        if known_types is not None and ref_key not in known_types:
            rejected.append(
                {
                    "index": str(idx),
                    "reference_key": ref_key,
                    "reason": "unknown_type",
                }
            )
            continue
        accepted.append(raw)
    return accepted, rejected


def compute_manifest_sha256(entries: list[dict[str, Any]]) -> str:
    canonical = json.dumps(entries, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def evaluate_visual_coverage(
    checklist: list[dict[str, Any]],
    covered_keys: set[str],
) -> dict[str, Any]:
    """Compare a coverage checklist against indexed reference keys."""
    covered: list[str] = []
    missing: list[dict[str, str]] = []
    for item in checklist:
        key = str(item.get("reference_key") or "").strip()
        if not key:
            continue
        if key in covered_keys:
            covered.append(key)
        else:
            missing.append(
                {
                    "reference_key": key,
                    "title": str(item.get("title") or key),
                    "exception_reason": str(item.get("exception_reason") or "pending_cc0_or_original_photo"),
                }
            )
    total = len(covered) + len(missing)
    return {
        "total": total,
        "covered_count": len(covered),
        "missing_count": len(missing),
        "coverage_pct": round((len(covered) / total) * 100, 2) if total else 0.0,
        "covered": covered,
        "exceptions": missing,
    }


def activate_visual_release(release_id: str, *, configured_model_version: str | None = None):
    """Atomically activate a VisualIndexRelease; refuses activation on model mismatch."""
    from apps.vision.embeddings import clear_embedding_index_cache
    from apps.vision.models import VisualIndexRelease

    active_model = (
        configured_model_version
        if configured_model_version is not None
        else str(getattr(settings, "VISUAL_EMBEDDING_MODEL_VERSION", "siglip-base-v1"))
    )
    with transaction.atomic():
        target = VisualIndexRelease.objects.select_for_update().get(id=release_id)
        if target.model_version != active_model:
            raise ValueError(
                f"Model mismatch: release={target.model_version!r} configured={active_model!r}"
            )
        VisualIndexRelease.objects.filter(status=VisualIndexRelease.Status.ACTIVE).exclude(
            id=target.id
        ).update(status=VisualIndexRelease.Status.RETIRED)
        target.status = VisualIndexRelease.Status.ACTIVE
        target.activated_at = timezone.now()
        target.save(update_fields=["status", "activated_at"])
    clear_embedding_index_cache()
    return target


def build_visual_index_status(*, checklist_path: Path | None = None) -> dict[str, Any]:
    """Return operator health payload: active release, counts by category, and coverage."""
    from apps.vision.embeddings import get_category_thresholds
    from apps.vision.models import VisualIndexRelease, VisualReferenceEmbedding

    active = (
        VisualIndexRelease.objects.filter(status=VisualIndexRelease.Status.ACTIVE)
        .order_by("-activated_at")
        .first()
    )
    qs = VisualReferenceEmbedding.objects.all()
    if active is not None:
        qs = qs.filter(model_version=active.model_version)
    cat_counts = {
        row["category"]: row["cnt"]
        for row in qs.values("category").annotate(cnt=Count("id"))
    }
    covered_keys = set(qs.values_list("reference_key", flat=True))

    checklist: list[dict[str, Any]] = []
    default_path = Path(__file__).resolve().parents[3] / "data" / "corpus" / "visual" / "coverage_checklist.json"
    cpath = checklist_path or default_path
    if cpath.exists():
        loaded = json.loads(cpath.read_text(encoding="utf-8"))
        if isinstance(loaded, list):
            checklist = loaded
    coverage = evaluate_visual_coverage(checklist, covered_keys)

    return {
        "active_release": (
            {
                "id": str(active.id),
                "version": active.version,
                "model_version": active.model_version,
                "corpus_version": active.corpus_version,
                "item_count": active.item_count,
                "manifest_sha256": active.manifest_sha256,
                "activated_at": active.activated_at.isoformat() if active.activated_at else None,
            }
            if active is not None
            else None
        ),
        "counts_by_category": cat_counts,
        "coverage": coverage,
        "thresholds": {
            cat: get_category_thresholds(cat)
            for cat in ("COIN", "BAR", "ROUND", "PAPER", "SLAB")
        },
    }
