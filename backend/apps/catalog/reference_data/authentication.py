from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Canonical Acoustic Ping Resonance Frequencies & Physical Specs
# Loaded from the single clean-room source of truth shared with Web & Mobile.
# ---------------------------------------------------------------------------
_PING_PROFILES_PATH = Path(__file__).resolve().parent / "acoustic_ping_profiles.json"
_PING_DATA = json.loads(_PING_PROFILES_PATH.read_text(encoding="utf-8"))
ALLOY_SG_SPECS: dict[str, dict[str, Any]] = _PING_DATA["alloy_sg"]
CANONICAL_PHYSICAL_PROFILES: list[dict[str, Any]] = _PING_DATA["profiles"]

PING_FREQUENCIES_HZ: dict[str, dict[str, Any]] = {
    row["key"]: {
        **row,
        "f1_fundamental_hz": row["f1_hz"],
        "f2_harmonic_hz": row["f2_hz"],
        "f3_harmonic_hz": row["f3_hz"],
    }
    for row in CANONICAL_PHYSICAL_PROFILES
}


def has_measured_acoustic_profile(profile: dict[str, Any] | None) -> bool:
    """Return True only when a profile carries a sourced acoustic measurement and tolerance."""
    if not isinstance(profile, dict):
        return False
    source = str(profile.get("measurement_source") or "").strip()
    f1 = profile.get("f1_hz")
    tol = profile.get("tolerance_pct")
    if not source or f1 is None or tol is None:
        return False
    try:
        return float(f1) > 0 and float(tol) > 0
    except (TypeError, ValueError):
        return False


def has_sourced_reed_count(profile: dict[str, Any] | None) -> bool:
    """Return True only when a profile carries a sourced expected reed count."""
    if not isinstance(profile, dict):
        return False
    source = str(profile.get("reed_source") or "").strip()
    reed = profile.get("reed_count")
    return bool(source and reed is not None)


_FRACTIONAL_SIZE_RE = re.compile(
    r"\b(1/20|1/10|1/8|1/5|1/4|1/2|2\s*oz|5\s*oz|10\s*oz|50\s*g|100\s*g|1\s*kg|kilo|tenth|quarter\s+oz|half\s+oz)\b",
    re.I,
)


def _profile_metal(row: dict[str, Any]) -> str:
    alloy = str(row.get("alloy") or "").upper()
    if alloy.startswith("AU"):
        return "GOLD"
    if alloy.startswith("AG"):
        return "SILVER"
    if alloy.startswith("PT"):
        return "PLATINUM"
    if alloy.startswith("PD"):
        return "PALLADIUM"
    if alloy.startswith("CU"):
        return "COPPER"
    return ""


def _infer_blob_metal(blob: str, metal_type: str = "") -> str:
    mt = (metal_type or "").strip().upper()
    if mt in {"GOLD", "SILVER", "PLATINUM", "PALLADIUM", "COPPER"}:
        return mt
    if re.search(r"\bGOLD\b", blob):
        return "GOLD"
    if re.search(r"\bSILVER\b", blob):
        return "SILVER"
    if re.search(r"\bPLATINUM\b", blob):
        return "PLATINUM"
    if re.search(r"\bPALLADIUM\b", blob):
        return "PALLADIUM"
    return ""


def _profile_size_token(key: str) -> str:
    for tok in ("1_10OZ", "1_4OZ", "1_2OZ", "1_20OZ", "2OZ", "5OZ", "10OZ", "1OZ"):
        if tok in key:
            return tok
    return ""


def _blob_size_token(blob: str) -> str:
    if re.search(r"\b1/10\b|\bTENTH\b", blob):
        return "1_10OZ"
    if re.search(r"\b1/4\b|\bQUARTER\s+(?:OZ|OUNCE)\b", blob):
        return "1_4OZ"
    if re.search(r"\b1/2\b|\bHALF\s+(?:OZ|OUNCE)\b", blob):
        return "1_2OZ"
    if re.search(r"\b1/20\b", blob):
        return "1_20OZ"
    if re.search(r"\b(?:2|5|10)\s*(?:OZ|OZT|OUNCE)\b", blob):
        m = re.search(r"\b(2|5|10)\s*(?:OZ|OZT|OUNCE)\b", blob)
        return f"{m.group(1)}OZ" if m else ""
    if re.search(r"\b(?:1\s*(?:KG|KILO)|50\s*G|100\s*G)\b", blob):
        return "OTHER_SIZE"
    if re.search(r"\b1\s*(?:OZ|OZT|OUNCE)\b", blob):
        return "1OZ"
    return ""


def get_physical_profile_for_item(
    title: str = "",
    series: str = "",
    year: str | int | None = None,
    metal_type: str = "",
) -> dict[str, Any] | None:
    """Resolve the canonical physical & multi-mode ping profile for an item.

    Matches by product, metal, size, and year; abstains (returns None) when no
    profile accurately fits the requested size, metal, or era.
    """
    blob = f"{series or ''} {title or ''}".upper()
    year_int: int | None = None
    if year is not None:
        m = re.search(r"\b(1[7-9]\d{2}|20[0-3]\d)\b", str(year))
        year_int = int(m.group(1)) if m else None
    if year_int is None:
        m = re.search(r"\b(1[7-9]\d{2}|20[0-3]\d)\b", blob)
        year_int = int(m.group(1)) if m else None

    item_metal = _infer_blob_metal(blob, metal_type)
    item_size = _blob_size_token(blob)

    # Special-case year-gated Chinese Silver Panda weight transition (2016+)
    if "PANDA" in blob and item_metal != "GOLD" and "GOLD" not in blob:
        if item_size and item_size != "1OZ":
            return None
        if year_int is not None and year_int >= 2016:
            return PING_FREQUENCIES_HZ.get("CHINESE_SILVER_PANDA_2016_PLUS")
        return PING_FREQUENCIES_HZ.get("CHINESE_SILVER_PANDA_PRE2016")

    # Fractional Gold Eagles checked before 1 oz AGE
    if "GOLD EAGLE" in blob or ("AMERICAN EAGLE" in blob and item_metal == "GOLD"):
        if item_size == "1_10OZ":
            return PING_FREQUENCIES_HZ.get("AMERICAN_GOLD_EAGLE_1_10OZ")
        if item_size == "1_4OZ":
            return PING_FREQUENCIES_HZ.get("AMERICAN_GOLD_EAGLE_1_4OZ")
        if item_size == "1_2OZ":
            return PING_FREQUENCIES_HZ.get("AMERICAN_GOLD_EAGLE_1_2OZ")
        if item_size in {"", "1OZ"}:
            return PING_FREQUENCIES_HZ.get("AMERICAN_GOLD_EAGLE_1OZ")
        return None

    for row in CANONICAL_PHYSICAL_PROFILES:
        if row["key"].startswith("CHINESE_SILVER_PANDA"):
            continue
        if row.get("year_min") and (year_int is None or year_int < row["year_min"]):
            continue
        if row.get("year_max") and (year_int is None or year_int > row["year_max"]):
            continue
        row_metal = _profile_metal(row)
        if item_metal and row_metal and item_metal != row_metal:
            continue
        row_size = _profile_size_token(row["key"])
        if item_size and row_size and item_size != row_size:
            continue
        if any(kw in blob for kw in row.get("match_keywords", [])):
            # Guard Buffalo Nickel vs Gold Buffalo
            if row["code"] == "BUFFALO" and "NICKEL" in blob:
                continue
            return PING_FREQUENCIES_HZ[row["key"]]
    return None

# ---------------------------------------------------------------------------
# Sovereign Mint Anti-Counterfeit Security Features Registry
# ---------------------------------------------------------------------------
MINT_SECURITY_FEATURES: dict[str, list[dict[str, str]]] = {
    "ROYAL_CANADIAN_MINT": [
        {"feature": "Bullion DNA Micro-Maple", "introduced_year": "2013", "desc": "Laser-micro-engraved maple leaf with two-digit year viewable under magnification."},
        {"feature": "Radial Lines", "introduced_year": "2015", "desc": "Sub-millimeter radial lines diffracted light pattern machined into master die (gold introduced 2015; silver 2014)."},
    ],
    "ROYAL_MINT_UK": [
        {"feature": "Surface Animation / Latent Image", "introduced_year": "2021", "desc": "Trident morphs into padlock as viewing angle changes."},
        {"feature": "Tincture Lines", "introduced_year": "2021", "desc": "Micro-groove alternating radial lines and micro-text border 'DECUS ET TUTAMEN'."},
    ],
    "US_MINT": [
        {"feature": "Type 2 Missing-Reed Security Notch", "introduced_year": "2021", "desc": "Interrupted reed notch at a specific position along the coin perimeter edge."},
        {"feature": "AW / AW Monogram", "introduced_year": "2021", "desc": "Adolph A. Weinman designer monogram on obverse of Type 2 Silver Eagle."},
    ],
    "GEIGER_EDELMETALLE": [
        {"feature": "UV Light Blue Schloss Guldengossa", "introduced_year": "2017", "desc": "Fluorescent blue LEV emblem visible strictly under 365nm UV blacklight."},
        {"feature": "Ribbed Textured Coin Edge", "introduced_year": "2017", "desc": "Reeded bullion security border on minted square bars."},
    ],
    "PAMP_SUISSE": [
        {"feature": "PAMP Veriscan Surface Fingerprint", "introduced_year": "2015", "desc": "Microscopic surface topography scanning matched against PAMP cloud database."},
        {"feature": "CertiPAMP Assay Card", "introduced_year": "Classic", "desc": "Tamper-evident sealed blister pack with matching serialized bar numbers."},
    ],
}

# ---------------------------------------------------------------------------
# High-Risk Counterfeit Alert Registry
# ---------------------------------------------------------------------------
HIGH_RISK_COUNTERFEITS: list[tuple[re.Pattern[str], dict[str, Any]]] = [
    (
        re.compile(r"\b1909[-\s]?S\s*VDB\b", re.I),
        {
            "target": "1909-S VDB Lincoln Cent",
            "risk_level": "CRITICAL",
            "common_fakes": ["Added 'S' mint mark", "Added 'V.D.B.' initials", "Altered 1909 plain cents"],
            "diagnostics": [
                "Genuine 'S' mint mark has parallel serifs with notch in upper serif.",
                "Genuine V.D.B. initials on reverse have slanted crossbar on 'B'.",
                "Weight must be exactly 3.11g ±0.13g bronze.",
            ],
        },
    ),
    (
        re.compile(r"\b1893[-\s]?S\b.*\bMORGAN\b", re.I),
        {
            "target": "1893-S Morgan Silver Dollar",
            "risk_level": "CRITICAL",
            "common_fakes": ["Added 'S' to 1893-P", "Removed mint mark from 1893-CC/O", "Cast and struck counterfeits"],
            "diagnostics": [
                "Genuine 1893-S obverse date has slight upward tilt, 1 rests slightly above denticle.",
                "Mint mark 'S' is slightly filled in top loop and tilted.",
                "Weight must be 26.73g ±0.15g (90% silver, SG 10.31).",
            ],
        },
    ),
    (
        re.compile(r"\b1916[-\s]?D\b.*\b(?:MERCURY|DIME)\b", re.I),
        {
            "target": "1916-D Mercury Dime",
            "risk_level": "CRITICAL",
            "common_fakes": ["Embossed mint mark from 1916-P", "Soldered 'D' mint mark"],
            "diagnostics": [
                "Genuine 'D' mint mark has triangular inner opening and distinct serifs.",
                "Only four obverse/reverse die pairs exist for genuine 1916-D.",
            ],
        },
    ),
    (
        re.compile(r"\b1943\b.*\b(?:COPPER|BRONZE)\b.*\bCENT\b", re.I),
        {
            "target": "1943 Copper Lincoln Cent (Wrong Planchet Error)",
            "risk_level": "GRAIL_ALERT",
            "common_fakes": ["Copper-plated 1943 steel cents", "Altered 1948 cents"],
            "diagnostics": [
                "Magnet check: Genuine copper cent is completely NON-MAGNETIC (steel cent sticks immediately).",
                "Weight check: Must weigh 3.11g, not 2.70g steel.",
            ],
        },
    ),
    (
        re.compile(r"\bCHARIZARD\b.*\b1ST\s+EDITION\b", re.I),
        {
            "target": "1999 Pokémon Base Set 1st Edition Charizard #4/102",
            "risk_level": "CRITICAL",
            "common_fakes": ["Fake 1st Edition stamp on Unlimited card", "Counterfeit proxy cards", "Acetone border alterations"],
            "diagnostics": [
                "Must be Shadowless (no drop shadow on right border of character portrait frame).",
                "Copyright date line must read: '©1995, 96, 98, 99 Nintendo, Creatures, GAMEFREAK. ©1999 Wizards.'",
                "Holo foil must feature authentic starburst pattern, not modern vertical foil.",
            ],
        },
    ),
    (
        re.compile(r"\bTRADE\s+DOLLAR\b", re.I),
        {
            "target": "US Trade Dollar (1873–1885)",
            "risk_level": "HIGH",
            "common_fakes": ["Base-metal/brass-core Asian cast counterfeits", "Wrong weight (<26.5g vs genuine 27.22g)", "Added CC mint mark"],
            "diagnostics": [
                "Weight must be 27.22g ±0.15g (420 grains .900 fine silver — heavier than Morgan 26.73g).",
                "Diameter must be 38.1mm; non-magnetic.",
                "Inspect Liberty's hand/olive branch and eagle's claw/arrows for soft cast details.",
            ],
        },
    ),
    (
        re.compile(r"\b(?:QUARTER\s+EAGLE|HALF\s+EAGLE|DOUBLE\s+EAGLE|SAINT[- ]GAUDENS|\$2\.50|\$5\s+GOLD|\$10\s+GOLD|\$20\s+GOLD)\b", re.I),
        {
            "target": "Pre-1933 US Gold Coinage",
            "risk_level": "HIGH",
            "common_fakes": ["1960s–1970s Middle Eastern jewelry restrikes (often .900 gold but wrong die polish)", "Tungsten-core plated $20 Double Eagles", "Added C/D/CC mint marks"],
            "diagnostics": [
                "Verify exact weight ($2.50=4.18g, $5=8.359g, $10=16.718g, $20=33.436g) and thickness.",
                "Sigma conductivity should match 90% gold alloy; check edge reeding sharpness.",
            ],
        },
    ),
    (
        re.compile(r"\b1914[-\s]?D\b.*\b(?:LINCOLN|CENT|PENNY)\b", re.I),
        {
            "target": "1914-D Lincoln Wheat Cent",
            "risk_level": "CRITICAL",
            "common_fakes": ["Altered 1944-D (removed first 4)", "Added D mint mark on 1914-P"],
            "diagnostics": [
                "1914-D has NO V.D.B. initials on Lincoln's shoulder truncation (unlike 1944-D).",
                "Check spacing between '1' and '9' vs '9' and '1' in date to rule out altered 1944-D.",
            ],
        },
    ),
    (
        re.compile(r"\b1932[-\s]?[DS]\b.*\b(?:WASHINGTON|QUARTER)\b", re.I),
        {
            "target": "1932-D / 1932-S Washington Quarter",
            "risk_level": "CRITICAL",
            "common_fakes": ["Added D or S mint mark to 1932-P", "Tooling marks around mint mark on reverse"],
            "diagnostics": [
                "Inspect mint mark below wreath on reverse under 10x loupe for solder seam or depression.",
                "Weight must be 6.25g (90% silver).",
            ],
        },
    ),
    (
        re.compile(r"\b1955\b.*\b(?:DDO|DOUBLED\s+DIE)\b", re.I),
        {
            "target": "1955 Doubled Die Obverse (DDO) Lincoln Cent",
            "risk_level": "CRITICAL",
            "common_fakes": ["Cast counterfeits", "Spark-erosion dies", "Common 1955 poor-man's die deterioration sold as DDO"],
            "diagnostics": [
                "Genuine FS-101 shows dramatic counterclockwise doubling on LIBERTY, IN GOD WE TRUST, and 1955.",
                "Check die polish lines on reverse T of CENT and E of ONE.",
            ],
        },
    ),
]


def get_authentication_profile(ref_key_or_text: str) -> dict[str, Any]:
    """Look up acoustic ping, mint security features, and counterfeit alert flags."""
    text = (ref_key_or_text or "").strip()
    upper = text.upper()

    # Ping specs (delegate to size/metal/era-aware selector first)
    ping_data = get_physical_profile_for_item(title=text)

    # High risk counterfeit checks
    counterfeit_alert = None
    for pattern, alert in HIGH_RISK_COUNTERFEITS:
        if pattern.search(upper):
            counterfeit_alert = alert
            break

    is_classic_us_gold = bool(
        re.search(r"\b(?:QUARTER\s+EAGLE|HALF\s+EAGLE|DOUBLE\s+EAGLE|SAINT[- ]GAUDENS|LIBERTY\s+HEAD|INDIAN\s+HEAD|\$2\.50|\$5\s+GOLD|\$10\s+GOLD|\$20\s+GOLD)\b", upper)
    )
    yr_m = re.search(r"\b(1[7-9]\d{2}|20[0-3]\d)\b", upper)
    yr_val = int(yr_m.group(1)) if yr_m else None

    mint_key = ""
    if "MAPLE" in upper or "ROYAL CANADIAN" in upper:
        mint_key = "ROYAL_CANADIAN_MINT"
    elif (
        not is_classic_us_gold
        and ("SILVER EAGLE" in upper or "GOLD EAGLE" in upper or "AMERICAN EAGLE" in upper or "ASE" in re.findall(r"[A-Z0-9]+", upper))
        and (yr_val is None or yr_val >= 2021)
    ):
        mint_key = "US_MINT"
    elif "BRITANNIA" in upper or "ROYAL MINT" in upper:
        mint_key = "ROYAL_MINT_UK"
    elif "GEIGER" in upper:
        mint_key = "GEIGER_EDELMETALLE"
    elif "PAMP" in upper or "FORTUNA" in upper:
        mint_key = "PAMP_SUISSE"

    measured_ping = ping_data if has_measured_acoustic_profile(ping_data) else None
    has_alert = counterfeit_alert is not None

    return {
        "has_counterfeit_alert": has_alert,
        "is_high_risk_counterfeit": has_alert,
        "counterfeit_alert": counterfeit_alert,
        "ping_specs": measured_ping,
        "ping_frequencies_hz": measured_ping,
        "security_features": MINT_SECURITY_FEATURES.get(mint_key) or [],
    }
