"""Varieties & errors reference: mint-error taxonomy, damage/details parser, designation rules, and overlays."""

from __future__ import annotations

import re
from typing import Any

# Hierarchical mint-error taxonomy (distinguishing true die varieties from mechanical doubling / PMD).
MINT_ERROR_TAXONOMY: dict[str, dict[str, Any]] = {
    "OFF_CENTER": {"class": "STRIKE", "is_mint_error": True, "severity_metric": "percent_off_center"},
    "BROADSTRIKE": {"class": "STRIKE", "is_mint_error": True, "severity_metric": "diameter_mm"},
    "WRONG_PLANCHET": {"class": "PLANCHET", "is_mint_error": True, "severity_metric": "weight_g"},
    "CLIPPED_PLANCHET": {"class": "PLANCHET", "is_mint_error": True, "severity_metric": "clip_percent"},
    "CUD": {"class": "DIE", "is_mint_error": True, "severity_metric": "rim_arc_deg"},
    "DIE_BREAK": {"class": "DIE", "is_mint_error": True, "severity_metric": "length_mm"},
    "DOUBLED_DIE_OBVERSE": {"class": "DIE", "is_mint_error": True, "doubled_die_classes": ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX"]},
    "MACHINE_DOUBLING": {"class": "NON_VARIETY_MECHANICAL", "is_mint_error": False, "lookalike_of": "DOUBLED_DIE_OBVERSE", "note": "Flat shelf-like mechanical strike doubling; common and not a die variety."},
    "DIE_DETERIORATION": {"class": "NON_VARIETY_MECHANICAL", "is_mint_error": False, "lookalike_of": "DOUBLED_DIE_OBVERSE"},
}

_DETAILS_REASON_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("CLEANED", re.compile(r"\bcleaned\b|\bwhizzed\b", re.I)),
    ("ENVIRONMENTAL_DAMAGE", re.compile(r"\benvironmental\s+damage\b|\bcorrosion\b", re.I)),
    ("QUESTIONABLE_COLOR", re.compile(r"\bquestionable\s+color\b|\bartificial\s+toning\b", re.I)),
    ("SCRATCHED", re.compile(r"\bscratched?\b|\bdeep\s+scratch\b", re.I)),
    ("ALTERED_SURFACES", re.compile(r"\baltered\s+surfaces?\b|\btooled\b|\bplugged\b|\bholed\b", re.I)),
)

# Per-service designation eligibility (service -> designation -> rules).
DESIGNATION_ELIGIBILITY_RULES: dict[str, dict[str, dict[str, Any]]] = {
    "PCGS": {
        "FS": {"series_contains": "jefferson", "min_grade": 60},
        "FB": {"series_contains": "mercury", "min_grade": 60},
        "FBL": {"series_contains": "franklin", "min_grade": 60},
        "FH": {"series_contains": "standing liberty", "min_grade": 60},
        "DMPL": {"series_contains": "morgan", "min_grade": 60},
        "DCAM": {"strike": "PROOF", "min_grade": 60},
    },
    "NGC": {
        "FS": {"series_contains": "jefferson", "min_grade": 60},
        "FT": {"series_contains": "roosevelt", "min_grade": 60},
        "FB": {"series_contains": "mercury", "min_grade": 60},
        "FBL": {"series_contains": "franklin", "min_grade": 60},
        "UCAM": {"strike": "PROOF", "min_grade": 60},
        "PL": {"series_contains": "morgan", "min_grade": 60},
    },
}

_ATTRIBUTION_PREFIXES: dict[str, str] = {
    "VAM": "VAM",
    "FS": "FS",
    "CONECA": "CONECA",
    "SNOW": "S",
    "OVERTON": "O",
    "SHELDON": "S",
    "BREEN": "B",
    "WB": "WB",
    "GREER": "G",
    "FORTIN": "F",
    "CHARLTON": "CH",
}

BULLION_SURFACE_DIAGNOSTICS: dict[str, str] = {
    "MILK_SPOTS": "White hazy detergent/borax residue on modern silver bullion; does not reduce fine silver weight.",
    "COPPER_SPOTS": "Small reddish spots on gold bullion from trace copper impurities reacting with air.",
    "HAIRLINES": "Fine parallel micro-scratches from wiping or improper handling.",
    "WHIZZED": "Artificially burnished/abraded surface mimicking mint luster; qualifies as altered surface.",
    "ARTIFICIAL_TONING": "Non-natural accelerated surface oxidation.",
}


def parse_details_grade_canonical(raw_grade: str, service: str = "") -> dict[str, Any]:
    text = (raw_grade or "").strip()
    is_details = bool(re.search(r"\b(?:details|genuine|net)\b", text, re.I))
    reasons = [code for code, pat in _DETAILS_REASON_PATTERNS if pat.search(text)]
    if reasons:
        is_details = True
    return {
        "service": (service or "").strip().upper(),
        "raw_grade": text,
        "is_details": is_details,
        "reasons": reasons,
    }


def evaluate_designation_eligibility(
    *,
    service: str,
    series: str,
    grade_num: int,
    designation: str,
    is_proof: bool = False,
) -> bool:
    svc_rules = DESIGNATION_ELIGIBILITY_RULES.get((service or "").strip().upper(), {})
    rule = svc_rules.get((designation or "").strip().upper())
    if rule is None:
        return False
    if int(grade_num) < int(rule.get("min_grade", 0)):
        return False
    if rule.get("strike") == "PROOF" and not is_proof:
        return False
    needle = rule.get("series_contains")
    if needle and needle not in (series or "").strip().lower():
        return False
    return True


def normalize_attribution_code(system: str, code: str) -> str:
    sys_key = (system or "").strip().upper()
    prefix = _ATTRIBUTION_PREFIXES.get(sys_key, sys_key)
    cleaned = re.sub(r"\s+", "", (code or "").strip().upper())
    if not cleaned:
        return ""
    if cleaned.startswith(f"{prefix}-"):
        return cleaned
    return f"{prefix}-{cleaned}"


def validate_overlay_coordinates(overlay: dict[str, Any]) -> bool:
    """Ensure die-marker overlay coordinates sit inside normalized [0, 1] bounds."""
    try:
        x = float(overlay["x"])
        y = float(overlay["y"])
        r = float(overlay.get("radius", 0.05))
    except (KeyError, TypeError, ValueError):
        return False
    return 0.0 <= x <= 1.0 and 0.0 <= y <= 1.0 and 0.0 < r <= 0.5
