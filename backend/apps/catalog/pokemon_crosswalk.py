"""Crosswalk mapping legacy Pokémon TCG set/card identifiers to TCGdex identifiers."""

from __future__ import annotations

import csv
import functools
from pathlib import Path

_CROSSWALK_PATH = (
    Path(__file__).resolve().parents[3] / "data" / "corpus" / "crosswalks" / "pokemon_sets.csv"
)


@functools.lru_cache(maxsize=1)
def _load_crosswalk() -> dict[str, dict[str, str]]:
    by_legacy: dict[str, dict[str, str]] = {}
    by_tcgdex: dict[str, dict[str, str]] = {}
    by_code: dict[str, dict[str, str]] = {}
    if not _CROSSWALK_PATH.exists():
        return {"by_legacy": by_legacy, "by_tcgdex": by_tcgdex, "by_code": by_code}
    with _CROSSWALK_PATH.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            legacy = (row.get("legacy_set_id") or "").strip().lower()
            tcgdex = (row.get("tcgdex_set_id") or "").strip().lower()
            code = (row.get("set_code") or "").strip().lower()
            if not legacy or not tcgdex:
                continue
            entry = {
                "legacy_set_id": legacy,
                "tcgdex_set_id": tcgdex,
                "set_code": (row.get("set_code") or "").strip().upper(),
                "set_name": (row.get("set_name") or "").strip(),
                "status": (row.get("status") or "MAPPED").strip().upper(),
            }
            by_legacy[legacy] = entry
            if tcgdex not in by_tcgdex or legacy == tcgdex:
                by_tcgdex[tcgdex] = entry
            if code and code not in by_code:
                by_code[code] = entry
    return {"by_legacy": by_legacy, "by_tcgdex": by_tcgdex, "by_code": by_code}


def resolve_tcgdex_set_id(set_id: str) -> str | None:
    """Resolve a legacy set id (e.g. ``sv1`` or ``sv3pt5``) or TCGdex id to canonical TCGdex id."""
    key = (set_id or "").strip().lower()
    if not key:
        return None
    data = _load_crosswalk()
    if key in data["by_legacy"]:
        return data["by_legacy"][key]["tcgdex_set_id"]
    if key in data["by_tcgdex"]:
        return data["by_tcgdex"][key]["tcgdex_set_id"]
    if key in data["by_code"]:
        return data["by_code"][key]["tcgdex_set_id"]
    return None


def resolve_legacy_set_id(tcgdex_set_id: str) -> str | None:
    """Resolve a TCGdex set id (e.g. ``sv01``) to its primary legacy set id (e.g. ``sv1``)."""
    key = (tcgdex_set_id or "").strip().lower()
    if not key:
        return None
    data = _load_crosswalk()
    if key in data["by_tcgdex"]:
        return data["by_tcgdex"][key]["legacy_set_id"]
    if key in data["by_legacy"]:
        return data["by_legacy"][key]["legacy_set_id"]
    return None


def normalize_pokemon_set_code(set_code: str) -> str:
    """Return all-lowercase canonical TCGdex set id when known, else lowered input."""
    key = (set_code or "").strip().lower()
    if not key:
        return ""
    resolved = resolve_tcgdex_set_id(key)
    return resolved or key


def equivalent_pokemon_set_codes(set_code: str) -> list[str]:
    """Return deduplicated equivalent set identifiers (legacy, tcgdex, short code)."""
    key = (set_code or "").strip().lower()
    if not key:
        return []
    out: list[str] = []

    def _add(val: str) -> None:
        v = (val or "").strip().lower()
        if v and v not in out:
            out.append(v)

    _add(key)
    tcgdex = resolve_tcgdex_set_id(key)
    if tcgdex:
        _add(tcgdex)
        legacy = resolve_legacy_set_id(tcgdex)
        if legacy:
            _add(legacy)
        entry = _load_crosswalk()["by_tcgdex"].get(tcgdex)
        if entry:
            _add(entry["set_code"])
    return out


def resolve_pokemon_card_id(card_id: str) -> str | None:
    """Map a legacy card id like ``sv1-25`` to canonical TCGdex id ``sv01-25``."""
    raw = (card_id or "").strip()
    if not raw or "-" not in raw:
        return None
    set_part, num_part = raw.rsplit("-", 1)
    tcgdex_set = resolve_tcgdex_set_id(set_part)
    if not tcgdex_set:
        return None
    return f"{tcgdex_set}-{num_part.strip()}"
