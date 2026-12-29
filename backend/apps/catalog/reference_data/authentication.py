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


def get_physical_profile_for_item(
    title: str = "",
    series: str = "",
    year: str | int | None = None,
    metal_type: str = "",
) -> dict[str, Any] | None:
    """Resolve the canonical physical & multi-mode ping profile for an item.

    Distinguishes 2016+ Chinese Silver Pandas (30.00 g) from pre-2016 (31.103 g).
    """
    blob = f"{series or ''} {title or ''}".upper()
    year_int: int | None = None
    if year is not None:
        m = re.search(r"\b(1[7-9]\d{2}|20[0-2]\d)\b", str(year))
        year_int = int(m.group(1)) if m else None
    if year_int is None:
        m = re.search(r"\b(1[7-9]\d{2}|20[0-2]\d)\b", blob)
        year_int = int(m.group(1)) if m else None

    # Special-case year-gated Chinese Silver Panda weight transition (2016+)
    if "PANDA" in blob and "GOLD" not in blob:
        if year_int is not None and year_int >= 2016:
            return PING_FREQUENCIES_HZ.get("CHINESE_SILVER_PANDA_2016_PLUS")
        return PING_FREQUENCIES_HZ.get("CHINESE_SILVER_PANDA_PRE2016")

    # Fractional Gold Eagles checked before 1 oz AGE
    if "GOLD EAGLE" in blob or "AMERICAN EAGLE" in blob and "GOLD" in blob:
        if "1/10" in blob or "TENTH" in blob:
            return PING_FREQUENCIES_HZ.get("AMERICAN_GOLD_EAGLE_1_10OZ")
        if "1/4" in blob or "QUARTER OZ" in blob:
            return PING_FREQUENCIES_HZ.get("AMERICAN_GOLD_EAGLE_1_4OZ")
        if "1/2" in blob or "HALF OZ" in blob:
            return PING_FREQUENCIES_HZ.get("AMERICAN_GOLD_EAGLE_1_2OZ")
        return PING_FREQUENCIES_HZ.get("AMERICAN_GOLD_EAGLE_1OZ")

    for row in CANONICAL_PHYSICAL_PROFILES:
        if row["key"].startswith("CHINESE_SILVER_PANDA"):
            continue
        if row.get("year_min") and (year_int is None or year_int < row["year_min"]):
            continue
        if row.get("year_max") and (year_int is None or year_int > row["year_max"]):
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

    # Ping specs
    ping_data = None
    for key, data in PING_FREQUENCIES_HZ.items():
        clean_key = key.replace("_", " ")
        d_title = data["title"].upper()
        if key in upper or clean_key in upper or d_title in upper or (len(upper) >= 6 and upper in d_title):
            ping_data = data
            break

    # High risk counterfeit checks
    counterfeit_alert = None
    for pattern, alert in HIGH_RISK_COUNTERFEITS:
        if pattern.search(upper):
            counterfeit_alert = alert
            break

    mint_key = ""
    if "MAPLE" in upper or "ROYAL CANADIAN" in upper:
        mint_key = "ROYAL_CANADIAN_MINT"
    elif "EAGLE" in upper or "US MINT" in upper or "AMERICAN" in upper:
        mint_key = "US_MINT"
    elif "BRITANNIA" in upper or "ROYAL MINT" in upper:
        mint_key = "ROYAL_MINT_UK"
    elif "GEIGER" in upper:
        mint_key = "GEIGER_EDELMETALLE"
    elif "PAMP" in upper or "FORTUNA" in upper:
        mint_key = "PAMP_SUISSE"

    measured_ping = ping_data if has_measured_acoustic_profile(ping_data) else None

    return {
        "has_counterfeit_alert": counterfeit_alert is not None,
        "counterfeit_alert": counterfeit_alert,
        "ping_specs": measured_ping,
        "ping_frequencies_hz": measured_ping,
        "security_features": MINT_SECURITY_FEATURES.get(mint_key) or [],
    }
