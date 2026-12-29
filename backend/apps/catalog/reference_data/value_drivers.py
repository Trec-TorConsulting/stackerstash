from __future__ import annotations

import re
from typing import Any


def load_us_series_corpus() -> list[dict[str, Any]]:
    """Load U.S. series master rows from the compiled us_series corpus chunk."""
    from apps.catalog.corpus_runtime import load_compiled_chunk

    return load_compiled_chunk("us_series")

# ---------------------------------------------------------------------------
# Grading Service Tiers & Third-Tier / Self-Slabber Recognition
# ---------------------------------------------------------------------------
GRADING_SERVICE_TIERS: dict[str, frozenset[str]] = {
    "TIER_1": frozenset(
        {
            "PCGS",
            "NGC",
            "CACG",
            "PMG",
            "PCGS_BANKNOTE",
            "PSA",
            "BGS",
            "CGC",
            "SGC",
            "TAG",
        }
    ),
    "TIER_2": frozenset({"ANACS", "ICG"}),
    "TIER_3": frozenset({"SEGS", "OTHER"}),
}

THIRD_TIER_SLAB_BRANDS: dict[str, dict[str, Any]] = {
    "SGS": {
        "code": "SGS",
        "name": "SGS (Star Grading Service)",
        "pattern": re.compile(r"\b(?:SGS|STAR\s+GRADING\s+SERVICE)\b", re.I),
        "notes": "Self-slab / third-tier holder; value near raw coin or bullion dealer price rather than Tier-1 PCGS/NGC MS70.",
    },
    "NNC": {
        "code": "NNC",
        "name": "NNC (National Numismatic Certification)",
        "pattern": re.compile(r"\b(?:NNC|NATIONAL\s+NUMISMATIC\s+CERTIFICATION)\b", re.I),
        "notes": "Third-tier holder; do not price at Tier-1 PCGS/NGC market levels.",
    },
    "INB": {
        "code": "INB",
        "name": "INB (International Numismatic Bureau)",
        "pattern": re.compile(r"\b(?:INB|INTERNATIONAL\s+NUMISMATIC\s+BUREAU)\b", re.I),
        "notes": "Third-tier holder; value near raw coin or bullion dealer price.",
    },
    "PCI": {
        "code": "PCI",
        "name": "PCI Coin Grading",
        "pattern": re.compile(r"\bPCI\b", re.I),
        "notes": "Third-tier / legacy holder; verify grade independently before applying slab premium.",
    },
    "SEGS": {
        "code": "SEGS",
        "name": "SEGS (Sovereign Entities Grading Service)",
        "pattern": re.compile(r"\bSEGS\b", re.I),
        "notes": "Third-tier holder; verify coin grade conservatively against raw comps.",
    },
    "ACG": {
        "code": "ACG",
        "name": "ACG (Accugrade)",
        "pattern": re.compile(r"\b(?:ACG|ACCUGRADE)\b", re.I),
        "notes": "Third-tier holder; value near raw market levels.",
    },
}


def detect_third_tier_slab_brand(text: str) -> str | None:
    """Return canonical third-tier slab brand name if present in text/OCR."""
    raw = str(text or "").strip()
    if not raw:
        return None
    for brand in THIRD_TIER_SLAB_BRANDS.values():
        if brand["pattern"].search(raw):
            return str(brand["name"])
    return None


def classify_grading_tier(grading_service: str | None, text: str = "") -> str:
    """Classify grading service into TIER_1, TIER_2, TIER_3, or RAW."""
    srv = str(grading_service or "").strip().upper()
    if detect_third_tier_slab_brand(text) and srv not in GRADING_SERVICE_TIERS["TIER_1"]:
        return "TIER_3"
    if srv in GRADING_SERVICE_TIERS["TIER_1"]:
        return "TIER_1"
    if srv in GRADING_SERVICE_TIERS["TIER_2"]:
        return "TIER_2"
    if srv in GRADING_SERVICE_TIERS["TIER_3"]:
        return "TIER_3"
    return "RAW"


# ---------------------------------------------------------------------------
# Key Collector Value Drivers: Privy Marks & Major Mint Errors / Varieties
# ---------------------------------------------------------------------------
PRIVY_MARK_CATALOG: dict[str, dict[str, Any]] = {
    "250_LIBERTY_BELL": {
        "code": "250_LIBERTY_BELL",
        "label": "250th Anniversary Liberty Bell Privy",
        "patterns": (
            re.compile(r"\b(?:LIBERTY\s+BELL\s+PRIVY|250(?:TH)?\s+(?:ANNIVERSARY\s+)?PRIVY|SEMIQUINCENTENNIAL\s+PRIVY)\b", re.I),
        ),
        "premium_tier": "SEMI_NUMISMATIC",
        "valuation_note": "2026 U.S. Mint 250th Anniversary Liberty Bell privy strike; limited-edition release trading at a collector premium over standard issues.",
    },
    "9_11_PRIVY": {
        "code": "9_11_PRIVY",
        "label": "9/11 Privy",
        "patterns": (
            re.compile(r"\b(?:9[-/\s]?11\s*PRIVY|SEPTEMBER\s+11\s*PRIVY|TWIN\s+TOWERS\s*PRIVY|9[-/\s]?11\s+MEMORIAL\s+PRIVY)\b", re.I),
        ),
        "premium_tier": "SEMI_NUMISMATIC",
        "valuation_note": "9/11 commemorative privy strike; niche collector premium over base bullion or circulating issue.",
    },
    "V75": {
        "code": "V75",
        "label": "V75 WWII 75th Anniversary Privy",
        "patterns": (
            re.compile(r"\bV\s*-?\s*75(?:\s+PRIVY)?\b", re.I),
        ),
        "premium_tier": "KEY_DATE_COLLECTIBLE",
        "valuation_note": "2020 V75 WWII 75th Anniversary privy mark (key low-mintage release commanding strong collector premium).",
    },
    "STAR_PRIVY": {
        "code": "STAR_PRIVY",
        "label": "Star Privy",
        "patterns": (
            re.compile(r"\bEIGHT\s+POINTED\s+STAR\s+PRIVY\b|\bSTAR\s+PRIVY\b", re.I),
        ),
        "premium_tier": "SEMI_NUMISMATIC",
        "valuation_note": "2024 Eight-Pointed Star Privy American Silver Eagle (500,000 mintage; significant premium over bullion ASE).",
    },
    "EAGLE_PRIVY": {
        "code": "EAGLE_PRIVY",
        "label": "Eagle Privy",
        "patterns": (
            re.compile(r"\bEAGLE\s+PRIVY\b", re.I),
        ),
        "premium_tier": "SEMI_NUMISMATIC",
        "valuation_note": "2025 Eagle Privy American Silver Eagle (limited privy strike commanding premium over standard bullion).",
    },
    "ARMY_250": {
        "code": "ARMY_250",
        "label": "U.S. Army 250th Anniversary Privy",
        "patterns": (
            re.compile(r"\bARMY\s+(?:250(?:TH)?\s+)?PRIVY\b", re.I),
        ),
        "premium_tier": "SEMI_NUMISMATIC",
        "valuation_note": "2025 250th Anniversary U.S. Army privy strike (limited mintage collector premium).",
    },
    "NAVY_250": {
        "code": "NAVY_250",
        "label": "U.S. Navy 250th Anniversary Privy",
        "patterns": (
            re.compile(r"\bNAVY\s+(?:250(?:TH)?\s+)?PRIVY\b", re.I),
        ),
        "premium_tier": "SEMI_NUMISMATIC",
        "valuation_note": "2025 250th Anniversary U.S. Navy privy strike (limited mintage collector premium).",
    },
    "MARINE_CORPS_250": {
        "code": "MARINE_CORPS_250",
        "label": "U.S. Marine Corps 250th Anniversary Privy",
        "patterns": (
            re.compile(r"\b(?:MARINE\s+CORPS|USMC)\s+(?:250(?:TH)?\s+)?PRIVY\b", re.I),
        ),
        "premium_tier": "SEMI_NUMISMATIC",
        "valuation_note": "2025 250th Anniversary Marine Corps privy strike (limited mintage collector premium).",
    },
    "O_PRIVY": {
        "code": "O_PRIVY",
        "label": "New Orleans 'O' Privy",
        "patterns": (
            re.compile(r"\bO\s+PRIVY\b", re.I),
        ),
        "premium_tier": "SEMI_NUMISMATIC",
        "valuation_note": "2021 Morgan Dollar 'O' Privy mark (175,000 mintage; high demand key modern issue).",
    },
    "CC_PRIVY": {
        "code": "CC_PRIVY",
        "label": "Carson City 'CC' Privy",
        "patterns": (
            re.compile(r"\bCC\s+PRIVY\b", re.I),
        ),
        "premium_tier": "KEY_DATE_COLLECTIBLE",
        "valuation_note": "2021 Morgan Dollar 'CC' Privy mark (175,000 mintage; strongest premium of 2021 Morgan privies).",
    },
    "GENERIC_PRIVY": {
        "code": "PRIVY_MARK",
        "label": "Privy Mark Issue",
        "patterns": (
            re.compile(r"\bPRIVY(?:\s+MARK)?\b", re.I),
        ),
        "premium_tier": "SEMI_NUMISMATIC",
        "valuation_note": "Confirmed privy mark issue; limited-mintage privy variants trade above standard bullion/circulating strikes.",
    },
}


ERROR_AND_VARIETY_CATALOG: dict[str, dict[str, Any]] = {
    "MISSING_EDGE_LETTERING": {
        "code": "MISSING_EDGE_LETTERING",
        "label": "Missing Edge Lettering Error",
        "patterns": (
            re.compile(r"\bMISSING\s+EDGE\s+LETTERING\b|\bGODLESS\s+DOLLAR\b", re.I),
        ),
        "premium_tier": "NUMISMATIC",
        "valuation_note": "Major mint error (Missing Edge Lettering) commanding substantial collector premium over face value.",
    },
    "WOUNDED_EAGLE": {
        "code": "WOUNDED_EAGLE",
        "label": "Wounded Eagle Variety (FS-901)",
        "patterns": (re.compile(r"\bWOUNDED\s+EAGLE\b", re.I),),
        "scoped_code_patterns": (re.compile(r"\bFS-?901\b", re.I),),
        "required_series_pattern": re.compile(r"\bSACAGAWEA\b", re.I),
        "required_year": 2000,
        "premium_tier": "KEY_DATE_COLLECTIBLE",
        "valuation_note": "2000-P Sacagawea 'Wounded Eagle' die gouge variety (major premium over face value).",
    },
    "CHEERIOS_DOLLAR": {
        "code": "CHEERIOS_DOLLAR",
        "label": "Cheerios Sacagawea Variety (FS-902)",
        "patterns": (re.compile(r"\bCHEERIOS\b", re.I),),
        "scoped_code_patterns": (re.compile(r"\bFS-?902\b", re.I),),
        "required_series_pattern": re.compile(r"\bSACAGAWEA\b", re.I),
        "required_year": 2000,
        "premium_tier": "KEY_DATE_COLLECTIBLE",
        "valuation_note": "Rare 2000-P Cheerios pattern reverse tail-feathers variety (high numismatic value).",
    },
    "DOUBLED_DIE": {
        "code": "DOUBLED_DIE",
        "label": "Doubled Die Variety (DDO/DDR)",
        "patterns": (
            re.compile(r"\b(?:DDO|DDR|DOUBLE[D]?\s+DIE(?:\s+(?:OBVERSE|REVERSE))?)\b", re.I),
        ),
        "premium_tier": "NUMISMATIC",
        "valuation_note": "True hub-doubled die variety (DDO/DDR); verify die markers and value well above ordinary strikes.",
    },
    "REPUNCHED_MINT_MARK": {
        "code": "REPUNCHED_MINT_MARK",
        "label": "Repunched / Over Mint Mark (RPM/OMM)",
        "patterns": (
            re.compile(r"\b(?:RPM|OMM|REPUNCHED\s+MINT\s+MARK|OVER\s+MINT\s+MARK)\b", re.I),
        ),
        "premium_tier": "NUMISMATIC",
        "valuation_note": "Die variety (RPM/OMM) carrying collector premium over standard date/mint issues.",
    },
    "OFF_CENTER_STRIKE": {
        "code": "OFF_CENTER_STRIKE",
        "label": "Off-Center Mint Error",
        "patterns": (
            re.compile(r"\bOFF[-\s]?CENTER\b", re.I),
        ),
        "premium_tier": "NUMISMATIC",
        "valuation_note": "Dramatic off-center strike mint error (pieces showing full date trade at highest premiums).",
    },
    "BROADSTRIKE_ERROR": {
        "code": "BROADSTRIKE_ERROR",
        "label": "Broadstrike Mint Error",
        "patterns": (
            re.compile(r"\bBROAD\s*STR(?:UCK|IKE)\b", re.I),
        ),
        "premium_tier": "NUMISMATIC",
        "valuation_note": "Out-of-collar broadstrike mint error commanding collector error premium.",
    },
    "WRONG_PLANCHET": {
        "code": "WRONG_PLANCHET",
        "label": "Wrong Planchet / Off-Metal Error",
        "patterns": (
            re.compile(r"\b(?:WRONG\s+PLANCHET|OFF[-\s]?METAL|STRUCK\s+ON\s+(?:CENT|NICKEL|DIME|QUARTER|SILVER)\s+PLANCHET)\b", re.I),
        ),
        "premium_tier": "KEY_DATE_COLLECTIBLE",
        "valuation_note": "High-value wrong-planchet / off-metal mint error.",
    },
    "CUD_OR_CLIP": {
        "code": "CUD_OR_CLIP",
        "label": "Cud Die Break / Clipped Planchet",
        "patterns": (
            re.compile(r"\b(?:CLIPPED\s+PLANCHET|CURVED\s+CLIP|RETAINED\s+CUD|\bCUD\b\s+ERROR)\b", re.I),
        ),
        "premium_tier": "NUMISMATIC",
        "valuation_note": "Notable mint error (cud die break or clipped planchet) carrying collector premium.",
    },
    "SPECIALLY_STRUCK_FINISH": {
        "code": "SPECIALLY_STRUCK_FINISH",
        "label": "Reverse Proof / Enhanced / Burnished Finish",
        "patterns": (
            re.compile(r"\b(?:REVERSE\s+PROOF|ENHANCED\s+REVERSE\s+PROOF|ENHANCED\s+UNCIRCULATED|BURNISHED)\b", re.I),
        ),
        "premium_tier": "SEMI_NUMISMATIC",
        "valuation_note": "Low-mintage collector finish (Reverse Proof / Enhanced / Burnished) pricing above bullion strike.",
    },
}


def detect_value_drivers(
    text: str,
    *,
    variety: str = "",
    error_type: str = "",
    slab_designation: str = "",
    grading_service: str = "",
    series: str = "",
    year: str | int | None = None,
) -> dict[str, Any]:
    """Detect privy marks, mint errors/varieties, and slab tier value drivers."""
    combined = " ".join(
        part.strip()
        for part in (text, series, str(year or ""), variety, error_type, slab_designation)
        if isinstance(part, str) and part.strip()
    )
    series_blob = f"{series} {text}".strip()
    yr_match = re.search(r"\b(1[7-9]\d{2}|20[0-3]\d)\b", str(year or "") or text)
    yr_int = int(yr_match.group(1)) if yr_match else None
    privy_matches: list[dict[str, str]] = []
    seen_privy_codes: set[str] = set()
    for key, entry in PRIVY_MARK_CATALOG.items():
        if key == "GENERIC_PRIVY" and privy_matches:
            continue
        if any(pat.search(combined) for pat in entry["patterns"]):
            code = str(entry["code"])
            if code not in seen_privy_codes:
                seen_privy_codes.add(code)
                privy_matches.append(
                    {
                        "code": code,
                        "label": str(entry["label"]),
                        "premium_tier": str(entry["premium_tier"]),
                        "valuation_note": str(entry["valuation_note"]),
                    }
                )

    error_matches: list[dict[str, str]] = []
    seen_err_codes: set[str] = set()
    for entry in ERROR_AND_VARIETY_CATALOG.values():
        matched = any(pat.search(combined) for pat in entry["patterns"])
        if not matched and entry.get("scoped_code_patterns"):
            code_hit = any(pat.search(combined) for pat in entry["scoped_code_patterns"])
            req_series = entry.get("required_series_pattern")
            req_year = entry.get("required_year")
            if code_hit:
                series_ok = req_series is None or bool(req_series.search(series_blob))
                year_ok = req_year is None or (yr_int is not None and yr_int == req_year)
                matched = series_ok and year_ok
        if matched:
            code = str(entry["code"])
            if code not in seen_err_codes:
                seen_err_codes.add(code)
                error_matches.append(
                    {
                        "code": code,
                        "label": str(entry["label"]),
                        "premium_tier": str(entry["premium_tier"]),
                        "valuation_note": str(entry["valuation_note"]),
                    }
                )

    explicit_error = str(error_type or "").strip()
    explicit_error_active = bool(
        explicit_error
        and explicit_error.upper() not in {"NONE", "N/A", "NA", "NO", "NULL"}
    )

    grading_tier = classify_grading_tier(grading_service, combined)
    third_tier_brand = detect_third_tier_slab_brand(combined)

    has_numismatic_premium_driver = bool(
        privy_matches or error_matches or explicit_error_active
    )

    prompt_lines: list[str] = []
    for p in privy_matches:
        prompt_lines.append(f"- PRIVY MARK ({p['label']}): {p['valuation_note']}")
    for e in error_matches:
        prompt_lines.append(f"- ERROR / VARIETY ({e['label']}): {e['valuation_note']}")
    if explicit_error_active and not error_matches:
        prompt_lines.append(
            f"- RECORDED MINT ERROR ({explicit_error}): Evaluate authenticated error premium over standard strike."
        )
    if grading_tier == "TIER_3":
        brand_note = third_tier_brand or "Third-tier / unverified slab holder"
        prompt_lines.append(
            f"- HOLDER TIER ({brand_note}): NOT Tier-1 PCGS/NGC/CACG. Do NOT apply Tier-1 MS70/PF70 slab premiums; price near raw/bullion market value."
        )

    return {
        "privy_marks": privy_matches,
        "privy_code": privy_matches[0]["code"] if privy_matches else "",
        "privy_label": privy_matches[0]["label"] if privy_matches else "",
        "errors_and_varieties": error_matches,
        "error_code": (
            error_matches[0]["code"]
            if error_matches
            else (re.sub(r"[^A-Z0-9]+", "_", explicit_error.upper()).strip("_") if explicit_error_active else "")
        ),
        "grading_tier": grading_tier,
        "third_tier_brand": third_tier_brand,
        "has_numismatic_premium_driver": has_numismatic_premium_driver,
        "prompt_summary": "\n".join(prompt_lines),
    }


SERIES_YEAR_RANGES: tuple[tuple[re.Pattern[str], str, tuple[tuple[int, int], ...]], ...] = (
    (re.compile(r"\bbarber\s+half\b", re.I), "Barber Half Dollar", ((1892, 1915),)),
    (re.compile(r"\bbarber\s+quarter\b", re.I), "Barber Quarter", ((1892, 1916),)),
    (re.compile(r"\bbarber\s+dime\b", re.I), "Barber Dime", ((1892, 1916),)),
    (re.compile(r"\bmorgan\b.*\bdollar\b|\bdollar\b.*\bmorgan\b", re.I), "Morgan Dollar", ((1878, 1921), (2021, 2030))),
    (re.compile(r"\bpeace\b.*\bdollar\b|\bdollar\b.*\bpeace\b", re.I), "Peace Dollar", ((1921, 1935), (2021, 2030))),
    (re.compile(r"\bcapped\s+bust\s+half\b", re.I), "Capped Bust Half Dollar", ((1807, 1839),)),
    (re.compile(r"\bwalking\s+liberty\s+half\b", re.I), "Walking Liberty Half Dollar", ((1916, 1947),)),
    (re.compile(r"\bfranklin\s+half\b", re.I), "Franklin Half Dollar", ((1948, 1963),)),
    (re.compile(r"\bmercury\s+dime\b", re.I), "Mercury Dime", ((1916, 1945),)),
    (re.compile(r"\bstanding\s+liberty\s+quarter\b", re.I), "Standing Liberty Quarter", ((1916, 1930),)),
    (re.compile(r"\bbuffalo\s+nickel\b", re.I), "Buffalo Nickel", ((1913, 1938),)),
)


def detect_valuation_anomalies(
    *,
    title: str = "",
    series: str = "",
    year: str = "",
    grading_service: str = "",
    grade: str = "",
    metal_type: str = "",
) -> dict[str, Any]:
    """Detect impossible series years or implausible Tier-3 MS70 business-strike grades."""
    warnings: list[str] = []
    combined = f"{title} {series}".strip()
    yr_match = re.search(r"\b(1[7-9]\d{2}|20[0-3]\d)\b", str(year or "") or title)
    yr_int = int(yr_match.group(1)) if yr_match else None

    if yr_int is not None and combined:
        for pat, label, periods in SERIES_YEAR_RANGES:
            if pat.search(combined) and not any(min_y <= yr_int <= max_y for min_y, max_y in periods):
                ranges_str = ", ".join(f"{min_y}-{max_y}" for min_y, max_y in periods)
                warnings.append(
                    f"Series-year mismatch: {label} was minted {ranges_str}, not {yr_int}; verify date/OCR before trusting price."
                )
                break

    tier = classify_grading_tier(grading_service, combined)
    grade_up = re.sub(r"[\s-]+", "", str(grade or "").upper())
    is_ms70 = grade_up.startswith(("MS70", "PF70", "PR70"))
    is_business_us_circ = bool(
        re.search(r"\b(quarter|dime|nickel|cent|penny|half\s+dollar)\b", combined, re.I)
        and not re.search(r"\b(silver\s+eagle|gold\s+eagle|proof|commemorative)\b", combined, re.I)
        and str(metal_type or "").upper() in {"", "NONE", "COPPER"}
    )
    impossible_ms70 = bool(is_ms70 and tier == "TIER_3" and is_business_us_circ)
    if impossible_ms70:
        warnings.append(
            "Implausible MS70 on third-tier/OTHER business-strike circulating coin; capped to raw/circulating baseline."
        )

    return {
        "warnings": warnings,
        "impossible_ms70": impossible_ms70,
        "has_year_mismatch": any(w.startswith("Series-year mismatch") for w in warnings),
    }
