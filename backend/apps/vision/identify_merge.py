"""Best-of-both merge for Front + Back identify candidates."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

LABEL_FIELDS = frozenset(
    {
        "cert_number",
        "grading_service",
        "grade",
        "slab_designation",
        "strike_designation",
        "color_designation",
        "is_details_grade",
        "details_reason",
        "surface_problems",
        "cac_sticker",
        "slab_stickers",
        "variety",
        "error_type",
        "mintage",
        "friedberg_number",
        "pick_number",
        "serial_number",
        "set_name",
        "set_code",
        "card_number",
        "barcode",
    }
)

MERGE_FIELDS = (
    "title",
    "category",
    "country",
    "year",
    "mint_mark",
    "mint_or_refiner",
    "denomination",
    "series",
    "metal_type",
    "grading_service",
    "cert_number",
    "grade",
    "slab_designation",
    "strike_designation",
    "color_designation",
    "is_details_grade",
    "details_reason",
    "surface_problems",
    "cac_sticker",
    "slab_stickers",
    "variety",
    "error_type",
    "mintage",
    "friedberg_number",
    "pick_number",
    "estimated_grade",
    "serial_number",
    "card_game",
    "set_name",
    "set_code",
    "card_number",
    "rarity",
    "card_finish",
    "card_edition",
    "language",
    "raw_condition",
    "notes",
    "taxonomy_path",
)


@dataclass
class FieldConflict:
    field: str
    front_value: Any
    back_value: Any
    front_confidence: float
    back_confidence: float


@dataclass
class MergeResult:
    merged: dict[str, Any]
    conflicts: list[FieldConflict] = field(default_factory=list)
    field_confidences: dict[str, float] = field(default_factory=dict)


def _conf(face: Mapping[str, Any], key: str, default: float = 0.0) -> float:
    fc = face.get("field_confidences") if isinstance(face.get("field_confidences"), dict) else {}
    if key in fc:
        try:
            return float(fc[key])
        except (TypeError, ValueError):
            return default
    try:
        return float(face.get("ai_confidence") or default)
    except (TypeError, ValueError):
        return default


def _label_strength(face: Mapping[str, Any]) -> float:
    """Prefer faces that carry OCR/barcode label evidence for cert-like fields."""
    score = 0.0
    if str(face.get("cert_number") or "").strip():
        score += 1.0
    if str(face.get("grading_service") or "").strip() not in ("", "NONE"):
        score += 0.5
    if str(face.get("grade") or "").strip():
        score += 0.35
    if str(face.get("serial_number") or "").strip():
        score += 0.25
    if str(face.get("set_name") or face.get("card_number") or "").strip():
        score += 0.25
    return score


def merge_identify_faces(
    front: Mapping[str, Any] | None,
    back: Mapping[str, Any] | None,
    *,
    near_tie_delta: float = 0.08,
) -> MergeResult:
    """
    Merge Front/Back identify candidates by per-field confidence.
    Label-bearing face wins cert/barcode/OCR fields when present.
    Near-ties become conflicts; never auto-creates vault items.
    """
    front = dict(front or {})
    back = dict(back or {})
    if not front and not back:
        return MergeResult(merged={})
    if front and not back:
        return MergeResult(
            merged=dict(front),
            field_confidences=dict(front.get("field_confidences") or {}),
        )
    if back and not front:
        return MergeResult(
            merged=dict(back),
            field_confidences=dict(back.get("field_confidences") or {}),
        )

    front_label = _label_strength(front)
    back_label = _label_strength(back)
    merged: dict[str, Any] = {}
    confidences: dict[str, float] = {}
    conflicts: list[FieldConflict] = []

    for key in MERGE_FIELDS:
        fv = front.get(key)
        bv = back.get(key)
        fc = _conf(front, key)
        bc = _conf(back, key)
        f_empty = fv in (None, "", [], {})
        b_empty = bv in (None, "", [], {})
        if f_empty and b_empty:
            continue
        if f_empty:
            merged[key] = bv
            confidences[key] = bc
            continue
        if b_empty:
            merged[key] = fv
            confidences[key] = fc
            continue
        if fv == bv:
            merged[key] = fv
            confidences[key] = max(fc, bc)
            continue

        if key in LABEL_FIELDS:
            if front_label > back_label + 0.05:
                merged[key] = fv
                confidences[key] = fc
                continue
            if back_label > front_label + 0.05:
                merged[key] = bv
                confidences[key] = bc
                continue

        if abs(fc - bc) <= near_tie_delta:
            conflicts.append(
                FieldConflict(
                    field=key,
                    front_value=fv,
                    back_value=bv,
                    front_confidence=fc,
                    back_confidence=bc,
                )
            )
            # Prefer higher confidence; if equal prefer front
            if bc > fc:
                merged[key] = bv
                confidences[key] = bc
            else:
                merged[key] = fv
                confidences[key] = fc
            continue

        if bc > fc:
            merged[key] = bv
            confidences[key] = bc
        else:
            merged[key] = fv
            confidences[key] = fc

    # Carry overall confidence as max of faces
    try:
        merged["ai_confidence"] = max(
            float(front.get("ai_confidence") or 0.0),
            float(back.get("ai_confidence") or 0.0),
        )
    except (TypeError, ValueError):
        merged["ai_confidence"] = confidences.get("title", 0.0)

    merged["field_confidences"] = confidences
    return MergeResult(merged=merged, conflicts=conflicts, field_confidences=confidences)
