from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass
from typing import Any

from django.core.cache import cache

from apps.catalog.reference_data.ancient import decode_ancient_legend
from apps.catalog.reference_data.authentication import get_authentication_profile
from apps.catalog.reference_data.banknote_guru import GOLDBACK_STATE_MATRIX, analyze_us_serial
from apps.catalog.reference_data.constants import detect_transition_year_metal
from apps.catalog.reference_data.grading import CARD_CENTERING_RUBRICS
from apps.catalog.reference_data.storage_fit import recommend_storage_fit

logger = logging.getLogger(__name__)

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
        keywords=("AMERICAN SILVER EAGLE", "WALKING LIBERTY", "1 OZ. FINE SILVER"),
        secondary_keywords=("ONE DOLLAR", "E PLURIBUS UNUM", "IN GOD WE TRUST", "UNITED STATES OF AMERICA"),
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
        keywords=("50 DOLLARS", "1 OZ. FINE GOLD", "AMERICAN GOLD EAGLE"),
        secondary_keywords=("UNITED STATES OF AMERICA", "IN GOD WE TRUST"),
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
        keywords=("1 OZ. .9999 FINE GOLD", "GOLD BUFFALO"),
        secondary_keywords=("UNITED STATES OF AMERICA", "$50"),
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
        keywords=("FINE GOLD 1 OZ OR PUR", "50 DOLLARS"),
        secondary_keywords=("CANADA", "9999"),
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
        keywords=("BRITANNIA", "999 FINE SILVER", "2 POUNDS"),
        secondary_keywords=("1 OZ", "ELIZABETH II", "CHARLES III"),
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
        keywords=("1 ONZA PLATA PURA", "LEY .999", "LIBERTAD"),
        secondary_keywords=("ESTADOS UNIDOS MEXICANOS", "MEXICO"),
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
        keywords=("PEACE", "PEACE DOLLAR"),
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
        keywords=("GEIGER", "EDELMETALLE", "FEINSILBER"),
        secondary_keywords=("999", "1 OZ", "31.1"),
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
        keywords=("PAMP", "SUISSE", "ESSAYEUR FONDEUR"),
        secondary_keywords=("999.9", "FINE GOLD", "1 OZ"),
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
    if auth.get("ping_frequencies_hz") or auth.get("security_features") or auth.get("is_high_risk_counterfeit"):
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
            point_thickness=point_th,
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

    return specs


def _variety_candidates_for(num: Any) -> list[dict[str, Any]]:
    """Load VARIETY rows linked to a parent date/mint (or self when already a variety)."""
    try:
        from apps.catalog.models import StaticNumismaticSpec
    except Exception:
        return []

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
                "is_key_date": bool(num.is_key_date),
            }
        )
        parent_key = str(extra.get("parent_ref_key") or parent_key)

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
                "is_key_date": bool(var.is_key_date),
            }
        )
    return candidates


def _match_from_database(
    upper: str,
    hints: dict[str, Any],
) -> dict[str, Any] | None:
    """Attempt match against StaticCardSpec, StaticBanknoteSpec, and StaticNumismaticSpec DB models."""
    try:
        from django.db.models import Q

        from apps.catalog.models import (
            StaticBanknoteSpec,
            StaticCardSpec,
            StaticNumismaticSpec,
        )
        # A. Trading cards: check set_code+number, set-index stubs, or keywords
        set_code = str(hints.get("set_code") or "").strip()
        card_num = str(hints.get("card_number") or "").strip()
        card = None
        if set_code and card_num:
            card = StaticCardSpec.objects.filter(
                set_code__iexact=set_code, card_number__iexact=card_num
            ).first()
        if card is None and set_code and not card_num:
            card = (
                StaticCardSpec.objects.filter(set_code__iexact=set_code, card_number="SET_INDEX").first()
                or StaticCardSpec.objects.filter(set_code__iexact=set_code).first()
            )
        if card is not None:
            cand_title = f"{card.release_year or ''} {card.card_game} {card.set_name} #{card.card_number} {card.card_name}".strip()
            return {
                "matched": True,
                "key": card.ref_key,
                "confidence": 0.95,
                "source": "STATIC_CATALOG",
                "candidate": {
                    "category": "CARD",
                    "title": cand_title,
                    "country": "",
                    "year": str(card.release_year or ""),
                    "mint_or_refiner": "",
                    "denomination": "",
                    "series": f"{card.card_game} {card.set_name}".strip(),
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
                    "card_game": card.card_game,
                    "set_name": card.set_name,
                    "set_code": card.set_code,
                    "card_number": card.card_number,
                    "rarity": card.rarity,
                },
                "specs": {
                    "point_thickness": card.thickness_pt,
                    "rarity": card.rarity,
                    "finish": card.card_finish,
                    "external_ids": card.external_ids or {},
                    "is_set_index": card.card_number == "SET_INDEX",
                },
            }
        # B. Banknotes: check catalog_number or keywords
        cat_num = str(hints.get("catalog_number") or "").strip()
        if not cat_num:
            # Accept FR-1600 / Fr. 1600 style tokens embedded in OCR text
            import re as _re

            fr_m = _re.search(r"\bFR[.\s-]*(\d{1,5}[A-Z]?)\b", upper)
            if fr_m:
                cat_num = f"Fr. {fr_m.group(1)}"
        if cat_num:
            cat_compact = "".join(ch for ch in cat_num.upper() if ch.isalnum())
            bn = StaticBanknoteSpec.objects.filter(
                Q(friedberg_number__iexact=cat_num) | Q(pick_number__iexact=cat_num)
            ).first()
            if bn is None and cat_compact:
                for candidate_bn in StaticBanknoteSpec.objects.exclude(friedberg_number="").iterator(
                    chunk_size=200
                ):
                    fr_compact = "".join(ch for ch in (candidate_bn.friedberg_number or "").upper() if ch.isalnum())
                    pk_compact = "".join(ch for ch in (candidate_bn.pick_number or "").upper() if ch.isalnum())
                    if cat_compact in {fr_compact, pk_compact} or cat_compact.endswith(fr_compact.replace("FR", "")):
                        # FR1600 matches Fr. 1600
                        digits = "".join(ch for ch in cat_compact if ch.isdigit())
                        fr_digits = "".join(ch for ch in fr_compact if ch.isdigit())
                        if digits and digits == fr_digits:
                            bn = candidate_bn
                            break
            if bn:
                cand_title = f"{bn.series} {bn.title} {bn.denomination}".strip()
                return {
                    "matched": True,
                    "key": bn.ref_key,
                    "confidence": 0.93,
                    "source": "STATIC_CATALOG",
                    "candidate": {
                        "category": "PAPER",
                        "title": cand_title,
                        "country": bn.country,
                        "year": bn.series,
                        "mint_or_refiner": "Bureau of Engraving and Printing",
                        "denomination": bn.denomination,
                        "series": bn.title,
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
                    },
                    "specs": {
                        "catalog_number": bn.friedberg_number or bn.pick_number,
                        "friedberg_number": bn.friedberg_number,
                        "pick_number": bn.pick_number,
                        "seal_color": bn.seal_color,
                        "size_class": bn.size_class,
                        "signatures": bn.signatures,
                        "is_star_note_run": bn.is_scarce_run,
                        "star_note_run_size": bn.print_run_size,
                        "print_run_size": bn.print_run_size,
                        "is_scarce_run": bn.is_scarce_run,
                    },
                }

        # C. Numismatics: keyword score from DB (no [:200] truncation)
        best_num: StaticNumismaticSpec | None = None
        best_score = 0
        import re as _re

        query_year = None
        ym = _re.search(r"\b(18|19|20)\d{2}\b", upper)
        if ym:
            query_year = int(ym.group(0))
        query_mint = None
        mm = _re.search(r"\b(?:18|19|20)\d{2}\s*[- ]\s*([PDSCOW])\b", upper) or _re.search(
            r"\b([PDSCOW])\s+(?:MINT|MORGAN|PEACE|MERCURY|LINCOLN|BUFFALO|WALKING|WASHINGTON)\b",
            upper,
        )
        if mm:
            query_mint = mm.group(1)

        # Distinctive series tokens in the query — candidates missing them are heavily penalized.
        _SERIES_ANCHORS = (
            "MORGAN",
            "PEACE",
            "MERCURY",
            "LINCOLN",
            "BUFFALO",
            "WALKING",
            "FRANKLIN",
            "KENNEDY",
            "WASHINGTON",
            "STANDING",
            "BARBER",
            "JEFFERSON",
            "INDIAN",
            "EISENHOWER",
            "SACAGAWEA",
            "MAPLE",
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
        query_anchors = [a for a in _SERIES_ANCHORS if a in upper]

        for num in StaticNumismaticSpec.objects.all().iterator(chunk_size=200):
            # Ignore 1–2 char mint-only keywords as primary hits (too noisy at guru scale).
            usable_kw = [kw for kw in (num.keywords or []) if len(str(kw).strip()) > 2]
            p_hits = sum(1 for kw in usable_kw if kw.upper() in upper)
            s_hits = sum(1 for kw in num.secondary_keywords if len(str(kw).strip()) > 2 and kw.upper() in upper)
            # Token fallback: require multiple distinctive tokens when phrase keywords miss
            if p_hits == 0 and usable_kw:
                for kw in usable_kw:
                    tokens = [t for t in kw.upper().replace("-", " ").split() if len(t) > 2]
                    if not tokens:
                        continue
                    hit_tokens = sum(1 for t in tokens if t in upper)
                    if hit_tokens >= max(3, len(tokens) - 1) and hit_tokens >= 3:
                        p_hits = max(p_hits, 1)
                        s_hits += hit_tokens
                        break
            # Series / title anchors count as primary evidence
            series_u = (num.series or "").upper()
            title_u = (num.title or "").upper()
            for anchor in query_anchors:
                if anchor in series_u or anchor in title_u:
                    p_hits += 2
                    s_hits += 2
            if p_hits > 0:
                sc = p_hits * 3 + s_hits
                # Prefer exact year + mint-mark alignment for date/mint corpus rows
                if query_year and num.year_start == query_year:
                    sc += 5
                marks = [str(m or "").upper() for m in (num.valid_mint_marks or [])]
                if query_mint:
                    if query_mint in marks or (query_mint == "P" and marks == [""]):
                        sc += 8
                    elif marks and query_mint not in marks and marks != [""]:
                        sc -= 6
                elif marks and any(m and f"-{m}" in upper for m in marks):
                    sc += 4
                # Prefer longer/more specific primary keyword hits (e.g. 1893-S vs 1893)
                for kw in usable_kw:
                    ku = kw.upper()
                    if ku in upper:
                        sc += min(len(ku) // 8, 6)
                if num.ref_key and num.ref_key.upper().replace("_", "-") in upper.replace(" ", "-"):
                    sc += 3
                # Penalize when query names a series the candidate is not
                for anchor in query_anchors:
                    if anchor not in series_u and anchor not in title_u:
                        # Allow VARIETY parents / shared design words
                        if num.item_kind == "VARIETY" and anchor in ("DOUBLE DIE", "DOUBLED DIE", "VDB"):
                            continue
                        sc -= 12
                # Prefer VARIETY rows when OCR clearly asks for a variety/error
                if num.item_kind == "VARIETY" and any(
                    t in upper for t in ("DOUBLED DIE", "DOUBLE DIE", "VARIETY", "ERROR", "VAM", "THREE-LEGGED")
                ):
                    sc += 15
                if sc >= 3 and sc > best_score:
                    best_score = sc
                    best_num = num

        if best_num:
            yr = str(hints.get("year") or "")
            if not yr and best_num.year_start:
                yr = str(best_num.year_start)
            t = best_num.title or (
                f"{yr} {best_num.series} {best_num.denomination}".strip()
                if yr
                else f"{best_num.series} {best_num.denomination}".strip()
            )
            if best_num.item_kind == StaticNumismaticSpec.ItemKind.VINTAGE_BAR:
                cat = "BAR"
            elif best_num.item_kind in ("COIN", "BAR", "ROUND"):
                cat = best_num.item_kind
            elif best_num.item_kind == StaticNumismaticSpec.ItemKind.VARIETY:
                cat = "COIN"
            else:
                cat = "COIN"

            variety_candidates = _variety_candidates_for(best_num)
            inline_varieties = (best_num.extra_specs or {}).get("varieties") or []
            if inline_varieties and not variety_candidates:
                variety_candidates = inline_varieties

            mint_mark = ""
            if best_num.valid_mint_marks:
                marks = [m for m in best_num.valid_mint_marks if m is not None]
                if len(marks) == 1:
                    mint_mark = str(marks[0] or "")

            return {
                "matched": True,
                "key": best_num.ref_key,
                "confidence": 0.90,
                "source": "STATIC_CATALOG",
                "candidate": {
                    "category": cat,
                    "title": t,
                    "country": best_num.country,
                    "year": yr,
                    "mint_or_refiner": best_num.mint_or_refiner,
                    "denomination": best_num.denomination,
                    "series": best_num.series,
                    "metal_type": best_num.metal_type,
                    "weight_value": str(best_num.weight_value or "0.0000"),
                    "weight_unit": best_num.weight_unit,
                    "purity": str(best_num.purity or "0.000000"),
                    "grading_service": str(hints.get("grading_service") or "NONE"),
                    "cert_number": str(hints.get("cert_number") or ""),
                    "grade": str(hints.get("grade") or ""),
                    "serial_number": str(hints.get("serial_number") or ""),
                    "ai_confidence": 0.90,
                    "notes": "Matched from static numismatic reference database.",
                    "mintage": best_num.mintage,
                    "mint_mark": mint_mark,
                    "composition": best_num.composition,
                    "diameter_mm": str(best_num.diameter_mm) if best_num.diameter_mm else None,
                    "is_key_date": best_num.is_key_date,
                    "variety_candidates": variety_candidates,
                },
                "specs": {
                    "diameter_mm": str(best_num.diameter_mm) if best_num.diameter_mm else None,
                    "thickness_mm": str(best_num.thickness_mm) if best_num.thickness_mm else None,
                    "gross_weight_grams": str(best_num.gross_weight_grams) if best_num.gross_weight_grams else None,
                    "composition": best_num.composition,
                    "edge_type": best_num.edge_type,
                    "mintage": best_num.mintage,
                    "mint_mark": mint_mark,
                    "is_key_date": best_num.is_key_date,
                    "is_high_counterfeit_risk": best_num.is_high_counterfeit_risk,
                    "catalog_numbers": best_num.catalog_numbers or {},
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

    # Check versioned hot Redis / Django cache
    try:
        cache_ver = cache.get("ref:match:version") or 1
    except Exception:
        cache_ver = 1
    cache_key = f"ref:match:v{cache_ver}:{hashlib.sha256((upper + json.dumps(hints, sort_keys=True, default=str)).encode()).hexdigest()}"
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
        primary_hits = sum(1 for kw in item.keywords if kw in upper)
        secondary_hits = sum(1 for kw in item.secondary_keywords if kw in upper)
        if primary_hits == 0:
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
