from __future__ import annotations

import json
import re
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Sheldon 1–70 Scale (Coins) and PMG 1–70 Scale (Paper)
# ---------------------------------------------------------------------------
SHELDON_SCALE_MAP: dict[int, dict[str, str]] = {
    1: {"code": "PO-1", "name": "Poor", "description": "Identifiable type and date, heavily worn"},
    2: {"code": "FR-2", "name": "Fair", "description": "Mostly worn smooth but major details outlined"},
    3: {"code": "AG-3", "name": "About Good", "description": "Heavily worn with portions of lettering blending into rim"},
    4: {"code": "G-4", "name": "Good", "description": "Heavily worn, major designs visible in outline"},
    6: {"code": "G-6", "name": "Good Plus", "description": "Fully distinct rim and complete outer devices"},
    8: {"code": "VG-8", "name": "Very Good", "description": "Well worn with design details beginning to show"},
    10: {"code": "VG-10", "name": "Very Good Plus", "description": "Slightly clearer inner design elements"},
    12: {"code": "F-12", "name": "Fine", "description": "Moderate wear on higher points, all letters sharp"},
    15: {"code": "F-15", "name": "Fine Plus", "description": "Recessed areas sharp, higher points moderately flattened"},
    20: {"code": "VF-20", "name": "Very Fine", "description": "Moderate wear on high relief areas, clear lines"},
    25: {"code": "VF-25", "name": "Very Fine Plus", "description": "All major features sharp with light-to-moderate wear"},
    30: {"code": "VF-30", "name": "Choice Very Fine", "description": "Light wear on high points, crisp legends"},
    35: {"code": "VF-35", "name": "Choice Very Fine Plus", "description": "Light wear, traces of mint luster in protected areas"},
    40: {"code": "EF-40", "name": "Extremely Fine", "description": "Light wear on highest points, luster in protected areas"},
    45: {"code": "EF-45", "name": "Choice Extremely Fine", "description": "Very light wear, substantial remaining mint luster"},
    50: {"code": "AU-50", "name": "About Uncirculated", "description": "Traces of wear or friction on high points, half luster remains"},
    53: {"code": "AU-53", "name": "About Uncirculated Plus", "description": "Light friction on high points, more than half luster"},
    55: {"code": "AU-55", "name": "Choice About Uncirculated", "description": "Slight friction on high points, 75%+ luster present"},
    58: {"code": "AU-58", "name": "Choice About Uncirculated Plus", "description": "Virtually uncirculated with slight cabinet friction"},
    60: {"code": "MS-60", "name": "Mint State 60", "description": "Uncirculated with heavy bag marks or dull luster"},
    61: {"code": "MS-61", "name": "Mint State 61", "description": "Uncirculated, multiple contact marks and scuffs"},
    62: {"code": "MS-62", "name": "Mint State 62", "description": "Uncirculated with noticeable contact marks"},
    63: {"code": "MS-63", "name": "Mint State 63 (Choice)", "description": "Moderate contact marks, attractive luster"},
    64: {"code": "MS-64", "name": "Mint State 64 (Near Gem)", "description": "Few scattered contact marks, very pleasing luster"},
    65: {"code": "MS-65", "name": "Mint State 65 (Gem)", "description": "High quality luster and strike, minimal minor marks"},
    66: {"code": "MS-66", "name": "Mint State 66 (Premium Gem)", "description": "Exceptional strike and luster, few minor distractions"},
    67: {"code": "MS-67", "name": "Mint State 67 (Superb Gem)", "description": "Sharp strike, pristine luster, virtually mark-free"},
    68: {"code": "MS-68", "name": "Mint State 68", "description": "Near perfection, microscopic imperfections only"},
    69: {"code": "MS-69", "name": "Mint State 69 (Near Perfect)", "description": "Virtually flawless with extraordinary eye appeal"},
    70: {"code": "MS-70", "name": "Mint State 70 (Perfect)", "description": "Flawless coin under 5x magnification, full strike and luster"},
}

# ---------------------------------------------------------------------------
# Strike & Paper Designations
# ---------------------------------------------------------------------------
COIN_STRIKE_DESIGNATIONS: dict[str, dict[str, str]] = {
    "DMPL": {"code": "DMPL", "name": "Deep Mirror Prooflike", "service": "PCGS", "desc": "6+ inch mirror reflection both sides (Morgan Dollars)"},
    "DPL": {"code": "DPL", "name": "Deep Prooflike", "service": "NGC", "desc": "NGC equivalent of DMPL"},
    "PL": {"code": "PL", "name": "Prooflike", "service": "PCGS/NGC", "desc": "2 to 4 inch mirror reflection in fields"},
    "CAM": {"code": "CAM", "name": "Cameo", "service": "PCGS/NGC", "desc": "Frosted devices contrasting with mirror fields on proofs"},
    "DCAM": {"code": "DCAM", "name": "Deep Cameo", "service": "PCGS", "desc": "Heavy frost on all devices with deep reflective fields"},
    "UC": {"code": "UC", "name": "Ultra Cameo", "service": "NGC", "desc": "NGC equivalent to Deep Cameo (DCAM)"},
    "FB": {"code": "FB", "name": "Full Bands", "service": "PCGS/NGC", "desc": "Completely split horizontal crossbands on Mercury Dimes or Roosevelts"},
    "FSB": {"code": "FSB", "name": "Full Split Bands", "service": "ANACS", "desc": "ANACS designation for split bands on Mercury Dimes"},
    "FS": {"code": "FS", "name": "Full Steps", "service": "PCGS/NGC", "desc": "5 or 6 complete uninterrupted steps on Monticello (Jefferson Nickels)"},
    "FBL": {"code": "FBL", "name": "Full Bell Lines", "service": "PCGS/NGC", "desc": "Complete horizontal lower bell lines on Franklin Halves"},
    "FH": {"code": "FH", "name": "Full Head", "service": "PCGS/NGC", "desc": "Complete hair line and ear hole on Standing Liberty Quarters"},
    "RD": {"code": "RD", "name": "Red", "service": "PCGS/NGC", "desc": "95%+ original red mint luster on copper coinage"},
    "RB": {"code": "RB", "name": "Red-Brown", "service": "PCGS/NGC", "desc": "Between 5% and 95% red mint color on copper"},
    "BN": {"code": "BN", "name": "Brown", "service": "PCGS/NGC", "desc": "Less than 5% red color; toned brown copper"},
}

BANKNOTE_DESIGNATIONS: dict[str, dict[str, str]] = {
    "EPQ": {"code": "EPQ", "name": "Exceptional Paper Quality", "service": "PMG", "desc": "Original paper without chemical, physical, or optical alterations"},
    "PPQ": {"code": "PPQ", "name": "Premium Paper Quality", "service": "PCGS_BANKNOTE", "desc": "Completely original paper surfaces and embossing"},
    "STAR": {"code": "STAR", "name": "Star Note (Replacement)", "service": "BEP", "desc": "Official replacement note printed with star symbol in serial"},
    "SPECIMEN": {"code": "SPECIMEN", "name": "Specimen Note", "service": "ALL", "desc": "Official archival or sample note with specimen overprint/perforation"},
}

# ---------------------------------------------------------------------------
# Card Grading Scales & Official Centering Rubrics
# ---------------------------------------------------------------------------
CARD_CONDITION_SCALES: dict[str, str] = {
    "10_GEM_MINT": "10 (Gem Mint / Pristine)",
    "9.5_MINT_PLUS": "9.5 (Mint+ / Gem Mint BGS)",
    "9_MINT": "9 (Mint)",
    "8.5_NM_MINT_PLUS": "8.5 (NM-MT+)",
    "8_NM_MINT": "8 (Near Mint-Mint)",
    "7.5_NM_PLUS": "7.5 (Near Mint+)",
    "7_NEAR_MINT": "7 (Near Mint)",
    "6_EX_MINT": "6 (Excellent-Mint)",
    "5_EXCELLENT": "5 (Excellent)",
    "4_VERY_GOOD_EX": "4 (Very Good-Excellent)",
    "3_VERY_GOOD": "3 (Very Good)",
    "2_GOOD": "2 (Good)",
    "1_POOR": "1 (Poor)",
}

CARD_CENTERING_RUBRICS: dict[str, dict[str, Any]] = {
    "PSA_10": {"service": "PSA", "grade": "10", "front_tolerance": "55/45 to 60/40", "back_tolerance": "75/25", "desc": "Gem Mint standard"},
    "PSA_9": {"service": "PSA", "grade": "9", "front_tolerance": "60/40", "back_tolerance": "90/10", "desc": "Mint standard (with discretionary leeway)"},
    "PSA_8": {"service": "PSA", "grade": "8", "front_tolerance": "70/30", "back_tolerance": "90/10", "desc": "Near Mint-Mint standard"},
    "BGS_BLACK_LABEL": {"service": "BGS", "grade": "10 Black Label", "front_tolerance": "50/50", "back_tolerance": "50/50", "desc": "Perfect subgrades 10/10/10/10"},
    "BGS_PRISTINE_10": {"service": "BGS", "grade": "10 Pristine", "front_tolerance": "50/50 to 55/45", "back_tolerance": "60/40", "desc": "Three 10s and one 9.5 subgrade minimum"},
    "BGS_GEM_9.5": {"service": "BGS", "grade": "9.5 Gem Mint", "front_tolerance": "50/50 to 55/45", "back_tolerance": "60/40", "desc": "Three 9.5s and one 9.0 subgrade minimum"},
    "CGC_PRISTINE_10": {"service": "CGC", "grade": "10 Pristine", "front_tolerance": "50/50", "back_tolerance": "55/45", "desc": "Flawless under 10x magnification"},
    "TAG_1000": {"service": "TAG", "grade": "1000", "front_tolerance": "Sub-millimeter algorithmic measurement", "back_tolerance": "DIG verification report", "desc": "Algorithmic 1000-point photogrammetry score"},
}

# ---------------------------------------------------------------------------
# Vintage Slab Generation Detector & Old Holder Premiums
# ---------------------------------------------------------------------------
_SLAB_GENERATION_PATTERNS: list[tuple[re.Pattern[str], dict[str, str]]] = [
    (
        re.compile(r"\b(?:RATTLER|GEN\s*1(?:\.2)?)\b", re.I),
        {
            "service": "PCGS",
            "generation": "Gen 1.2 (Rattler)",
            "era": "1986–1989",
            "premium_tier": "HIGH",
            "notes": "Small white two-piece holder where coin rattles inside; highly collected with strong green label premium.",
        },
    ),
    (
        re.compile(r"\b(?:DOILY|GEN\s*2(?:\.1)?)\b", re.I),
        {
            "service": "PCGS",
            "generation": "Gen 2.1 (Doily)",
            "era": "1989",
            "premium_tier": "VERY_HIGH",
            "notes": "Intricate lace-like doily background print; in use for only ~6 months; exceptionally scarce collector holder.",
        },
    ),
    (
        re.compile(r"\b(?:OGH|OLD\s+GREEN\s+HOLDER|GEN\s*3)\b", re.I),
        {
            "service": "PCGS",
            "generation": "Gen 3 (Old Green Holder / OGH)",
            "era": "1990–1998",
            "premium_tier": "MEDIUM_HIGH",
            "notes": "Classic dark green label; renowned for conservative grading standards and CAC bean stickering candidates.",
        },
    ),
    (
        re.compile(r"\b(?:FATTY|OLD\s+FATTY|NGC\s+NO\s+LINE)\b", re.I),
        {
            "service": "NGC",
            "generation": "NGC Fatty (Gen 1–3)",
            "era": "1987–1997",
            "premium_tier": "MEDIUM_HIGH",
            "notes": "Thick two-piece NGC holder without top rim line; conservative early NGC grading standard.",
        },
    ),
    (
        re.compile(r"\b(?:PSA\s+OLD\s+FLIP|PSA\s+RED\s+BORDER|PSA\s+GEN\s*1)\b", re.I),
        {
            "service": "PSA",
            "generation": "PSA Gen 1 / Old Flip",
            "era": "1991–1999",
            "premium_tier": "MEDIUM",
            "notes": "Early PSA label without hologram or modern security features.",
        },
    ),
    (
        re.compile(r"\b(?:PCGS\s+BLUE\s+LABEL|GEN\s*4(?:\.\d)?)\b", re.I),
        {
            "service": "PCGS",
            "generation": "Gen 4 (Blue Label)",
            "era": "1998–2005",
            "premium_tier": "LOW",
            "notes": "Classic blue PCGS label transitional generation after OGH.",
        },
    ),
    (
        re.compile(r"\b(?:GOLD\s+SHIELD|PCGS\s+SECURE|NFC\s+SHIELD|GEN\s*[56])\b", re.I),
        {
            "service": "PCGS",
            "generation": "Gen 5–6 (Secure / Gold Shield / NFC)",
            "era": "2010–Present",
            "premium_tier": "STANDARD",
            "notes": "Modern PCGS tamper-evident holder with Gold Shield imaging and NFC chip.",
        },
    ),
    (
        re.compile(r"\b(?:EDGEVIEW|NGC\s+SCRATCH\s+RESISTANT|NGC\s+GEN\s*[4-6])\b", re.I),
        {
            "service": "NGC",
            "generation": "NGC EdgeView / Modern",
            "era": "2008–Present",
            "premium_tier": "STANDARD",
            "notes": "Modern NGC four-prong EdgeView clear-rim holder.",
        },
    ),
    (
        re.compile(r"\b(?:ANACS\s+SOAPBOX|SOAPBOX|SMALL\s+WHITE\s+HOLDER)\b", re.I),
        {
            "service": "ANACS",
            "generation": "ANACS Small White 'Soapbox'",
            "era": "1990–2006",
            "premium_tier": "MEDIUM_HIGH",
            "notes": "Compact white two-piece ANACS holder valued by variety collectors for conservative early grading.",
        },
    ),
    (
        re.compile(r"\bSAMPLE\s+SLAB\b", re.I),
        {
            "service": "ALL",
            "generation": "Promotional Sample Slab",
            "era": "1986–Present",
            "premium_tier": "COLLECTIBLE",
            "notes": "Show/promotional sample slab (00000000 or Sample cert); collected separately as exonumia.",
        },
    ),
]


_DETAILS_REASON_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(?:IMPROPERLY\s+)?CLEANED\b", re.I), "Cleaned"),
    (re.compile(r"\bQUESTIONABLE\s+COLOR\b", re.I), "Questionable Color"),
    (re.compile(r"\bENVIRONMENTAL\s+DAMAGE\b", re.I), "Environmental Damage"),
    (re.compile(r"\bCORROSION\b", re.I), "Corrosion"),
    (re.compile(r"\bSCRATCH(?:ED|ES)?\b", re.I), "Scratched"),
    (re.compile(r"\bALTERED\s+SURFACES?\b", re.I), "Altered Surfaces"),
    (re.compile(r"\bWHIZZED\b", re.I), "Whizzed"),
    (re.compile(r"\bTOOLED\b", re.I), "Tooled"),
    (re.compile(r"\bBENT\b", re.I), "Bent"),
    (re.compile(r"\bPLUGGED\b", re.I), "Plugged"),
    (re.compile(r"\bDAMAGE[D]?\b", re.I), "Damaged"),
    (re.compile(r"\bGENUINE\b", re.I), "Genuine (No Numeric Grade)"),
)
_DETAILS_FLAG_RE = re.compile(r"\b(?:DETAILS|GENUINE|NOT\s+GRADABLE|NO\s+GRADE)\b", re.I)


def parse_details_grade(grade_text: str, slab_designation: str = "") -> dict[str, Any]:
    """
    Detect non-numeric / problem-coin Details or Genuine slab labels so valuation
    does not apply straight-grade MS/PF price-guide premiums.
    """
    combined = f"{grade_text or ''} {slab_designation or ''}".strip()
    if not combined:
        return {"is_details_grade": False, "details_reason": None}

    reason = None
    for pat, label in _DETAILS_REASON_PATTERNS:
        if pat.search(combined):
            reason = label
            break

    is_details = bool(_DETAILS_FLAG_RE.search(combined) or reason is not None)
    return {
        "is_details_grade": is_details,
        "details_reason": reason or ("Details" if is_details else None),
    }


def detect_slab_generation(text: str) -> dict[str, str] | None:
    """Detect whether slab text or cert description indicates a vintage holder generation."""
    if not text:
        return None
    for pattern, info in _SLAB_GENERATION_PATTERNS:
        if pattern.search(text):
            return dict(info)
    return None


def get_cac_eligibility(grading_service: str, grade: str) -> dict[str, Any]:
    """
    Return CAC (Certified Acceptance Corp) Green/Gold sticker eligibility.
    CAC evaluates PCGS and NGC slabs only; CACG is their own grading service.
    """
    srv = (grading_service or "").strip().upper()
    is_eligible = srv in ("PCGS", "NGC")
    return {
        "eligible_for_cac_sticker": is_eligible,
        "eligible_services": ["PCGS", "NGC"],
        "verification_url": "https://www.caccoin.com",
        "description": "CAC awards Green Bean for solid/high-end for the grade, Gold Bean for undergraded items.",
        "note": "CACG is CAC's standalone grading service; CAC stickering applies to PCGS and NGC holders.",
    }


# ---------------------------------------------------------------------------
# Collector Glossary & Hobby Jargon Lookup
# ---------------------------------------------------------------------------
COLLECTOR_GLOSSARY: dict[str, dict[str, str]] = {
    "VAM": {"term": "VAM", "category": "COIN", "full_name": "Van Allen-Mallis", "desc": "Comprehensive variety reference system for Morgan and Peace silver dollars by Leroy Van Allen and A. George Mallis."},
    "DDO": {"term": "DDO", "category": "COIN", "full_name": "Doubled Die Obverse", "desc": "Minting error where the obverse die received multiple misaligned impressions from the hub."},
    "DDR": {"term": "DDR", "category": "COIN", "full_name": "Doubled Die Reverse", "desc": "Minting error where the reverse die received multiple misaligned impressions from the hub."},
    "RPM": {"term": "RPM", "category": "COIN", "full_name": "Repunched Mint Mark", "desc": "Mint mark punched into the working die more than once in slightly different positions."},
    "OMM": {"term": "OMM", "category": "COIN", "full_name": "Over Mint Mark", "desc": "One mint mark punched over a different mint mark on the same die (e.g. 1938-D/S)."},
    "OGH": {"term": "OGH", "category": "COIN", "full_name": "Old Green Holder", "desc": "PCGS slab generation (1990–1998) featuring a green label, often commanding a market premium."},
    "CAC": {"term": "CAC", "category": "COIN", "full_name": "Certified Acceptance Corporation", "desc": "Independent third-party verification that affixes Green (solid for grade) or Gold (undergraded) stickers."},
    "EPQ": {"term": "EPQ", "category": "PAPER", "full_name": "Exceptional Paper Quality", "desc": "PMG paper designation denoting completely original, unpressed, chemically unaltered banknote paper."},
    "PPQ": {"term": "PPQ", "category": "PAPER", "full_name": "Premium Paper Quality", "desc": "PCGS Banknote designation for unaltered, original paper surfaces with crisp embossing."},
    "RPA": {"term": "RPA", "category": "CARD", "full_name": "Rookie Patch Auto", "desc": "High-end modern sports card featuring a rookie player, authentic game-worn patch swatch, and on-card or sticker autograph."},
    "SSP": {"term": "SSP", "category": "CARD", "full_name": "Super Short Print", "desc": "Trading card inserted into packs at an extremely low print run / high rarity ratio."},
    "SIR": {"term": "SIR", "category": "CARD", "full_name": "Special Illustration Rare", "desc": "Modern Pokémon TCG top-tier rarity card featuring textured full-card artwork."},
    "SAR": {"term": "SAR", "category": "CARD", "full_name": "Special Art Rare", "desc": "Japanese Pokémon TCG equivalent of Special Illustration Rare."},
    "TG": {"term": "TG", "category": "CARD", "full_name": "Trainer Gallery", "desc": "Subset of Pokémon cards highlighting Pokémon paired with their iconic trainer."},
    "REFRACTOR": {"term": "REFRACTOR", "category": "CARD", "full_name": "Refractor / Rainbow Parallel", "desc": "Metallic foil card treatment introduced by Topps Chrome that reflects rainbow light spectrums."},
}


def lookup_glossary_term(term: str) -> dict[str, str] | None:
    """Return dictionary definition and metadata for a collector abbreviation or slang term."""
    key = re.sub(r"[^A-Za-z0-9]", "", term or "").upper()
    if key in COLLECTOR_GLOSSARY:
        return COLLECTOR_GLOSSARY[key]
    if key in COIN_STRIKE_DESIGNATIONS:
        c = COIN_STRIKE_DESIGNATIONS[key]
        return {"term": c["code"], "category": "COIN", "full_name": c["name"], "desc": c["desc"]}
    if key in BANKNOTE_DESIGNATIONS:
        b = BANKNOTE_DESIGNATIONS[key]
        return {"term": b["code"], "category": "PAPER", "full_name": b["name"], "desc": b["desc"]}
    return None


from .value_drivers import (  # noqa: E402, F401
    GRADING_SERVICE_TIERS,
    classify_grading_tier,
    detect_third_tier_slab_brand,
    detect_value_drivers,
)

# ---------------------------------------------------------------------------
# Photograde Manifest, Numeric Grade Parser & Series-Eligibility Guardrails
# ---------------------------------------------------------------------------
_REF_DATA_DIR = Path(__file__).resolve().parent


@lru_cache(maxsize=1)
def load_photograde_plates() -> dict[str, Any]:
    path = _REF_DATA_DIR / "photograde_plates.json"
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_designation_eligibility() -> dict[str, Any]:
    path = _REF_DATA_DIR / "designation_eligibility.json"
    return json.loads(path.read_text(encoding="utf-8"))


DESIGNATION_ELIGIBILITY: dict[str, Any] = load_designation_eligibility()

_ADJECTIVAL_GRADE_MAP: tuple[tuple[re.Pattern[str], Decimal], ...] = (
    (re.compile(r"\b(?:GEM\s+BU|GEM\s+UNC|GEM\s+MINT)\b", re.I), Decimal("65.0")),
    (re.compile(r"\b(?:CHOICE\s+BU|CHOICE\s+UNC)\b", re.I), Decimal("63.0")),
    (re.compile(r"\b(?:BU|UNCIRCULATED|UNC|BRILLIANT\s+UNC)\b", re.I), Decimal("60.0")),
    (re.compile(r"\b(?:CHOICE\s+AU|CH\.?\s*AU)\b", re.I), Decimal("55.0")),
    (re.compile(r"\b(?:ABOUT\s+UNC|AU)\b", re.I), Decimal("50.0")),
    (re.compile(r"\b(?:CHOICE\s+[EX]F|CH\.?\s*[EX]F)\b", re.I), Decimal("45.0")),
    (re.compile(r"\b(?:EXTREMELY\s+FINE|XF|EF)\b", re.I), Decimal("40.0")),
    (re.compile(r"\b(?:CHOICE\s+VF|CH\.?\s*VF)\b", re.I), Decimal("30.0")),
    (re.compile(r"\b(?:VERY\s+FINE|VF)\b", re.I), Decimal("20.0")),
    (re.compile(r"\b(?:FINE|F)\b", re.I), Decimal("12.0")),
    (re.compile(r"\b(?:VERY\s+GOOD|VG)\b", re.I), Decimal("8.0")),
    (re.compile(r"\b(?:ABOUT\s+GOOD|AG)\b", re.I), Decimal("3.0")),
    (re.compile(r"\b(?:GOOD|G)\b", re.I), Decimal("4.0")),
    (re.compile(r"\b(?:FAIR|FR)\b", re.I), Decimal("2.0")),
    (re.compile(r"\b(?:POOR|PO)\b", re.I), Decimal("1.0")),
)

_CARD_ALPHA_GRADE_MAP: dict[str, Decimal] = {
    "GEM MT": Decimal("10.0"),
    "GEM MINT": Decimal("10.0"),
    "PRISTINE": Decimal("10.0"),
    "MINT": Decimal("9.0"),
    "NM-MT": Decimal("8.0"),
    "NM": Decimal("7.0"),
    "LP": Decimal("5.0"),
    "MP": Decimal("3.0"),
    "HP": Decimal("2.0"),
    "DMG": Decimal("1.0"),
}

_NUMERIC_PREFIX_RE = re.compile(
    r"\b(?:MS|PF|PR|SP|AU|EF|XF|VF|F|VG|G|AG|FR|PO|PMG|GEM\s*MT|NM-MT|NM|EX-MT|EX|MINT|PSA|BGS|CGC|SGC|TAG)[-\s]*(\d{1,2}(?:\.\d)?)\+?\b",
    re.I,
)
_BARE_NUMERIC_RE = re.compile(r"^\s*(\d{1,2}(?:\.\d)?)\+?\s*\*?\s*$")

_DETAILS_ENUM_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(?:IMPROPERLY\s+)?CLEANED\b", re.I), "CLEANED"),
    (re.compile(r"\bQUESTIONABLE\s+COLOR\b", re.I), "QUESTIONABLE_COLOR"),
    (re.compile(r"\bENVIRONMENTAL\s+DAMAGE\b", re.I), "ENVIRONMENTAL_DAMAGE"),
    (re.compile(r"\bCORROSION\b", re.I), "CORROSION"),
    (re.compile(r"\bSCRATCH(?:ED|ES)?\b", re.I), "SCRATCHED"),
    (re.compile(r"\bALTERED\s+SURFACES?\b", re.I), "ALTERED_SURFACES"),
    (re.compile(r"\bWHIZZED\b", re.I), "WHIZZED"),
    (re.compile(r"\bTOOLED\b", re.I), "TOOLED"),
    (re.compile(r"\bBENT\b", re.I), "BENT"),
    (re.compile(r"\bHOLED\b", re.I), "HOLED"),
    (re.compile(r"\bPLUGGED\b", re.I), "PLUGGED"),
    (re.compile(r"\bDAMAGE[D]?\b", re.I), "DAMAGED"),
    (re.compile(r"\bGENUINE\b", re.I), "GENUINE"),
)

_STRIKE_TOKEN_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bDMPL\b|\bDEEP\s+MIRROR\s+PROOFLIKE\b", re.I), "DMPL"),
    (re.compile(r"\bDPL\b|\bDEEP\s+PROOFLIKE\b", re.I), "DPL"),
    (re.compile(r"\bPL\b|\bPROOFLIKE\b", re.I), "PL"),
    (re.compile(r"\bDCAM\b|\bDEEP\s+CAMEO\b", re.I), "DCAM"),
    (re.compile(r"\bUCAM\b|\bULTRA\s+CAMEO\b|\bUC\b", re.I), "UCAM"),
    (re.compile(r"\bCAM\b|\bCAMEO\b", re.I), "CAM"),
    (re.compile(r"\bFSB\b|\bFULL\s+SPLIT\s+BANDS?\b", re.I), "FSB"),
    (re.compile(r"\bFBL\b|\bFULL\s+BELL\s+LINES?\b", re.I), "FBL"),
    (re.compile(r"\bFB\b|\bFULL\s+BANDS?\b", re.I), "FB"),
    (re.compile(r"\bFS\b(?!\s*[-#]?\s*\d)|\bFULL\s+STEPS?\b", re.I), "FS"),
    (re.compile(r"\bFH\b|\bFULL\s+HEAD\b", re.I), "FH"),
)

_COLOR_TOKEN_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bRB\b|\bRED[-\s]BROWN\b", re.I), "RB"),
    (re.compile(r"\bRD\b|\bRED\b", re.I), "RD"),
    (re.compile(r"\bBN\b|\bBROWN\b", re.I), "BN"),
)

_SLAB_KEY_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(?:RATTLER|GEN\s*1(?:\.2)?)\b", re.I), "PCGS_RATTLER"),
    (re.compile(r"\b(?:DOILY|GEN\s*2(?:\.1)?)\b", re.I), "PCGS_DOILY"),
    (re.compile(r"\b(?:OGH|OLD\s+GREEN\s+HOLDER|GEN\s*3)\b", re.I), "PCGS_OGH"),
    (re.compile(r"\b(?:PCGS\s+BLUE\s+LABEL|GEN\s*4(?:\.\d)?)\b", re.I), "PCGS_BLUE"),
    (re.compile(r"\b(?:GOLD\s+SHIELD|PCGS\s+SECURE|NFC\s+SHIELD|GEN\s*[56])\b", re.I), "PCGS_GOLD_SHIELD"),
    (re.compile(r"\b(?:FATTY|OLD\s+FATTY|NGC\s+NO\s+LINE)\b", re.I), "NGC_FATTY"),
    (re.compile(r"\b(?:EDGEVIEW|NGC\s+SCRATCH\s+RESISTANT|NGC\s+GEN\s*[4-6])\b", re.I), "NGC_EDGEVIEW"),
    (re.compile(r"\b(?:ANACS\s+SOAPBOX|SOAPBOX|SMALL\s+WHITE\s+HOLDER)\b", re.I), "ANACS_SOAPBOX"),
    (re.compile(r"\b(?:PSA\s+OLD\s+FLIP|PSA\s+RED\s+BORDER|PSA\s+GEN\s*1)\b", re.I), "PSA_OLD_FLIP"),
    (re.compile(r"\bSAMPLE\s+SLAB\b", re.I), "SAMPLE_SLAB"),
)


def parse_numeric_grade(grade_text: str, category: str = "COIN") -> Decimal | None:
    """Parse a grade string into a sortable numeric Decimal (Sheldon/PMG 1-70, TCG 1-10)."""
    text = (grade_text or "").strip()
    if not text:
        return None
    if _DETAILS_FLAG_RE.search(text):
        return None
    max_val = Decimal("10.0") if (category or "").upper() == "CARD" else Decimal("70.0")
    match = _NUMERIC_PREFIX_RE.search(text) or _BARE_NUMERIC_RE.match(text)
    if match:
        val = Decimal(match.group(1))
        if Decimal("1.0") <= val <= max_val:
            return val.quantize(Decimal("0.1"))
        return None
    if (category or "").upper() == "CARD":
        key = re.sub(r"\s+", " ", text.upper())
        if key in _CARD_ALPHA_GRADE_MAP:
            return _CARD_ALPHA_GRADE_MAP[key]
        return None
    for pat, val in _ADJECTIVAL_GRADE_MAP:
        if pat.search(text):
            return val
    return None


def normalize_slab_generation_key(text: str) -> str:
    """Return normalized slab generation key (e.g. PCGS_OGH) or empty string."""
    if not text:
        return ""
    for pat, key in _SLAB_KEY_PATTERNS:
        if pat.search(text):
            return key
    return ""


def extract_grade_modifiers(
    grade_text: str,
    slab_designation: str = "",
    *,
    category: str = "COIN",
    grading_service: str = "",
) -> dict[str, Any]:
    """Deterministically extract structured grading modifiers from free text."""
    combined = f"{grade_text or ''} {slab_designation or ''}".strip()
    if not combined:
        return {
            "numeric_grade": None,
            "is_details_grade": False,
            "details_reason": "NONE",
            "surface_problems": [],
            "strike_designation": "NONE",
            "color_designation": "NONE",
            "cac_sticker": "NONE",
            "slab_generation": "",
        }
    problems: list[str] = []
    for pat, code in _DETAILS_ENUM_PATTERNS:
        if pat.search(combined) and code not in problems:
            problems.append(code)
    is_details = bool(_DETAILS_FLAG_RE.search(combined) or problems)
    details_reason = problems[0] if problems else ("GENUINE" if is_details else "NONE")

    strike = "NONE"
    for pat, code in _STRIKE_TOKEN_PATTERNS:
        if pat.search(combined):
            strike = code
            break

    color = "NONE"
    for pat, code in _COLOR_TOKEN_PATTERNS:
        if pat.search(combined):
            color = code
            break

    cac = "NONE"
    svc_u = (grading_service or "").strip().upper()
    is_cacg_grade_text = svc_u == "CACG" or bool(
        re.search(
            r"\bCACG\b|\bCAC\s+(?:MS|PF|PR|AU|XF|EF|VF|F|VG|G|AG|FR|PO|GENUINE|DETAILS)\b",
            combined,
            re.I,
        )
    )
    if not is_cacg_grade_text:
        if re.search(r"\bCAC\s+GOLD\b|\bGOLD\s+BEAN\b", combined, re.I):
            cac = "GOLD"
        elif re.search(r"\bCAC(?:\s+GREEN)?\b|\bGREEN\s+BEAN\b", combined, re.I):
            cac = "GREEN"

    return {
        "numeric_grade": None if is_details else parse_numeric_grade(grade_text, category=category),
        "is_details_grade": is_details,
        "details_reason": details_reason,
        "surface_problems": problems,
        "strike_designation": strike,
        "color_designation": color,
        "cac_sticker": cac,
        "slab_generation": normalize_slab_generation_key(combined),
    }


def _is_proof_grade(grade_text: str) -> bool:
    return bool(re.search(r"\b(?:PF|PR|PROOF)[-\s]*\d*\b", grade_text or "", re.I))


def _matches_series_pattern(pattern: str, haystack: str) -> bool:
    p = (pattern or "").strip().lower()
    if not p:
        return False
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(p)}(?![a-z0-9])", haystack))


def _rule_matches_series(rule: dict[str, Any], haystack: str) -> bool:
    excludes = rule.get("exclude_series_patterns") or []
    if excludes and any(_matches_series_pattern(p, haystack) for p in excludes):
        return False
    patterns = rule.get("series_patterns") or []
    if not patterns:
        return True
    return any(_matches_series_pattern(p, haystack) for p in patterns)


def get_eligible_designations_for_series(
    series: str = "",
    *,
    category: str = "COIN",
    grade: str = "",
    title: str = "",
) -> dict[str, list[str]]:
    """Return allowed strike and color designations for the given series/grade."""
    haystack = f"{series or ''} {title or ''}".strip().lower()
    is_proof = _is_proof_grade(grade) or "proof" in haystack
    has_series_hint = bool(haystack)

    strike_cfg = DESIGNATION_ELIGIBILITY.get("strike") or {}
    color_cfg = DESIGNATION_ELIGIBILITY.get("color") or {}

    allowed_strike = ["NONE"]
    for code, rule in strike_cfg.items():
        if rule.get("proof_only"):
            if is_proof or not grade:
                allowed_strike.append(code)
            continue
        if not has_series_hint or _rule_matches_series(rule, haystack):
            allowed_strike.append(code)

    allowed_color = ["NONE"]
    for code, rule in color_cfg.items():
        if not has_series_hint or _rule_matches_series(rule, haystack):
            allowed_color.append(code)

    return {
        "strike_designations": allowed_strike,
        "color_designations": allowed_color,
    }


def validate_designation_for_series(
    series: str = "",
    strike_designation: str = "NONE",
    color_designation: str = "NONE",
    *,
    grade: str = "",
    category: str = "COIN",
    title: str = "",
) -> None:
    """Raise ValueError with eligible series hint if a designation is incompatible."""
    haystack = f"{series or ''} {title or ''}".strip().lower()
    if not haystack:
        return

    strike_code = (strike_designation or "NONE").strip().upper()
    if strike_code and strike_code != "NONE":
        rule = (DESIGNATION_ELIGIBILITY.get("strike") or {}).get(strike_code)
        if rule:
            if rule.get("proof_only"):
                if grade and not _is_proof_grade(grade) and "proof" not in haystack:
                    raise ValueError(
                        f"strike_designation '{strike_code}' is only valid for {rule['eligible_series_label']}."
                    )
            else:
                if not _rule_matches_series(rule, haystack):
                    raise ValueError(
                        f"strike_designation '{strike_code}' is not valid for '{series or title}'. "
                        f"Eligible series: {rule['eligible_series_label']}."
                    )

    color_code = (color_designation or "NONE").strip().upper()
    if color_code and color_code != "NONE":
        rule = (DESIGNATION_ELIGIBILITY.get("color") or {}).get(color_code)
        if rule:
            if not _rule_matches_series(rule, haystack):
                raise ValueError(
                    f"color_designation '{color_code}' is not valid for '{series or title}'. "
                    f"Eligible series: {rule['eligible_series_label']}."
                )


def filter_photograde_plates(series: str = "") -> dict[str, Any]:
    """Return Photograde manifest optionally filtered to a matching series."""
    manifest = load_photograde_plates()
    query = (series or "").strip().lower()
    if not query:
        return manifest
    matched = [
        s
        for s in manifest.get("series") or []
        if query == s["series_id"].lower()
        or query in s["name"].lower()
        or any(alias in query or query in alias for alias in (s.get("aliases") or []))
    ]
    return {**manifest, "series": matched}
