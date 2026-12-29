"""Stage 2B: CPU-friendly ONNX visual embedding narrowing & cosine search.

Strictly tenant-safe: queries and stores only normalized vectors plus canonical
reference keys (no vault IDs, raw user photos, or instance cert/serial numbers).
Degrades cleanly as a no-op when ONNX weights are absent or the index is empty.
"""

from __future__ import annotations

import logging
import math
import os
import threading
import time
from typing import Any

import numpy as np
from django.conf import settings
from django.db import connection
from django.db.models import Count, Max
from PIL import Image

from apps.catalog.image_io import safe_open_image

logger = logging.getLogger(__name__)

VISUAL_SHORT_CIRCUIT_MIN_SIM = 0.90
VISUAL_SHORT_CIRCUIT_MIN_MARGIN = 0.06
VISUAL_HINT_MIN_SIM = 0.75


def get_category_thresholds(category: str) -> dict[str, Any]:
    """Return calibrated visual short-circuit thresholds and enabled flag for a category."""
    cat = str(category or "COIN").strip().upper()
    overrides = getattr(settings, "VISUAL_CATEGORY_THRESHOLDS", None) or {}
    entry = overrides.get(cat) if isinstance(overrides, dict) else None
    if isinstance(entry, dict):
        return {
            "min_sim": float(entry.get("min_sim", VISUAL_SHORT_CIRCUIT_MIN_SIM)),
            "min_margin": float(entry.get("min_margin", VISUAL_SHORT_CIRCUIT_MIN_MARGIN)),
            "enabled": bool(entry.get("enabled", True)),
        }
    return {
        "min_sim": VISUAL_SHORT_CIRCUIT_MIN_SIM,
        "min_margin": VISUAL_SHORT_CIRCUIT_MIN_MARGIN,
        "enabled": True,
    }
_EMBEDDER_RETRY_BACKOFF_SECONDS = 60.0

_EMBEDDER_LOCK = threading.Lock()
_EMBEDDER_SESSION: Any = None
_EMBEDDER_MODEL_PATH: str = ""
_EMBEDDER_LAST_FAIL_TS: float = 0.0

_INDEX_LOCK = threading.Lock()
_INDEX_CACHE: dict[tuple[str, int], tuple[tuple[int, Any], list[dict[str, Any]], np.ndarray]] = {}


def _get_embedder_session() -> Any:
    """Lazy-load and cache an ONNX Runtime CPU session with 60s retry backoff."""
    global _EMBEDDER_SESSION, _EMBEDDER_MODEL_PATH, _EMBEDDER_LAST_FAIL_TS
    model_path = str(getattr(settings, "VISUAL_EMBEDDING_MODEL_PATH", "") or "").strip()
    if not model_path or not os.path.isfile(model_path):
        logger.debug("Visual embedding model path unset or missing; Stage 2B disabled.")
        return None
    if _EMBEDDER_SESSION is not None and _EMBEDDER_MODEL_PATH == model_path:
        return _EMBEDDER_SESSION
    with _EMBEDDER_LOCK:
        if _EMBEDDER_SESSION is not None and _EMBEDDER_MODEL_PATH == model_path:
            return _EMBEDDER_SESSION
        now = time.monotonic()
        if (
            _EMBEDDER_MODEL_PATH == model_path
            and _EMBEDDER_LAST_FAIL_TS
            and (now - _EMBEDDER_LAST_FAIL_TS) < _EMBEDDER_RETRY_BACKOFF_SECONDS
        ):
            return None
        try:
            import onnxruntime as ort

            _EMBEDDER_SESSION = ort.InferenceSession(
                model_path, providers=["CPUExecutionProvider"]
            )
            _EMBEDDER_MODEL_PATH = model_path
            _EMBEDDER_LAST_FAIL_TS = 0.0
            return _EMBEDDER_SESSION
        except Exception as exc:
            _EMBEDDER_SESSION = None
            _EMBEDDER_MODEL_PATH = model_path
            _EMBEDDER_LAST_FAIL_TS = time.monotonic()
            logger.debug("Failed to initialize visual embedding ONNX session: %s", exc)
            return None


def pack_embedding(vec: list[float] | np.ndarray) -> bytes:
    """L2-normalize a vector and encode it as compact float32 bytes."""
    arr = np.asarray(vec, dtype=np.float32).reshape(-1)
    if arr.size == 0 or not np.all(np.isfinite(arr)):
        return b""
    norm = float(np.linalg.norm(arr))
    if not math.isfinite(norm) or norm <= 0.0:
        return b""
    return (arr / norm).astype(np.float32).tobytes()


def unpack_embedding(blob: bytes | memoryview, dim: int) -> np.ndarray | None:
    """Decode packed float32 bytes back into a 1D numpy vector of length `dim`."""
    if dim <= 0:
        return None
    raw = bytes(blob)
    if len(raw) != dim * 4:
        return None
    arr = np.frombuffer(raw, dtype=np.float32)
    if not np.all(np.isfinite(arr)):
        return None
    return arr


def _preprocess_for_embedding(img_bytes: bytes) -> np.ndarray | None:
    try:
        img, _ = safe_open_image(img_bytes, draft_max_dimension=512)
        rgb = img.convert("RGB").resize((224, 224), Image.Resampling.BILINEAR)
        arr = (np.asarray(rgb, dtype=np.float32) / 255.0 - 0.5) / 0.5
        return np.transpose(arr, (2, 0, 1))[np.newaxis, ...].astype(np.float32)
    except Exception:
        return None


def compute_image_embedding(img_bytes: bytes) -> list[float] | None:
    """Embed a single image into an L2-normalized float vector via ONNX Runtime."""
    session = _get_embedder_session()
    if session is None:
        return None
    tensor = _preprocess_for_embedding(img_bytes)
    if tensor is None:
        return None
    try:
        input_name = session.get_inputs()[0].name
        outputs = session.run(None, {input_name: tensor})
        arr = np.asarray(outputs[0], dtype=np.float32).reshape(-1)
        packed = pack_embedding(arr)
        if not packed:
            return None
        return np.frombuffer(packed, dtype=np.float32).tolist()
    except Exception as exc:
        logger.debug("Visual embedding inference failed: %s", exc)
        return None


def clear_embedding_index_cache() -> None:
    """Invalidate the process-local NumPy visual reference cache."""
    with _INDEX_LOCK:
        _INDEX_CACHE.clear()


def _load_numpy_index(
    model_version: str,
    expected_dim: int,
) -> tuple[list[dict[str, Any]], np.ndarray | None]:
    from .models import VisualReferenceEmbedding

    qs = VisualReferenceEmbedding.objects.filter(
        model_version=model_version, embedding_dim=expected_dim
    )
    stats = qs.aggregate(cnt=Count("id"), max_upd=Max("updated_at"))
    count = int(stats["cnt"] or 0)
    if count == 0:
        return [], None
    cache_key = (model_version, expected_dim)
    signature = (count, stats["max_upd"])
    with _INDEX_LOCK:
        cached = _INDEX_CACHE.get(cache_key)
        if cached is not None and cached[0] == signature:
            return cached[1], cached[2]

    rows: list[dict[str, Any]] = []
    vectors: list[np.ndarray] = []
    for obj in qs.only(
        "reference_key",
        "category",
        "series",
        "title",
        "side",
        "embedding_dim",
        "embedding_blob",
    ):
        vec = unpack_embedding(obj.embedding_blob, obj.embedding_dim)
        if vec is None:
            continue
        rows.append(
            {
                "reference_key": obj.reference_key,
                "category": obj.category,
                "series": obj.series,
                "title": obj.title,
                "side": obj.side,
            }
        )
        vectors.append(vec)
    if not vectors:
        return [], None
    matrix = np.vstack(vectors).astype(np.float32)
    with _INDEX_LOCK:
        _INDEX_CACHE[cache_key] = (signature, rows, matrix)
    return rows, matrix


def _search_pgvector(
    query_arr: np.ndarray,
    *,
    model_version: str,
    top_k: int,
) -> list[dict[str, Any]] | None:
    """Optional Postgres pgvector acceleration hook; returns None to fall back to NumPy."""
    if not bool(getattr(settings, "VISUAL_EMBEDDING_USE_PGVECTOR", False)):
        return None
    if connection.vendor != "postgresql":
        return None
    try:
        from pgvector.django import CosineDistance  # type: ignore[import-not-found]

        from .models import VisualReferenceEmbedding

        qs = (
            VisualReferenceEmbedding.objects.filter(model_version=model_version)
            .annotate(distance=CosineDistance("embedding", query_arr.tolist()))
            .order_by("distance")[: max(1, top_k * 3)]
        )
        dedup: dict[str, dict[str, Any]] = {}
        for row in qs:
            sim = float(1.0 - float(row.distance))
            if row.reference_key not in dedup or sim > dedup[row.reference_key]["similarity"]:
                dedup[row.reference_key] = {
                    "reference_key": row.reference_key,
                    "category": row.category,
                    "series": row.series,
                    "title": row.title,
                    "side": row.side,
                    "similarity": round(sim, 4),
                }
        return sorted(dedup.values(), key=lambda r: r["similarity"], reverse=True)[:top_k]
    except Exception as exc:
        logger.debug("pgvector visual search unavailable; falling back to NumPy: %s", exc)
        return None


def search_visual_references(
    query_vec: list[float] | np.ndarray,
    *,
    model_version: str | None = None,
    top_k: int = 3,
) -> list[dict[str, Any]]:
    """Return deduplicated top-K visual reference matches sorted by cosine similarity."""
    packed = pack_embedding(query_vec)
    if not packed:
        return []
    query_arr = np.frombuffer(packed, dtype=np.float32)
    version = (
        model_version
        or str(getattr(settings, "VISUAL_EMBEDDING_MODEL_VERSION", "siglip-base-v1"))
    )
    pg_hits = _search_pgvector(query_arr, model_version=version, top_k=top_k)
    if pg_hits is not None:
        return pg_hits

    rows, matrix = _load_numpy_index(version, int(query_arr.shape[0]))
    if matrix is None:
        return []
    scores = matrix @ query_arr
    dedup: dict[str, dict[str, Any]] = {}
    for idx, meta in enumerate(rows):
        sim = float(scores[idx])
        key = meta["reference_key"]
        if key not in dedup or sim > dedup[key]["similarity"]:
            dedup[key] = {**meta, "similarity": round(sim, 4)}
    return sorted(dedup.values(), key=lambda r: r["similarity"], reverse=True)[:top_k]


def match_visual_embedding(
    images: list[tuple[bytes, str]],
    *,
    top_k: int = 3,
) -> dict[str, Any]:
    """Embed up to 2 intake images and merge best cosine scores per reference_key."""
    empty: dict[str, Any] = {"matches": [], "top1_similarity": 0.0, "margin": 0.0}
    if not images:
        return empty
    merged: dict[str, dict[str, Any]] = {}
    for img_bytes, _ in images[:2]:
        vec = compute_image_embedding(img_bytes)
        if not vec:
            continue
        for hit in search_visual_references(vec, top_k=max(top_k, 3)):
            key = hit["reference_key"]
            if key not in merged or hit["similarity"] > merged[key]["similarity"]:
                merged[key] = hit
    if not merged:
        return empty
    ordered = sorted(merged.values(), key=lambda r: r["similarity"], reverse=True)[:top_k]
    top1 = float(ordered[0]["similarity"])
    top2 = float(ordered[1]["similarity"]) if len(ordered) > 1 else 0.0
    return {
        "matches": ordered,
        "top1_similarity": top1,
        "margin": round(top1 - top2, 4),
    }


def format_visual_hints(
    matches: list[dict[str, Any]],
    *,
    min_similarity: float = VISUAL_HINT_MIN_SIM,
    limit: int = 3,
) -> list[str]:
    """Format top-K visual similarity matches into concise user-prompt RAG hint lines."""
    hints: list[str] = []
    for match in matches:
        sim = float(match.get("similarity") or 0.0)
        if sim < min_similarity:
            continue
        title = str(match.get("title") or "").strip()
        series = str(match.get("series") or "").strip()
        if not title:
            continue
        detail = f" (series={series}, score={sim:.2f})" if series else f" (score={sim:.2f})"
        hints.append(f"{title}{detail}")
        if len(hints) >= limit:
            break
    return hints
