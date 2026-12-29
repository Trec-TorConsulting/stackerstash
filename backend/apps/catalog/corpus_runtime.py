"""Runtime loader for compiled static corpus chunks with process-level caching."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

_COMPILED_CHUNKS_DIR = Path(__file__).resolve().parent / "fixtures" / "reference" / "compiled" / "chunks"


@lru_cache(maxsize=64)
def _load_chunk_cached(name: str, base_dir_str: str) -> tuple[dict[str, Any], ...]:
    path = Path(base_dir_str) / f"{name}.json"
    if not path.exists():
        return ()
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        return ()
    return tuple(row for row in data if isinstance(row, dict))


def load_compiled_chunk(name: str, *, chunks_dir: Path | None = None) -> list[dict[str, Any]]:
    """Return compiled chunk rows as a list of dicts (empty list when missing)."""
    base = str((chunks_dir or _COMPILED_CHUNKS_DIR).resolve())
    return [dict(row) for row in _load_chunk_cached(name, base)]


def clear_corpus_runtime_cache() -> None:
    """Invalidate cached compiled corpus chunks (e.g. after sync or in tests)."""
    _load_chunk_cached.cache_clear()
