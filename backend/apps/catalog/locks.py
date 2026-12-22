"""Centralized lock enforcement helpers for automated vault reviews and cleanups."""

from __future__ import annotations

from typing import Any

_TAXONOMY_FIELDS = frozenset({"sort_category", "sort_subcategory", "taxonomy_path", "taxonomy_node"})


def is_item_locked(item: Any) -> bool:
    """Return True when the whole item record is locked against automated mutations."""
    return getattr(item, "is_locked", False) is True


def is_field_locked(item: Any, field: str) -> bool:
    """Return True when an automated job MUST NOT modify ``field`` on ``item``.

    Whole-item locks freeze specs, title, grade, market value, taxonomy, and photos,
    while still allowing live spot melt recomputation (``melt_value_unit``).
    """
    if field == "melt_value_unit":
        return False
    if is_item_locked(item):
        return True
    if field in _TAXONOMY_FIELDS and getattr(item, "sort_override", False) is True:
        return True
    prov = getattr(item, "specs_provenance", None)
    if isinstance(prov, dict) and prov.get(field) == "USER":
        return True
    return False


def is_photo_locked(photo: Any) -> bool:
    """Return True when an automated CV cleanup MUST NOT modify ``photo``."""
    if getattr(photo, "is_locked", False) is True:
        return True
    return is_item_locked(getattr(photo, "item", None))
