from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.core.cache import cache

from apps.catalog.reference_data.ancient import decode_ancient_legend
from apps.catalog.reference_data.authentication import get_authentication_profile
from apps.catalog.reference_data.banknote_guru import GOLDBACK_STATE_MATRIX, analyze_us_serial
from apps.catalog.reference_data.constants import detect_transition_year_metal
from apps.catalog.reference_data.grading import CARD_CENTERING_RUBRICS
from apps.catalog.reference_data.storage_fit import recommend_storage_fit
from apps.catalog.spot_checks import build_spot_checks

logger = logging.getLogger(__name__)

CATALOG_MATCHER_VERSION = 6

# Goldback fractional denominations -> fine troy ounces of 24K (.9999) gold
GOLDBACK_DENOM_OZT: dict[str, str] = {
    "1/4": "0.00025",
    "1/2": "0.0005",
    "1": "0.001",
    "2": "0.002",
    "5": "0.005",
    "10": "0.01",
    "25": "0.025",
    "50": "0.05",
    "100": "0.1",
}

GOLDBACK_STATES: tuple[str, ...] = (
    "UTAH",
    "NEVADA",
    "NEW HAMPSHIRE",
    "WYOMING",
    "SOUTH DAKOTA",
    "FLORIDA",
    "OKLAHOMA",
    "ARIZONA",
)


@dataclass(frozen=True)
class ReferenceItem:
    key: str
    title: str
    category: str
    country: str
    mint_or_refiner: str
    denomination: str
    series: str
    metal_type: str
    weight_value: str
    weight_unit: str
    purity: str
    keywords: tuple[str, ...]
    secondary_keywords: tuple[str, ...] = ()
    diameter_mm: str | None = None
    thickness_mm: str | None = None
    gross_weight_grams: str | None = None
    composition: str = ""
    edge_type: str = ""
    confidence: float = 0.88


STATIC_REFERENCE_CATALOG: tuple[ReferenceItem, ...] = (
    ReferenceItem(
        key="us_ase_1oz",
        title="American Silver Eagle 1 oz",
        category="COIN",
        country="United States",
        mint_or_refiner="U.S. Mint",
        denomination="$1",
        series="American Silver Eagle",
        metal_type="SILVER",
        weight_value="1.0000",
        weight_unit="OZ_T",
        purity="0.999000",
        keywords=("AMERICAN SILVER EAGLE", "SILVER EAGLE"),
        secondary_keywords=("WALKING LIBERTY", "1 OZ. FINE SILVER", "ONE DOLLAR", "E PLURIBUS UNUM", "IN GOD WE TRUST", "UNITED STATES OF AMERICA"),
        diameter_mm="40.6",
        thickness_mm="2.98",
        gross_weight_grams="31.103",
        composition="99.9% Silver",
        edge_type="Reeded",
        confidence=0.90,
    ),
    ReferenceItem(
        key="us_age_1oz",
        title="American Gold Eagle 1 oz",
        category="COIN",
        country="United States",
        mint_or_refiner="U.S. Mint",
        denomination="$50",
        series="American Gold Eagle",
        metal_type="GOLD",
        weight_value="1.0000",
        weight_unit="OZ_T",
        purity="0.916700",
        keywords=("AMERICAN GOLD EAGLE", "GOLD EAGLE"),
        secondary_keywords=("50 DOLLARS", "1 OZ. FINE GOLD", "UNITED STATES OF AMERICA", "IN GOD WE TRUST"),
        diameter_mm="32.7",
        thickness_mm="2.87",
        gross_weight_grams="33.93",
        composition="91.67% Gold, 3% Silver, 5.33% Copper",
        edge_type="Reeded",
        confidence=0.90,
    ),
    ReferenceItem(
        key="us_gold_buffalo_1oz",
        title="American Gold Buffalo 1 oz",
        category="COIN",
        country="United States",
        mint_or_refiner="U.S. Mint",
        denomination="$50",
        series="American Gold Buffalo",
        metal_type="GOLD",
        weight_value="1.0000",
        weight_unit="OZ_T",
        purity="0.999900",
        keywords=("GOLD BUFFALO", "AMERICAN GOLD BUFFALO"),
        secondary_keywords=("1 OZ. .9999 FINE GOLD", "UNITED STATES OF AMERICA", "$50"),
        diameter_mm="32.7",
        thickness_mm="2.95",
        gross_weight_grams="31.103",
        composition="99.99% Gold",
        edge_type="Reeded",
        confidence=0.90,
    ),
    ReferenceItem(
        key="ca_silver_maple_1oz",
        title="Canadian Silver Maple Leaf 1 oz",
        category="COIN",
        country="Canada",
        mint_or_refiner="Royal Canadian Mint",
        denomination="$5",
        series="Silver Maple Leaf",
        metal_type="SILVER",
        weight_value="1.0000",
        weight_unit="OZ_T",
        purity="0.999900",
        keywords=("FINE SILVER 1 OZ ARGENT PUR", "CANADA 9999", "MAPLE LEAF"),
        secondary_keywords=("5 DOLLARS", "ELIZABETH II", "CHARLES III"),
        diameter_mm="38.0",
        thickness_mm="3.29",
        gross_weight_grams="31.103",
        composition="99.99% Silver",
        edge_type="Reeded",
        confidence=0.90,
    ),
    ReferenceItem(
        key="ca_gold_maple_1oz",
        title="Canadian Gold Maple Leaf 1 oz",
        category="COIN",
        country="Canada",
        mint_or_refiner="Royal Canadian Mint",
        denomination="$50",
        series="Gold Maple Leaf",
        metal_type="GOLD",
        weight_value="1.0000",
        weight_unit="OZ_T",
        purity="0.999900",
        keywords=("CANADIAN GOLD MAPLE", "GOLD MAPLE LEAF", "FINE GOLD 1 OZ OR PUR"),
        secondary_keywords=("50 DOLLARS", "CANADA", "9999"),
        diameter_mm="30.0",
        thickness_mm="2.80",
        gross_weight_grams="31.103",
        composition="99.99% Gold",
        edge_type="Reeded",
        confidence=0.90,
    ),
    ReferenceItem(
        key="gb_silver_britannia_1oz",
        title="British Silver Britannia 1 oz",
        category="COIN",
        country="United Kingdom",
        mint_or_refiner="Royal Mint",
        denomination="£2",
        series="Britannia",
        metal_type="SILVER",
        weight_value="1.0000",
        weight_unit="OZ_T",
        purity="0.999000",
        keywords=("BRITANNIA", "SILVER BRITANNIA"),
        secondary_keywords=("999 FINE SILVER", "2 POUNDS", "1 OZ", "ELIZABETH II", "CHARLES III"),
        diameter_mm="38.61",
        thickness_mm="3.0",
        gross_weight_grams="31.103",
        composition="99.9% Silver",
        edge_type="Reeded",
        confidence=0.89,
    ),
    ReferenceItem(
        key="za_krugerrand_1oz_gold",
        title="South African Gold Krugerrand 1 oz",
        category="COIN",
        country="South Africa",
        mint_or_refiner="Rand Refinery",
        denomination="1 oz",
        series="Krugerrand",
        metal_type="GOLD",
        weight_value="1.0000",
        weight_unit="OZ_T",
        purity="0.916700",
        keywords=("KRUGERRAND", "FYNGOUD 1 OZ FINE GOLD"),
        secondary_keywords=("SUID-AFRIKA", "SOUTH AFRICA"),
        diameter_mm="32.77",
        thickness_mm="2.84",
        gross_weight_grams="33.93",
        composition="91.67% Gold, 8.33% Copper",
        edge_type="Reeded",
        confidence=0.90,
    ),
    ReferenceItem(
        key="mx_silver_libertad_1oz",
        title="Mexican Silver Libertad 1 oz",
        category="COIN",
        country="Mexico",
        mint_or_refiner="Casa de Moneda de Mexico",
        denomination="1 Onza",
        series="Libertad",
        metal_type="SILVER",
        weight_value="1.0000",
        weight_unit="OZ_T",
        purity="0.999000",
        keywords=("LIBERTAD", "1 ONZA PLATA PURA"),
        secondary_keywords=("LEY .999", "ESTADOS UNIDOS MEXICANOS", "MEXICO"),
        diameter_mm="40.0",
        thickness_mm="3.0",
        gross_weight_grams="31.103",
        composition="99.9% Silver",
        edge_type="Reeded",
        confidence=0.89,
    ),
    ReferenceItem(
        key="us_morgan_dollar",
        title="Morgan Silver Dollar",
        category="COIN",
        country="United States",
        mint_or_refiner="U.S. Mint",
        denomination="$1",
        series="Morgan Dollar",
        metal_type="SILVER",
        weight_value="0.7734",
        weight_unit="OZ_T",
        purity="0.900000",
        keywords=("MORGAN", "MORGAN DOLLAR"),
        secondary_keywords=("ONE DOLLAR", "UNITED STATES OF AMERICA", "E PLURIBUS UNUM"),
        diameter_mm="38.1",
        thickness_mm="2.4",
        gross_weight_grams="26.73",
        composition="90% Silver, 10% Copper",
        edge_type="Reeded",
        confidence=0.87,
    ),
    ReferenceItem(
        key="us_peace_dollar",
        title="Peace Silver Dollar",
        category="COIN",
        country="United States",
        mint_or_refiner="U.S. Mint",
        denomination="$1",
        series="Peace Dollar",
        metal_type="SILVER",
        weight_value="0.7734",
        weight_unit="OZ_T",
        purity="0.900000",
        keywords=("PEACE DOLLAR", "PEACE SILVER DOLLAR"),
        secondary_keywords=("ONE DOLLAR", "TRVST", "LIBERTY"),
        diameter_mm="38.1",
        thickness_mm="2.4",
        gross_weight_grams="26.73",
        composition="90% Silver, 10% Copper",
        edge_type="Reeded",
        confidence=0.87,
    ),
    ReferenceItem(
        key="geiger_silver_bar_1oz",
        title="Geiger Edelmetalle 1 oz Silver Bar",
        category="BAR",
        country="Germany",
        mint_or_refiner="Geiger Edelmetalle",
        denomination="",
        series="Geiger Original",
        metal_type="SILVER",
        weight_value="1.0000",
        weight_unit="OZ_T",
        purity="0.999000",
        keywords=("GEIGER", "GEIGER EDELMETALLE"),
        secondary_keywords=("EDELMETALLE", "FEINSILBER", "999", "1 OZ", "31.1"),
        gross_weight_grams="31.103",
        composition="99.9% Silver",
        confidence=0.88,
    ),
    ReferenceItem(
        key="pamp_gold_bar_1oz",
        title="PAMP Suisse 1 oz Gold Bar",
        category="BAR",
        country="Switzerland",
        mint_or_refiner="PAMP Suisse",
        denomination="",
        series="Fortuna",
        metal_type="GOLD",
        weight_value="1.0000",
        weight_unit="OZ_T",
        purity="0.999900",
        keywords=("PAMP SUISSE", "PAMP FORTUNA"),
        secondary_keywords=("PAMP", "SUISSE", "ESSAYEUR FONDEUR", "999.9", "FINE GOLD", "1 OZ"),
        gross_weight_grams="31.103",
        composition="99.99% Gold",
        confidence=0.89,
    ),
)


def _match_goldback(upper: str, hints: dict[str, Any]) -> dict[str, Any] | None:
    if "GOLDBACK" not in upper and "NEGOTIABLE INSTRUMENT" not in upper and "24K GOLD" not in upper:
        return None
    if "GOLDBACK" not in upper:
        return None

    state = ""
    for st in GOLDBACK_STATES:
        if st in upper:
            state = st.title()
            break

    denom = ""
    # Check fractional Goldbacks first (e.g. "1/4", "1/2", "1/4000th", "1/2000th")
    if re.search(r"\b1\s*/\s*4\b", upper) or "ONE FOURTH" in upper or "1/4000" in upper:
        denom = "1/4"
    elif re.search(r"\b1\s*/\s*2\b", upper) or "ONE HALF" in upper or "1/2000" in upper:
        denom = "1/2"
    else:
        for d in ("100", "50", "25", "10", "5", "2", "1"):
            if re.search(rf"\b{d}\s+GOLDBACK", upper) or re.search(rf"\bGOLDBACK\b.*\b{d}\b", upper):
                denom = d
                break
        if not denom and hints.get("denomination"):
            cleaned = str(hints["denomination"]).replace("Goldback", "").strip()
            if cleaned in GOLDBACK_DENOM_OZT:
                denom = cleaned

    weight_ozt = GOLDBACK_DENOM_OZT.get(denom, "0.001")
    year = str(hints.get("year") or "")
    if not year:
        ym = re.search(r"\b(2019|202\d)\b", upper)
        if ym:
            year = ym.group(1)

    # Avoid duplicating "Goldback"
    if denom:
        title = " ".join(p for p in (year, state, denom, "Goldback") if p)
    else:
        title = " ".join(p for p in (year, state, "Goldback") if p)

    res = {
        "matched": True,
        "key": f"goldback_{state.lower().replace(' ', '_') or 'us'}_{denom or '1'}",
        "confidence": 0.92 if (state and denom) else 0.82,
        "source": "STATIC_CATALOG",
        "candidate": {
            "category": "PAPER",
            "title": title,
            "country": "United States",
            "year": year,
            "mint_or_refiner": "Goldback Inc.",
            "denomination": f"{denom} Goldback" if denom else "Goldback",
            "series": f"{state} Goldback" if state else "Goldback",
            "metal_type": "GOLD",
            "weight_value": weight_ozt,
            "weight_unit": "OZ_T",
            "purity": "0.999900",
            "grading_service": hints.get("grading_service") or "NONE",
            "cert_number": hints.get("cert_number") or "",
            "grade": hints.get("grade") or "",
            "serial_number": hints.get("serial_number") or "",
            "ai_confidence": 0.92 if (state and denom) else 0.82,
            "notes": "Matched locally from static Goldback reference catalog.",
            "catalog_matcher_version": CATALOG_MATCHER_VERSION,
        },
        "specs": {
            "composition": "99.99% 24K Gold (Polymer Foil)",
            "storage_fit": recommend_storage_fit(item_type="PAPER"),
        },
    }
    if state and state.upper() in GOLDBACK_STATE_MATRIX:
        res["specs"]["goldback_matrix"] = GOLDBACK_STATE_MATRIX[state.upper()]
    return res


def _enrich_specs(
    candidate: dict[str, Any],
    specs: dict[str, Any],
    ocr_text: str,
    hints: dict[str, Any],
) -> dict[str, Any]:
    """Enrich specs with deterministic physical, grading, and authentication metrics."""
    upper = (ocr_text or "").upper()
    cat = candidate.get("category", "")
    year_str = str(candidate.get("year") or hints.get("year") or "")
    year_int = int(year_str) if year_str.isdigit() else None

    # 1. Transition-year silver/copper detection
    trans = detect_transition_year_metal(
        country=hints.get("country") or candidate.get("country", ""),
        denomination=hints.get("denomination") or candidate.get("denomination", ""),
        year=year_int,
        mint_mark=hints.get("mint_mark"),
    )
    if trans:
        specs["transition_metal"] = trans

    # 2. Authentication, acoustic ping & counterfeit risk
    auth = get_authentication_profile(candidate.get("series") or candidate.get("title") or "")
    if auth.get("ping_frequencies_hz") or auth.get("security_features") or auth.get("has_counterfeit_alert") or auth.get("is_high_risk_counterfeit"):
        specs["authentication"] = auth

    # 3. Storage fit (capsule, tube, toploader, sleeve)
    if "storage_fit" not in specs:
        dia = float(specs["diameter_mm"]) if specs.get("diameter_mm") else None
        thick = float(specs["thickness_mm"]) if specs.get("thickness_mm") else None
        point_th = int(specs.get("point_thickness", 35)) if cat == "CARD" else None
        specs["storage_fit"] = recommend_storage_fit(
            item_type=cat,
            diameter_mm=dia,
            thickness_mm=thick,
            series=str(candidate.get("series") or ""),
            point_thickness=point_th,
            holder_type=str(candidate.get("holder_type") or hints.get("holder_type") or ""),
            holder_material=str(candidate.get("holder_material") or hints.get("holder_material") or ""),
            weight_value=candidate.get("weight_value"),
            weight_unit=str(candidate.get("weight_unit") or "OZ_T"),
            metal_type=str(candidate.get("metal_type") or ""),
            is_sealed_assay=bool(candidate.get("is_sealed_assay")),
        )

    # 4. Ancient coinage legend decoding
    if "ANCIENT" in upper or "ROMAN" in upper or "GREEK" in upper or (year_int and year_int < 500) or "BC" in upper:
        ancient = decode_ancient_legend(ocr_text)
        if ancient.get("matched_ruler") or ancient.get("abbreviations"):
            specs["ancient_legend"] = ancient

    # 5. Banknote fancy serial number analysis
    serial = str(hints.get("serial_number") or candidate.get("serial_number") or "").strip()
    if not serial and cat == "PAPER":
        sm = re.search(r"\b([A-L]\s*\d{8}\s*[A-Z*])(?:\b|\s|$)", upper)
        if sm:
            serial = sm.group(1).replace(" ", "")
    if serial:
        specs["serial_analysis"] = analyze_us_serial(serial)

    # 6. Trading card centering rubrics
    if cat == "CARD":
        specs["centering_rubrics"] = CARD_CENTERING_RUBRICS

    # 7. Deterministic spot checks from compiled corpus + variety diagnostics
    spot_checks = build_spot_checks(candidate, specs)
    specs["spot_checks"] = spot_checks
    candidate["spot_checks"] = spot_checks

    return specs


def _variety_candidates_for(num: Any, index_bundle: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Load VARIETY rows linked to a parent date/mint (or self when already a variety)."""
    candidates: list[dict[str, Any]] = []
    parent_key = num.ref_key
    extra = num.extra_specs or {}
    if num.item_kind == "VARIETY":
        candidates.append(
            {
                "ref_key": num.ref_key,
                "title": num.title,
                "catalog_numbers": num.catalog_numbers or {},
                "error_type": extra.get("error_type") or "",
                "diagnostics": extra.get("diagnostics") or [],
                "pmd_check": extra.get("pmd_check") or "",
                "key_tier": extra.get("key_tier") or "",
                "is_key_date": bool(num.is_key_date),
            }
        )
        parent_key = str(extra.get("parent_ref_key") or parent_key)

    if index_bundle is not None:
        related = list((index_bundle.get("varieties_by_parent") or {}).get(parent_key) or [])[:25]
        if not related and num.year_start is not None and num.year_end is not None and num.series:
            skey = (str(num.series).lower(), int(num.year_start), int(num.year_end))
            related = list((index_bundle.get("varieties_by_series_year") or {}).get(skey) or [])[:25]
        seen = {c.get("ref_key") for c in candidates}
        for vrec in related:
            if vrec.get("ref_key") not in seen:
                seen.add(vrec.get("ref_key"))
                candidates.append(vrec)
        return candidates

    try:
        from apps.catalog.models import StaticNumismaticSpec
    except Exception:
        return candidates

    qs = StaticNumismaticSpec.objects.filter(item_kind="VARIETY")
    related = list(qs.filter(extra_specs__parent_ref_key=parent_key)[:25])
    if not related and num.year_start and num.series:
        related = list(
            qs.filter(series__iexact=num.series, year_start=num.year_start, year_end=num.year_end)[:25]
        )
    for var in related:
        if any(c.get("ref_key") == var.ref_key for c in candidates):
            continue
        vextra = var.extra_specs or {}
        candidates.append(
            {
                "ref_key": var.ref_key,
                "title": var.title,
                "catalog_numbers": var.catalog_numbers or {},
                "error_type": vextra.get("error_type") or "",
                "diagnostics": vextra.get("diagnostics") or [],
                "pmd_check": vextra.get("pmd_check") or "",
                "key_tier": vextra.get("key_tier") or "",
                "is_key_date": bool(var.is_key_date),
            }
        )
    return candidates


_GENERIC_STANDALONE_KEYWORDS = frozenset(
    {
        "SILVER",
        "GOLD",
        "COPPER",
        "NICKEL",
        "PLATINUM",
        "PALLADIUM",
        "CLAD",
        "DOLLAR",
        "DOLLARS",
        "QUARTER",
        "QUARTER DOLLAR",
        "DIME",
        "HALF",
        "HALF DOLLAR",
        "CENT",
        "CENTS",
        "PENNY",
        "5 CENTS",
        "10 CENTS",
        "25 CENTS",
        "50 CENTS",
        "1 CENT",
        "1 OZ",
        "1/2 OZ",
        "1/4 OZ",
        "1/10 OZ",
        "FINE SILVER",
        "FINE GOLD",
        "1 OZ FINE SILVER",
        "1 OZ. FINE SILVER",
        "1 OZ FINE GOLD",
        "1 OZ. FINE GOLD",
        "999 FINE SILVER",
        "999+",
        "9999",
        "9999 GOLD",
        "1 OZ 9999 GOLD",
        "UNITED STATES",
        "UNITED STATES OF AMERICA",
        "USA",
        "CANADA",
        "MEXICO",
        "AUSTRALIA",
        "AUSTRIA",
        "SOUTH AFRICA",
        "GREAT BRITAIN",
        "UNITED KINGDOM",
        "LIBERTY",
        "E PLURIBUS UNUM",
        "IN GOD WE TRUST",
        "ONE DOLLAR",
        "FIVE CENTS",
        "ONE CENT",
        "ONE DIME",
        "PESO",
        "POUND",
        "ONE POUND",
        "TWO POUND",
        "SEATED",
        "WASHINGTON",
        "EAGLE",
        "PRESIDENTIAL",
        "PRIVATE",
        "STATE QUARTER",
        "1_10OZ",
        "1_4OZ",
        "1_2OZ",
        "1OZ",
        "AGE",
        "ATB",
        "POURED",
        "EXTRUDED",
        "PRESSED BAR",
        "P SERIES",
        "P PREFIX",
        "C SERIES",
        "C PREFIX",
        "P LOAF",
        "PROSPECTOR",
    }
)
_BARE_YEAR_OR_MINT_RE = re.compile(r"^(?:17|18|19|20)\d{2}(?:[- ]?[A-Z]{1,2})?$")


def _is_distinctive_keyword(kw: str) -> bool:
    s = str(kw or "").strip().upper()
    if len(s) < 4:
        return False
    if _BARE_YEAR_OR_MINT_RE.fullmatch(s):
        return False
    return s not in _GENERIC_STANDALONE_KEYWORDS


def _keyword_in_text(kw: str, upper: str) -> bool:
    s = str(kw or "").strip().upper()
    if not s:
        return False
    escaped = re.escape(s).replace(r"\-", r"[-\s]?").replace(r"\ ", r"\s+")
    return bool(re.search(rf"(?<![A-Z0-9]){escaped}(?![A-Z0-9])", upper))


def _extract_ocr_year_and_mint(upper: str, hints: dict[str, Any]) -> tuple[int | None, str | None, bool]:
    has_date_range_or_undated = bool(
        "UNDATED" in upper
        or re.search(r"(?<![0-9])(1[7-9]\d{2}|20[0-3]\d)\s*[~\-–—]\s*(1[7-9]\d{2}|20[0-3]\d)(?![0-9])", upper)
    )
    query_year: int | None = None
    if not has_date_range_or_undated:
        ym = re.search(r"(?<![0-9])((?:18|19|20)\d{2})(?![0-9])", upper)
        if ym:
            query_year = int(ym.group(1))
    query_mint: str | None = None
    mm = (
        re.search(r"(?<![0-9])(?:18|19|20)\d{2}\s*-\s*([PDSCOW])(?![A-Z0-9])", upper)
        or re.search(r"(?<![0-9])(?:18|19|20)\d{2}\s*([PDSCOW])(?=$|[^A-Z0-9]|S1\b|AUSTR)", upper)
        or re.search(
            r"\b([PDSCOW])\s+(?:MINT|MORGAN|PEACE|MERCURY|LINCOLN|BUFFALO|WALKING|WASHINGTON)\b",
            upper,
        )
    )
    if mm:
        query_mint = mm.group(1)
    elif hints.get("mint_mark"):
        hm = str(hints["mint_mark"]).strip().upper()
        if hm in {"P", "D", "S", "C", "O", "W", "CC"} and re.search(rf"(?<![A-Z0-9]){hm}(?![A-Z0-9])", upper):
            query_mint = hm
    return query_year, query_mint, has_date_range_or_undated


def _normalize_country_name(country: str) -> str:
    c = str(country or "").strip().upper()
    if c in {"US", "USA", "U.S.", "U.S.A.", "UNITED STATES", "UNITED STATES OF AMERICA"}:
        return "UNITED STATES"
    if c in {"UK", "GB", "GREAT BRITAIN", "UNITED KINGDOM"}:
        return "UNITED KINGDOM"
    return c


def _candidate_denom_family(denomination: str) -> str | None:
    d = str(denomination or "").strip().upper()
    if not d:
        return None
    if any(t in d for t in ("HALF DOLLAR", "50 CENTS", "50C")):
        return "HALF"
    if any(t in d for t in ("QUARTER", "25 CENTS", "25C")):
        return "QUARTER"
    if any(t in d for t in ("DIME", "10 CENTS", "10C")):
        return "DIME"
    if any(t in d for t in ("NICKEL", "5 CENTS", "5C")):
        return "NICKEL"
    if any(t in d for t in ("1 CENT", "ONE CENT", "PENNY", "1C")) or d == "CENT":
        return "CENT"
    if d in {"$1", "1 DOLLAR", "ONE DOLLAR"}:
        return "DOLLAR"
    if d in {"$2", "2 DOLLARS", "TWO DOLLARS"}:
        return "TWO_DOLLARS"
    if d in {"$5", "5 DOLLARS"}:
        return "FIVE_DOLLARS"
    if d in {"$10", "10 DOLLARS"}:
        return "TEN_DOLLARS"
    if d in {"$20", "20 DOLLARS"}:
        return "TWENTY_DOLLARS"
    if d in {"$25", "25 DOLLARS"}:
        return "TWENTYFIVE_DOLLARS"
    if d in {"$50", "50 DOLLARS"}:
        return "FIFTY_DOLLARS"
    if "PESO" in d:
        return "PESO"
    if d in {"£1", "1 POUND", "ONE POUND"}:
        return "ONE_POUND"
    if d in {"£2", "2 POUNDS", "TWO POUND"}:
        return "TWO_POUND"
    return None


def _ocr_denom_family(upper: str) -> str | None:
    if re.search(r"S\$2|SS2|(?<![A-Z0-9])\$2(?![0-9])|\bTWO\s+DOLLARS?\b", upper):
        return "TWO_DOLLARS"
    if re.search(r"\b(?:50\s*CENTS?|50C|HALF\s+DOLLAR)\b", upper):
        return "HALF"
    if re.search(r"\b(?:25\s*CENTS?|25C|QUARTER\s+DOLLAR)\b", upper):
        return "QUARTER"
    if re.search(r"\b(?:10\s*CENTS?|10C|ONE\s+DIME)\b", upper):
        return "DIME"
    if re.search(r"\b(?:5\s*CENTS?|5C|FIVE\s+CENTS?)\b", upper):
        return "NICKEL"
    if re.search(r"\b(?:1\s*CENT|1C|ONE\s+CENT|PENNY)\b", upper):
        return "CENT"
    if re.search(r"PESO", upper):
        return "PESO"
    if re.search(
        r"(?<![A-Z0-9])\$1(?![0-9])|\bONE\s+DOLLAR\b|(?:18|19|20)\d{2}[PDSCOW]?S1(?![A-Z0-9])|(?<![A-Z0-9])S1(?![A-Z0-9])",
        upper,
    ):
        return "DOLLAR"
    if re.search(r"(?<![A-Z0-9])\$5(?![0-9])|\b5\s+DOLLARS?\b|\bFIVE\s+DOLLARS?\b", upper):
        return "FIVE_DOLLARS"
    if re.search(r"(?<![A-Z0-9])\$10(?![0-9])|\b10\s+DOLLARS?\b|\bTEN\s+DOLLARS?\b", upper):
        return "TEN_DOLLARS"
    if re.search(r"(?<![A-Z0-9])\$25(?![0-9])|\b25\s+DOLLARS?\b", upper):
        return "TWENTYFIVE_DOLLARS"
    if re.search(r"(?<![A-Z0-9])\$50(?![0-9])|\b50\s+DOLLARS?\b|\bFIFTY\s+DOLLARS?\b", upper):
        return "FIFTY_DOLLARS"
    return None


def _candidate_contradicts_ocr(
    upper: str,
    hints: dict[str, Any],
    *,
    title: str,
    series: str,
    country: str,
    denomination: str,
    metal_type: str,
    year_start: int | None = None,
    year_end: int | None = None,
    valid_mint_marks: list[str] | None = None,
    weight_value: Any = None,
    weight_unit: str = "OZ_T",
    extra_specs: dict[str, Any] | None = None,
    allow_unspecified_metal: bool = False,
) -> bool:
    """Return True when OCR text clearly contradicts key factual attributes of a candidate."""
    cand_country = _normalize_country_name(country)
    # 1. Country contradiction
    country_cues = (
        ("AUSTRALIA", ("AUSTRALIA", "AUSTRALLA", "PERTH MINT")),
        ("MEXICO", ("MEXICO", "MEXICOPESO", "MEXICAN", "ESTADOS UNIDOS MEXICANOS")),
        ("CANADA", ("CANADA", "CANADIAN", "ROYAL CANADIAN MINT", "ARGENT PUR", "OR PUR")),
        ("UNITED KINGDOM", ("UNITED KINGDOM", "GREAT BRITAIN", "BRITANNIA", "THE ROYAL MINT", "PENCE")),
        ("SOUTH AFRICA", ("SOUTH AFRICA", "KRUGERRAND", "SUID-AFRIKA", "FYNGOUD")),
        ("AUSTRIA", ("AUSTRIA", "AUSTRIAN", "PHILHARMONIC", "WIENER")),
        ("CHINA", ("CHINESE PANDA", "PEOPLE'S REPUBLIC OF CHINA")),
        ("UNITED STATES", ("UNITED STATES", "E PLURIBUS UNUM", "IN GOD WE TRUST")),
    )
    for ocr_country, patterns in country_cues:
        if any(p in upper for p in patterns):
            if cand_country and cand_country != ocr_country:
                return True

    # 2. Metal contradiction
    cand_metal = str(metal_type or "NONE").upper()
    title_u_check = str(title or "").upper()
    metal_unspecified = allow_unspecified_metal and cand_metal in {"", "NONE"} and not any(
        tok in title_u_check for tok in ("GOLD", "SILVER", "PLATINUM", "PALLADIUM", "COPPER", "NICKEL", "CLAD")
    )
    has_silver_ocr = bool(
        re.search(r"(?:SILVER|SILVOR|PLATA|ARGENT)", upper) and "SILVER CERTIFICATE" not in upper
    )
    has_gold_ocr = bool(
        re.search(r"\bGOLD\b", upper)
        and not re.search(r"GOLD\s+CERTIFICATE|GOLD[-\s]?PLATED|GOLDBACK", upper)
    )
    has_plat_ocr = bool(re.search(r"\bPLATINUM\b", upper))
    has_pall_ocr = bool(re.search(r"\bPALLADIUM\b", upper))
    has_copper_ocr = bool(
        re.search(
            r"\b(?:FINE\s+COPPER|PURE\s+COPPER|\.9999?\s*(?:FINE\s+)?COPPER|999\s*(?:FINE\s+)?COPPER|"
            r"COPPER\s+(?:BAR|INGOT|ROUND|BULLION)|CU\s*\.?999|999\s*CU|FEINKUPFER|KUPFER)\b",
            upper,
        )
    )
    if not metal_unspecified:
        if has_silver_ocr and cand_metal != "SILVER":
            return True
        if has_gold_ocr and cand_metal != "GOLD":
            return True
        if has_plat_ocr and cand_metal != "PLATINUM":
            return True
        if has_pall_ocr and cand_metal != "PALLADIUM":
            return True
        if has_copper_ocr and cand_metal != "COPPER":
            return True

    # 3. Denomination family contradiction
    ocr_denom = _ocr_denom_family(upper)
    cand_denom = _candidate_denom_family(denomination)
    if ocr_denom and cand_denom and ocr_denom != cand_denom:
        return True

    # 4. Year / Undated / Date-range contradiction
    query_year, query_mint, has_date_range_or_undated = _extract_ocr_year_and_mint(upper, hints)
    if has_date_range_or_undated and year_start is not None and year_end is not None and year_start == year_end:
        return True
    if query_year is not None and year_start is not None and year_end is not None:
        if not (year_start <= query_year <= year_end):
            return True

    # 5. Mint-mark contradiction
    if query_mint and valid_mint_marks:
        marks = [str(m or "").upper() for m in valid_mint_marks]
        if query_mint not in marks and not (query_mint == "P" and "" in marks):
            return True

    # 6. Fractional / bullion weight contradiction
    from apps.catalog.weight_and_metal import parse_stamped_weight, weight_to_grams, weights_contradict

    title_u = str(title or "").upper()
    series_u = str(series or "").upper()
    extra_u = json.dumps(extra_specs or {}, default=str).upper()
    cand_blob = f"{title_u} {series_u} {extra_u}"
    ocr_pw = parse_stamped_weight(upper, metal_hint=cand_metal if cand_metal != "NONE" else "")
    cand_grams = weight_to_grams(weight_value, weight_unit)
    if ocr_pw is not None and cand_grams is not None:
        # Allow circulating 90%/alloy coin mismatch only if non-bullion coin context
        if weights_contradict(ocr_pw.grams, cand_grams, tolerance=Decimal("0.12")):
            return True

    frac_map = {
        "1/10": ("1/10", "0.10", "1_10", "$5", "5 DOLLARS"),
        "1/4": ("1/4", "0.25", "1_4", "$10", "10 DOLLARS"),
        "1/2": ("1/2", "0.50", "1_2", "$25", "25 DOLLARS"),
        "1/20": ("1/20", "0.05", "1_20"),
        "1/200": ("1/200", "0.005", "1_200"),
        "1/250": ("1/250", "0.004", "1_250"),
        "1/500": ("1/500", "0.002", "1_500"),
        "1/1000": ("1/1000", "0.001", "1_1000"),
        "1/2000": ("1/2000", "0.0005", "1_2000"),
    }
    for frac_tok, acceptable in frac_map.items():
        if frac_tok in title_u or f'"{frac_tok.replace("/", "_")}' in extra_u:
            if not any(tok in upper for tok in acceptable):
                return True
            break
    else:
        try:
            wt = float(weight_value or 0)
        except (TypeError, ValueError):
            wt = 0.0
        if ("1 OZ" in title_u or (abs(wt - 1.0) < 1e-4 and str(weight_unit or "").upper() in {"OZ_T", "OZT"})) and re.search(
            r"\b(?:1/10|1/4|1/2|1/8|1/5|1/20|1/25|1/50|1/100|1/200|1/250|1/400|1/500|1/1000|1/2000|"
            r"2\s*OZ|5\s*OZ|10\s*OZ|100\s*OZ|\d+\s*KG|\d+\s*KILO(?:GRAM)?|1000\s*G|500\s*G|250\s*G|100\s*G|1\s*LB)\b",
            upper,
        ):
            return True

    # 7. Distinguishing design/issue qualifier veto
    qualifier_vetoes = (
        ("PRIVATE ISSUE", ("PRIVATE ISSUE", "PRIVATELSSU", "PRIVATE LSSU")),
        ("WEDGE-TAILED", ("WEDGE-TAILED", "WEDGE-TALLED", "WEDGETAILED")),
        ("KOOKABURRA", ("KOOKABURRA",)),
        ("KOALA", ("KOALA",)),
        ("PANDA", ("PANDA",)),
        ("NATIVE AMERICAN", ("NATIVE AMERICAN",)),
        ("ONEIDA", ("ONEIDA", "GNEIDA")),
        ("VALLEY FORGE", ("VALLEY FORGE", "VALLEYFORGE")),
        ("BALD EAGLE", ("BALD EAGLE", "BALDEAGLE")),
        ("FIRST PRESIDENT", ("FIRST PRESIDENT", "FIRSTPRESIDENT")),
        ("PRESIDENTIAL", ("PRESIDENTIAL",)),
        ("REPLICA", ("REPLICA", "COPY", "NOVELTY")),
    )
    for canon, aliases in qualifier_vetoes:
        if any(a in upper for a in aliases):
            if canon not in cand_blob and not any(a in cand_blob for a in aliases):
                return True

    if ("50 STATE QUARTERS" in series_u or "WASHINGTON QUARTER" in series_u) and any(
        tok in upper for tok in ("GEORGE WASHINGTON", "FIRST PRESIDENT", "FIRSTPRESIDENT", "PRESIDENTIAL", "S1", "$1", "DOLLAR")
    ):
        return True

    return False


_SNAPSHOT_CACHE: dict[str, Any] = {
    "version": None,
    "numismatics": None,
    "banknotes_by_cat": None,
    "cards_by_set_num": None,
    "cards_by_set_index": None,
    "cards_all": None,
}


def clear_static_reference_snapshot_cache() -> None:
    """Clear in-memory DB reference snapshots (used by tests and after reseeding)."""
    _SNAPSHOT_CACHE["version"] = None
    _SNAPSHOT_CACHE["numismatics"] = None
    _SNAPSHOT_CACHE["banknotes_by_cat"] = None
    _SNAPSHOT_CACHE["cards_by_set_num"] = None
    _SNAPSHOT_CACHE["cards_by_set_index"] = None
    _SNAPSHOT_CACHE["cards_all"] = None


def _current_ref_version() -> int:
    try:
        return int(cache.get("ref:match:version") or 1)
    except Exception:
        return 1


def _ensure_snapshot_version() -> int:
    ver = _current_ref_version()
    if _SNAPSHOT_CACHE["version"] != ver:
        clear_static_reference_snapshot_cache()
        _SNAPSHOT_CACHE["version"] = ver
    return ver


_SERIES_ANCHORS: tuple[str, ...] = (
    "MORGAN",
    "PEACE DOLLAR",
    "MERCURY",
    "LINCOLN",
    "BUFFALO",
    "WALKING LIBERTY",
    "FRANKLIN",
    "KENNEDY",
    "STANDING LIBERTY",
    "BARBER",
    "JEFFERSON",
    "INDIAN HEAD",
    "EISENHOWER",
    "SACAGAWEA",
    "MAPLE LEAF",
    "LIBERTAD",
    "KRUGERRAND",
    "BRITANNIA",
    "PHILHARMONIC",
    "GOLDBACK",
    "DOUBLE DIE",
    "DOUBLED DIE",
    "VDB",
    "THREE-LEGGED",
    "THREE LEGGED",
)

_INDEX_TOK_RE = re.compile(r"[A-Z]{2,}|[0-9]{2,}")
_HYPHEN_ALPHA_RE = re.compile(r"([A-Z]+)-([A-Z]+)")


def _compile_kw_regex(kw: str) -> re.Pattern[str]:
    s = str(kw or "").strip().upper()
    escaped = re.escape(s).replace(r"\-", r"[-\s]?").replace(r"\ ", r"\s+")
    return re.compile(rf"(?<![A-Z0-9]){escaped}(?![A-Z0-9])")


def _extract_index_tokens(text_upper: str) -> set[str]:
    toks = set(_INDEX_TOK_RE.findall(text_upper))
    for a, b in _HYPHEN_ALPHA_RE.findall(text_upper):
        toks.add(a + b)
    return toks


def _get_numismatic_snapshot() -> dict[str, Any]:
    _ensure_snapshot_version()
    if _SNAPSHOT_CACHE["numismatics"] is not None:
        return _SNAPSHOT_CACHE["numismatics"]
    from apps.catalog.reference_models import StaticNumismaticSpec

    snap: list[dict[str, Any]] = []
    postings: dict[str, list[int]] = {}
    anchor_postings: dict[str, list[int]] = {a: [] for a in _SERIES_ANCHORS}
    always_check: list[int] = []
    varieties_by_parent: dict[str, list[dict[str, Any]]] = {}
    varieties_by_series_year: dict[tuple[str, int, int], list[dict[str, Any]]] = {}

    for row in StaticNumismaticSpec.objects.values(
        "ref_key",
        "item_kind",
        "title",
        "country",
        "series",
        "denomination",
        "year_start",
        "year_end",
        "mint_or_refiner",
        "valid_mint_marks",
        "metal_type",
        "purity",
        "weight_value",
        "weight_unit",
        "gross_weight_grams",
        "diameter_mm",
        "thickness_mm",
        "edge_type",
        "composition",
        "mintage",
        "is_key_date",
        "key_date_tier",
        "survival_estimate_total",
        "survival_estimate_ms65",
        "is_high_counterfeit_risk",
        "catalog_numbers",
        "keywords",
        "secondary_keywords",
        "extra_specs",
    ):
        idx = len(snap)
        usable_kw = tuple(str(kw) for kw in (row.get("keywords") or []) if _is_distinctive_keyword(str(kw)))
        sec_kw = tuple(str(kw) for kw in (row.get("secondary_keywords") or []) if _is_distinctive_keyword(str(kw)))
        usable_compiled = tuple((kw, _compile_kw_regex(kw)) for kw in usable_kw)
        sec_compiled = tuple((kw, _compile_kw_regex(kw)) for kw in sec_kw)
        series_u = (row.get("series") or "").upper()
        title_u = (row.get("title") or "").upper()
        marks = tuple(str(m or "").upper() for m in (row.get("valid_mint_marks") or []))
        snap.append(
            {
                **row,
                "_usable_kw": usable_kw,
                "_usable_compiled": usable_compiled,
                "_sec_kw": sec_kw,
                "_sec_compiled": sec_compiled,
                "_series_u": series_u,
                "_title_u": title_u,
                "_marks_u": marks,
                "_rk_u": (row.get("ref_key") or "").upper().replace("_", "-"),
            }
        )
        indexed_any = False
        for kw in usable_kw:
            kw_u = kw.upper()
            toks = _INDEX_TOK_RE.findall(kw_u)
            if toks:
                alpha_toks = [t for t in toks if t.isalpha()]
                sel_tok = max(alpha_toks, key=len) if alpha_toks else max(toks, key=len)
                postings.setdefault(sel_tok, []).append(idx)
                indexed_any = True
                for a, b in _HYPHEN_ALPHA_RE.findall(kw_u):
                    postings.setdefault(a + b, []).append(idx)
        for anchor in _SERIES_ANCHORS:
            if anchor in series_u or anchor in title_u:
                anchor_postings[anchor].append(idx)
                indexed_any = True
        if not indexed_any and usable_kw:
            always_check.append(idx)
        if row.get("item_kind") == "VARIETY":
            vextra = row.get("extra_specs") or {}
            vrec = {
                "ref_key": row["ref_key"],
                "title": row["title"],
                "catalog_numbers": row.get("catalog_numbers") or {},
                "error_type": vextra.get("error_type") or "",
                "diagnostics": vextra.get("diagnostics") or [],
                "pmd_check": vextra.get("pmd_check") or "",
                "key_tier": vextra.get("key_tier") or "",
                "is_key_date": bool(row.get("is_key_date")),
            }
            prk = str(vextra.get("parent_ref_key") or "")
            if prk:
                varieties_by_parent.setdefault(prk, []).append(vrec)
            if row.get("series") and row.get("year_start") is not None and row.get("year_end") is not None:
                skey = (str(row["series"]).lower(), int(row["year_start"]), int(row["year_end"]))
                varieties_by_series_year.setdefault(skey, []).append(vrec)

    index_bundle = {
        "rows": snap,
        "postings": postings,
        "anchor_postings": anchor_postings,
        "always_check": always_check,
        "varieties_by_parent": varieties_by_parent,
        "varieties_by_series_year": varieties_by_series_year,
    }
    _SNAPSHOT_CACHE["numismatics"] = index_bundle
    return index_bundle


def _get_card_snapshot() -> tuple[
    dict[tuple[str, str], list[dict[str, Any]]],
    dict[str, list[dict[str, Any]]],
    list[dict[str, Any]],
]:
    _ensure_snapshot_version()
    if _SNAPSHOT_CACHE["cards_by_set_num"] is not None:
        return (
            _SNAPSHOT_CACHE["cards_by_set_num"],
            _SNAPSHOT_CACHE["cards_by_set_index"],
            _SNAPSHOT_CACHE["cards_all"],
        )
    from apps.catalog.reference_models import StaticCardSpec

    by_sn: dict[tuple[str, str], list[dict[str, Any]]] = {}
    by_set_index: dict[str, list[dict[str, Any]]] = {}
    all_cards: list[dict[str, Any]] = []
    for row in StaticCardSpec.objects.values(
        "ref_key",
        "card_game",
        "set_name",
        "set_code",
        "card_number",
        "card_name",
        "release_year",
        "rarity",
        "card_finish",
        "thickness_pt",
        "external_ids",
    ):
        sc = (row.get("set_code") or "").strip().lower()
        cn = (row.get("card_number") or "").strip().lower()
        if cn == "set_index":
            if sc:
                by_set_index.setdefault(sc, []).append(row)
        else:
            all_cards.append(row)
            if sc and cn:
                by_sn.setdefault((sc, cn), []).append(row)
    _SNAPSHOT_CACHE["cards_by_set_num"] = by_sn
    _SNAPSHOT_CACHE["cards_by_set_index"] = by_set_index
    _SNAPSHOT_CACHE["cards_all"] = all_cards
    return by_sn, by_set_index, all_cards


def _get_banknote_snapshot() -> dict[str, dict[str, dict[str, Any]]]:
    _ensure_snapshot_version()
    if _SNAPSHOT_CACHE["banknotes_by_cat"] is not None:
        return _SNAPSHOT_CACHE["banknotes_by_cat"]
    from apps.catalog.reference_models import StaticBanknoteSpec

    by_friedberg: dict[str, dict[str, Any]] = {}
    by_pick: dict[str, dict[str, Any]] = {}
    for row in StaticBanknoteSpec.objects.values(
        "ref_key",
        "record_kind",
        "country",
        "title",
        "series",
        "denomination",
        "friedberg_number",
        "pick_number",
        "seal_color",
        "size_class",
        "signatures",
        "print_run_size",
        "is_scarce_run",
        "extra_specs",
    ):
        fr_val = (row.get("friedberg_number") or "").strip()
        if fr_val:
            compact = "".join(ch for ch in fr_val.upper() if ch.isalnum())
            if compact:
                by_friedberg.setdefault(compact, row)
            by_friedberg.setdefault(fr_val.lower(), row)
        pk_val = (row.get("pick_number") or "").strip()
        if pk_val:
            compact = "".join(ch for ch in pk_val.upper() if ch.isalnum())
            if compact:
                by_pick.setdefault(compact, row)
            by_pick.setdefault(pk_val.lower(), row)
    by_cat = {"friedberg": by_friedberg, "pick": by_pick}
    _SNAPSHOT_CACHE["banknotes_by_cat"] = by_cat
    return by_cat


def _match_from_database(
    upper: str,
    hints: dict[str, Any],
) -> dict[str, Any] | None:
    """Attempt match against StaticCardSpec, StaticBanknoteSpec, and StaticNumismaticSpec DB models."""
    try:
        from apps.catalog.models import StaticNumismaticSpec
        from apps.catalog.reference_matching import (
            detect_banknote_catalog_query,
            match_card_candidates,
        )

        # A. Trading cards: strict matching within one franchise; set-only returns SET_INDEX only.
        set_code = str(hints.get("set_code") or "").strip()
        card_num = str(hints.get("card_number") or "").strip()
        card_game_hint = str(hints.get("card_game") or "").strip()
        card = None
        by_sn, by_set_index, all_cards = _get_card_snapshot()
        from apps.catalog.pokemon_crosswalk import equivalent_pokemon_set_codes

        if set_code and card_num:
            lookup_codes = (
                equivalent_pokemon_set_codes(set_code)
                if (not card_game_hint or "pok" in card_game_hint.lower())
                else [set_code.lower()]
            )
            pool_rows: list[dict[str, Any]] = []
            seen_refs: set[str] = set()
            for lc in lookup_codes:
                for row in by_sn.get((lc, card_num.lower()), []):
                    rk = str(row.get("ref_key") or "")
                    if rk not in seen_refs:
                        seen_refs.add(rk)
                        pool_rows.append(row)
            card = match_card_candidates(
                pool_rows,
                card_game=card_game_hint,
                set_code=set_code,
                set_name=str(hints.get("set_name") or ""),
                card_number=card_num,
                year=hints.get("year") or "",
                brand=str(hints.get("brand") or ""),
                query_text=upper,
            )
        elif set_code and not card_num:
            lookup_codes = (
                equivalent_pokemon_set_codes(set_code)
                if (not card_game_hint or "pok" in card_game_hint.lower())
                else [set_code.lower()]
            )
            idx_rows: list[dict[str, Any]] = []
            seen_refs = set()
            for lc in lookup_codes:
                for r in by_set_index.get(lc) or []:
                    rk = str(r.get("ref_key") or "")
                    if rk not in seen_refs:
                        seen_refs.add(rk)
                        idx_rows.append(r)
            if card_game_hint:
                idx_rows = [
                    r for r in idx_rows if (r.get("card_game") or "").upper() == card_game_hint.upper()
                ]
            if len(idx_rows) == 1:
                card = idx_rows[0]
        elif all_cards:
            card = match_card_candidates(
                all_cards,
                card_game=card_game_hint,
                set_code=set_code,
                set_name=str(hints.get("set_name") or ""),
                card_number=card_num,
                year=hints.get("year") or "",
                brand=str(hints.get("brand") or ""),
                query_text=upper,
            )
        if card is not None:
            cand_title = f"{card.get('release_year') or ''} {card['card_game']} {card['set_name']} #{card['card_number']} {card['card_name']}".strip()
            return {
                "matched": True,
                "key": card["ref_key"],
                "confidence": 0.95,
                "source": "STATIC_CATALOG",
                "candidate": {
                    "category": "SLAB" if str(hints.get("grading_service") or "NONE").upper() != "NONE" else "CARD",
                    "title": cand_title,
                    "country": "",
                    "year": str(card.get("release_year") or ""),
                    "mint_or_refiner": "",
                    "denomination": "",
                    "series": f"{card['card_game']} {card['set_name']}".strip(),
                    "metal_type": "NONE",
                    "weight_value": "0.0000",
                    "weight_unit": "OZ_T",
                    "purity": "0.000000",
                    "grading_service": str(hints.get("grading_service") or "NONE"),
                    "cert_number": str(hints.get("cert_number") or ""),
                    "grade": str(hints.get("grade") or ""),
                    "serial_number": str(hints.get("serial_number") or ""),
                    "ai_confidence": 0.95,
                    "notes": "Matched from static trading card catalog.",
                    "catalog_matcher_version": CATALOG_MATCHER_VERSION,
                    "card_game": card["card_game"],
                    "set_name": card["set_name"],
                    "set_code": card["set_code"],
                    "card_number": card["card_number"],
                    "rarity": card["rarity"],
                },
                "specs": {
                    "point_thickness": card["thickness_pt"],
                    "rarity": card["rarity"],
                    "finish": card["card_finish"],
                    "external_ids": card.get("external_ids") or {},
                    "is_set_index": card["card_number"] == "SET_INDEX",
                },
            }
        # B. Banknotes: strictly separate Pick and Friedberg lookup (no cross-system fallback)
        cat_system, cat_key = detect_banknote_catalog_query(
            str(hints.get("catalog_number") or ""),
            upper,
            pick_number=str(hints.get("pick_number") or ""),
            friedberg_number=str(hints.get("friedberg_number") or ""),
        )
        if cat_system and cat_key:
            by_cat = _get_banknote_snapshot()
            system_map = by_cat.get(cat_system) or {}
            raw_hint = str(
                hints.get("pick_number")
                if cat_system == "pick"
                else hints.get("friedberg_number")
                if cat_system == "friedberg"
                else hints.get("catalog_number") or ""
            ).strip()
            bn = system_map.get(cat_key) or (system_map.get(raw_hint.lower()) if raw_hint else None)
            if bn:
                cand_title = f"{bn['series']} {bn['title']} {bn['denomination']}".strip()
                return {
                    "matched": True,
                    "key": bn["ref_key"],
                    "confidence": 0.93,
                    "source": "STATIC_CATALOG",
                    "candidate": {
                        "category": "SLAB" if str(hints.get("grading_service") or "NONE").upper() != "NONE" else "PAPER",
                        "title": cand_title,
                        "country": bn["country"],
                        "year": bn["series"],
                        "mint_or_refiner": "Bureau of Engraving and Printing",
                        "denomination": bn["denomination"],
                        "series": bn["title"],
                        "metal_type": "NONE",
                        "weight_value": "0.0000",
                        "weight_unit": "OZ_T",
                        "purity": "0.000000",
                        "grading_service": str(hints.get("grading_service") or "NONE"),
                        "cert_number": str(hints.get("cert_number") or ""),
                        "grade": str(hints.get("grade") or ""),
                        "serial_number": str(hints.get("serial_number") or ""),
                        "ai_confidence": 0.93,
                        "notes": "Matched from static banknote reference database.",
                        "catalog_matcher_version": CATALOG_MATCHER_VERSION,
                    },
                    "specs": {
                        "catalog_number": bn["friedberg_number"] or bn["pick_number"],
                        "friedberg_number": bn["friedberg_number"],
                        "pick_number": bn["pick_number"],
                        "seal_color": bn["seal_color"],
                        "size_class": bn["size_class"],
                        "signatures": bn["signatures"],
                        "is_star_note_run": bn["is_scarce_run"],
                        "star_note_run_size": bn["print_run_size"],
                        "print_run_size": bn["print_run_size"],
                        "is_scarce_run": bn["is_scarce_run"],
                    },
                }

        # C. Numismatics: inverted token/anchor index + precompiled regexes + O(1) year pre-filter
        best_num: dict[str, Any] | None = None
        best_score = 0

        query_year, query_mint, _ = _extract_ocr_year_and_mint(upper, hints)
        query_anchors = [a for a in _SERIES_ANCHORS if a in upper]
        upper_dashed = upper.replace(" ", "-")

        index_bundle = _get_numismatic_snapshot()
        snap_rows = index_bundle["rows"]
        postings = index_bundle["postings"]
        anchor_postings = index_bundle["anchor_postings"]
        cand_idxs: set[int] = set(index_bundle["always_check"])
        for tok in _extract_index_tokens(upper):
            hits = postings.get(tok)
            if hits:
                cand_idxs.update(hits)
        for anchor in query_anchors:
            hits = anchor_postings.get(anchor)
            if hits:
                cand_idxs.update(hits)

        for idx in sorted(cand_idxs):
            num = snap_rows[idx]
            ys = num["year_start"]
            ye = num["year_end"]
            if query_year is not None and ys is not None and ye is not None and not (ys <= query_year <= ye):
                continue
            usable_compiled = num["_usable_compiled"]
            matched_usable = [kw for kw, pat in usable_compiled if pat.search(upper) is not None]
            p_hits = len(matched_usable)
            s_hits = sum(1 for _kw, pat in num["_sec_compiled"] if pat.search(upper) is not None)
            series_u = num["_series_u"]
            title_u = num["_title_u"]
            anchor_hits = 0
            for anchor in query_anchors:
                if anchor in series_u or anchor in title_u:
                    anchor_hits += 1
            if anchor_hits > 0:
                p_hits += anchor_hits * 2
                s_hits += anchor_hits * 2
            if p_hits > 0:
                if _candidate_contradicts_ocr(
                    upper,
                    hints,
                    title=num["title"] or "",
                    series=num["series"] or "",
                    country=num["country"] or "",
                    denomination=num["denomination"] or "",
                    metal_type=num["metal_type"] or "NONE",
                    year_start=ys,
                    year_end=ye,
                    valid_mint_marks=list(num["valid_mint_marks"] or []),
                    weight_value=num["weight_value"],
                    weight_unit=num["weight_unit"] or "OZ_T",
                    extra_specs=num["extra_specs"] or {},
                ):
                    continue
                sc = p_hits * 3 + s_hits
                if query_year and ys == query_year:
                    sc += 5
                marks = num["_marks_u"]
                if query_mint:
                    if query_mint in marks or (query_mint == "P" and marks == ("",)):
                        sc += 8
                    elif marks and query_mint not in marks and marks != ("",):
                        sc -= 6
                elif marks and any(m and f"-{m}" in upper for m in marks):
                    sc += 4
                for kw in matched_usable:
                    sc += min(len(kw) // 8, 6)
                if num["_rk_u"] and num["_rk_u"] in upper_dashed:
                    sc += 3
                for anchor in query_anchors:
                    if anchor not in series_u and anchor not in title_u:
                        if num["item_kind"] == "VARIETY" and anchor in ("DOUBLE DIE", "DOUBLED DIE", "VDB"):
                            continue
                        sc -= 12
                if num["item_kind"] == "VARIETY" and any(
                    t in upper for t in ("DOUBLED DIE", "DOUBLE DIE", "VARIETY", "ERROR", "VAM", "THREE-LEGGED")
                ):
                    sc += 15
                if sc >= 3 and sc > best_score:
                    best_score = sc
                    best_num = num

        if best_num:
            yr = str(hints.get("year") or "")
            if not yr and best_num["year_start"]:
                yr = str(best_num["year_start"])
            t = best_num["title"] or (
                f"{yr} {best_num['series']} {best_num['denomination']}".strip()
                if yr
                else f"{best_num['series']} {best_num['denomination']}".strip()
            )
            grading_service_val = str(hints.get("grading_service") or "NONE").upper()
            if grading_service_val != "NONE":
                cat = "SLAB"
            elif best_num["item_kind"] == StaticNumismaticSpec.ItemKind.VINTAGE_BAR:
                cat = "BAR"
            elif best_num["item_kind"] in ("COIN", "BAR", "ROUND"):
                cat = best_num["item_kind"]
            elif best_num["item_kind"] == StaticNumismaticSpec.ItemKind.VARIETY:
                cat = "COIN"
            else:
                cat = "COIN"

            from types import SimpleNamespace

            best_obj = SimpleNamespace(**best_num)
            variety_candidates = _variety_candidates_for(best_obj, index_bundle=index_bundle)
            extra = best_num.get("extra_specs") or {}
            inline_varieties = extra.get("varieties") or []
            if inline_varieties and not variety_candidates:
                variety_candidates = inline_varieties

            mint_mark = ""
            if best_num["valid_mint_marks"]:
                marks_list = [m for m in best_num["valid_mint_marks"] if m is not None]
                if len(marks_list) == 1:
                    mint_mark = str(marks_list[0] or "")

            return {
                "matched": True,
                "key": best_num["ref_key"],
                "confidence": 0.90,
                "source": "STATIC_CATALOG",
                "candidate": {
                    "category": cat,
                    "title": t,
                    "country": best_num["country"],
                    "year": yr,
                    "mint_or_refiner": best_num["mint_or_refiner"],
                    "denomination": best_num["denomination"],
                    "series": best_num["series"],
                    "metal_type": best_num["metal_type"],
                    "weight_value": str(best_num["weight_value"]) if best_num["weight_value"] is not None else None,
                    "weight_unit": best_num["weight_unit"],
                    "purity": str(best_num["purity"]) if best_num["purity"] is not None else None,
                    "grading_service": grading_service_val,
                    "cert_number": str(hints.get("cert_number") or ""),
                    "grade": str(hints.get("grade") or ""),
                    "serial_number": str(hints.get("serial_number") or ""),
                    "ai_confidence": 0.90,
                    "notes": "Matched from static numismatic reference database.",
                    "catalog_matcher_version": CATALOG_MATCHER_VERSION,
                    "mintage": best_num["mintage"],
                    "mint_mark": mint_mark,
                    "composition": best_num["composition"],
                    "diameter_mm": str(best_num["diameter_mm"]) if best_num["diameter_mm"] else None,
                    "is_key_date": best_num["is_key_date"],
                    "key_date_tier": best_num.get("key_date_tier") or ("KEY" if best_num["is_key_date"] else "COMMON"),
                    "survival_estimate_total": best_num.get("survival_estimate_total"),
                    "survival_estimate_ms65": best_num.get("survival_estimate_ms65"),
                    "variety_candidates": variety_candidates,
                },
                "specs": {
                    "diameter_mm": str(best_num["diameter_mm"]) if best_num["diameter_mm"] else None,
                    "thickness_mm": str(best_num["thickness_mm"]) if best_num["thickness_mm"] else None,
                    "gross_weight_grams": str(best_num["gross_weight_grams"]) if best_num["gross_weight_grams"] else None,
                    "composition": best_num["composition"],
                    "edge_type": best_num["edge_type"],
                    "mintage": best_num["mintage"],
                    "mint_mark": mint_mark,
                    "is_key_date": best_num["is_key_date"],
                    "key_date_tier": best_num.get("key_date_tier") or ("KEY" if best_num["is_key_date"] else "COMMON"),
                    "survival_estimate_total": best_num.get("survival_estimate_total"),
                    "survival_estimate_ms65": best_num.get("survival_estimate_ms65"),
                    "bar_dimensions_mm": extra.get("dimensions_mm") or "",
                    "refiner_id": extra.get("refiner_id") or "",
                    "is_high_counterfeit_risk": best_num["is_high_counterfeit_risk"],
                    "catalog_numbers": best_num["catalog_numbers"] or {},
                    "varieties": variety_candidates,
                    "variety_candidates": variety_candidates,
                },
            }
    except Exception as exc:
        from django.db import OperationalError, ProgrammingError

        if not isinstance(exc, (OperationalError, ProgrammingError, RuntimeError)):
            raise
        logger.debug("Database reference match skipped or failed: %s", exc)

    return None


def resolve_canonical_issue(ref_or_id: str) -> dict[str, Any] | None:
    """Resolve a canonical issue/type ID or legacy ref_key alias with provenance and estimates."""
    key = (ref_or_id or "").strip()
    if not key:
        return None
    from apps.catalog.reference_models import (
        CorpusAlias,
        CorpusEstimate,
        CorpusFieldSource,
        CorpusIssue,
        CorpusType,
    )

    canonical_id = key
    alias_used: str | None = None
    if not key.startswith(("isu_", "typ_")):
        alias = CorpusAlias.objects.filter(alias_key=key).first()
        if alias is None:
            return None
        canonical_id = alias.canonical_id
        alias_used = alias.alias_key

    issue = (
        CorpusIssue.objects.select_related("corpus_type", "spec", "issuer", "mint", "source")
        .filter(issue_id=canonical_id)
        .first()
    )
    if issue is not None:
        overrides = {
            fs.field_name: {
                "source_id": fs.source_id,
                "publisher": fs.source.publisher,
                "title": fs.source.title,
                "locator": fs.citation_locator,
                "license": fs.source.license,
                "review_status": fs.review_status,
                "reviewer": fs.reviewer,
                "review_date": fs.review_date.isoformat() if fs.review_date else None,
            }
            for fs in CorpusFieldSource.objects.select_related("source").filter(record_id=issue.issue_id)
        }
        estimates = [
            {
                "estimate_id": est.estimate_id,
                "estimate_kind": est.estimate_kind,
                "value": est.value,
                "is_estimate": True,
                "estimator": est.estimator,
                "estimate_date": est.estimate_date.isoformat() if est.estimate_date else None,
                "basis": est.basis,
                "source_id": est.source_id,
                "source_publisher": est.source.publisher,
                "license": est.source.license,
            }
            for est in CorpusEstimate.objects.select_related("source").filter(issue=issue)
        ]
        spec = issue.spec
        return {
            "entity_kind": "ISSUE",
            "canonical_issue_id": issue.issue_id,
            "canonical_type_id": issue.corpus_type_id,
            "alias_used": alias_used,
            "asset_class": issue.asset_class,
            "title": issue.title,
            "issuer": issue.issuer.name,
            "mint": issue.mint.name if issue.mint else None,
            "year": issue.year,
            "year_start": issue.year_start,
            "year_end": issue.year_end,
            "inscribed_date": issue.inscribed_date or None,
            "strike_period": issue.strike_period or None,
            "is_bce": issue.is_bce,
            "is_undated": issue.is_undated,
            "mint_mark": issue.mint_mark or None,
            "design": issue.design or None,
            "finish": issue.finish or None,
            "variant_key": issue.variant_key or None,
            "language": issue.language or None,
            "denomination": issue.denomination or None,
            "mintage": issue.mintage,
            "is_aggregate": issue.is_aggregate,
            "catalog_numbers": issue.catalog_numbers or {},
            "spec": (
                {
                    "spec_id": spec.spec_id,
                    "metal_type": spec.metal_type or None,
                    "fineness": str(spec.fineness) if spec.fineness is not None else None,
                    "composition": spec.composition or None,
                    "weight_g": str(spec.weight_g) if spec.weight_g is not None else None,
                    "weight_tolerance_g": str(spec.weight_tolerance_g) if spec.weight_tolerance_g is not None else None,
                    "diameter_mm": str(spec.diameter_mm) if spec.diameter_mm is not None else None,
                    "thickness_mm": str(spec.thickness_mm) if spec.thickness_mm is not None else None,
                    "edge_type": spec.edge_type or None,
                    "size_class": spec.size_class or None,
                }
                if spec is not None
                else None
            ),
            "estimates": estimates,
            "provenance": {
                "source_id": issue.source_id,
                "publisher": issue.source.publisher,
                "title": issue.source.title,
                "locator": issue.citation_locator,
                "license": issue.source.license,
                "review_status": issue.review_status,
                "reviewer": issue.reviewer,
                "review_date": issue.review_date.isoformat() if issue.review_date else None,
                "field_overrides": overrides,
            },
        }

    ctype = (
        CorpusType.objects.select_related("issuer", "source")
        .filter(type_id=canonical_id)
        .first()
    )
    if ctype is not None:
        return {
            "entity_kind": "TYPE",
            "canonical_issue_id": "",
            "canonical_type_id": ctype.type_id,
            "alias_used": alias_used,
            "asset_class": ctype.asset_class,
            "name": ctype.name,
            "issuer": ctype.issuer.name,
            "denomination": ctype.denomination or None,
            "year_start": ctype.year_start,
            "year_end": ctype.year_end,
            "era": ctype.era or None,
            "is_aggregate": ctype.is_aggregate,
            "estimates": [],
            "provenance": {
                "source_id": ctype.source_id,
                "publisher": ctype.source.publisher,
                "title": ctype.source.title,
                "locator": ctype.citation_locator,
                "license": ctype.source.license,
                "review_status": ctype.review_status,
                "reviewer": ctype.reviewer,
                "review_date": ctype.review_date.isoformat() if ctype.review_date else None,
                "field_overrides": {},
            },
        }
    return None


def load_cards_ocr_rules() -> list[dict[str, Any]]:
    """Load card OCR pattern rules from the compiled cards_ocr corpus chunk."""
    from apps.catalog.corpus_runtime import load_compiled_chunk

    return load_compiled_chunk("cards_ocr")


def match_static_reference(
    ocr_text: str,
    hints: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """
    Match OCR text and parsed numismatic hints against the server-hosted static
    reference catalog. Returns a structured match dict with candidate + specs,
    or None when no confident match exists.
    """
    text = (ocr_text or "").strip()
    if not text:
        return None
    upper = text.upper()
    hints = hints or {}

    # Check versioned hot Redis / Django cache (includes corpus bundle version)
    from apps.catalog.corpus_views import get_current_corpus_bundle_version

    bundle_ver = get_current_corpus_bundle_version()
    try:
        cache_ver = cache.get("ref:match:version") or 1
    except Exception:
        cache_ver = 1
    cache_key = f"ref:match:m{CATALOG_MATCHER_VERSION}:b{bundle_ver}:v{cache_ver}:{hashlib.sha256((upper + json.dumps(hints, sort_keys=True, default=str)).encode()).hexdigest()}"
    try:
        cached = cache.get(cache_key)
        if cached is not None:
            return cached
    except Exception as exc:
        logger.debug("Cache get skipped: %s", exc)

    # 1. Goldbacks (very high precision via state + fractional denominator)
    gb = _match_goldback(upper, hints)
    if gb is not None:
        gb["specs"] = _enrich_specs(gb["candidate"], gb["specs"], ocr_text, hints)
        try:
            cache.set(cache_key, gb, timeout=3600)
        except Exception as exc:
            logger.debug("Cache set skipped: %s", exc)
        return gb

    # 2. Database models (StaticCardSpec, StaticBanknoteSpec, StaticNumismaticSpec)
    db_match = _match_from_database(upper, hints)
    if db_match is not None:
        db_match["specs"] = _enrich_specs(db_match["candidate"], db_match["specs"], ocr_text, hints)
        try:
            cache.set(cache_key, db_match, timeout=3600)
        except Exception as exc:
            logger.debug("Cache set skipped: %s", exc)
        return db_match

    # 3. Built-in classic & bullion fallback catalog entries
    best_item: ReferenceItem | None = None
    best_score = 0
    for item in STATIC_REFERENCE_CATALOG:
        primary_hits = sum(1 for kw in item.keywords if _keyword_in_text(kw, upper))
        secondary_hits = sum(1 for kw in item.secondary_keywords if _keyword_in_text(kw, upper))
        if primary_hits == 0:
            continue
        if _candidate_contradicts_ocr(
            upper,
            hints,
            title=item.title,
            series=item.series,
            country=item.country,
            denomination=item.denomination,
            metal_type=item.metal_type,
            weight_value=item.weight_value,
            weight_unit=item.weight_unit,
        ):
            continue
        score = primary_hits * 3 + secondary_hits
        # Require either a very specific primary phrase or corroborating context
        if score >= 3 and score > best_score:
            best_score = score
            best_item = item

    if best_item is None:
        return None

    year = str(hints.get("year") or "")
    grading_service = str(hints.get("grading_service") or "NONE")
    category = "SLAB" if grading_service != "NONE" else best_item.category
    title = f"{year} {best_item.title}".strip() if year else best_item.title

    res = {
        "matched": True,
        "key": best_item.key,
        "confidence": best_item.confidence,
        "source": "STATIC_CATALOG",
        "candidate": {
            "category": category,
            "title": title,
            "country": best_item.country,
            "year": year,
            "mint_or_refiner": best_item.mint_or_refiner,
            "denomination": best_item.denomination,
            "series": best_item.series,
            "metal_type": best_item.metal_type,
            "weight_value": best_item.weight_value,
            "weight_unit": best_item.weight_unit,
            "purity": best_item.purity,
            "grading_service": grading_service,
            "cert_number": str(hints.get("cert_number") or ""),
            "grade": str(hints.get("grade") or ""),
            "serial_number": str(hints.get("serial_number") or ""),
            "ai_confidence": best_item.confidence,
            "notes": "Matched locally from static collectible reference catalog.",
            "catalog_matcher_version": CATALOG_MATCHER_VERSION,
        },
        "specs": {
            "diameter_mm": best_item.diameter_mm,
            "thickness_mm": best_item.thickness_mm,
            "gross_weight_grams": best_item.gross_weight_grams,
            "composition": best_item.composition,
            "edge_type": best_item.edge_type,
        },
    }
    res["specs"] = _enrich_specs(res["candidate"], res["specs"], ocr_text, hints)

    try:
        cache.set(cache_key, res, timeout=3600)
    except Exception as exc:
        logger.debug("Cache set fallback skipped: %s", exc)

    return res
