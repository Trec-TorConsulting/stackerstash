"""Canonical normalization and constants for numismatic attribution catalogs."""

from __future__ import annotations

import re

ATTRIBUTION_CODE_FIELDS = (
    "fs_number",
    "vam_number",
    "overton_number",
    "sheldon_number",
    "coneca_number",
    "breen_number",
    "snow_number",
)

ATTRIBUTION_TRACKED_FIELDS = frozenset(
    {
        *ATTRIBUTION_CODE_FIELDS,
        "variety",
        "error_type",
        "attribution_status",
        "error_classification",
        "pmd_type",
    }
)

_UNICODE_DASH_RE = re.compile(r"[\u2010-\u2015\u2212]")
_WHITESPACE_RE = re.compile(r"\s+")
_CONECA_PREFIX_RE = re.compile(r"^(DDO|DDR|RPM|OMM|DMO|BIE|RPD)[-\s]?(\d{1,3})([A-Z]?)$")
_SIMPLE_NUM_RE = re.compile(r"^(\d+[A-Z0-9.]*)$")
_PREFIXED_NUM_RE = re.compile(r"^([A-Z]+)[-\s]?(\d+[A-Z0-9.-]*)$")
_SNOW_NUM_RE = re.compile(r"^S(\d+)[-\s](\d+[A-Z]?)$")

_CATALOG_ALIASES = {
    "fs_number": "FS",
    "fs": "FS",
    "vam_number": "VAM",
    "vam": "VAM",
    "overton_number": "OVERTON",
    "overton": "OVERTON",
    "o": "OVERTON",
    "sheldon_number": "SHELDON",
    "sheldon": "SHELDON",
    "s": "SHELDON",
    "coneca_number": "CONECA",
    "coneca": "CONECA",
    "breen_number": "BREEN",
    "breen": "BREEN",
    "b": "BREEN",
    "snow_number": "SNOW",
    "snow": "SNOW",
}


def normalize_attribution_code(catalog: str, raw: str | None) -> str:
    """Normalize an attribution catalog code to canonical uppercase hyphenated form.

    Raises ValueError if the input contains control characters or exceeds 32 chars.
    """
    if raw is None:
        return ""
    text = str(raw)
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
        raise ValueError(f"Invalid control character in {catalog} code.")
    cleaned = _UNICODE_DASH_RE.sub("-", text).strip().lstrip("#").strip()
    if not cleaned:
        return ""
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).upper()
    kind = _CATALOG_ALIASES.get(catalog.strip().lower(), catalog.strip().upper())

    if kind == "FS":
        if cleaned.startswith("FS"):
            rest = cleaned[2:].lstrip("- ").replace(" ", "-")
            result = f"FS-{rest}" if rest else "FS"
        else:
            result = f"FS-{cleaned.replace(' ', '-')}"
    elif kind == "VAM":
        if cleaned.startswith("VAM"):
            rest = cleaned[3:].lstrip("- ").replace(" ", "-")
            result = f"VAM-{rest}" if rest else "VAM"
        else:
            result = f"VAM-{cleaned.replace(' ', '-')}"
    elif kind == "OVERTON":
        if cleaned.startswith("OVERTON"):
            rest = cleaned[7:].lstrip("- ").replace(" ", "-")
            result = f"O-{rest}" if rest else "O"
        elif cleaned.startswith("O-") or cleaned.startswith("O "):
            rest = cleaned[1:].lstrip("- ").replace(" ", "-")
            result = f"O-{rest}" if rest else "O"
        elif re.match(r"^O\d", cleaned):
            result = f"O-{cleaned[1:]}"
        else:
            result = f"O-{cleaned.replace(' ', '-')}"
    elif kind == "SHELDON":
        if cleaned.startswith("SHELDON"):
            rest = cleaned[7:].lstrip("- ").replace(" ", "-")
            result = f"S-{rest}" if rest else "S"
        elif cleaned.startswith("NC"):
            rest = cleaned[2:].lstrip("- ").replace(" ", "-")
            result = f"NC-{rest}" if rest else "NC"
        elif cleaned.startswith("S-") or cleaned.startswith("S "):
            rest = cleaned[1:].lstrip("- ").replace(" ", "-")
            result = f"S-{rest}" if rest else "S"
        elif re.match(r"^S\d", cleaned):
            result = f"S-{cleaned[1:]}"
        else:
            result = f"S-{cleaned.replace(' ', '-')}"
    elif kind == "CONECA":
        m = _CONECA_PREFIX_RE.match(cleaned)
        if m:
            prefix, digits, suffix = m.groups()
            result = f"{prefix}-{digits.zfill(3)}{suffix}"
        else:
            result = cleaned.replace(" ", "-")
    elif kind == "BREEN":
        if cleaned.startswith("BREEN"):
            rest = cleaned[5:].lstrip("- ").replace(" ", "-")
            result = f"B-{rest}" if rest else "B"
        elif cleaned.startswith("B-") or cleaned.startswith("B "):
            rest = cleaned[1:].lstrip("- ").replace(" ", "-")
            result = f"B-{rest}" if rest else "B"
        elif re.match(r"^B\d", cleaned):
            result = f"B-{cleaned[1:]}"
        else:
            result = f"B-{cleaned.replace(' ', '-')}"
    elif kind == "SNOW":
        base = cleaned[4:].lstrip("- ") if cleaned.startswith("SNOW") else cleaned
        ms = _SNOW_NUM_RE.match(base)
        if ms:
            result = f"S{ms.group(1)}-{ms.group(2)}"
        elif base.startswith("S-") or base.startswith("S "):
            rest = base[1:].lstrip("- ").replace(" ", "-")
            result = f"S-{rest}" if rest else "S"
        elif _SIMPLE_NUM_RE.match(base):
            result = f"S-{base}"
        else:
            mp = _PREFIXED_NUM_RE.match(base)
            result = f"{mp.group(1)}-{mp.group(2)}" if mp else base.replace(" ", "-")
    else:
        result = cleaned.replace(" ", "-")

    if len(result) > 32:
        raise ValueError(f"{catalog} attribution code exceeds 32 characters.")
    return result


def safe_normalize_filter_code(catalog: str, raw: str | None) -> str:
    """Normalize a query-filter code without raising on partial user input."""
    if raw is None:
        return ""
    try:
        return normalize_attribution_code(catalog, raw)
    except ValueError:
        return _UNICODE_DASH_RE.sub("-", str(raw)).strip().lstrip("#").strip().upper()
