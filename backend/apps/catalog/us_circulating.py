from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

# 2026 Semiquincentennial circulating Emerging Liberty dime (clad P/D; silver proof S is separate).
EMERGING_LIBERTY_DIME: dict[str, Any] = {
    "category": "COIN",
    "title": "2026 Emerging Liberty Dime",
    "country": "United States",
    "year": "2026",
    "denomination": "10 Cents",
    "series": "Emerging Liberty",
    "metal_type": "NONE",
    "weight_value": Decimal("2.268"),
    "weight_unit": "G",
    "purity": Decimal("0"),
    "gross_weight_grams": Decimal("2.268"),
    "diameter_mm": Decimal("17.91"),
    "thickness_mm": Decimal("1.35"),
    "composition": "Copper-nickel clad copper (91.67% Cu, 8.33% Ni)",
    "edge_type": "Reeded",
}

SEMIQUINCENTENNIAL_HALF_DOLLAR: dict[str, Any] = {
    "category": "COIN",
    "title": "2026 Semiquincentennial Half Dollar",
    "country": "United States",
    "year": "2026",
    "denomination": "50 Cents",
    "series": "Semiquincentennial Half Dollar",
    "metal_type": "NONE",
    "weight_value": Decimal("11.340"),
    "weight_unit": "G",
    "purity": Decimal("0"),
    "gross_weight_grams": Decimal("11.340"),
    "diameter_mm": Decimal("30.61"),
    "thickness_mm": Decimal("2.15"),
    "composition": "Copper-Nickel Clad (91.67% Cu, 8.33% Ni)",
    "edge_type": "Reeded",
}

NATIVE_AMERICAN_DOLLAR: dict[str, Any] = {
    "category": "COIN",
    "title": "Native American $1 Coin",
    "country": "United States",
    "year": "",
    "denomination": "$1",
    "series": "Native American $1 Coin",
    "metal_type": "NONE",
    "weight_value": Decimal("8.100"),
    "weight_unit": "G",
    "purity": Decimal("0"),
    "gross_weight_grams": Decimal("8.100"),
    "diameter_mm": Decimal("26.49"),
    "thickness_mm": Decimal("2.00"),
    "composition": "Manganese-Brass Clad Copper (88.5% Cu, 6% Zn, 3.5% Mn, 2% Ni)",
    "edge_type": "Lettered",
}

_CIRCULATING_US_LEGEND_RE = re.compile(
    r"\b(?:UNITED\s+STATES(?:\s+OF\s+AMERICA)?|E\s+PLURIBUS\s+UNUM|IN\s+GOD\s+WE\s+TRUST)\b",
    re.I,
)
_ONE_DIME_RE = re.compile(r"\bONE\s+DIME\b|\b10\s*CENTS?\b", re.I)
_EMERGING_LIBERTY_RE = re.compile(
    r"\bEMERGING\s+LIBERTY\b|\bLIBERTY\s+OVER\s+TYRANNY\b",
    re.I,
)
_MULTI_COIN_SET_RE = re.compile(r"\b(?:PROOF|MINT)\s+SET\b", re.I)
_BULLION_STAMP_RE = re.compile(
    r"\b(?:FINE\s+(?:GOLD|SILVER)|BULLION|\.9999?|9999?\s*(?:GOLD|SILVER)|TROY|OZT|1/\d+\s*(?:OZ|OZT))\b",
    re.I,
)
_PRECIOUS_COLLECTOR_RE = re.compile(
    r"\b(?:SILVER\s+PROOF|GOLD\s+PROOF|PLATINUM\s+PROOF|PALLADIUM\s+PROOF|"
    r"99\.9%\s*SILVER|\.9999?\s*(?:FINE\s+)?(?:SILVER|GOLD|PLATINUM|PALLADIUM)|"
    r"FINE\s+(?:SILVER|GOLD|PLATINUM|PALLADIUM)|90%\s+SILVER|40%\s+SILVER|"
    r"AMERICAN\s+(?:SILVER|GOLD|PLATINUM|PALLADIUM)\s+EAGLE|GOLD\s+BUFFALO|"
    r"COMMEMORATIVE|SILVER\s+SET|LIMITED\s+EDITION\s+SILVER)\b",
    re.I,
)
_MICRO_ROUND_RE = re.compile(r"\b(?:micro\s+gold|micro\s+silver|fractional\s+round)\b", re.I)


def _combined(*parts: str | None) -> str:
    # Skip non-strings (MagicMock attrs on partial test doubles, etc.).
    return " ".join(p for p in parts if isinstance(p, str) and p)


def is_precious_collector_issue(*parts: str | None) -> bool:
    """True for proof, commemorative, or bullion precious-metal issues exempt from clad overrides."""
    text = _combined(*parts)
    if not text:
        return False
    if _PRECIOUS_COLLECTOR_RE.search(text):
        return True
    # Catch "2026-S Proof Silver Dime" / "Silver Proof" / "S Proof" + silver cue
    if re.search(r"\bSILVER\b", text, re.I) and re.search(r"\b(?:PROOF|PF[-\s]?\d{2}|PR[-\s]?\d{2}|COMMEMORATIVE|BULLION|ENHANCED|REVERSE\s+PROOF)\b", text, re.I):
        return True
    return False


def is_circulating_us_coin_context(*parts: str | None) -> bool:
    """True for US circulating coin legends without bullion/fine-metal stamps."""
    text = _combined(*parts)
    if not text or _BULLION_STAMP_RE.search(text):
        return False
    return bool(_CIRCULATING_US_LEGEND_RE.search(text) and (_ONE_DIME_RE.search(text) or _EMERGING_LIBERTY_RE.search(text)))


def is_emerging_liberty_dime(*parts: str | None) -> bool:
    """Detect 2026 Emerging Liberty / Semiquincentennial dime from text + legends."""
    text = _combined(*parts)
    if not text or _MULTI_COIN_SET_RE.search(text):
        return False
    if is_precious_collector_issue(text):
        return False
    if _BULLION_STAMP_RE.search(text) and not _ONE_DIME_RE.search(text):
        return False
    if _EMERGING_LIBERTY_RE.search(text):
        return True
    # ONE DIME + dual 1776/2026 (or misread nearby year) + US legends
    if _ONE_DIME_RE.search(text) and _CIRCULATING_US_LEGEND_RE.search(text):
        if re.search(r"\b2026\b", text) or re.search(r"\b1776\b", text):
            return True
    # Vision models sometimes misread 2026 as 2024/2025 and guess American Women Quarters / Eagle / Liberty
    if _ONE_DIME_RE.search(text) and re.search(r"\b202[4-6]\b", text):
        if re.search(r"\b(?:AMERICAN\s+WOMEN|SEMIQUINCENTENNIAL|EAGLE|LIBERTY)\b", text, re.I):
            return True
    # AI sometimes invents "micro gold" titles while notes still say ONE DIME / 1776-2026
    if _ONE_DIME_RE.search(text) and re.search(r"\b1776\b.*\b202[4-6]\b|\b202[4-6]\b.*\b1776\b", text, re.I):
        return True
    return False


def is_semiquincentennial_half_dollar(*parts: str | None) -> bool:
    """Detect 2026 Semiquincentennial Half Dollar ('Knowledge is the Only Guardian of True Liberty')."""
    text = _combined(*parts)
    if not text or is_precious_collector_issue(text):
        return False
    if _BULLION_STAMP_RE.search(text) and not re.search(r"\bHALF\s*DOLLAR\b|\b50\s*CENTS?\b", text, re.I):
        return False
    if re.search(r"\bKNOWLEDGE\s+IS\s+THE\s+ONLY\s+GUARDIAN\b|\bGUARDIAN\s+OF\s+TRUE\s+LIBERTY\b", text, re.I):
        return True
    if re.search(r"\bSEMIQUINCENTENNIAL\b.*\bHALF\s*DOLLAR\b|\bHALF\s*DOLLAR\b.*\bSEMIQUINCENTENNIAL\b", text, re.I):
        return True
    return False


def is_native_american_dollar(*parts: str | None) -> bool:
    """Detect US Native American $1 manganese-brass clad coins."""
    text = _combined(*parts)
    if not text:
        return False
    if re.search(r"\bNATIVE\s+AMERICAN\b", text, re.I) and re.search(r"\$1|\bDOLLAR\b|\bCOIN\b", text, re.I):
        return True
    return bool(re.search(r"\bONEIDA\s+ALLIES\b|\bVALLEY\s+FORGE\b", text, re.I))


def normalize_us_circulating_candidate(candidate: dict[str, Any]) -> dict[str, Any]:
    """
    Force correct taxonomy for 2026 Emerging Liberty dimes, 2026 Semiquincentennial
    Half Dollars, and Native American $1 coins when Vision/OCR mislabels them as bullion.
    """
    if candidate.get("cert_verified"):
        return candidate
    title = str(candidate.get("title") or "")
    notes = str(candidate.get("notes") or "")
    series = str(candidate.get("series") or "")
    denomination = str(candidate.get("denomination") or "")
    mint = str(candidate.get("mint_or_refiner") or "")
    grade = str(candidate.get("grade") or "")
    year = str(candidate.get("year") or "")
    if is_precious_collector_issue(title, notes, series, denomination, mint, grade):
        return candidate

    if is_semiquincentennial_half_dollar(title, notes, series, denomination, mint):
        spec = SEMIQUINCENTENNIAL_HALF_DOLLAR
        if str(candidate.get("grading_service") or "NONE").upper() in {"", "NONE"}:
            candidate["category"] = spec["category"]
        candidate["title"] = spec["title"]
        candidate["country"] = spec["country"]
        candidate["year"] = str(candidate.get("year") or spec["year"])
        candidate["denomination"] = spec["denomination"]
        candidate["series"] = spec["series"]
        candidate["metal_type"] = spec["metal_type"]
        candidate["weight_value"] = float(spec["weight_value"])
        candidate["weight_unit"] = spec["weight_unit"]
        candidate["purity"] = float(spec["purity"])
        candidate["gross_weight_grams"] = float(spec["gross_weight_grams"])
        candidate["diameter_mm"] = float(spec["diameter_mm"])
        candidate["thickness_mm"] = float(spec["thickness_mm"])
        candidate["composition"] = spec["composition"]
        candidate["edge_type"] = spec["edge_type"]
        if not str(candidate.get("mint_or_refiner") or "").strip():
            candidate["mint_or_refiner"] = "U.S. Mint"
        candidate.pop("fractional_metal_key", None)
        return candidate

    if is_native_american_dollar(title, notes, series, denomination, mint):
        spec = NATIVE_AMERICAN_DOLLAR
        if str(candidate.get("grading_service") or "NONE").upper() in {"", "NONE"}:
            candidate["category"] = spec["category"]
        candidate["country"] = spec["country"]
        candidate["denomination"] = spec["denomination"]
        candidate["series"] = spec["series"]
        if "999" not in f"{title} {notes}" and "SILVER" not in f"{title} {notes}".upper():
            candidate["metal_type"] = spec["metal_type"]
            candidate["weight_value"] = float(spec["weight_value"])
            candidate["weight_unit"] = spec["weight_unit"]
            candidate["purity"] = float(spec["purity"])
            candidate["gross_weight_grams"] = float(spec["gross_weight_grams"])
            candidate["diameter_mm"] = float(spec["diameter_mm"])
            candidate["thickness_mm"] = float(spec["thickness_mm"])
            candidate["composition"] = spec["composition"]
            candidate["edge_type"] = spec["edge_type"]
        if not str(candidate.get("mint_or_refiner") or "").strip():
            candidate["mint_or_refiner"] = "U.S. Mint"
        candidate.pop("fractional_metal_key", None)
        return candidate

    if not is_emerging_liberty_dime(title, notes, series, denomination, mint, year):
        return candidate

    spec = EMERGING_LIBERTY_DIME
    if str(candidate.get("grading_service") or "NONE").upper() in {"", "NONE"}:
        candidate["category"] = spec["category"]
    else:
        candidate["category"] = "SLAB"
    candidate["title"] = spec["title"]
    candidate["country"] = spec["country"]
    candidate["year"] = spec["year"]
    candidate["denomination"] = spec["denomination"]
    candidate["series"] = spec["series"]
    candidate["metal_type"] = spec["metal_type"]
    candidate["weight_value"] = float(spec["weight_value"])
    candidate["weight_unit"] = spec["weight_unit"]
    candidate["purity"] = float(spec["purity"])
    candidate["gross_weight_grams"] = float(spec["gross_weight_grams"])
    candidate["diameter_mm"] = float(spec["diameter_mm"])
    candidate["thickness_mm"] = float(spec["thickness_mm"])
    candidate["composition"] = spec["composition"]
    candidate["edge_type"] = spec["edge_type"]
    if not str(candidate.get("mint_or_refiner") or "").strip() or _MICRO_ROUND_RE.search(
        str(candidate.get("mint_or_refiner") or "")
    ) or str(candidate.get("mint_or_refiner") or "").strip().upper() in {"CAC", "FA", "FG", "JS", "JF", "VDB"}:
        candidate["mint_or_refiner"] = "United States Mint"
    if str(candidate.get("mint_mark") or "").strip().upper() in {"CAC", "FA", "FG", "JS", "JF", "VDB"}:
        candidate["mint_mark"] = ""
    # Clear invented fractional / micro labels
    candidate.pop("fractional_metal_key", None)
    notes_clean = notes
    if _MICRO_ROUND_RE.search(notes_clean) or "9999" in notes_clean:
        notes_clean = (
            "2026 United States Semiquincentennial Emerging Liberty circulating dime. "
            "Obverse: Liberty with dual date 1776 ~ 2026. Reverse: eagle with ONE DIME / LIBERTY OVER TYRANNY."
        )
        candidate["notes"] = notes_clean
    return candidate


def apply_emerging_liberty_specs_to_item(item: Any) -> bool:
    """Apply Emerging Liberty dime specs onto a CollectionItem. Returns True if changed."""
    if str(getattr(item, "cert_verification_status", "") or "").upper() == "VERIFIED":
        return False

    def _field(name: str) -> str:
        value = getattr(item, name, "")
        return value if isinstance(value, str) else ""

    parts = [
        _field("title"),
        _field("notes"),
        _field("series"),
        _field("denomination"),
        _field("mint_or_refiner"),
        _field("grade"),
    ]
    if is_precious_collector_issue(*parts) or not is_emerging_liberty_dime(*parts):
        return False

    changed = False
    prov = dict(getattr(item, "specs_provenance", None) or {})
    spec = EMERGING_LIBERTY_DIME
    has_slab = str(getattr(item, "grading_service", "") or "NONE").upper() not in {"", "NONE"}

    field_map = {
        "category": "SLAB" if has_slab else spec["category"],
        "title": spec["title"],
        "country": spec["country"],
        "year": spec["year"],
        "denomination": spec["denomination"],
        "series": spec["series"],
        "metal_type": spec["metal_type"],
        "weight_value": spec["weight_value"],
        "weight_unit": spec["weight_unit"],
        "purity": spec["purity"],
        "gross_weight_grams": spec["gross_weight_grams"],
        "diameter_mm": spec["diameter_mm"],
        "thickness_mm": spec["thickness_mm"],
        "composition": spec["composition"],
        "edge_type": spec["edge_type"],
    }
    for field, value in field_map.items():
        if prov.get(field) == "USER":
            continue
        current = getattr(item, field, None)
        if current != value:
            setattr(item, field, value)
            prov[field] = "US_CIRCULATING"
            changed = True

    if prov.get("mint_or_refiner") != "USER":
        mint = str(getattr(item, "mint_or_refiner", "") or "")
        if not mint or _MICRO_ROUND_RE.search(mint) or mint == "United States Mint":
            if mint != "United States Mint":
                item.mint_or_refiner = "United States Mint"
                prov["mint_or_refiner"] = "US_CIRCULATING"
                changed = True

    attrs = dict(getattr(item, "attributes", None) or {})
    if attrs.pop("fractional_metal_key", None) is not None:
        changed = True
    item.attributes = attrs
    if changed:
        item.specs_provenance = prov
        # Circulating clad has no precious melt
        item.melt_value_unit = Decimal("0.00")
        item.fine_troy_oz = Decimal("0.000000")
    return changed
