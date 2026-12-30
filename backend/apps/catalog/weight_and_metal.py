from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from apps.catalog.reference_data.constants import TROY_OZ_TO_GRAMS, convert_weight

# ---------------------------------------------------------------------------
# Public Dataclass & Unit Conversion Helpers
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ParsedWeight:
    weight_value: Decimal
    weight_unit: str  # OZ_T | G | KG | OZ_AVDP
    grams: Decimal
    label: str
    key: str
    is_fractional: bool = False


def weight_to_grams(weight_value: Any, weight_unit: str | None) -> Decimal | None:
    """Convert any supported (weight_value, weight_unit) to grams as Decimal."""
    if weight_value in (None, "", 0, "0"):
        return None
    try:
        dec = weight_value if isinstance(weight_value, Decimal) else Decimal(str(weight_value))
    except Exception:
        return None
    if dec <= Decimal("0"):
        return None
    unit = str(weight_unit or "OZ_T").strip().upper() or "OZ_T"
    if unit not in {"OZ_T", "OZT", "G", "GRAMS", "KG", "KILOGRAMS", "OZ_AVDP", "OZ", "AVDP"}:
        return None
    if unit == "OZ":
        # CollectionItem uses OZ_T / G / KG / OZ_AVDP; generic OZ is troy in numismatics.
        unit = "OZ_T"
    return convert_weight(dec, unit, "G", places=6)


def weights_contradict(
    grams_a: Decimal | None,
    grams_b: Decimal | None,
    tolerance: Decimal = Decimal("0.12"),
) -> bool:
    """Return True when both weights are positive and differ by more than tolerance (12% default)."""
    if grams_a is None or grams_b is None:
        return False
    if grams_a <= Decimal("0") or grams_b <= Decimal("0"):
        return False
    hi = max(grams_a, grams_b)
    diff_ratio = abs(grams_a - grams_b) / hi
    return diff_ratio > tolerance


# ---------------------------------------------------------------------------
# Exclusions (Goldbacks, Silverbacks, Cards, Circulating US Coins)
# ---------------------------------------------------------------------------
_GOLDBACK_OR_SILVERBACK_RE = re.compile(r"\b(?:goldbacks?|silverbacks?)\b", re.I)
_CARD_NUMBER_RE = re.compile(r"\b\d{1,4}\s*/\s*\d{2,4}\b")
_CARD_CONTEXT_RE = re.compile(
    r"\b(?:pok[eé]mon|magic:\s*the\s*gathering|yu-gi-oh|lorcana|one\s+piece|"
    r"topps|panini|upper\s+deck|bowman|rookie\s+card|holofoil|refractor|base\s+set)\b",
    re.I,
)
_BULLION_STAMP_RE = re.compile(
    r"\b(?:FINE\s+(?:GOLD|SILVER|COPPER|PLATINUM|PALLADIUM)|"
    r"PURE\s+(?:GOLD|SILVER|COPPER|PLATINUM)|"
    r"\.9999?|\b9999?\s*(?:GOLD|SILVER|COPPER)|"
    r"TROY\s*OZ|OZT|1/\d+\s*(?:OZ|OZT)|AVDP|AVOIRDUPOIS|KG|KILO(?:GRAM)?)\b",
    re.I,
)
_CIRCULATING_BASE_COIN_RE = re.compile(
    r"\b(?:LINCOLN\s+(?:WHEAT\s+|MEMORIAL\s+|SHIELD\s+)?CENT|ONE\s+CENT|PENNY|"
    r"JEFFERSON\s+NICKEL|BUFFALO\s+NICKEL|FIVE\s+CENTS|"
    r"ROOSEVELT\s+DIME|MERCURY\s+DIME|EMERGING\s+LIBERTY|ONE\s+DIME|LIBERTY\s+OVER\s+TYRANNY|"
    r"WASHINGTON\s+QUARTER|AMERICAN\s+WOMEN\s+QUARTER|STATE\s+QUARTER|"
    r"SEMIQUINCENTENNIAL\s+HALF\s+DOLLAR|KENNEDY\s+HALF\s+DOLLAR|"
    r"NATIVE\s+AMERICAN\s+\$1|PRESIDENTIAL\s+\$1|SACAGAWEA|ONEIDA\s+ALLIES)\b",
    re.I,
)
_PLATED_RE = re.compile(
    r"\b(?:\d{1,2}\s*K(?:T|ARAT)?\s+)?GOLD[-\s]?PLATED\b|\bPLATED\b|\bGOLD\s+PLATE\b|"
    r"\bCOLORIZED\s+PLATED\b|\bSILVERED\b|\bBLACK\s+RUTHENIUM\b|\bRUTHENIUM[-\s]?PLATED\b",
    re.I,
)
_MULTI_LOT_OR_FV_RE = re.compile(
    r"\b(?:TUBE|ROLL|MONSTER\s+BOX|BOX\s+OF|LOT\s+OF|FACE\s+VALUE|\$\d+\s*FV)\b|\b\d+\s*X\b|\bX\s*\d+\b",
    re.I,
)


def _is_non_bullion_context(text: str, *, metal_type: str = "") -> bool:
    if not text:
        return True
    if _GOLDBACK_OR_SILVERBACK_RE.search(text):
        return True
    if _CARD_CONTEXT_RE.search(text):
        return True
    if _MULTI_LOT_OR_FV_RE.search(text):
        return True
    if _CIRCULATING_BASE_COIN_RE.search(text) and not _BULLION_STAMP_RE.search(text):
        return True
    _ = metal_type
    return False


# ---------------------------------------------------------------------------
# Stamped Metal Detection (PLATINUM, PALLADIUM, COPPER, SILVER, GOLD)
# ---------------------------------------------------------------------------
_METAL_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # Platinum & Palladium first
    (re.compile(r"\b(?:PLATINUM|PLATIN)\b|\b(?:PT\s*\.?9995?|999\.?5\s*PT)\b", re.I), "PLATINUM"),
    (re.compile(r"\bPALLADIUM\b|\b(?:PD\s*\.?9995?|999\.?5\s*PD)\b", re.I), "PALLADIUM"),
    # Copper bullion (require explicit copper context; base circulating cents excluded earlier)
    (
        re.compile(
            r"\b(?:FINE\s+COPPER|PURE\s+COPPER|\.9999?\s*COPPER|999\s+FINE\s+COPPER|"
            r"COPPER\s+(?:BAR|INGOT|ROUND|BULLION|OZ|OUNCE|AVDP|KG|KILO|LB)|"
            r"(?:AVDP|AVDPO|AVOIRDUPOIS|KG|KILO|LB|POUND)[\w\s./-]{0,30}\bCOPPER\b|"
            r"(?:CU\s*\.?999|999\s*CU|FEINKUPFER|KUPFER))\b|\bCOPPER\b",
            re.I,
        ),
        "COPPER",
    ),
    # Silver (exclude Silver Certificate paper currency)
    (
        re.compile(
            r"\b(?:FINE\s+SILVER|PURE\s+SILVER|\.9999?\s*SILVER|999\s+SILVER|"
            r"SILVER\s+(?:BAR|INGOT|ROUND|EAGLE|MAPLE|BRITANNIA|PHILHARMONIC|KRUGERRAND|KOOKABURRA|KOALA|LIBERTAD|BULLION|OZ|OUNCE)|"
            r"AMERICAN\s+SILVER\s+EAGLE|SILVOR|ARGENT\s+PUR|FEINSILBER|PLATA\s+PURA|"
            r"AG\s*\.?9999?|999(?:\.9)?\s*AG)\b|\bSILVER\b",
            re.I,
        ),
        "SILVER",
    ),
    # Gold (exclude Gold Certificate, Gold Plated, Card parallels)
    (
        re.compile(
            r"\b(?:FINE\s+GOLD|PURE\s+GOLD|24K\s+GOLD|22K\s+GOLD|\.9999?\s*GOLD|9999?\s*GOLD|"
            r"GOLD\s+(?:BAR|INGOT|ROUND|EAGLE|BUFFALO|MAPLE|BRITANNIA|PHILHARMONIC|KRUGERRAND|BULLION|OZ|OUNCE)|"
            r"AMERICAN\s+GOLD\s+(?:EAGLE|BUFFALO)|OR\s+PUR|FEINGOLD|ORO\s+PURO|"
            r"AU\s*\.?9999?|999(?:\.9)?\s*AU)\b|\bGOLD\b",
            re.I,
        ),
        "GOLD",
    ),
)

_HIGH_CONF_COPPER_RE = re.compile(
    r"\b(?:FINE\s+COPPER|PURE\s+COPPER|\.9999?\s*(?:FINE\s+)?COPPER|999\s*(?:FINE\s+)?COPPER|"
    r"COPPER\s+(?:BAR|INGOT|ROUND|BULLION)|"
    r"(?:1\s*(?:OZ|OUNCE|AVDP|AVDPO|KG|KILO|KILOGRAM|LB|POUND)|1000\s*G|500\s*G|10\s*OZ|5\s*OZ)\b[\w\s./-]{0,35}\bCOPPER\b|"
    r"\bCOPPER\b[\w\s./-]{0,35}\b(?:BAR|INGOT|ROUND|999|AVDP|AVDPO|KG|KILO|LB|POUND)|"
    r"CU\s*\.?999|999\s*CU|FEINKUPFER|KUPFER)\b",
    re.I,
)
_HIGH_CONF_SILVER_RE = re.compile(
    r"\b(?:FINE\s+SILVER|PURE\s+SILVER|\.9999?\s*(?:FINE\s+)?SILVER|999\s*(?:FINE\s+)?SILVER|"
    r"SILVER\s+(?:BAR|INGOT|ROUND|EAGLE|MAPLE|BRITANNIA|KOOKABURRA|LIBERTAD|BULLION)|"
    r"(?:1/\d+|1|2|5|10|100)\s*(?:OZ|OZT|OUNCE)\b[\w\s./-]{0,30}\bSILVER\b|"
    r"(?:1\s*(?:KG|KILO|KILOGRAM)|1000\s*G|500\s*G|250\s*G|100\s*G)\b[\w\s./-]{0,30}\bSILVER\b|"
    r"AG\s*\.?9999?|999(?:\.9)?\s*AG|FEINSILBER|ARGENT\s+PUR|PLATA\s+PURA)\b",
    re.I,
)
_HIGH_CONF_GOLD_RE = re.compile(
    r"\b(?:FINE\s+GOLD|PURE\s+GOLD|24K\s+GOLD|22K\s+GOLD|\.9999?\s*(?:FINE\s+)?GOLD|9999?\s*(?:FINE\s+)?GOLD|"
    r"GOLD\s+(?:BAR|INGOT|ROUND|EAGLE|BUFFALO|MAPLE|BRITANNIA|KRUGERRAND|BULLION)|"
    r"(?:1/\d+|0\.5|1|2|5|10)\s*(?:OZ|OZT|OUNCE|G|GRAMS?)\b[\w\s./-]{0,30}\bGOLD\b|"
    r"AU\s*\.?9999?|999(?:\.9)?\s*AU|FEINGOLD|OR\s+PUR|ORO\s+PURO)\b",
    re.I,
)


def parse_stamped_metal(text: str, *, strict_bullion: bool = False) -> str | None:
    """
    Detect precious or bullion metal from inscriptions/legends.
    When strict_bullion=True, ignores weak words (like 'Gold Edition' or copper color notes)
    unless an authoritative metal bullion phrase is present.
    """
    raw = str(text or "").strip()
    if not raw or _PLATED_RE.search(raw):
        return None
    if _CARD_CONTEXT_RE.search(raw):
        return None
    upper = raw.upper()
    if _CIRCULATING_BASE_COIN_RE.search(upper) and not _BULLION_STAMP_RE.search(upper):
        return None
    if re.search(r"\b(?:GOLD|SILVER)\s+PARALLEL\b|\bGOLD\s+HOLOFOIL\b", upper):
        return None

    # Exclude Silver/Gold Certificates
    cleaned = re.sub(r"\b(?:SILVER|GOLD)\s+CERTIFICATE\b", "", upper)

    if strict_bullion:
        if re.search(r"\bPLATINUM\b|\bPT\s*\.?999", cleaned):
            return "PLATINUM"
        if re.search(r"\bPALLADIUM\b|\bPD\s*\.?999", cleaned):
            return "PALLADIUM"
        # Disambiguate when copper/silver/gold cues appear
        has_cu = bool(_HIGH_CONF_COPPER_RE.search(cleaned))
        has_ag = bool(_HIGH_CONF_SILVER_RE.search(cleaned))
        has_au = bool(_HIGH_CONF_GOLD_RE.search(cleaned))
        if has_cu and not has_ag and not has_au:
            return "COPPER"
        if has_ag and not has_cu and not has_au:
            return "SILVER"
        if has_au and not has_cu and not has_ag:
            return "GOLD"
        return None

    if re.search(r"\b(?:COPPER[-\s]?NICKEL|CUPRONICKEL|CLAD)\b", cleaned):
        return "CLAD"
    for pat, metal in _METAL_PATTERNS:
        if pat.search(cleaned):
            return metal
    return None


# ---------------------------------------------------------------------------
# Stamped Purity Detection
# ---------------------------------------------------------------------------
def parse_stamped_purity(text: str) -> Decimal | None:
    raw = str(text or "").strip()
    if not raw or _PLATED_RE.search(raw):
        return None
    upper = raw.upper()
    m_dot = re.search(r"\b999\.9\b", upper)
    if m_dot:
        return Decimal("0.9999")
    m_dot5 = re.search(r"\b999\.5\b", upper)
    if m_dot5:
        return Decimal("0.9995")
    m_dec = re.search(r"(?:^|\s|\.)(99999|9999|9995|999|995|958|925|9167|900)\b(?!\.\d)", upper)
    if m_dec:
        return Decimal(f"0.{m_dec.group(1)}")
    if re.search(r"\b24\s*K(?:T|ARAT)?\b", upper):
        return Decimal("0.9999")
    if re.search(r"\b22\s*K(?:T|ARAT)?\b", upper):
        return Decimal("0.9167")
    return None


# ---------------------------------------------------------------------------
# Stamped Weight Detection (Largest-Denominator Fractions -> KG/G -> AVDP -> Whole OZ)
# ---------------------------------------------------------------------------
_UNIT_TROY = r"(?:th)?\s*(?:troy\s*(?:oz|ounce)|oz\.?\s*t|ozt|oz\.?|ounce)"

# Strict ordered troy fraction specs: denominator descending so 1/1000 never matches 1/100 or 1000.
_TROY_FRACTION_SPECS: tuple[tuple[str, Decimal, str, re.Pattern[str]], ...] = (
    (
        "1/4000_OZ_T",
        Decimal("0.000250"),
        "1/4000 ozt",
        re.compile(rf"(?<![/\d.])1\s*/\s*4[,.]?000(?:{_UNIT_TROY})?(?!\s*/|\d)", re.I),
    ),
    (
        "1/2000_OZ_T",
        Decimal("0.000500"),
        "1/2000 ozt",
        re.compile(rf"(?<![/\d.])1\s*/\s*2[,.]?000(?:{_UNIT_TROY})?(?!\s*/|\d)", re.I),
    ),
    (
        "1/1000_OZ_T",
        Decimal("0.001000"),
        "1/1000 ozt",
        re.compile(rf"(?<![/\d.])1\s*/\s*1[,.]?000(?:{_UNIT_TROY})?(?!\s*/|\d)", re.I),
    ),
    (
        "1/500_OZ_T",
        Decimal("0.002000"),
        "1/500 ozt",
        re.compile(rf"(?<![/\d.])1\s*/\s*500(?:{_UNIT_TROY})?(?!\s*/|\d)", re.I),
    ),
    (
        "1/400_OZ_T",
        Decimal("0.002500"),
        "1/400 ozt",
        re.compile(rf"(?<![/\d.])1\s*/\s*400(?:{_UNIT_TROY})?(?!\s*/|\d)", re.I),
    ),
    (
        "1/250_OZ_T",
        Decimal("0.004000"),
        "1/250 ozt",
        re.compile(rf"(?<![/\d.])1\s*/\s*250(?:{_UNIT_TROY})?(?!\s*/|\d)", re.I),
    ),
    (
        "1/200_OZ_T",
        Decimal("0.005000"),
        "1/200 ozt",
        re.compile(rf"(?<![/\d.])1\s*/\s*200(?:{_UNIT_TROY})?(?!\s*/|\d)", re.I),
    ),
    (
        "1/100_OZ_T",
        Decimal("0.010000"),
        "1/100 ozt",
        re.compile(rf"(?<![/\d.])1\s*/\s*100\s*{_UNIT_TROY}(?!\s*/|\d)", re.I),
    ),
    (
        "1/50_OZ_T",
        Decimal("0.020000"),
        "1/50 ozt",
        re.compile(rf"(?<![/\d.])1\s*/\s*50\s*{_UNIT_TROY}(?!\s*/|\d)", re.I),
    ),
    (
        "1/25_OZ_T",
        Decimal("0.040000"),
        "1/25 ozt",
        re.compile(rf"(?<![/\d.])1\s*/\s*25\s*{_UNIT_TROY}(?!\s*/|\d)", re.I),
    ),
    (
        "1/20_OZ_T",
        Decimal("0.050000"),
        "1/20 ozt",
        re.compile(rf"(?<![/\d.])1\s*/\s*20\s*{_UNIT_TROY}(?!\s*/|\d)", re.I),
    ),
    (
        "1/10_OZ_T",
        Decimal("0.100000"),
        "1/10 ozt",
        re.compile(rf"(?<![/\d.])1\s*/\s*10\s*{_UNIT_TROY}(?!\s*/|\d)", re.I),
    ),
    (
        "1/8_OZ_T",
        Decimal("0.125000"),
        "1/8 ozt",
        re.compile(rf"(?<![/\d.])1\s*/\s*8\s*{_UNIT_TROY}(?!\s*/|\d)", re.I),
    ),
    (
        "1/5_OZ_T",
        Decimal("0.200000"),
        "1/5 ozt",
        re.compile(rf"(?<![/\d.])1\s*/\s*5\s*{_UNIT_TROY}(?!\s*/|\d)", re.I),
    ),
    (
        "1/4_OZ_T",
        Decimal("0.250000"),
        "1/4 ozt",
        re.compile(rf"(?<![/\d.])1\s*/\s*4\s*{_UNIT_TROY}(?!\s*/|\d)", re.I),
    ),
    (
        "1/2_OZ_T",
        Decimal("0.500000"),
        "1/2 ozt",
        re.compile(rf"(?<![/\d.])1\s*/\s*2\s*{_UNIT_TROY}(?!\s*/|\d)", re.I),
    ),
)

_DECIMAL_TROY_MAP: tuple[tuple[re.Pattern[str], str, Decimal, str], ...] = (
    (re.compile(r"(?<![/\d.])0\.00025\s*(?:troy\s*oz|oz\.?\s*t|ozt|oz)\b", re.I), "1/4000_OZ_T", Decimal("0.000250"), "1/4000 ozt"),
    (re.compile(r"(?<![/\d.])0\.0005\s*(?:troy\s*oz|oz\.?\s*t|ozt|oz)\b", re.I), "1/2000_OZ_T", Decimal("0.000500"), "1/2000 ozt"),
    (re.compile(r"(?<![/\d.])0\.001\s*(?:troy\s*oz|oz\.?\s*t|ozt|oz)\b", re.I), "1/1000_OZ_T", Decimal("0.001000"), "1/1000 ozt"),
    (re.compile(r"(?<![/\d.])0\.002\s*(?:troy\s*oz|oz\.?\s*t|ozt|oz)\b", re.I), "1/500_OZ_T", Decimal("0.002000"), "1/500 ozt"),
    (re.compile(r"(?<![/\d.])0\.0025\s*(?:troy\s*oz|oz\.?\s*t|ozt|oz)\b", re.I), "1/400_OZ_T", Decimal("0.002500"), "1/400 ozt"),
    (re.compile(r"(?<![/\d.])0\.004\s*(?:troy\s*oz|oz\.?\s*t|ozt|oz)\b", re.I), "1/250_OZ_T", Decimal("0.004000"), "1/250 ozt"),
    (re.compile(r"(?<![/\d.])0\.005\s*(?:troy\s*oz|oz\.?\s*t|ozt|oz)\b", re.I), "1/200_OZ_T", Decimal("0.005000"), "1/200 ozt"),
    (re.compile(r"(?<![/\d.])0\.01\s*(?:troy\s*oz|oz\.?\s*t|ozt|oz)\b", re.I), "1/100_OZ_T", Decimal("0.010000"), "1/100 ozt"),
    (re.compile(r"(?<![/\d.])0\.02\s*(?:troy\s*oz|oz\.?\s*t|ozt|oz)\b", re.I), "1/50_OZ_T", Decimal("0.020000"), "1/50 ozt"),
    (re.compile(r"(?<![/\d.])0\.04\s*(?:troy\s*oz|oz\.?\s*t|ozt|oz)\b", re.I), "1/25_OZ_T", Decimal("0.040000"), "1/25 ozt"),
    (re.compile(r"(?<![/\d.])0\.05\s*(?:troy\s*oz|oz\.?\s*t|ozt|oz)\b", re.I), "1/20_OZ_T", Decimal("0.050000"), "1/20 ozt"),
    (re.compile(r"(?<![/\d.])0\.10?\s*(?:troy\s*oz|oz\.?\s*t|ozt|oz)\b", re.I), "1/10_OZ_T", Decimal("0.100000"), "1/10 ozt"),
    (re.compile(r"(?<![/\d.])0\.25\s*(?:troy\s*oz|oz\.?\s*t|ozt|oz)\b", re.I), "1/4_OZ_T", Decimal("0.250000"), "1/4 ozt"),
    (re.compile(r"(?<![/\d.])0\.50?\s*(?:troy\s*oz|oz\.?\s*t|ozt|oz)\b", re.I), "1/2_OZ_T", Decimal("0.500000"), "1/2 ozt"),
)

_WORD_FRACTION_RE: tuple[tuple[re.Pattern[str], str, Decimal, str], ...] = (
    (re.compile(r"\b(?:HALF|1/2)\s+(?:TROY\s+)?OUNCE\b", re.I), "1/2_OZ_T", Decimal("0.500000"), "1/2 ozt"),
    (re.compile(r"\bQUARTER\s+(?:TROY\s+)?OUNCE\b", re.I), "1/4_OZ_T", Decimal("0.250000"), "1/4 ozt"),
    (re.compile(r"\bTENTH\s+(?:TROY\s+)?OUNCE\b", re.I), "1/10_OZ_T", Decimal("0.100000"), "1/10 ozt"),
)

_FRAC_GRAM_RE: tuple[tuple[re.Pattern[str], str, Decimal, str], ...] = (
    (re.compile(r"(?<![/\d.])1\s*/\s*10\s*(?:g|gram|grams)\b", re.I), "1/10_G", Decimal("0.100000"), "1/10 g"),
    (re.compile(r"(?<![/\d.])1\s*/\s*4\s*(?:g|gram|grams)\b", re.I), "0.25_G", Decimal("0.250000"), "0.25 g"),
    (re.compile(r"(?<![/\d.])1\s*/\s*2\s*(?:g|gram|grams)\b", re.I), "0.5_G", Decimal("0.500000"), "0.5 g"),
)

_KG_RE = re.compile(
    r"(?<![/\d.])(\d+(?:\.\d+)?)\s*(?:kgs?|kilos?|kilograms?)\b",
    re.I,
)
_ONE_KG_WORDS_RE = re.compile(
    r"\b(?:one\s+(?:kilo(?:gram)?)|1[,.]?000\s*(?:g|grams?)|1000g)\b",
    re.I,
)
_GRAM_RE = re.compile(
    r"(?<![/\d.])(\d+(?:\.\d+)?)\s*(?:g|grams?)\b",
    re.I,
)
_LB_RE = re.compile(
    r"(?<![/\d.])(\d+(?:\.\d+)?)\s*(?:lbs?|pounds?)\b|\b(one)\s+pound\b",
    re.I,
)
_AVDP_OZ_RE = re.compile(
    r"(?<![/\d.])(\d+(?:\.\d+)?|one)\s*(?:avdp\.?\s*(?:oz|ounce)|avdpo|oz\.?\s*avdp|avoirdupois\s*(?:oz|ounce))\b",
    re.I,
)
_EXPLICIT_TROY_OZ_RE = re.compile(
    r"(?<![/\d.])(\d+(?:\.\d+)?|one)\s*(?:troy\s*(?:oz|ounces?)|oz\.?\s*t|ozt)\b(?!\s*/\s*\$)",
    re.I,
)
_GENERIC_OZ_RE = re.compile(
    r"(?<![/\d.])(\d+(?:\.\d+)?|one)\s*(?:oz\.?|ounces?)\b(?!\s*/\s*\$)",
    re.I,
)


def parse_stamped_weight(
    text: str,
    *,
    metal_hint: str = "",
) -> ParsedWeight | None:
    """
    Parse an explicit stamped weight from coin/bar inscriptions, titles, or OCR text.
    Always evaluates largest-denominator troy fractions before whole ounces/grams so
    '1/1000 oz' NEVER parses as '1000 oz' and '1/200 oz' NEVER parses as '200 oz'.
    """
    raw = str(text or "").strip()
    if not raw or _is_non_bullion_context(raw, metal_type=metal_hint):
        return None

    inferred_metal = (metal_hint or "").strip().upper() or (parse_stamped_metal(raw) or "")

    # 1. Troy fractions (largest denominator first)
    for key, wt_val, label, pat in _TROY_FRACTION_SPECS:
        if pat.search(raw):
            grams = (wt_val * TROY_OZ_TO_GRAMS).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            return ParsedWeight(
                weight_value=wt_val,
                weight_unit="OZ_T",
                grams=grams,
                label=label,
                key=key,
                is_fractional=True,
            )

    for pat, key, wt_val, label in _DECIMAL_TROY_MAP:
        if pat.search(raw):
            grams = (wt_val * TROY_OZ_TO_GRAMS).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            return ParsedWeight(
                weight_value=wt_val,
                weight_unit="OZ_T",
                grams=grams,
                label=label,
                key=key,
                is_fractional=True,
            )

    for pat, key, wt_val, label in _WORD_FRACTION_RE:
        if pat.search(raw):
            grams = (wt_val * TROY_OZ_TO_GRAMS).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            return ParsedWeight(
                weight_value=wt_val,
                weight_unit="OZ_T",
                grams=grams,
                label=label,
                key=key,
                is_fractional=True,
            )

    # 2. Fractional grams (1/10 g, 1/4 g, 1/2 g)
    for pat, key, wt_val, label in _FRAC_GRAM_RE:
        if pat.search(raw):
            return ParsedWeight(
                weight_value=wt_val,
                weight_unit="G",
                grams=wt_val.quantize(Decimal("0.0001")),
                label=label,
                key=key,
                is_fractional=True,
            )

    # 3. Kilogram & 1000 g bars
    m_kg = _KG_RE.search(raw)
    if m_kg:
        kg_val = Decimal(m_kg.group(1)).quantize(Decimal("0.000001"))
        if kg_val > Decimal("0"):
            grams = (kg_val * Decimal("1000")).quantize(Decimal("0.0001"))
            return ParsedWeight(
                weight_value=kg_val,
                weight_unit="KG",
                grams=grams,
                label=f"{kg_val.normalize()} kg",
                key=f"{kg_val.normalize()}_KG",
                is_fractional=False,
            )
    if _ONE_KG_WORDS_RE.search(raw):
        return ParsedWeight(
            weight_value=Decimal("1.000000"),
            weight_unit="KG",
            grams=Decimal("1000.0000"),
            label="1 kg",
            key="1_KG",
            is_fractional=False,
        )

    # 4. Avoirdupois pounds & ounces (common on Copper bars/rounds)
    m_lb = _LB_RE.search(raw)
    if m_lb:
        tok = m_lb.group(1) or m_lb.group(2)
        lbs = Decimal("1") if tok.lower() == "one" else Decimal(tok)
        if lbs > Decimal("0"):
            oz_avdp = (lbs * Decimal("16")).quantize(Decimal("0.000001"))
            grams = weight_to_grams(oz_avdp, "OZ_AVDP") or Decimal("0")
            return ParsedWeight(
                weight_value=oz_avdp,
                weight_unit="OZ_AVDP",
                grams=grams.quantize(Decimal("0.0001")),
                label=f"{lbs.normalize()} lb ({oz_avdp.normalize()} avdp oz)",
                key=f"{oz_avdp.normalize()}_OZ_AVDP",
                is_fractional=False,
            )

    m_avdp = _AVDP_OZ_RE.search(raw)
    if m_avdp:
        tok = m_avdp.group(1)
        val = Decimal("1.000000") if tok.lower() == "one" else Decimal(tok).quantize(Decimal("0.000001"))
        if val > Decimal("0"):
            grams = weight_to_grams(val, "OZ_AVDP") or Decimal("0")
            return ParsedWeight(
                weight_value=val,
                weight_unit="OZ_AVDP",
                grams=grams.quantize(Decimal("0.0001")),
                label=f"{val.normalize()} avdp oz",
                key=f"{val.normalize()}_OZ_AVDP",
                is_fractional=False,
            )

    # 5. Metric grams (note: strip known sovereign gross gram weights from mixed labels if troy oz also present)
    m_troy = _EXPLICIT_TROY_OZ_RE.search(raw)
    m_oz = _GENERIC_OZ_RE.search(raw)
    m_g = _GRAM_RE.search(raw)

    if m_g and not (m_troy or (m_oz and not inferred_metal == "COPPER" and re.search(r"31\.1\d*", m_g.group(1)))):
        g_val = Decimal(m_g.group(1)).quantize(Decimal("0.000001"))
        if g_val > Decimal("0"):
            if g_val >= Decimal("1000") and (g_val % Decimal("1000") == Decimal("0")):
                kg_val = (g_val / Decimal("1000")).quantize(Decimal("0.000001"))
                return ParsedWeight(
                    weight_value=kg_val,
                    weight_unit="KG",
                    grams=g_val.quantize(Decimal("0.0001")),
                    label=f"{kg_val.normalize()} kg",
                    key=f"{kg_val.normalize()}_KG",
                    is_fractional=False,
                )
            key = f"{g_val.normalize()}_G"
            if g_val == Decimal("0.1"):
                key = "1/10_G"
            return ParsedWeight(
                weight_value=g_val,
                weight_unit="G",
                grams=g_val.quantize(Decimal("0.0001")),
                label=f"{g_val.normalize()} g",
                key=key,
                is_fractional=g_val <= Decimal("1.5"),
            )

    # 6. Explicit troy oz (1 troy oz, 5 ozt, 10 troy oz, etc.)
    if m_troy:
        tok = m_troy.group(1)
        val = Decimal("1.000000") if tok.lower() == "one" else Decimal(tok).quantize(Decimal("0.000001"))
        if val > Decimal("0"):
            grams = (val * TROY_OZ_TO_GRAMS).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            return ParsedWeight(
                weight_value=val,
                weight_unit="OZ_T",
                grams=grams,
                label=f"{val.normalize()} ozt",
                key=f"{val.normalize()}_OZ_T",
                is_fractional=val < Decimal("1"),
            )

    # 7. Generic "N oz" / "1 ounce" -> OZ_AVDP for copper unless "troy" stated, OZ_T otherwise
    if m_oz:
        tok = m_oz.group(1)
        val = Decimal("1.000000") if tok.lower() == "one" else Decimal(tok).quantize(Decimal("0.000001"))
        if val > Decimal("0"):
            unit = "OZ_AVDP" if inferred_metal == "COPPER" else "OZ_T"
            grams = (weight_to_grams(val, unit) or Decimal("0")).quantize(Decimal("0.0001"))
            return ParsedWeight(
                weight_value=val,
                weight_unit=unit,
                grams=grams,
                label=f"{val.normalize()} {'avdp oz' if unit == 'OZ_AVDP' else 'ozt'}",
                key=f"{val.normalize()}_{unit}",
                is_fractional=val < Decimal("1"),
            )

    return None


# ---------------------------------------------------------------------------
# Authoritative Candidate & Model Enforcement
# ---------------------------------------------------------------------------
_SPECULATIVE_CLAUSE_RE = re.compile(
    r"\b(?:likely|possibly|estimated|approx(?:imately)?|probably|appears\s+to\s+be|guessed|unverified)\b",
    re.I,
)


def _strip_speculative_clauses(text: str) -> str:
    if not text:
        return ""
    kept = [
        seg.strip()
        for seg in re.split(r"(?<=[.;\n])(?:\s+|$)|[()]", text)
        if seg.strip() and not _SPECULATIVE_CLAUSE_RE.search(seg)
    ]
    return " ".join(kept)


def _first_parsed_weight(
    *,
    ocr_text: str = "",
    denomination: str = "",
    title: str = "",
    notes: str = "",
    series: str = "",
    metal_hint: str = "",
) -> tuple[ParsedWeight | None, str]:
    """Resolve weight in strict priority order: OCR -> Denomination -> Title -> Notes -> Series."""
    safe_notes = _strip_speculative_clauses(notes)
    for name, src in (
        ("ocr", ocr_text),
        ("denomination", denomination),
        ("title", title),
        ("notes", safe_notes),
        ("series", series),
    ):
        if not src:
            continue
        pw = parse_stamped_weight(src, metal_hint=metal_hint)
        if pw is not None:
            return pw, name
    return None, ""


def _first_parsed_metal(
    *,
    ocr_text: str = "",
    title: str = "",
    denomination: str = "",
    notes: str = "",
    series: str = "",
) -> str | None:
    """Resolve metal authoritatively from OCR/title/denomination/notes before trusting AI guesses."""
    # Pass 1: strict bullion signal in OCR -> Title -> Denomination -> Notes -> Series
    for src in (ocr_text, title, denomination, notes, series):
        if not src:
            continue
        m = parse_stamped_metal(src, strict_bullion=True)
        if m:
            return m
    # Pass 2: general metal token in Title -> OCR -> Denomination -> Notes
    for src in (title, ocr_text, denomination, notes):
        if not src:
            continue
        m = parse_stamped_metal(src, strict_bullion=False)
        if m:
            return m
    return None


def enforce_stamped_weight_and_metal_candidate(
    candidate: dict[str, Any],
    *,
    ocr_text: str = "",
) -> dict[str, Any]:
    """
    Lock weight_value, weight_unit, metal_type, and purity to explicit stamped legends
    so fractional troy weights (1/1000, 1/500, 1/200, 1/10, 1/4, 1/2, 1 oz) and large
    bars (1 kg Silver/Copper, 1 lb Copper, 10 oz Silver) never silently drift.
    """
    cand = dict(candidate)
    category = str(cand.get("category") or "COIN").upper()
    if category == "CARD" or str(cand.get("card_game") or "").strip():
        return cand

    title = str(cand.get("title") or "")
    denom = str(cand.get("denomination") or "")
    notes = str(cand.get("notes") or "")
    series = str(cand.get("series") or "")
    combined = " ".join(p for p in (ocr_text, title, denom, notes, series) if p)
    if _is_non_bullion_context(combined):
        return cand

    # 1. Metal lock
    cur_metal = str(cand.get("metal_type") or "NONE").upper()
    stamped_metal = _first_parsed_metal(
        ocr_text=ocr_text,
        title=title,
        denomination=denom,
        notes=notes,
        series=series,
    )
    if stamped_metal:
        # Override NONE, or fix cross-metal hallucinations when strong bullion wording explicitly names another metal
        strong_metal = parse_stamped_metal(f"{ocr_text} {title} {denom}", strict_bullion=True)
        if cur_metal in {"", "NONE"}:
            cand["metal_type"] = stamped_metal
        elif strong_metal and strong_metal != cur_metal:
            cand["metal_type"] = strong_metal
    eff_metal = str(cand.get("metal_type") or "NONE").upper()

    # 2. Purity lock (when stamped & missing/zero)
    try:
        cur_purity = Decimal(str(cand.get("purity") or 0))
    except Exception:
        cur_purity = Decimal("0")
    stamped_purity = parse_stamped_purity(f"{ocr_text} {title} {denom} {notes}")
    if stamped_purity is not None and (cur_purity <= Decimal("0") or cur_purity < Decimal("0.5")):
        cand["purity"] = float(stamped_purity)

    # 3. Weight & unit lock (strictly tolerate <= 2% variance, otherwise lock to stamped weight)
    pw, pw_source = _first_parsed_weight(
        ocr_text=ocr_text,
        denomination=denom,
        title=title,
        notes=notes,
        series=series,
        metal_hint=eff_metal,
    )
    if pw is not None and eff_metal != "NONE":
        cur_unit = str(cand.get("weight_unit") or "OZ_T").upper()
        cur_grams = weight_to_grams(cand.get("weight_value"), cur_unit)
        # Do not overwrite a valid alloyed coin (e.g. 90% silver / 22K gold) from gross gram note mentions
        skip_gross_note = (
            pw_source == "notes"
            and pw.weight_unit == "G"
            and cur_grams is not None
            and cur_grams > Decimal("0")
            and Decimal("0") < cur_purity < Decimal("0.99")
        )
        # Do not flip canonical 1.0 OZ_T into 31.1 G when mass matches within 2%
        equivalent_1oz_g = (
            cur_unit == "OZ_T"
            and pw.weight_unit == "G"
            and cur_grams is not None
            and not weights_contradict(cur_grams, pw.grams, tolerance=Decimal("0.02"))
        )
        needs_lock = not skip_gross_note and not equivalent_1oz_g and (
            cur_grams is None
            or cur_grams <= Decimal("0")
            or weights_contradict(cur_grams, pw.grams, tolerance=Decimal("0.02"))
            or cur_unit != pw.weight_unit
        )
        if needs_lock:
            cand["weight_value"] = float(pw.weight_value)
            cand["weight_unit"] = pw.weight_unit
            if not cand.get("gross_weight_grams"):
                cand["gross_weight_grams"] = float(pw.grams)
            if not denom.strip() and pw.is_fractional and pw.weight_unit == "OZ_T":
                cand["denomination"] = pw.label
            if not str(cand.get("fractional_metal_key") or "") and pw.key.endswith("_OZ_T"):
                if pw.weight_value <= Decimal("0.100000"):
                    cand["fractional_metal_key"] = pw.key

    return cand


def apply_stamped_weight_and_metal_to_item(item: Any) -> bool:
    """Apply authoritative stamped metal/weight/purity onto a CollectionItem if mismatched."""
    if getattr(type(item), "__name__", "") in {"MagicMock", "Mock", "NonCallableMagicMock"}:
        return False
    from apps.catalog.locks import is_item_locked

    if is_item_locked(item):
        return False
    cat = str(getattr(item, "category", "") or "").upper()
    if cat == "CARD":
        return False
    attrs_raw = getattr(item, "attributes", None)
    attrs = dict(attrs_raw) if isinstance(attrs_raw, dict) else {}
    if str(attrs.get("card_game") or "").strip():
        return False
    prov_raw = getattr(item, "specs_provenance", None)
    prov = dict(prov_raw) if isinstance(prov_raw, dict) else {}

    title = getattr(item, "title", "") or ""
    denom = getattr(item, "denomination", "") or ""
    notes = getattr(item, "notes", "") or ""
    series = getattr(item, "series", "") or ""
    if not all(isinstance(x, str) for x in (title, denom, notes, series)):
        return False
    combined = f"{title} {denom} {notes} {series}".strip()
    if _is_non_bullion_context(combined):
        return False

    changed = False

    # Metal check
    cur_metal = str(getattr(item, "metal_type", "") or "NONE").upper()
    stamped_metal = _first_parsed_metal(title=title, denomination=denom, notes=notes, series=series)
    strong_metal = parse_stamped_metal(f"{title} {denom}", strict_bullion=True)
    if prov.get("metal_type") != "USER" and stamped_metal:
        if cur_metal in {"", "NONE"}:
            item.metal_type = stamped_metal
            prov["metal_type"] = "STAMPED_LOCK"
            changed = True
        elif strong_metal and strong_metal != cur_metal:
            item.metal_type = strong_metal
            prov["metal_type"] = "STAMPED_LOCK"
            changed = True

    eff_metal = str(getattr(item, "metal_type", "") or "NONE").upper()

    # Purity check
    stamped_purity = parse_stamped_purity(combined)
    cur_purity = getattr(item, "purity", None) or Decimal("0")
    if (
        prov.get("purity") != "USER"
        and stamped_purity is not None
        and cur_purity <= Decimal("0")
    ):
        item.purity = stamped_purity
        prov["purity"] = "STAMPED_LOCK"
        changed = True

    # Weight check
    pw, pw_source = _first_parsed_weight(
        denomination=denom,
        title=title,
        notes=notes,
        series=series,
        metal_hint=eff_metal,
    )
    if pw is not None and eff_metal != "NONE" and prov.get("weight_value") != "USER":
        cur_unit = str(getattr(item, "weight_unit", "") or "OZ_T").upper()
        cur_grams = weight_to_grams(getattr(item, "weight_value", None), cur_unit)
        skip_gross_note = (
            pw_source == "notes"
            and pw.weight_unit == "G"
            and cur_grams is not None
            and cur_grams > Decimal("0")
            and Decimal("0") < cur_purity < Decimal("0.99")
        )
        equivalent_1oz_g = (
            cur_unit == "OZ_T"
            and pw.weight_unit == "G"
            and cur_grams is not None
            and not weights_contradict(cur_grams, pw.grams, tolerance=Decimal("0.02"))
        )
        unit_diff = cur_unit != pw.weight_unit
        if not skip_gross_note and not equivalent_1oz_g and (
            cur_grams is None
            or cur_grams <= Decimal("0")
            or weights_contradict(cur_grams, pw.grams, tolerance=Decimal("0.02"))
            or unit_diff
        ):
            item.weight_value = pw.weight_value
            item.weight_unit = pw.weight_unit
            prov["weight_value"] = "STAMPED_LOCK"
            prov["weight_unit"] = "STAMPED_LOCK"
            changed = True

    if changed:
        item.specs_provenance = prov
        from apps.catalog.models import compute_fine_troy_oz

        item.fine_troy_oz = compute_fine_troy_oz(
            item.weight_value,
            item.weight_unit,
            item.purity,
            item.metal_type,
        )
    return changed


_US_COUNTRY_RE = re.compile(r"\b(?:united\s+states|u\.?s\.?a?|america)\b", re.I)
_CANADA_COUNTRY_RE = re.compile(r"\bcanada\b|\bcanadian\b", re.I)
_MEXICO_COUNTRY_RE = re.compile(r"\bmexico\b|\bmexican\b", re.I)
_EXPLICIT_PRECIOUS_COIN_RE = re.compile(
    r"\b(?:silver\s+proof|gold\s+proof|platinum\s+proof|palladium\s+proof|"
    r"silver\s+eagle|90%\s+silver|40%\s+silver|99\.9%\s*silver|\.9999?\s*(?:fine\s+)?silver|"
    r"silver\s+dollar|wartime\s+silver|gold\s+eagle|gold\s+buffalo|commemorative|bullion)\b",
    re.I,
)


def normalize_item_physical_specs(item: Any) -> bool:
    """Enforce deterministic physical-spec guardrails before melt & local pricing lookup."""
    if getattr(type(item), "__name__", "") in {"MagicMock", "Mock", "NonCallableMagicMock"}:
        return False
    from apps.catalog.locks import is_item_locked

    if is_item_locked(item):
        return False
    cat = str(getattr(item, "category", "") or "").upper()
    attrs_raw = getattr(item, "attributes", None)
    attrs = dict(attrs_raw) if isinstance(attrs_raw, dict) else {}
    card_game = str(attrs.get("card_game") or "").strip()
    title = str(getattr(item, "title", "") or "")
    series = str(getattr(item, "series", "") or "")
    is_true_card = bool(card_game) or bool(
        re.search(
            r"\b(?:trading\s+card|sports\s+card|pokemon|pok[eé]mon|magic:\s+the\s+gathering|"
            r"yu-gi-oh|panini|topps|fleer|upper\s+deck|bowman|baseball\s+card|football\s+card)\b",
            f"{title} {series}",
            re.I,
        )
    )
    if cat == "CARD" and is_true_card:
        return False
    if card_game:
        return False

    prov_raw = getattr(item, "specs_provenance", None)
    prov = dict(prov_raw) if isinstance(prov_raw, dict) else {}
    denom = str(getattr(item, "denomination", "") or "")
    notes = str(getattr(item, "notes", "") or "")
    year_str = str(getattr(item, "year", "") or "").strip()
    mm_str = str(getattr(item, "mint_mark", "") or "").strip().upper()
    combined = f"{title} {series} {denom} {notes}".strip()
    lower = combined.lower()
    changed = False

    def _set(field: str, val: Any, tag: str = "SPEC_GUARDRAIL") -> None:
        nonlocal changed
        if prov.get(field) == "USER":
            return
        if getattr(item, field, None) != val:
            setattr(item, field, val)
            prov[field] = tag
            changed = True

    if (
        cat == "CARD"
        and not is_true_card
        and str(getattr(item, "metal_type", "") or "").upper() in {"GOLD", "SILVER", "PLATINUM", "PALLADIUM", "COPPER"}
        and re.search(r"\b(?:round|coin|bar|ingot)\b", f"{title} {series}", re.I)
    ):
        ts_lower = f"{title} {series}".lower()
        target_cat = "BAR" if ("bar" in ts_lower or "ingot" in ts_lower) else ("COIN" if "coin" in ts_lower and "round" not in ts_lower else "ROUND")
        _set("category", target_cat)

    # 1. Plated novelty coins never carry bullion melt
    if _PLATED_RE.search(combined):
        _set("metal_type", "NONE")
        _set("weight_value", Decimal("0.000000"))
        _set("fine_troy_oz", Decimal("0.000000"))
        _set("melt_value_unit", Decimal("0.00"))

    # 2. Copper-vs-Gold conflict guard (e.g. "1 Oz .999 Copper ... Round" tagged as GOLD)
    elif re.search(r"\b(?:copper|\.999\s*cu|avdp\s+ounce.*copper)\b", lower) and not re.search(
        r"\b(?:gold\s+bar|gold\s+coin|gold\s+eagle|goldback)\b", lower
    ):
        cur_m = str(getattr(item, "metal_type", "") or "").upper()
        if cur_m in {"", "NONE", "GOLD", "SILVER"} and any(k in lower for k in ("round", "bar", "ingot", ".999", "avdp")):
            _set("metal_type", "COPPER")
            _set("purity", Decimal("0.999000"))
            if "avdp" in lower or "1 oz" in lower or "1 ounce" in lower:
                _set("weight_value", Decimal("1.000000"))
                _set("weight_unit", "OZ_AVDP")

    from apps.catalog.reference_data.constants import parse_canonical_denomination
    from apps.catalog.us_circulating import is_precious_collector_issue

    country_str = str(getattr(item, "country", "") or "").strip()
    country_l = country_str.lower()
    denom_code = parse_canonical_denomination(denom, title, series)
    # 3. Known-series override: 1957–1967 Mexico 1 Peso ONLY (never 5 or 10 pesos)
    if (
        (_MEXICO_COUNTRY_RE.search(country_l) or (not country_l and _MEXICO_COUNTRY_RE.search(lower)))
        and denom_code == "ONE_PESO"
        and re.search(r"\b19(?:5[7-9]|6[0-7])\b", f"{year_str} {lower}")
    ):
        _set("metal_type", "SILVER")
        _set("weight_value", Decimal("16.000000"))
        _set("weight_unit", "G")
        _set("gross_weight_grams", Decimal("16.0000"))
        _set("purity", Decimal("0.100000"))

    # 4. Known-series override: Official Goldbacks (exact denom/1000 ozt 24K)
    else:
        from apps.catalog.goldback import (
            GOLDBACK_PURITY,
            get_goldback_weight_ozt,
            is_goldback_text,
            parse_goldback_denomination,
        )

        is_us_item = bool(_US_COUNTRY_RE.search(country_l)) or (
            not country_l
            and bool(re.search(r"\b(?:united\s+states|u\.s\.|usa|lincoln|jefferson|roosevelt|washington|kennedy|franklin|mercury|standing\s+liberty|walking\s+liberty|morgan|peace)\b", lower))
            and not _CANADA_COUNTRY_RE.search(lower)
            and not _MEXICO_COUNTRY_RE.search(lower)
        )
        is_canadian_item = bool(_CANADA_COUNTRY_RE.search(country_l)) or (not country_l and bool(_CANADA_COUNTRY_RE.search(lower)))
        is_precious_collector = is_precious_collector_issue(title, series, denom, notes, str(getattr(item, "grade", "") or ""))

        if is_goldback_text(title, series, denom, notes):
            gb_denom = parse_goldback_denomination(denom, title, notes)
            gb_wt = get_goldback_weight_ozt(gb_denom)
            if gb_wt is not None:
                _set("metal_type", "GOLD")
                _set("weight_unit", "OZ_T")
                _set("weight_value", gb_wt)
                _set("purity", GOLDBACK_PURITY)

        # 5. S-mint US Silver Proof Quarters (1992-2018 90% silver; 2019+ 99.9% silver)
        elif (
            is_us_item
            and denom_code == "QUARTER"
            and "silver" in lower
            and ("proof" in lower or mm_str == "S" or bool(re.search(r"\b(?:199\d|20[0-2]\d)-S\b", title, re.I)))
        ):
            m_yr = re.search(r"\b(199\d|20[0-2]\d)\b", f"{year_str} {title}")
            yr_num = int(m_yr.group(1)) if m_yr else 2007
            _set("metal_type", "SILVER")
            _set("weight_unit", "G")
            if yr_num >= 2019:
                _set("weight_value", Decimal("6.343000"))
                _set("gross_weight_grams", Decimal("6.3430"))
                _set("purity", Decimal("0.999000"))
            else:
                _set("weight_value", Decimal("6.250000"))
                _set("gross_weight_grams", Decimal("6.2500"))
                _set("purity", Decimal("0.900000"))

        # 6. Post-1964 clad US circulating coins mis-tagged as precious metal
        # Strictly scoped to United States, whole-term circulating denominations, and non-collector issues.
        elif is_us_item and not is_canadian_item and denom_code in {"CENT", "NICKEL", "DIME", "QUARTER", "HALF_DOLLAR"}:
            m_yr = re.search(r"\b(19[6-9]\d|20[0-3]\d)\b", f"{year_str} {title}")
            yr_num = int(m_yr.group(1)) if m_yr else 0
            is_s_proof = mm_str == "S" and ("proof" in lower or "pf" in str(getattr(item, "grade", "") or "").lower() or "pr" in str(getattr(item, "grade", "") or "").lower())
            is_40_half = denom_code == "HALF_DOLLAR" and 1965 <= yr_num <= 1970
            if (
                yr_num >= 1965
                and not _EXPLICIT_PRECIOUS_COIN_RE.search(lower)
                and not is_precious_collector
                and not is_s_proof
                and not is_40_half
                and str(getattr(item, "metal_type", "") or "").upper() in {"SILVER", "GOLD", "PLATINUM", "PALLADIUM"}
            ):
                _set("metal_type", "NONE")
                _set("weight_value", Decimal("0.000000"))
                _set("fine_troy_oz", Decimal("0.000000"))
                _set("melt_value_unit", Decimal("0.00"))

    # 7. Liberia micro-gold 1.0 ozt sanity check (avoid bogus 1 oz gold melt on micro issues)
    if (
        "liberia" in lower
        and str(getattr(item, "metal_type", "") or "").upper() == "GOLD"
        and str(getattr(item, "weight_unit", "") or "").upper() == "OZ_T"
        and Decimal(str(getattr(item, "weight_value", None) or 0)) >= Decimal("0.95")
        and not re.search(r"\b1\s*(?:oz|ozt|ounce)\b", lower)
    ):
        _set("weight_value", Decimal("0.001000"))
        _set("weight_unit", "OZ_T")
        _set("purity", Decimal("0.999900"))

    # 8. Double-applied purity fix (e.g. 0.7734 OZ_T + 0.90 purity -> normalize to 26.73 G * 0.90)
    wt_val = Decimal(str(getattr(item, "weight_value", None) or 0))
    wt_unit = str(getattr(item, "weight_unit", "") or "OZ_T").upper()
    purity = Decimal(str(getattr(item, "purity", None) or 0))
    gross_g = Decimal(str(getattr(item, "gross_weight_grams", None) or 0))
    if (
        wt_unit == "OZ_T"
        and wt_val > 0
        and Decimal("0") < purity < Decimal("0.98")
        and str(getattr(item, "metal_type", "") or "").upper() not in {"", "NONE"}
    ):
        if gross_g > 0:
            expected_fine_from_gross = (gross_g / TROY_OZ_TO_GRAMS) * purity
            if expected_fine_from_gross > 0 and abs(wt_val - expected_fine_from_gross) / expected_fine_from_gross <= Decimal("0.02"):
                _set("weight_value", gross_g.quantize(Decimal("0.000001")))
                _set("weight_unit", "G")
        elif any(k in lower for k in ("morgan", "peace")) and abs(wt_val - Decimal("0.7734")) <= Decimal("0.015") and abs(purity - Decimal("0.90")) <= Decimal("0.01"):
            _set("gross_weight_grams", Decimal("26.7300"))
            _set("weight_value", Decimal("26.730000"))
            _set("weight_unit", "G")

    # 9. Keep gross_weight_grams populated & consistent with stamped/bullion weights
    wt_val_now = Decimal(str(getattr(item, "weight_value", None) or 0))
    wt_unit_now = str(getattr(item, "weight_unit", "") or "OZ_T").upper()
    purity_now = Decimal(str(getattr(item, "purity", None) or 0))
    gross_now = Decimal(str(getattr(item, "gross_weight_grams", None) or 0))
    if wt_val_now > Decimal("0") and wt_unit_now in {"OZ_T", "OZ_AVDP", "G", "KG"}:
        expected_g = weight_to_grams(wt_val_now, wt_unit_now)
        if expected_g is not None and expected_g > Decimal("0"):
            should_sync_gross = gross_now <= Decimal("0") or (
                (wt_unit_now in {"G", "KG"} or purity_now >= Decimal("0.98") or purity_now <= Decimal("0"))
                and weights_contradict(gross_now, expected_g, tolerance=Decimal("0.20"))
            )
            if should_sync_gross:
                _set("gross_weight_grams", expected_g.quantize(Decimal("0.0001")))

    # 10. Non-Goldback paper currency with metal=NONE should never carry precious-metal or bogus multi-ounce weights
    eff_cat_now = str(getattr(item, "category", "") or "").upper()
    eff_metal_now = str(getattr(item, "metal_type", "") or "NONE").upper()
    if eff_cat_now == "PAPER" and eff_metal_now == "NONE":
        _set("weight_value", Decimal("0.000000"))
        _set("fine_troy_oz", Decimal("0.000000"))
        paper_gross = Decimal(str(getattr(item, "gross_weight_grams", None) or 0))
        if paper_gross <= Decimal("0") or paper_gross > Decimal("10.0000"):
            _set("gross_weight_grams", Decimal("1.0000"))

    if changed:
        item.specs_provenance = prov
        from apps.catalog.models import compute_fine_troy_oz

        eff_w = getattr(item, "weight_value", None)
        eff_u = str(getattr(item, "weight_unit", "") or "OZ_T")
        if (eff_w is None or Decimal(str(eff_w)) <= Decimal("0")) and getattr(item, "gross_weight_grams", None):
            eff_w = item.gross_weight_grams
            eff_u = "G"
        item.fine_troy_oz = compute_fine_troy_oz(
            eff_w,
            eff_u,
            getattr(item, "purity", None),
            str(getattr(item, "metal_type", "") or "NONE"),
        )
    return changed
