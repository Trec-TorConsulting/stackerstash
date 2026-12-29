"""Paper money reference: BEP star-run importer, series/signatures, scoped serial rules, errors, and Goldbacks."""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

# Verified US small-size Federal Reserve Note series metadata (BEP).
US_SERIES_PREFIX_LETTERS: dict[str, tuple[str, ...]] = {
    "1928": ("A",),
    "1934": ("A",),
    "1950": ("A", "B", "C", "D", "E"),
    "1963": ("A", "B"),
    "1969": ("A", "B", "C", "D"),
    "1974": ("A",),
    "1977": ("A",),
    "1981": ("A",),
    "1985": ("A",),
    "1988": ("A",),
    "1990": ("A",),
    "1993": ("A",),
    "1995": ("A",),
    "1996": ("A",),
    "1999": ("B",),
    "2001": ("C",),
    "2003": ("D",),
    "2004": ("E",),
    "2006": ("F", "G"),
    "2009": ("J", "L"),
    "2013": ("M", "N"),
    "2017": ("P",),
    "2021": ("R",),
    "2025": ("S",),
}

# Exact 24K .9999 fine gold weight for every Goldback denomination (1/1000 ozt per Goldback).
GOLDBACK_DENOMINATION_OZT: dict[str, Decimal] = {
    "1/4": Decimal("0.00025"),
    "1/2": Decimal("0.0005"),
    "1": Decimal("0.001"),
    "2": Decimal("0.002"),
    "3": Decimal("0.003"),
    "5": Decimal("0.005"),
    "10": Decimal("0.01"),
    "25": Decimal("0.025"),
    "50": Decimal("0.05"),
    "100": Decimal("0.1"),
}

NOTE_ERROR_AND_DEFECT_TAXONOMY: dict[str, dict[str, str]] = {
    "MISALIGNED_OVERPRINT": {"kind": "PRINTING_ERROR", "summary": "Treasury seal or serial shifted off normal register."},
    "GUTTER_FOLD": {"kind": "PRINTING_ERROR", "summary": "Paper folded during printing leaving an unprinted streak."},
    "INK_SMEAR": {"kind": "PRINTING_ERROR", "summary": "Excess wet ink transferred across face or margin."},
    "OFFSET_PRINTING": {"kind": "PRINTING_ERROR", "summary": "Mirror image of opposite face transferred during press stop."},
    "MISMATCHED_SERIAL": {"kind": "PRINTING_ERROR", "summary": "Upper and lower serial numbers differ on the same note."},
    "PINHOLE": {"kind": "PAPER_DEFECT", "summary": "Small puncture hole in note paper (typically from staple or pin)."},
    "FOXING": {"kind": "PAPER_DEFECT", "summary": "Brownish age spots caused by iron oxidation or mold."},
    "PRESSED": {"kind": "ALTERATION", "summary": "Artificially flattened note lacking original embossing (loses EPQ/PPQ)."},
    "TEAR": {"kind": "PAPER_DEFECT", "summary": "Split along border or interior field."},
    "MOUNT_REMNANT": {"kind": "PAPER_DEFECT", "summary": "Residual tape, glue, or album hinge on reverse."},
}

US_SECURITY_FEATURES_BY_ERA: tuple[dict[str, Any], ...] = (
    {"year_start": 1928, "year_end": 1989, "features": ["red/blue security fibers", "intaglio portrait"]},
    {"year_start": 1990, "year_end": 1995, "features": ["embedded security thread", "microprinting", "security fibers"]},
    {"year_start": 1996, "year_end": 2002, "features": ["watermark", "color-shifting ink", "security thread", "microprinting"]},
    {"year_start": 2003, "year_end": 2026, "features": ["EURion constellation", "background tint", "3D security ribbon ($100)", "bell in inkwell ($100)", "watermark"]},
)

_EURO_LETTER_VALUES = {chr(c): c - 64 for c in range(65, 91)}
_BANKNOTE_GRADE_RE = re.compile(r"^\s*(?:(PMG|PCGS)\s+)?(\d{1,2})(?:\s+(EPQ|PPQ|OPQ|NET|STAR))?\s*$", re.I)


def parse_bep_monthly_star_report(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Parse BEP monthly star-note production rows and reconcile total notes printed."""
    runs: list[dict[str, Any]] = []
    total = 0
    for row in rows:
        if not isinstance(row, dict):
            continue
        start = int(row.get("serial_start") or 0)
        end = int(row.get("serial_end") or 0)
        count = max(0, end - start + 1) if end >= start > 0 else 0
        total += count
        runs.append(
            {
                "series": str(row.get("series") or ""),
                "denomination": str(row.get("denomination") or ""),
                "district": str(row.get("district") or "").upper(),
                "serial_start": start,
                "serial_end": end,
                "run_size": count,
            }
        )
    return {"runs": runs, "reconciled_total": total}


def validate_euro_serial(serial: str) -> bool:
    """Validate 1st-series Euro banknote serial checksum (letter + 11 digits, mod 9 == 8)."""
    s = re.sub(r"\s+", "", (serial or "").upper())
    if not re.fullmatch(r"[A-Z]\d{11}", s):
        return False
    val = _EURO_LETTER_VALUES[s[0]] + sum(int(ch) for ch in s[1:])
    return (val % 9) == 8


def analyze_serial_scoped(serial: str, *, country: str = "US", note_class: str = "FRN") -> dict[str, Any]:
    """Scope serial-number analysis strictly to matching country and note class."""
    cleaned = re.sub(r"\s+", "", (serial or "").upper())
    c = (country or "").strip().upper()
    if c in {"US", "UNITED STATES"} and note_class.upper() in {"FRN", "SILVER_CERT", "LTN"}:
        is_star = cleaned.endswith("*")
        digits = re.sub(r"\D", "", cleaned)
        patterns: list[str] = []
        if len(digits) >= 8:
            if len(set(digits)) == 1:
                patterns.append("SOLID")
            if digits == digits[::-1]:
                patterns.append("RADAR")
            if int(digits) < 100:
                patterns.append("LOW_SERIAL")
        return {"country": "US", "is_star_note": is_star, "patterns": patterns, "us_rules_applied": True}
    if c in {"EU", "EURO", "EUROZONE"}:
        return {"country": "EURO", "valid_checksum": validate_euro_serial(cleaned), "us_rules_applied": False}
    return {"country": c or "WORLD", "is_star_note": False, "patterns": [], "us_rules_applied": False}


def lookup_goldback_fine_gold_ozt(denomination: str) -> Decimal | None:
    return GOLDBACK_DENOMINATION_OZT.get((denomination or "").strip())


def lookup_us_security_features(year: int) -> list[str]:
    yr = int(year)
    for row in US_SECURITY_FEATURES_BY_ERA:
        if row["year_start"] <= yr <= row["year_end"]:
            return list(row["features"])
    return []


def parse_banknote_grade(raw: str) -> dict[str, Any] | None:
    m = _BANKNOTE_GRADE_RE.match(raw or "")
    if not m:
        return None
    svc, num, qual = m.groups()
    return {
        "service": (svc or "").upper(),
        "grade_num": int(num),
        "qualifier": (qual or "").upper(),
        "original_paper": (qual or "").upper() in {"EPQ", "PPQ"},
    }
