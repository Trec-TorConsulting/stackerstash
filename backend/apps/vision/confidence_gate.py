"""Deterministic confidence gate & structured telemetry for Vision/OCR identification."""

from __future__ import annotations

from typing import Any

LOCAL_CONFIDENCE_THRESHOLD = 0.88
OCR_TEXT_MIN_CONFIDENCE = 0.70


def check_identity_completeness(category: str, candidate: dict[str, Any]) -> list[str]:
    """Return missing required identity reason codes for the candidate's asset class."""
    cat = (category or candidate.get("category") or "COIN").upper()
    reasons: list[str] = []

    def _has(key: str) -> bool:
        val = candidate.get(key)
        return val not in (None, "", "NONE", 0, "0")

    if cat == "SLAB":
        if not _has("grading_service"):
            reasons.append("MISSING_GRADING_SERVICE")
        if not _has("cert_number"):
            reasons.append("MISSING_CERT_NUMBER")
    elif cat in ("BAR", "ROUND"):
        if not _has("metal_type"):
            reasons.append("MISSING_METAL_TYPE")
        if not _has("weight_value"):
            reasons.append("MISSING_WEIGHT")
        if not (_has("mint_or_refiner") or _has("purity")):
            reasons.append("MISSING_REFINER_OR_PURITY")
    elif cat == "PAPER":
        if not _has("denomination"):
            reasons.append("MISSING_DENOMINATION")
        if not (_has("series_year") or _has("year")):
            reasons.append("MISSING_SERIES_YEAR")
        if not (_has("country") or _has("friedberg_number") or _has("pick_number")):
            reasons.append("MISSING_CATALOG_OR_COUNTRY")
    elif cat == "CARD":
        if not _has("card_game"):
            reasons.append("MISSING_CARD_GAME")
        if not (_has("set_code") or _has("set_name")):
            reasons.append("MISSING_SET")
        if not _has("card_number"):
            reasons.append("MISSING_CARD_NUMBER")
    else:
        if not _has("series"):
            reasons.append("MISSING_SERIES")
        if not _has("year"):
            reasons.append("MISSING_YEAR")
        if not (_has("denomination") or _has("mint_mark")):
            reasons.append("MISSING_DENOM_OR_MINT")
    return reasons


def evaluate_confidence_gate(
    *,
    local_confidence: float,
    candidate: dict[str, Any] | None = None,
    category: str = "COIN",
    force_vision_ai: bool = False,
    allow_ai_escalation: bool = True,
    incomplete_slab: bool = False,
) -> dict[str, Any]:
    """Deterministically decide LOCAL_PASS vs ESCALATED_VISION vs DEFERRED_OFFLINE."""
    conf = max(0.0, min(1.0, float(local_confidence or 0.0)))
    reasons: list[str] = []

    if force_vision_ai:
        return {
            "gate_decision": "ESCALATED_VISION",
            "local_confidence": round(conf, 4),
            "escalation_reasons": ["USER_FORCED_AI"],
            "should_short_circuit": False,
        }

    if conf < LOCAL_CONFIDENCE_THRESHOLD:
        reasons.append("LOW_CONFIDENCE")
    if incomplete_slab:
        reasons.append("INCOMPLETE_SLAB")
    if candidate:
        reasons.extend(check_identity_completeness(category, candidate))
    else:
        reasons.append("NO_LOCAL_CANDIDATE")

    if not reasons:
        return {
            "gate_decision": "LOCAL_PASS",
            "local_confidence": round(conf, 4),
            "escalation_reasons": [],
            "should_short_circuit": True,
        }

    return {
        "gate_decision": "ESCALATED_VISION" if allow_ai_escalation else "DEFERRED_OFFLINE",
        "local_confidence": round(conf, 4),
        "escalation_reasons": reasons,
        "should_short_circuit": False,
    }


def is_ocr_text_confident(ai_confidence: float | int | None) -> bool:
    """Return True only when OCR_TEXT output clears the 0.70 confidence threshold."""
    try:
        return float(ai_confidence or 0.0) >= OCR_TEXT_MIN_CONFIDENCE
    except (TypeError, ValueError):
        return False
