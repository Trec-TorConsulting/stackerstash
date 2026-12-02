"""CSV formula-injection neutralization shared by every CSV export."""

from __future__ import annotations

import re
from typing import Any

_SIGNED_DECIMAL_RE = re.compile(r"^[+-]?(?:\d+\.?\d*|\.\d+)$")
_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def csv_safe_cell(value: Any) -> Any:
    """Neutralize CSV formula injection payloads while keeping signed numbers intact."""
    if value is None:
        return ""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    text = str(value)
    stripped = text.lstrip(" \t\r\n")
    if text.startswith(_CSV_FORMULA_PREFIXES) or text.startswith("\n") or stripped.startswith(_CSV_FORMULA_PREFIXES):
        if stripped and stripped[0] in {"+", "-"} and _SIGNED_DECIMAL_RE.match(stripped):
            return text
        return f"'{text}"
    return text
