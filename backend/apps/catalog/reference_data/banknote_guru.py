from __future__ import annotations

import re
from typing import Any

# ---------------------------------------------------------------------------
# Federal Reserve Bank Districts (12 Districts: A1 to L12)
# ---------------------------------------------------------------------------
FRB_DISTRICTS: dict[str, dict[str, str]] = {
    "A": {"number": "1", "code": "A1", "bank": "Boston", "letter": "A"},
    "B": {"number": "2", "code": "B2", "bank": "New York", "letter": "B"},
    "C": {"number": "3", "code": "C3", "bank": "Philadelphia", "letter": "C"},
    "D": {"number": "4", "code": "D4", "bank": "Cleveland", "letter": "D"},
    "E": {"number": "5", "code": "E5", "bank": "Richmond", "letter": "E"},
    "F": {"number": "6", "code": "F6", "bank": "Atlanta", "letter": "F"},
    "G": {"number": "7", "code": "G7", "bank": "Chicago", "letter": "G"},
    "H": {"number": "8", "code": "H8", "bank": "St. Louis", "letter": "H"},
    "I": {"number": "9", "code": "I9", "bank": "Minneapolis", "letter": "I"},
    "J": {"number": "10", "code": "J10", "bank": "Kansas City", "letter": "J"},
    "K": {"number": "11", "code": "K11", "bank": "Dallas", "letter": "K"},
    "L": {"number": "12", "code": "L12", "bank": "San Francisco", "letter": "L"},
}

# ---------------------------------------------------------------------------
# Goldback Complete State Matrix (unified from goldback.py — 12 active states)
# ---------------------------------------------------------------------------
from apps.catalog.goldback import GOLDBACK_STATES  # noqa: E402

_GOLDBACK_FIRST_YEARS: dict[str, int] = {
    "Utah": 2019,
    "Nevada": 2020,
    "New Hampshire": 2021,
    "Wyoming": 2022,
    "South Dakota": 2023,
    "Florida": 2024,
    "Oklahoma": 2025,
    "Arizona": 2025,
    "Idaho": 2026,
    "California": 2026,
    "Washington D.C.": 2026,
    "Texas": 2026,
}

GOLDBACK_STATE_MATRIX: dict[str, dict[str, Any]] = {
    st.upper(): {
        "state": st,
        "first_year": _GOLDBACK_FIRST_YEARS.get(st, 2025),
        "has_alpha": True,
        "series_active": True,
    }
    for st in GOLDBACK_STATES
}

# ---------------------------------------------------------------------------
# US FRN Series-to-Treasurer / Secretary Signature Validation Matrix (BEP PD)
# ---------------------------------------------------------------------------
FRN_SIGNATURE_MATRIX: dict[str, list[tuple[str, str]]] = {
    "1996": [("withrow", "rubin")],
    "1999": [("withrow", "summers")],
    "2001": [("marin", "o'neill")],
    "2003": [("marin", "snow")],
    "2003A": [("cabral", "snow")],
    "2006": [("cabral", "paulson")],
    "2009": [("rios", "geithner")],
    "2013": [("rios", "lew")],
    "2017": [("carranza", "mnuchin")],
    "2017A": [("carranza", "mnuchin")],
    "2021": [("malerba", "yellen")],
}


def validate_frn_signatures(
    series_year: str,
    treasurer: str,
    secretary: str,
) -> dict[str, Any]:
    """Validate US FRN (series_year, treasurer, secretary) against public-domain BEP pairings."""
    sy = (series_year or "").strip().upper()
    tr = (treasurer or "").strip().lower()
    sec = (secretary or "").strip().lower()
    if not sy or (not tr and not sec):
        return {"valid": None, "mismatch": False, "expected": FRN_SIGNATURE_MATRIX.get(sy, [])}
    pairs = FRN_SIGNATURE_MATRIX.get(sy)
    if not pairs:
        return {"valid": None, "mismatch": False, "expected": []}
    matched = any((not tr or t in tr) and (not sec or s in sec) for t, s in pairs)
    if matched:
        return {"valid": True, "mismatch": False, "expected": pairs}
    return {
        "valid": False,
        "mismatch": True,
        "expected": pairs,
        "warning": (
            f"Signature pair ({treasurer or '?'} / {secretary or '?'}) does not match "
            f"official BEP records for Series {sy}."
        ),
    }


def _classify_print_run_rarity(print_run: int | None) -> str:
    if print_run is None or print_run <= 0:
        return "SCARCE"
    if print_run <= 640_000:
        return "RARE"
    if print_run <= 1_280_000:
        return "SCARCE"
    if print_run <= 3_200_000:
        return "SEMI_SCARCE"
    return "COMMON"


def lookup_star_note_run(
    series: str,
    denomination: str,
    frb_district: str,
    serial_num: int | None,
    *,
    block: str = "",
) -> dict[str, Any] | None:
    """Query StaticBanknoteSpec(STAR_RUN) with strict exact matching.

    Requires exact series (including suffix), exact numeric denomination,
    district match for Federal Reserve Notes, block match when recorded,
    and exactly one matching run (overlapping candidates return None).
    """
    from apps.catalog.reference_matching import (
        normalize_frb_district,
        normalize_star_block,
        normalize_star_denomination,
        normalize_star_series,
    )

    if serial_num is None:
        return None
    try:
        sn_int = int(serial_num)
    except (TypeError, ValueError):
        return None
    if sn_int <= 0:
        return None

    target_series = normalize_star_series(series)
    target_denom = normalize_star_denomination(denomination)
    if not target_series or target_denom is None:
        return None

    target_district = normalize_frb_district(frb_district)
    target_block = normalize_star_block(block)

    try:
        from apps.catalog.reference_models import StaticBanknoteSpec

        candidates = list(
            StaticBanknoteSpec.objects.filter(
                record_kind=StaticBanknoteSpec.RecordKind.STAR_RUN,
                serial_range_start__lte=sn_int,
                serial_range_end__gte=sn_int,
            )
        )
        matches: list[StaticBanknoteSpec] = []
        for row in candidates:
            if normalize_star_series(row.series) != target_series:
                continue
            if normalize_star_denomination(row.denomination) != target_denom:
                continue

            row_dist = normalize_frb_district(row.frb_district)
            is_frn = bool(row_dist) or "federal reserve" in (row.title or "").lower()
            if is_frn:
                if not target_district or (row_dist and row_dist != target_district):
                    continue
            elif row_dist and target_district and row_dist != target_district:
                continue

            row_block = normalize_star_block((row.extra_specs or {}).get("block"))
            if row_block:
                if not target_block or target_block != row_block:
                    continue

            matches.append(row)

        if len(matches) != 1:
            return None
        row = matches[0]
        return {
            "ref_key": row.ref_key,
            "print_run_size": row.print_run_size,
            "star_note_rarity_tier": _classify_print_run_rarity(row.print_run_size),
        }
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Deterministic Fancy Serial Number Detector & Scorer
# ---------------------------------------------------------------------------
def _bump_common(rarity: str, to: str) -> str:
    """Upgrade only COMMON rarity; any rarer tier assigned earlier is preserved."""
    return to if rarity == "COMMON" else rarity


def _is_date_serial(digits: str) -> bool:
    """Check if 8 digits match MMDDYYYY or YYYYMMDD date format."""
    if len(digits) != 8:
        return False
    # MMDDYYYY
    mm = int(digits[:2])
    dd = int(digits[2:4])
    yyyy = int(digits[4:])
    if 1 <= mm <= 12 and 1 <= dd <= 31 and 1776 <= yyyy <= 2030:
        return True
    # YYYYMMDD
    yyyy2 = int(digits[:4])
    mm2 = int(digits[4:6])
    dd2 = int(digits[6:])
    if 1776 <= yyyy2 <= 2030 and 1 <= mm2 <= 12 and 1 <= dd2 <= 31:
        return True
    return False


def analyze_us_serial(
    serial_number: str,
    *,
    series: str = "",
    denomination: str = "",
) -> dict[str, Any]:
    """
    Deterministically analyze a US currency serial number for fancy patterns,
    rarity tiers, Federal Reserve Bank district, and replacement/facility markers.
    """
    raw = (serial_number or "").strip().upper()
    if not raw:
        return {
            "cleaned": "",
            "is_valid_us_serial": False,
            "patterns": [],
            "rarity_tier": "COMMON",
            "summary": "Empty serial number",
        }

    is_star = "*" in raw or raw.endswith("STAR")
    is_fw = "FW" in raw or "FORT WORTH" in raw

    # Extract leading letter, digits, trailing letter/star
    # Standard modern US serial: 1-2 prefix letters, 8 digits, 1 suffix letter or star
    m = re.search(r"([A-Z]{1,2})\s*(\d{8})\s*([A-Z\*])", raw)
    if m:
        prefix, digits, suffix = m.group(1), m.group(2), m.group(3)
    else:
        # Fallback to extracting just digits
        m_dig = re.search(r"(\d{4,8})", raw)
        if not m_dig:
            return {
                "cleaned": raw,
                "is_valid_us_serial": False,
                "patterns": [],
                "rarity_tier": "COMMON",
                "summary": "Could not extract digits from serial",
            }
        digits = m_dig.group(1).zfill(8)
        prefix = raw[0] if raw and raw[0].isalpha() else ""
        suffix = "*" if is_star else (raw[-1] if raw and raw[-1].isalpha() else "")

    # Resolve FRB district from first letter of prefix (or second on modern 1996+ series)
    frb_letter = prefix[-1] if len(prefix) >= 2 else (prefix[0] if prefix else "")
    district_info = FRB_DISTRICTS.get(frb_letter, {})

    patterns: list[str] = []
    rarity = "COMMON"

    # Analyze digits
    unique_digits = set(digits)
    num_unique = len(unique_digits)
    numeric_val = int(digits)

    # 1. Solid (all 8 identical)
    if num_unique == 1:
        patterns.append("SOLID")
        rarity = "GRAIL"
    # 2. Near Solid (7 identical)
    elif max(digits.count(d) for d in unique_digits) == 7:
        patterns.append("NEAR_SOLID")
        rarity = "ULTRA_RARE"
    # 3. Low Serial (< 1000)
    if numeric_val < 1000:
        patterns.append("LOW_SERIAL")
        if numeric_val <= 10:
            rarity = "GRAIL"
        elif numeric_val <= 100 and rarity != "GRAIL":
            rarity = "ULTRA_RARE"
        else:
            rarity = _bump_common(rarity, "RARE")
    # 4. High Serial (> 99999000)
    elif numeric_val > 99999000:
        patterns.append("HIGH_SERIAL")
        rarity = "ULTRA_RARE" if numeric_val >= 99999900 else "RARE"
    # 5. Radar (palindromic e.g. 12344321)
    if digits == digits[::-1] and num_unique > 1:
        patterns.append("RADAR")
        if num_unique == 2:
            patterns.append("SUPER_RADAR")
            rarity = "ULTRA_RARE"
        else:
            rarity = _bump_common(rarity, "RARE")
    # 6. Repeater (e.g. 12341234 or 12121212)
    if digits[:4] == digits[4:] and num_unique > 1:
        patterns.append("REPEATER")
        if digits[:2] * 4 == digits:
            patterns.append("SUPER_REPEATER")
            rarity = "ULTRA_RARE"
        else:
            rarity = _bump_common(rarity, "RARE")
    # 7. Binary (exactly 2 unique digits)
    if num_unique == 2:
        patterns.append("BINARY")
        if set(unique_digits).issubset({"0", "1"}):
            patterns.append("TRUE_BINARY")
            if rarity in ("COMMON", "RARE"):
                rarity = "ULTRA_RARE"
        elif rarity == "COMMON":
            rarity = "SCARCE"
    # 8. Ladder (ascending or descending)
    if digits in ("01234567", "12345678", "23456789", "98765432", "87654321", "76543210"):
        patterns.append("LADDER")
        rarity = "GRAIL" if digits in ("12345678", "87654321") else "ULTRA_RARE"
    # 9. Rotator / Flipper (reads upside down using 0, 1, 6, 8, 9)
    rotator_map = {"0": "0", "1": "1", "6": "9", "8": "8", "9": "6"}
    if all(d in rotator_map for d in digits):
        rotated = "".join(rotator_map[d] for d in reversed(digits))
        if rotated == digits:
            patterns.append("ROTATOR")
            if rarity in ("COMMON", "SCARCE"):
                rarity = "RARE"
    # 10. Bookends (first 2-3 match last 2-3)
    if digits[:2] == digits[-2:] and "REPEATER" not in patterns:
        patterns.append("BOOKENDS")
        if rarity == "COMMON":
            rarity = "MINOR"
    # 11. Birthday / Date Serial
    if _is_date_serial(digits) and num_unique >= 4:
        patterns.append("BIRTHDAY")
        rarity = _bump_common(rarity, "SCARCE")
    # 12. Star note (wired to BEP StaticBanknoteSpec STAR_RUN print-run lookup)
    star_run_info: dict[str, Any] | None = None
    star_note_rarity_tier = "NONE"
    if is_star:
        patterns.append("STAR_NOTE")
        star_run_info = (
            lookup_star_note_run(
                series=series,
                denomination=denomination,
                frb_district=district_info.get("code", ""),
                serial_num=numeric_val,
                block=prefix,
            )
            if (series and denomination)
            else None
        )
        if star_run_info:
            star_note_rarity_tier = star_run_info["star_note_rarity_tier"]
            rarity = star_note_rarity_tier if rarity == "COMMON" else rarity
        else:
            star_note_rarity_tier = "SCARCE"
            if rarity == "COMMON":
                rarity = "SCARCE"

    summary_parts = []
    if is_star:
        summary_parts.append("Star Note")
    if patterns:
        summary_parts.append(" / ".join(p.replace("_", " ").title() for p in patterns))
    else:
        summary_parts.append("Standard Serial")

    return {
        "cleaned": f"{prefix}{digits}{suffix}".strip(),
        "digits": digits,
        "is_valid_us_serial": True,
        "prefix": prefix,
        "suffix": suffix,
        "is_star_note": is_star,
        "star_note_rarity_tier": star_note_rarity_tier,
        "print_run_size": star_run_info["print_run_size"] if star_run_info else None,
        "is_fort_worth": is_fw,
        "frb_district": district_info.get("code", ""),
        "frb_bank": district_info.get("bank", ""),
        "patterns": patterns,
        "rarity_tier": rarity,
        "summary": " — ".join(summary_parts),
    }
