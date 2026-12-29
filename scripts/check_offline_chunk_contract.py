#!/usr/bin/env python3
"""Verify client chunk contracts and core bundle size budget against compiled manifest.json."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTRACT_PATH = REPO_ROOT / "data" / "corpus" / "offline_chunk_contract.json"
MANIFEST_PATH = REPO_ROOT / "backend" / "apps" / "catalog" / "fixtures" / "reference" / "compiled" / "manifest.json"


def check_contract(
    *,
    contract_path: Path = CONTRACT_PATH,
    manifest_path: Path = MANIFEST_PATH,
    core_gzip_bytes: int | None = None,
) -> list[str]:
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    published = set((manifest.get("chunks") or {}).keys())
    errors: list[str] = []

    for client, required in (contract.get("required_chunks") or {}).items():
        for chunk in required:
            if chunk not in published:
                errors.append(f"[{client}] Missing required chunk '{chunk}' in compiled manifest.json")

    budget = int(contract.get("core_gzip_budget_bytes") or 0)
    actual_gz = core_gzip_bytes
    if actual_gz is None:
        sqlite_meta = manifest.get("sqlite") or {}
        if sqlite_meta.get("gzip_bytes"):
            actual_gz = int(sqlite_meta["gzip_bytes"])
    if budget > 0 and actual_gz is not None and actual_gz > budget:
        errors.append(f"Core gzip bundle ({actual_gz} B) exceeds budget ({budget} B)")
    return errors


def main() -> int:
    errs = check_contract()
    if errs:
        for e in errs:
            print(e, file=sys.stderr)
        return 1
    print("Offline chunk contract and core budget OK.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
