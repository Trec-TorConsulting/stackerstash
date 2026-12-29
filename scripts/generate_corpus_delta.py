#!/usr/bin/env python3
"""Generate and verify incremental corpus delta patches between two chunk sets."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def _row_key(row: dict[str, Any]) -> str:
    for field in ("issue_id", "type_id", "spec_id", "ref_key", "id", "record_id", "service_code", "variety_id"):
        val = row.get(field)
        if val not in (None, ""):
            return str(val)
    return hashlib.sha256(json.dumps(row, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()[:16]


def compute_corpus_delta(
    from_version: str,
    to_version: str,
    old_chunks: dict[str, list[dict[str, Any]]],
    new_chunks: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    upserts: dict[str, list[dict[str, Any]]] = {}
    deletes: dict[str, list[str]] = {}
    for name in sorted(set(old_chunks) | set(new_chunks)):
        old_map = {_row_key(r): r for r in old_chunks.get(name, []) if isinstance(r, dict)}
        new_map = {_row_key(r): r for r in new_chunks.get(name, []) if isinstance(r, dict)}
        chunk_upserts = [r for k, r in sorted(new_map.items()) if old_map.get(k) != r]
        chunk_deletes = sorted(k for k in old_map if k not in new_map)
        if chunk_upserts:
            upserts[name] = chunk_upserts
        if chunk_deletes:
            deletes[name] = chunk_deletes
    body = {
        "from_version": from_version,
        "to_version": to_version,
        "upserts": upserts,
        "deletes": deletes,
    }
    digest = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    body["sha256"] = digest
    return body


def verify_delta_sha256(patch: dict[str, Any]) -> bool:
    expected = str(patch.get("sha256") or "")
    if not expected:
        return False
    body = {k: v for k, v in patch.items() if k != "sha256"}
    actual = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    return actual == expected


def apply_corpus_delta(
    old_chunks: dict[str, list[dict[str, Any]]],
    patch: dict[str, Any],
) -> dict[str, list[dict[str, Any]]]:
    if not verify_delta_sha256(patch):
        raise ValueError("Delta patch SHA-256 verification failed.")
    result: dict[str, list[dict[str, Any]]] = {}
    names = sorted(set(old_chunks) | set((patch.get("upserts") or {}).keys()) | set((patch.get("deletes") or {}).keys()))
    for name in names:
        cur = {_row_key(r): r for r in old_chunks.get(name, []) if isinstance(r, dict)}
        for dk in (patch.get("deletes") or {}).get(name, []):
            cur.pop(str(dk), None)
        for row in (patch.get("upserts") or {}).get(name, []):
            if isinstance(row, dict):
                cur[_row_key(row)] = row
        result[name] = [cur[k] for k in sorted(cur)]
    return result


def load_chunks_dir(chunks_dir: Path) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for path in sorted(chunks_dir.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            out[path.stem] = data
    return out
