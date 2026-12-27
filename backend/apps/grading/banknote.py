"""Consolidated fancy-serial classifier delegating to reference_data.banknote_guru."""

from __future__ import annotations

from apps.catalog.reference_data.banknote_guru import analyze_us_serial


def classify_banknote_serial(serial: str) -> list[str]:
    """Return fancy-serial tags for a banknote serial string (order stable)."""
    raw = (serial or "").strip().upper()
    if not raw:
        return []
    result = analyze_us_serial(raw)
    return list(result.get("patterns") or [])
