from __future__ import annotations

import re
from typing import Any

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
        "patterns": (
            re.compile(r"\bWOUNDED\s+EAGLE\b|\bFS-?901\b", re.I),
        ),
        "premium_tier": "KEY_DATE_COLLECTIBLE",
        "valuation_note": "2000-P Sacagawea 'Wounded Eagle' die gouge variety (major premium over face value).",
    },
    "CHEERIOS_DOLLAR": {
        "code": "CHEERIOS_DOLLAR",
        "label": "Cheerios Sacagawea Variety (FS-902)",
        "patterns": (
            re.compile(r"\bCHEERIOS\b|\bFS-?902\b", re.I),
        ),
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
) -> dict[str, Any]:
    """Detect privy marks, mint errors/varieties, and slab tier value drivers."""
    combined = " ".join(
        part.strip()
        for part in (text, variety, error_type, slab_designation)
        if isinstance(part, str) and part.strip()
    )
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
        if any(pat.search(combined) for pat in entry["patterns"]):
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
