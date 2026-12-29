"""Public, non-PII, CDN-cacheable static corpus and delta-sync views (Django + Vercel/R2 portable)."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from django.http import FileResponse, Http404, HttpResponse, HttpResponseNotModified, JsonResponse

_COMPILED_DIR = Path(__file__).resolve().parent / "fixtures" / "reference" / "compiled"
_REPO_BUILD_DIR = Path(__file__).resolve().parents[3] / "build" / "corpus"
_SAFE_TOKEN_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_PUBLIC_MANIFEST_CACHE = "public, max-age=300, stale-while-revalidate=3600"
_IMMUTABLE_CACHE = "public, max-age=31536000, immutable"


def _load_base_manifest() -> dict[str, Any]:
    path = _COMPILED_DIR / "manifest.json"
    if not path.exists():
        raise Http404("Compiled corpus manifest not found.")
    return json.loads(path.read_text(encoding="utf-8"))


def get_current_corpus_bundle_version() -> str:
    """Return the active compiled corpus bundle version, or '0' if unavailable."""
    try:
        raw = json.loads((_COMPILED_DIR / "manifest.json").read_text(encoding="utf-8"))
        return str(raw.get("version") or raw.get("bundle_version") or "0")
    except Exception:
        return "0"


def _resolve_sqlite_path() -> Path | None:
    for base in (_COMPILED_DIR, _REPO_BUILD_DIR):
        candidate = base / "stackerstash_corpus.sqlite.gz"
        if candidate.exists():
            return candidate
    return None


def _resolve_deltas_dir() -> Path | None:
    for base in (_COMPILED_DIR, _REPO_BUILD_DIR):
        candidate = base / "deltas"
        if candidate.exists():
            return candidate
    return None


def _build_public_manifest() -> tuple[bytes, str, dict[str, Any]]:
    raw = _load_base_manifest()
    version = str(raw.get("version") or raw.get("bundle_version") or "1.0.0")
    chunks_in = raw.get("chunks") or {}
    chunks_out: dict[str, dict[str, Any]] = {}
    for name, meta in chunks_in.items():
        if not isinstance(meta, dict):
            continue
        sha = str(meta.get("sha256") or "")
        chunks_out[name] = {
            **meta,
            "url": f"/api/corpus/chunks/{name}.{sha}.json" if sha else f"/api/corpus/chunks/{name}.json",
        }
    sqlite_path = _resolve_sqlite_path()
    sqlite_sha = (
        hashlib.sha256(sqlite_path.read_bytes()).hexdigest() if sqlite_path else ""
    )
    packs_out = [
        {
            "pack_id": "core",
            "title": "Core Reference Bundle",
            "category": "ALL",
            "version": version,
            "required": True,
            "bytes": sqlite_path.stat().st_size if sqlite_path else 0,
        },
        *[
            {
                "pack_id": name,
                "title": meta.get("title") or name.replace("_", " ").title(),
                "category": "CARD" if "card" in name else ("PAPER" if "banknote" in name else "COIN"),
                "version": version,
                "required": False,
                "bytes": int(meta.get("bytes") or 0),
                "url": meta.get("url"),
                "sha256": meta.get("sha256"),
            }
            for name, meta in sorted(chunks_out.items())
            if name in {"world_ancient", "banknotes", "cards_ocr", "varieties_errors"}
        ],
    ]
    payload = {
        "version": version,
        "schema_version": str(raw.get("schema_version") or "2.0.0"),
        "chunks": chunks_out,
        "packs": packs_out,
        "sqlite": {
            "version": version,
            "url": f"/api/corpus/sqlite/{version}.sqlite.gz",
            "sha256": sqlite_sha,
            "gzip_bytes": sqlite_path.stat().st_size if sqlite_path else 0,
        },
        "deltas": raw.get("deltas") or {},
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    etag = f'"{hashlib.sha256(encoded).hexdigest()[:24]}"'
    return encoded, etag, payload


def corpus_manifest_view(request):
    encoded, etag, _payload = _build_public_manifest()
    inm = (request.META.get("HTTP_IF_NONE_MATCH") or "").strip()
    if inm == etag:
        resp = HttpResponseNotModified()
        resp["ETag"] = etag
        resp["Cache-Control"] = _PUBLIC_MANIFEST_CACHE
        return resp
    resp = HttpResponse(encoded, content_type="application/json")
    resp["ETag"] = etag
    resp["Cache-Control"] = _PUBLIC_MANIFEST_CACHE
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


def corpus_chunk_view(request, chunk_name: str, sha256: str):
    if not _SAFE_TOKEN_RE.match(chunk_name) or not _SAFE_TOKEN_RE.match(sha256):
        raise Http404("Invalid chunk identifier.")
    manifest = _load_base_manifest()
    meta = (manifest.get("chunks") or {}).get(chunk_name)
    if not meta:
        raise Http404("Unknown corpus chunk.")
    expected_sha = str(meta.get("sha256") or "")
    if expected_sha and sha256 != expected_sha:
        raise Http404("Chunk hash mismatch.")
    chunk_path = (_COMPILED_DIR / str(meta["file"])).resolve()
    if not str(chunk_path).startswith(str(_COMPILED_DIR.resolve())) or not chunk_path.exists():
        raise Http404("Corpus chunk file missing.")
    resp = HttpResponse(chunk_path.read_bytes(), content_type="application/json")
    resp["Cache-Control"] = _IMMUTABLE_CACHE
    resp["ETag"] = f'"{expected_sha[:24]}"' if expected_sha else f'"{sha256[:24]}"'
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


def corpus_sqlite_view(request, version: str):
    if not _SAFE_TOKEN_RE.match(version):
        raise Http404("Invalid sqlite version.")
    manifest = _load_base_manifest()
    cur_version = str(manifest.get("version") or manifest.get("bundle_version") or "1.0.0")
    if version != cur_version:
        raise Http404("Unknown corpus sqlite version.")
    sqlite_path = _resolve_sqlite_path()
    if sqlite_path is None:
        raise Http404("Compiled sqlite bundle not available.")
    resp = FileResponse(sqlite_path.open("rb"), content_type="application/gzip")
    resp["Cache-Control"] = _IMMUTABLE_CACHE
    resp["Content-Disposition"] = f'attachment; filename="{version}.sqlite.gz"'
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


def corpus_delta_view(request, from_version: str, to_version: str):
    if not _SAFE_TOKEN_RE.match(from_version) or not _SAFE_TOKEN_RE.match(to_version):
        raise Http404("Invalid delta version range.")
    deltas_dir = _resolve_deltas_dir()
    if deltas_dir is not None:
        delta_file = (deltas_dir / f"{from_version}..{to_version}.json").resolve()
        if str(delta_file).startswith(str(deltas_dir.resolve())) and delta_file.exists():
            raw = delta_file.read_bytes()
            resp = HttpResponse(raw, content_type="application/json")
            resp["Cache-Control"] = _IMMUTABLE_CACHE
            resp["X-Content-Type-Options"] = "nosniff"
            return resp
    if from_version == to_version:
        body = {"from_version": from_version, "to_version": to_version, "upserts": {}, "deletes": {}}
        encoded = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
        body["sha256"] = hashlib.sha256(encoded).hexdigest()
        return JsonResponse(body)
    raise Http404("Delta patch not available for requested version range.")
