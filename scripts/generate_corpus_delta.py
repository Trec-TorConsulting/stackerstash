#!/usr/bin/env python3
"""Generate incremental SHA-256-verified delta patches between two compiled corpus snapshots."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path


def compute_delta(
    old_chunks: dict[str, list[dict]],
    new_chunks: dict[str, list[dict]],
    *,
    from_version: str,
    to_version: str,
    key_field: str = "id",
) -> dict:
    upserts: dict[str, list[dict]] = {}
    deletes: dict[str, list[str]] = {}

    for table in sorted(set(old_chunks.keys()) | set(new_chunks.keys())):
        old_rows = {str(r.get(key_field) or r.get("ref_key") or i): r for i, r in enumerate(old_chunks.get(table, []))}
        new_rows = {str(r.get(key_field) or r.get("ref_key") or i): r for i, r in enumerate(new_chunks.get(table, []))}

        changed = [row for k, row in new_rows.items() if old_rows.get(k) != row]
        removed = [k for k in old_rows if k not in new_rows]
        if changed:
            upserts[table] = changed
        if removed:
            deletes[table] = sorted(removed)

    body = {
        "from_version": from_version,
        "to_version": to_version,
        "upserts": upserts,
        "deletes": deletes,
    }
    encoded = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    body["sha256"] = hashlib.sha256(encoded).hexdigest()
    return body


def main() -> int:
    if len(sys.argv) != 5:
        print("Usage: generate_corpus_delta.py <old_dir> <new_dir> <from_version> <to_version>")
        return 1
    old_dir, new_dir = Path(sys.argv[1]), Path(sys.argv[2])
    from_v, to_v = sys.argv[3], sys.argv[4]
    old_chunks = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in old_dir.glob("*.json")}
    new_chunks = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in new_dir.glob("*.json")}
    patch = compute_delta(old_chunks, new_chunks, from_version=from_v, to_version=to_v)
    out_dir = Path(__file__).resolve().parents[1] / "build" / "corpus" / "deltas"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{from_v}..{to_v}.json"
    out_path.write_text(json.dumps(patch, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote delta patch -> {out_path} (sha256={patch['sha256'][:16]}...)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
