"""Shared serial-number normalization and Geiger Silver Bar detection helpers."""

from __future__ import annotations

import re

GEIGER_MISSING_SERIAL_WARNING = (
    "Geiger Silver Bar detected without a visible back serial number — "
    "capture the reverse (back) and record the stamped serial number to "
    "prevent duplicate scans."
)

GEIGER_SERIAL_REQUIRED_ERROR = (
    "Geiger Silver Bars require the serial number stamped on the back "
    "before saving to prevent duplicate scans."
)

_NORM_RE = re.compile(r"[\s\-]+")
_NON_SILVER_METALS = ("gold", "copper", "platinum", "palladium")


def normalize_serial_for_compare(raw: str | None) -> str:
    """Normalize a serial number for case-, space-, and hyphen-insensitive comparison."""
    return _NORM_RE.sub("", (raw or "").strip()).upper()


def is_geiger_silver_bar(
    *,
    title: str = "",
    mint_or_refiner: str = "",
    series: str = "",
    taxonomy_path: str = "",
    metal_type: str = "",
    category: str = "",
) -> bool:
    """Return True when item metadata identifies a Geiger Edelmetalle Silver Bar."""
    cat = (category or "").strip().upper()
    if cat in {"PAPER", "CARD"}:
        return False

    blob = " ".join(
        str(v or "") for v in (title, mint_or_refiner, series, taxonomy_path)
    ).lower()
    if "geiger" not in blob:
        return False

    metal = (metal_type or "").strip().upper()
    if metal == "SILVER":
        return True
    if metal in {"", "NONE"}:
        has_silver = "silver" in blob or "feinsilber" in blob
        has_other = any(m in blob for m in _NON_SILVER_METALS)
        return has_silver and not has_other
    return False
