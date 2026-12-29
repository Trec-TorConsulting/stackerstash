"""Bullion reference: unified physical properties, tolerances, security eras, compliance rules, and scrap units."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

# Single authoritative physical properties table (CRC Handbook / NIST / Mint statutory specs).
PHYSICAL_PROPERTIES: dict[str, dict[str, Any]] = {
    "GOLD_9999": {"metal": "GOLD", "density_g_cm3": 19.32, "conductivity_iacs_pct": 76.0, "magnetic": False, "source": "NIST/CRC"},
    "GOLD_9167_AGE": {"metal": "GOLD", "density_g_cm3": 17.45, "conductivity_iacs_pct": 18.0, "magnetic": False, "source": "US_MINT"},
    "SILVER_999": {"metal": "SILVER", "density_g_cm3": 10.49, "conductivity_iacs_pct": 105.0, "magnetic": False, "source": "NIST/CRC"},
    "SILVER_900": {"metal": "SILVER", "density_g_cm3": 10.31, "conductivity_iacs_pct": 85.0, "magnetic": False, "source": "US_MINT"},
    "PLATINUM_9995": {"metal": "PLATINUM", "density_g_cm3": 21.45, "conductivity_iacs_pct": 16.0, "magnetic": False, "source": "NIST/CRC"},
    "PALLADIUM_9995": {"metal": "PALLADIUM", "density_g_cm3": 12.02, "conductivity_iacs_pct": 16.0, "magnetic": False, "source": "NIST/CRC"},
    "RHODIUM_999": {"metal": "RHODIUM", "density_g_cm3": 12.41, "conductivity_iacs_pct": 38.0, "magnetic": False, "source": "NIST/CRC"},
    "COPPER_999": {"metal": "COPPER", "density_g_cm3": 8.96, "conductivity_iacs_pct": 100.0, "magnetic": False, "source": "NIST/CRC"},
}

SOVEREIGN_BULLION_PROGRAMS: tuple[dict[str, Any], ...] = (
    {"program": "American Silver Eagle", "country": "United States", "metal": "SILVER", "purity": "0.999", "security_eras": [{"year_start": 2021, "features": ["anti-counterfeit reeded edge variation (missing reed)"]}]},
    {"program": "American Gold Eagle", "country": "United States", "metal": "GOLD", "purity": "0.9167", "security_eras": [{"year_start": 2021, "features": ["Type 2 anti-counterfeit reeded edge variation"]}]},
    {"program": "American Gold Buffalo", "country": "United States", "metal": "GOLD", "purity": "0.9999", "security_eras": []},
    {"program": "Canadian Maple Leaf", "country": "Canada", "metal": "SILVER", "purity": "0.9999", "security_eras": [{"year_start": 2014, "features": ["radial lines", "micro-engraved maple leaf privy", "Bullion DNA"]}, {"year_start": 2018, "features": ["MINTSHIELD surface protection"]}]},
    {"program": "British Britannia", "country": "United Kingdom", "metal": "GOLD", "purity": "0.9999", "security_eras": [{"year_start": 2021, "features": ["latent image", "surface animation", "micro-text", "tincture lines"]}]},
    {"program": "South African Krugerrand", "country": "South Africa", "metal": "GOLD", "purity": "0.9167", "security_eras": []},
    {"program": "Austrian Philharmonic", "country": "Austria", "metal": "SILVER", "purity": "0.999", "security_eras": []},
    {"program": "Australian Kangaroo", "country": "Australia", "metal": "SILVER", "purity": "0.9999", "security_eras": [{"year_start": 2016, "features": ["micro-engraved letter inside A"]}]},
    {"program": "Mexican Libertad", "country": "Mexico", "metal": "SILVER", "purity": "0.999", "security_eras": []},
    {"program": "Chinese Panda", "country": "China", "metal": "SILVER", "purity": "0.999", "weight_system_cutoff": {"pre_2016": "troy_oz", "2016_plus": "grams"}, "security_eras": []},
)

KARAT_FINENESS: dict[str, Decimal] = {
    "9K": Decimal("0.375"),
    "10K": Decimal("0.417"),
    "14K": Decimal("0.583"),
    "18K": Decimal("0.750"),
    "22K": Decimal("0.9167"),
    "24K": Decimal("0.9999"),
}

_UNIT_TO_GRAMS: dict[str, Decimal] = {
    "G": Decimal("1"),
    "DWT": Decimal("1.55517384"),
    "OZ_T": Decimal("31.1034768"),
    "KG": Decimal("1000"),
}

_NON_ADVISORY_NOTICE = "Informational reference only — not tax, legal, or investment advice."


def evaluate_physical_measurement(measured: float, expected: float, tolerance: float) -> dict[str, Any]:
    diff = abs(float(measured) - float(expected))
    passed = diff <= float(tolerance)
    return {"passed": passed, "measured": float(measured), "expected": float(expected), "delta": round(diff, 4), "tolerance": float(tolerance)}


def lookup_bullion_security_features(program: str, year: int) -> list[str]:
    prog_l = (program or "").strip().lower()
    yr = int(year)
    for row in SOVEREIGN_BULLION_PROGRAMS:
        if prog_l in row["program"].lower():
            feats: list[str] = []
            for era in row["security_eras"]:
                if yr >= int(era["year_start"]):
                    feats.extend(era["features"])
            return feats
    return []


def lookup_panda_weight_system(year: int) -> str:
    return "troy_oz" if int(year) < 2016 else "grams"


def evaluate_bullion_compliance_rule(
    rule_kind: str,
    *,
    metal: str,
    fineness: float,
    country: str = "",
) -> dict[str, Any]:
    """Evaluate dated IRA fineness, IRS broker reporting, or UK CGT legal-tender rules."""
    kind = (rule_kind or "").strip().upper()
    m = (metal or "").strip().upper()
    f = float(fineness)
    if kind == "US_IRA":
        mins = {"GOLD": 0.995, "SILVER": 0.999, "PLATINUM": 0.9995, "PALLADIUM": 0.9995}
        eligible = m in mins and f >= mins[m]
        return {"rule": "US_IRA", "eligible": eligible, "notice": _NON_ADVISORY_NOTICE}
    if kind == "UK_CGT":
        eligible = (country or "").strip().upper() in {"UK", "UNITED KINGDOM", "GREAT BRITAIN"} and m in {"GOLD", "SILVER", "PLATINUM"}
        return {"rule": "UK_CGT", "eligible": eligible, "notice": _NON_ADVISORY_NOTICE}
    return {"rule": kind, "eligible": False, "notice": _NON_ADVISORY_NOTICE}


def convert_scrap_to_fine_troy_oz(weight_value: float, unit: str, karat_or_fineness: str) -> Decimal:
    u_g = _UNIT_TO_GRAMS.get((unit or "").strip().upper())
    if u_g is None:
        raise ValueError(f"Unsupported weight unit: {unit!r}")
    key = (karat_or_fineness or "").strip().upper()
    fineness = KARAT_FINENESS.get(key)
    if fineness is None:
        fineness = Decimal(str(karat_or_fineness))
    fine_grams = Decimal(str(weight_value)) * u_g * fineness
    return (fine_grams / _UNIT_TO_GRAMS["OZ_T"]).quantize(Decimal("0.0001"))
