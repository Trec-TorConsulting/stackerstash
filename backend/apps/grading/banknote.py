"""Deterministic fancy-serial classifier for banknote OCR intake."""

from __future__ import annotations

import re

_STAR_RE = re.compile(r"[★*]$")
_DIGITS_RE = re.compile(r"\d+")


def classify_banknote_serial(serial: str) -> list[str]:
    """Return fancy-serial tags for a banknote serial string (order stable)."""
    raw = (serial or "").strip().upper()
    if not raw:
        return []
    tags: list[str] = []
    if _STAR_RE.search(raw):
        tags.append("STAR_NOTE")
    digits = "".join(_DIGITS_RE.findall(raw))
    if not digits:
        return tags
    if digits == digits[::-1] and len(digits) >= 2:
        tags.append("RADAR")
    half = len(digits) // 2
    if len(digits) >= 4 and len(digits) % 2 == 0 and digits[:half] == digits[half:]:
        tags.append("REPEATER")
    if len(set(digits)) == 1 and len(digits) >= 2:
        tags.append("SOLID")
    if len(set(digits)) == 2 and len(digits) >= 4:
        tags.append("BINARY")
    if len(digits) >= 4:
        asc = all(int(digits[i + 1]) - int(digits[i]) == 1 for i in range(len(digits) - 1))
        desc = all(int(digits[i]) - int(digits[i + 1]) == 1 for i in range(len(digits) - 1))
        if asc or desc:
            tags.append("LADDER")
    try:
        if int(digits) < 1000:
            tags.append("LOW_SERIAL")
    except ValueError:
        pass
    # Deduplicate while preserving order
    seen: set[str] = set()
    out: list[str] = []
    for t in tags:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return out
