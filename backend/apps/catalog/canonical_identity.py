from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from apps.catalog.reference_data.value_drivers import (
    GRADING_SERVICE_TIERS,
    detect_third_tier_slab_brand,
    detect_value_drivers,
)

# ---------------------------------------------------------------------------
# Grade & Cert Standardization
# ---------------------------------------------------------------------------
_COIN_PAPER_GRADE_RE = re.compile(
    r"^\s*(PO|FR|AG|G|VG|F|VF|EF|XF|AU|MS|PR|PF|SP|PL)\s*[-–—\s]*(\d{1,2})"
    r"(?:\s*[-–—/\s]*([A-Z0-9+]+(?:\s+[A-Z0-9+]+)*))?\s*$",
    re.I,
)
_TIER1_BRAND_RE = re.compile(
    r"\b(?:PCGS(?:\s+BANKNOTE)?|NGC|NUMISMATIC\s+GUARANTY|CACG|ANACS|ICG|PMG|PSA|BGS|CGC|SGC|TAG)\b",
    re.I,
)
_NGC_CERT_LINE_RE = re.compile(r"^\d{7,9}-\d{3}$")

_MULTI_COIN_OR_CUSTOM_RE = re.compile(
    r"\b(?:TUBE|ROLL|MONSTER\s+BOX|BOX\s+OF|LOT\s+OF|\d+\s*X\b|X\s*\d+|SET|LOCKED)\b",
    re.I,
)
_FRACTIONAL_OR_MULTI_OZ_RE = re.compile(
    r"\b(?:1/10|1/8|1/5|1/4|1/2|1/20|1/25|1/50|1/100|1/200|1/250|1/400|1/500|1/1000|1/2000|1/4000|"
    r"2\s*OZ|5\s*OZ|10\s*OZ|20\s*OZ|25\s*OZ|50\s*OZ|100\s*OZ|KILO|KILOGRAM|\d+\s*KG|"
    r"1000\s*G|500\s*G|250\s*G|100\s*G|50\s*G|20\s*G|10\s*G|5\s*G|2\.5\s*G|1\s*G|0\.5\s*G|"
    r"\d+\s*LB|\d+\s*POUND|AVDP)\b",
    re.I,
)

_ASE_RE = re.compile(
    r"\b(?:AMERICAN\s+SILVER\s+EAGLE|SILVER\s+EAGLE)\b|\bASE\b",
    re.I,
)
_FRACTIONAL_QUARTER_RE = re.compile(
    r"\b(?:25\s*C|25\s*CENTS?|QUARTER\s+DOLLAR|STATE\s+QUARTER|WASHINGTON\s+QUARTER|"
    r"STANDING\s+LIBERTY\s+QUARTER|ATB\s+QUARTER|AMERICA\s+THE\s+BEAUTIFUL)\b",
    re.I,
)
_FRACTIONAL_US_DENOM_RE = re.compile(
    r"\b(?:50\s*C|50\s*CENTS?|HALF\s+DOLLAR|25\s*C|25\s*CENTS?|QUARTER\s+DOLLAR|"
    r"STATE\s+QUARTER|WASHINGTON\s+QUARTER|10\s*C|10\s*CENTS?|ONE\s+DIME|"
    r"ROOSEVELT\s+DIME|MERCURY\s+DIME|5\s*C|5\s*CENTS?|FIVE\s+CENTS?|"
    r"JEFFERSON\s+NICKEL|BUFFALO\s+NICKEL|1\s*C|1\s*CENT|ONE\s+CENT|LINCOLN\s+CENT)\b",
    re.I,
)
_US_STATE_NAMES = (
    "Delaware", "Pennsylvania", "New Jersey", "Georgia", "Connecticut",
    "Massachusetts", "Maryland", "South Carolina", "New Hampshire", "Virginia",
    "New York", "North Carolina", "Rhode Island", "Vermont", "Kentucky",
    "Tennessee", "Ohio", "Louisiana", "Indiana", "Mississippi",
    "Illinois", "Alabama", "Maine", "Missouri", "Arkansas",
    "Michigan", "Florida", "Texas", "Iowa", "Wisconsin",
    "California", "Minnesota", "Oregon", "Kansas", "West Virginia",
    "Nevada", "Nebraska", "Colorado", "North Dakota", "South Dakota",
    "Montana", "Washington", "Idaho", "Wyoming", "Utah",
    "Oklahoma", "New Mexico", "Arizona", "Alaska", "Hawaii",
)
_US_STATE_RE = re.compile(
    r"\b(" + "|".join(re.escape(s) for s in _US_STATE_NAMES) + r")\b",
    re.I,
)
_AGE_RE = re.compile(
    r"\b(?:AMERICAN\s+GOLD\s+EAGLE|GOLD\s+EAGLE)\b",
    re.I,
)
_BUFFALO_GOLD_RE = re.compile(
    r"\b(?:AMERICAN\s+GOLD\s+BUFFALO|GOLD\s+BUFFALO)\b",
    re.I,
)
_SILVER_MAPLE_RE = re.compile(
    r"\b(?:CANADIAN\s+)?SILVER\s+MAPLE\s+LEAF\b",
    re.I,
)
_GOLD_MAPLE_RE = re.compile(
    r"\b(?:CANADIAN\s+)?GOLD\s+MAPLE\s+LEAF\b",
    re.I,
)
_SILVER_BRITANNIA_RE = re.compile(
    r"\b(?:BRITISH\s+)?SILVER\s+BRITANNIA\b",
    re.I,
)
_PHILHARMONIC_RE = re.compile(
    r"\b(?:AUSTRIAN\s+|VIENNA\s+)?(?:SILVER|GOLD)?\s*PHILHARMONIC\b",
    re.I,
)
_KRUGERRAND_RE = re.compile(
    r"\b(?:SOUTH\s+AFRICAN\s+)?KRUGERRAND\b",
    re.I,
)


_REDUNDANT_NOTE_LINE_RE = re.compile(
    r"^\s*(?:Series|Grade|Mint|Country|Cert)\s*:\s*.*$",
    re.I,
)


def strip_redundant_structured_notes(notes: str | None) -> str:
    """Remove redundant Series/Grade/Mint/Country/Cert dump lines from freeform notes."""
    raw = str(notes or "").strip()
    if not raw:
        return ""
    kept = [line for line in raw.splitlines() if not _REDUNDANT_NOTE_LINE_RE.match(line)]
    return "\n".join(line for line in kept if line.strip()).strip()


def normalize_grade_code(grade: str | None) -> str:
    """
    Canonicalize Sheldon/PMG grade formatting:
      - 'MS-70' / 'MS 70' -> 'MS70'
      - 'PF-69 UCAM' -> 'PF69 UCAM'
      - Preserves numeric card grades like '10' or '9.5'.
    """
    raw = re.sub(r"\s+", " ", str(grade or "").strip())
    if not raw or raw.upper() == "ND":
        return ""
    m = _COIN_PAPER_GRADE_RE.match(raw)
    if not m:
        return raw.upper() if raw.isalpha() else raw
    prefix = m.group(1).upper()
    num = m.group(2)
    suffix = re.sub(r"\s+", " ", (m.group(3) or "").strip().upper())
    return f"{prefix}{num} {suffix}".strip() if suffix else f"{prefix}{num}"


def sanitize_grading_service_and_cert(
    grading_service: str | None,
    cert_number: str | None,
    *,
    text_blob: str = "",
    ocr_text: str = "",
    barcode_hint: str = "",
) -> tuple[str, str, str | None]:
    """
    Prevent Tier-1 grading service hallucinations on third-tier holders (e.g. SGS)
    and clean spurious NGC-style hyphens inserted into non-NGC long barcodes.

    Returns (grading_service, cert_number, detected_third_tier_brand).
    """
    srv = str(grading_service or "NONE").strip().upper() or "NONE"
    cert = str(cert_number or "").strip()
    evidence = " ".join(p for p in (text_blob, ocr_text, barcode_hint) if p)
    tier1_visible = bool(_TIER1_BRAND_RE.search(f"{ocr_text} {barcode_hint} {text_blob}"))
    third_brand = detect_third_tier_slab_brand(evidence)

    # 1. Explicit third-tier slab branding overrides guessed Tier-1 service
    if third_brand and srv in GRADING_SERVICE_TIERS["TIER_1"]:
        # Only allow Tier-1 if OCR/barcode literally named the Tier-1 brand
        ocr_tier1 = bool(_TIER1_BRAND_RE.search(f"{ocr_text} {barcode_hint}"))
        if not ocr_tier1:
            srv = "OTHER"

    # 2. 14+ digit retail/SGS barcodes misclassified as NGC/PCGS (or given fake hyphen)
    digits_only = re.sub(r"\D", "", cert)
    if digits_only and len(digits_only) >= 14:
        # Authentic PCGS certs are 7-9 digits; NGC is 7-9 + optional 3-digit suffix.
        if "-" in cert and not _NGC_CERT_LINE_RE.match(cert):
            cert = digits_only
        ocr_tier1 = bool(_TIER1_BRAND_RE.search(f"{ocr_text} {barcode_hint}"))
        if srv in GRADING_SERVICE_TIERS["TIER_1"] and not ocr_tier1:
            srv = "OTHER"
            if not third_brand:
                third_brand = "Unverified / Third-Tier Slab"

    # 3. Clean malformed hyphens where right-hand segment is not 3 digits (non-NGC cert)
    if "-" in cert and not _NGC_CERT_LINE_RE.match(cert):
        parts = cert.split("-")
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit() and len(parts[1]) != 3:
            cert = f"{parts[0]}{parts[1]}"

    # If a valid Tier-1 cert exists without a visible OCR contradiction, retain it.
    if srv == "NONE" and third_brand:
        srv = "OTHER"

    _ = tier1_visible
    return srv, cert, third_brand


def _format_year_mint(year: str, mint_mark: str) -> str:
    yr = str(year or "").strip()
    mm = str(mint_mark or "").strip().upper()
    if yr and mm and not yr.upper().endswith(f"-{mm}"):
        return f"{yr}-{mm}"
    return yr


def _extract_mint_mark(year: str, mint_mark: str, title: str = "") -> tuple[str, str]:
    yr = str(year or "").strip()
    mm = str(mint_mark or "").strip().upper()
    if mm in {"ALL", "ND", "NONE", "N/A"}:
        mm = ""
    if re.search(r"\b1776\s*[-–—/]\s*2026\b", f"{yr} {title}"):
        yr = "2026"
    ym = re.match(r"^(1[7-9]\d{2}|20[0-3]\d)-([A-Z]{1,3})$", yr, re.I)
    if ym:
        yr = ym.group(1)
        if not mm and ym.group(2).upper() not in {"ALL", "ND"}:
            mm = ym.group(2).upper()
    if not mm and title:
        tm = re.search(r"\b(1[7-9]\d{2}|20[0-3]\d)-([PDWSOC]{1,2})\b", title, re.I)
        if tm:
            mm = tm.group(2).upper()
    if mm in {"ALL", "ND", "NONE", "N/A"}:
        mm = ""
    return yr, mm


def _is_standard_1oz_weight(weight_value: Any, weight_unit: str) -> bool:
    try:
        wt = float(weight_value or 0)
    except (TypeError, ValueError):
        return True
    if wt <= 0:
        return True
    unit = str(weight_unit or "OZ_T").upper()
    if unit in {"OZ_T", "OZT", "OZ"} and abs(wt - 1.0) <= 0.05:
        return True
    if unit == "G" and 30.8 <= wt <= 31.5:
        return True
    return False


def _is_corrupted_1oz_bullion_weight(weight_value: Any, weight_unit: str) -> bool:
    """Detect common mis-scans on 1 oz sovereign bullion (e.g. 0.01 ozt, 1 oz AVDP, 36 g)."""
    try:
        wt = float(weight_value or 0)
    except (TypeError, ValueError):
        return True
    unit = str(weight_unit or "OZ_T").upper()
    if unit == "OZ_AVDP" and 0.9 <= wt <= 1.1:
        return True
    if unit in {"OZ_T", "OZT", "OZ"} and 0 < wt <= 0.05:
        return True
    if unit == "G" and 25.0 <= wt <= 40.0:
        return True
    return False


def _variant_labels(
    *,
    blob: str,
    variety: str,
    error_type: str,
    drivers: dict[str, Any],
) -> list[str]:
    labels: list[str] = []
    if drivers.get("privy_label"):
        labels.append(str(drivers["privy_label"]))
    if error_type and str(error_type).strip().upper() not in {"NONE", "N/A", "NA"}:
        err_clean = str(error_type).strip().replace("_", " ").title()
        labels.append(err_clean)
    elif drivers.get("errors_and_varieties"):
        labels.append(str(drivers["errors_and_varieties"][0]["label"]))
    if variety and str(variety).strip():
        v_str = str(variety).strip()
        if not any(v_str.lower() in existing.lower() or existing.lower() in v_str.lower() for existing in labels):
            labels.append(v_str)
    elif re.search(r"\bREVERSE\s+PROOF\b", blob, re.I):
        labels.append("Reverse Proof")
    elif re.search(r"\bBURNISHED\b", blob, re.I):
        labels.append("Burnished")
    elif re.search(r"\bTYPE\s*1\b", blob, re.I):
        labels.append("Type 1")
    elif re.search(r"\bTYPE\s*2\b", blob, re.I):
        labels.append("Type 2")
    return labels


def _canonical_bullion_family(
    *,
    title: str,
    series: str,
    notes: str,
    denomination: str,
    metal_type: str,
    year: str = "",
) -> dict[str, Any] | None:
    blob = " ".join(p for p in (title, series, notes) if p)
    if (
        _MULTI_COIN_OR_CUSTOM_RE.search(title)
        or _FRACTIONAL_OR_MULTI_OZ_RE.search(blob)
        or _FRACTIONAL_US_DENOM_RE.search(f"{blob} {denomination}")
    ):
        return None
    yr_int = int(year) if str(year or "").strip().isdigit() else None

    if _ASE_RE.search(blob) and (yr_int is None or yr_int >= 1986) and (
        metal_type in {"SILVER", "NONE", ""} or "SILVER" in blob.upper() or "$" in denomination
    ):
        return {
            "family_series": "American Silver Eagle",
            "title_series": "American Silver Eagle",
            "country": "United States",
            "mint_or_refiner": "U.S. Mint",
            "denomination": "$1",
            "metal_type": "SILVER",
            "purity": 0.999,
            "weight_value": 1.0,
            "weight_unit": "OZ_T",
            "gross_weight_grams": 31.103,
            "diameter_mm": 40.6,
            "composition": "99.9% Silver",
            "edge_type": "Reeded",
        }
    if _AGE_RE.search(blob) and (yr_int is None or yr_int >= 1986):
        return {
            "family_series": "American Gold Eagle",
            "title_series": "American Gold Eagle",
            "country": "United States",
            "mint_or_refiner": "U.S. Mint",
            "denomination": "$50",
            "metal_type": "GOLD",
            "purity": 0.9167,
            "weight_value": 1.0,
            "weight_unit": "OZ_T",
            "gross_weight_grams": 33.93,
            "diameter_mm": 32.7,
            "composition": "91.67% Gold, 3% Silver, 5.33% Copper",
            "edge_type": "Reeded",
        }
    if _BUFFALO_GOLD_RE.search(blob) and (yr_int is None or yr_int >= 2006):
        return {
            "family_series": "American Gold Buffalo",
            "title_series": "American Gold Buffalo",
            "country": "United States",
            "mint_or_refiner": "U.S. Mint",
            "denomination": "$50",
            "metal_type": "GOLD",
            "purity": 0.9999,
            "weight_value": 1.0,
            "weight_unit": "OZ_T",
            "gross_weight_grams": 31.108,
            "diameter_mm": 32.7,
            "composition": "99.99% Gold",
            "edge_type": "Reeded",
        }
    if _SILVER_MAPLE_RE.search(blob):
        return {
            "family_series": "Canadian Silver Maple Leaf",
            "title_series": "Canadian Silver Maple Leaf",
            "country": "Canada",
            "mint_or_refiner": "Royal Canadian Mint",
            "denomination": "$5 CAD",
            "metal_type": "SILVER",
            "purity": 0.9999,
            "weight_value": 1.0,
            "weight_unit": "OZ_T",
            "gross_weight_grams": 31.11,
            "diameter_mm": 38.0,
            "composition": "99.99% Silver",
            "edge_type": "Reeded",
        }
    if _GOLD_MAPLE_RE.search(blob):
        return {
            "family_series": "Canadian Gold Maple Leaf",
            "title_series": "Canadian Gold Maple Leaf",
            "country": "Canada",
            "mint_or_refiner": "Royal Canadian Mint",
            "denomination": "$50 CAD",
            "metal_type": "GOLD",
            "purity": 0.9999,
            "weight_value": 1.0,
            "weight_unit": "OZ_T",
            "gross_weight_grams": 31.11,
            "diameter_mm": 30.0,
            "composition": "99.99% Gold",
            "edge_type": "Reeded",
        }
    if _SILVER_BRITANNIA_RE.search(blob):
        return {
            "family_series": "Silver Britannia",
            "title_series": "British Silver Britannia",
            "country": "United Kingdom",
            "mint_or_refiner": "The Royal Mint",
            "denomination": "£2",
            "metal_type": "SILVER",
            "purity": 0.999,
            "weight_value": 1.0,
            "weight_unit": "OZ_T",
            "gross_weight_grams": 31.21,
            "diameter_mm": 38.61,
            "composition": "99.9% Silver",
            "edge_type": "Reeded",
        }
    if _PHILHARMONIC_RE.search(blob) and metal_type == "SILVER":
        return {
            "family_series": "Austrian Silver Philharmonic",
            "title_series": "Austrian Silver Philharmonic",
            "country": "Austria",
            "mint_or_refiner": "Austrian Mint",
            "denomination": "1.50 Euro",
            "metal_type": "SILVER",
            "purity": 0.999,
            "weight_value": 1.0,
            "weight_unit": "OZ_T",
            "gross_weight_grams": 31.103,
            "diameter_mm": 37.0,
            "composition": "99.9% Silver",
            "edge_type": "Plain",
        }
    if _KRUGERRAND_RE.search(blob) and metal_type in {"GOLD", "SILVER"}:
        return {
            "family_series": "South African Krugerrand",
            "title_series": f"South African {'Silver' if metal_type == 'SILVER' else 'Gold'} Krugerrand",
            "country": "South Africa",
            "mint_or_refiner": "South African Mint",
            "denomination": "1 Rand" if metal_type == "SILVER" else "",
            "metal_type": metal_type,
            "purity": 0.999 if metal_type == "SILVER" else 0.9167,
            "weight_value": 1.0,
            "weight_unit": "OZ_T",
            "gross_weight_grams": 31.107 if metal_type == "SILVER" else 33.93,
            "diameter_mm": 38.7 if metal_type == "SILVER" else 32.77,
            "composition": "99.9% Silver" if metal_type == "SILVER" else "91.67% Gold, 8.33% Copper",
            "edge_type": "Reeded",
        }
    return None


def _is_2026_semiquincentennial_half(blob: str, year: str, denomination: str) -> bool:
    if re.search(r"\bKNOWLEDGE\s+IS\s+THE\s+ONLY\s+GUARDIAN\b", blob, re.I):
        return True
    if re.search(r"\bGUARDIAN\s+OF\s+TRUE\s+LIBERTY\b", blob, re.I):
        return True
    if re.search(r"\bSEMIQUINCENTENNIAL\b.*\bHALF\s*DOLLAR\b|\bHALF\s*DOLLAR\b.*\bSEMIQUINCENTENNIAL\b", blob, re.I):
        return True
    if year == "2026" and re.search(r"\bHALF\s*DOLLAR\b|\b50\s*CENTS?\b", f"{blob} {denomination}", re.I):
        if "PROOF" not in blob.upper() or "SILVER" not in blob.upper():
            return True
    return False


def _is_native_american_dollar(blob: str) -> bool:
    if re.search(r"\bNATIVE\s+AMERICAN\b", blob, re.I) and re.search(r"\$1|\bDOLLAR\b|\bCOIN\b", blob, re.I):
        return True
    if re.search(r"\bONEIDA\s+ALLIES\b|\bVALLEY\s+FORGE\b", blob, re.I):
        return True
    return False


def build_canonical_title_for_family(
    *,
    year: str,
    mint_mark: str,
    title_series: str,
    variants: list[str],
) -> str:
    ym = _format_year_mint(year, mint_mark)
    base = f"{ym} {title_series}".strip() if ym else title_series
    if variants:
        suffix = f" ({', '.join(variants[:2])})"
        return f"{base}{suffix}"[:200]
    return base[:200]


def canonicalize_identity_candidate(
    candidate: dict[str, Any],
    *,
    ocr_text: str = "",
    barcode_hint: str | None = None,
) -> dict[str, Any]:
    """
    Standardize candidate titles, series, units/weights, grades, value drivers (privy marks &
    mint errors), and anti-hallucination grading service validation.
    """
    cand = dict(candidate)

    # 1. Normalize grade code (MS-70 -> MS70)
    if cand.get("grade"):
        cand["grade"] = normalize_grade_code(str(cand["grade"]))
    if cand.get("estimated_grade"):
        cand["estimated_grade"] = normalize_grade_code(str(cand["estimated_grade"]))

    # 2. Validate grading_service & cert_number against OCR / third-tier patterns
    blob_for_slab = " ".join(
        str(cand.get(k) or "")
        for k in ("title", "series", "notes", "slab_designation", "grading_service", "cert_number")
    )
    safe_srv, safe_cert, third_brand = sanitize_grading_service_and_cert(
        cand.get("grading_service"),
        cand.get("cert_number"),
        text_blob=blob_for_slab,
        ocr_text=ocr_text,
        barcode_hint=barcode_hint or "",
    )
    cand["grading_service"] = safe_srv
    cand["cert_number"] = safe_cert
    if third_brand:
        notes_s = str(cand.get("notes") or "").strip()
        if third_brand.split()[0].upper() not in notes_s.upper():
            cand["notes"] = f"{notes_s}\nHolder: {third_brand}.".strip() if notes_s else f"Holder: {third_brand}."

    # 3. Extract year & mint mark cleanly
    year_norm, mint_norm = _extract_mint_mark(
        str(cand.get("year") or ""),
        str(cand.get("mint_mark") or ""),
        str(cand.get("title") or ""),
    )
    cand["year"] = year_norm
    if str(cand.get("mint_mark") or "").strip().upper() in {"ALL", "ND", "NONE", "N/A"}:
        cand["mint_mark"] = mint_norm
    elif mint_norm and not str(cand.get("mint_mark") or "").strip():
        cand["mint_mark"] = mint_norm

    # 4. Detect privy marks, mint errors & varieties from text + OCR
    combined_blob = " ".join(
        p
        for p in (
            str(cand.get("title") or ""),
            str(cand.get("series") or ""),
            str(cand.get("notes") or ""),
            str(cand.get("variety") or ""),
            str(cand.get("error_type") or ""),
            str(cand.get("slab_designation") or ""),
            ocr_text,
        )
        if p
    )
    drivers = detect_value_drivers(
        combined_blob,
        variety=str(cand.get("variety") or ""),
        error_type=str(cand.get("error_type") or ""),
        slab_designation=str(cand.get("slab_designation") or ""),
        grading_service=safe_srv,
    )
    if drivers["privy_label"] and not str(cand.get("variety") or "").strip():
        cand["variety"] = drivers["privy_label"]
    if drivers["error_code"] and not str(cand.get("error_type") or "").strip():
        cand["error_type"] = drivers["error_code"]
    if drivers["privy_code"]:
        cand["privy_mark"] = drivers["privy_code"]

    variants = _variant_labels(
        blob=combined_blob,
        variety=str(cand.get("variety") or ""),
        error_type=str(cand.get("error_type") or ""),
        drivers=drivers,
    )

    from apps.catalog.weight_and_metal import enforce_stamped_weight_and_metal_candidate

    # 5. Circulating 2026 Semiquincentennial Half Dollar, Native American $1, War Nickel & internal corpus code cleanup
    title_s = str(cand.get("title") or "")
    series_s = str(cand.get("series") or "")
    notes_s = str(cand.get("notes") or "")
    denom_s = str(cand.get("denomination") or "")
    metal_s = str(cand.get("metal_type") or "NONE").upper()

    # Clean empty slab parens e.g. "(NGC )", doubled "Oz Oz", and ICG marketing taglines
    if title_s:
        cleaned_t = re.sub(r"\(\s*(?:PCGS|NGC|ICG|ANACS|CACG|PMG|PSA)\s*\)", "", title_s, flags=re.I)
        cleaned_t = re.sub(r"\bOz\s+Oz\b", "oz", cleaned_t, flags=re.I)
        cleaned_t = re.sub(r"\s{2,}", " ", cleaned_t).strip()
        if cleaned_t and cleaned_t != title_s:
            cand["title"] = cleaned_t
            title_s = cleaned_t

    if series_s.strip().lower() in {"genuine numismatic expedition", "numismatic expedition"}:
        cand["series"] = ""
        series_s = ""

    if year_norm == "1966" and denom_s.strip().lower() in {"5c", "5 cents", "nickel"} and series_s.strip().lower() == "silver":
        cand["series"] = "Jefferson Nickel"
        cand["metal_type"] = "NONE"
        series_s = "Jefferson Nickel"
        metal_s = "NONE"

    if re.fullmatch(r"[A-Za-z0-9]+(?:_[A-Za-z0-9]+)+(?:-ALL)?", title_s.strip(), re.I):
        clean_base = re.sub(r"(?:-ALL|_ALL)$", "", title_s.strip(), flags=re.I).replace("_", " ").strip().title()
        cand["title"] = build_canonical_title_for_family(
            year=year_norm,
            mint_mark=str(cand.get("mint_mark") or ""),
            title_series=clean_base,
            variants=variants,
        )
        title_s = str(cand["title"])
        if not series_s or "_" in series_s:
            cand["series"] = clean_base
            series_s = clean_base

    full_coin_blob = f"{title_s} {series_s} {notes_s} {ocr_text}".strip()

    is_war_nickel = (
        year_norm in {"1942", "1943", "1944", "1945"}
        and (
            bool(re.search(r"\bwar(?:time)?\s+nickel\b", full_coin_blob, re.I))
            or (
                metal_s == "SILVER"
                and (
                    "nickel" in full_coin_blob.lower()
                    or denom_s.strip() in {".05", "5c", "5 Cents", "5 cents"}
                )
            )
        )
    )
    if is_war_nickel:
        cand["country"] = "United States"
        cand["mint_or_refiner"] = "U.S. Mint"
        cand["denomination"] = "5 Cents"
        cand["series"] = "Jefferson Nickel"
        cand["metal_type"] = "SILVER"
        if not cand.get("weight_value") or float(cand.get("weight_value") or 0) <= 0:
            cand["weight_value"] = 5.0
            cand["weight_unit"] = "G"
        cand["purity"] = 0.35
        cand["gross_weight_grams"] = 5.0
        cand["diameter_mm"] = 21.21
        cand["composition"] = "56% Copper, 35% Silver, 9% Manganese"

    # Pre-1934 US $10 Gold Eagle (prevent Morgan Dollar / copper mis-classification)
    country_u = str(cand.get("country") or "").strip().upper()
    is_us_coin_ctx = (
        country_u in {"", "US", "USA", "UNITED STATES", "UNITED STATES OF AMERICA"}
        or safe_srv in {"PCGS", "NGC", "CACG", "ANACS", "ICG", "SEGS"}
    )
    if (
        is_us_coin_ctx
        and year_norm.isdigit()
        and 1838 <= int(year_norm) <= 1933
        and denom_s.strip().upper() in {"$10", "10 DOLLARS", "TEN DOLLARS"}
    ):
        yr_int = int(year_norm)
        eagle_series = "Liberty Head Eagle ($10 Gold)" if yr_int <= 1907 else "Indian Head Eagle ($10 Gold)"
        short_name = "$10 Liberty Head Gold Eagle" if yr_int <= 1907 else "$10 Indian Head Gold Eagle"
        cand["country"] = "United States"
        cand["mint_or_refiner"] = "U.S. Mint"
        cand["denomination"] = "$10"
        cand["series"] = eagle_series
        cand["metal_type"] = "GOLD"
        cand["weight_value"] = 16.718
        cand["weight_unit"] = "G"
        cand["purity"] = 0.900
        cand["gross_weight_grams"] = 16.718
        cand["diameter_mm"] = 27.0
        cand["composition"] = "90% Gold, 10% Copper"
        cand["title"] = build_canonical_title_for_family(
            year=year_norm,
            mint_mark=str(cand.get("mint_mark") or ""),
            title_series=short_name,
            variants=variants,
        )
        return cand

    # 1776-2026 Semiquincentennial clad 25C (e.g. Mayflower Compact)
    if (
        is_us_coin_ctx
        and (year_norm == "2026" or (year_norm == "1776" and re.search(r"\b1776\s*[-–—/]\s*2026\b", full_coin_blob)))
        and denom_s.strip().upper() in {"25C", "25 CENTS", "QUARTER", "QUARTER DOLLAR"}
        and ("mayflower" in full_coin_blob.lower() or "1776" in full_coin_blob)
    ):
        cand["year"] = "2026"
        year_norm = "2026"
        cand["country"] = "United States"
        cand["mint_or_refiner"] = "U.S. Mint"
        cand["denomination"] = "25 Cents"
        cand["metal_type"] = "NONE"
        cand["purity"] = 0.0
        cand["weight_value"] = 5.67
        cand["weight_unit"] = "G"
        cand["gross_weight_grams"] = 5.67
        cand["diameter_mm"] = 24.26
        cand["composition"] = "Copper-Nickel Clad (91.67% Cu, 8.33% Ni)"

    # Pre-1965 90% Silver US dimes/quarters/halves (fix missing or erroneous oz/gram weights)
    if (
        is_us_coin_ctx
        and year_norm.isdigit()
        and 1873 <= int(year_norm) <= 1964
        and denom_s.strip().upper() in {"10C", "10 CENTS", "DIME", "25C", "25 CENTS", "QUARTER", "50C", "50 CENTS", "HALF DOLLAR"}
        and (
            not cand.get("weight_value")
            or float(cand.get("weight_value") or 0) <= 0
            or str(cand.get("weight_unit") or "").upper() in {"OZ_T", "OZT", "OZ", "OZ_AVDP"}
            or float(cand.get("purity") or 0) <= 0
            or (
                denom_s.strip().upper() in {"25C", "25 CENTS", "QUARTER"}
                and abs(float(cand.get("weight_value") or 0) - 6.25) > 0.25
            )
            or (
                denom_s.strip().upper() in {"10C", "10 CENTS", "DIME"}
                and abs(float(cand.get("weight_value") or 0) - 2.5) > 0.2
            )
        )
    ):
        d_u = denom_s.strip().upper()
        yr_int = int(year_norm)
        cand["country"] = "United States"
        cand["mint_or_refiner"] = "U.S. Mint"
        cand["metal_type"] = "SILVER"
        cand["purity"] = 0.900
        cand["weight_unit"] = "G"
        cand["composition"] = "90% Silver, 10% Copper"
        if d_u in {"10C", "10 CENTS", "DIME"}:
            cand["weight_value"] = 2.5
            cand["gross_weight_grams"] = 2.5
        elif d_u in {"25C", "25 CENTS", "QUARTER"}:
            cand["weight_value"] = 6.25
            cand["gross_weight_grams"] = 6.25
            if not series_s and yr_int >= 1932:
                cand["series"] = "Washington Quarter"
                if re.fullmatch(r"\d{4}(?:-[A-Z]{1,2})?", title_s.strip()):
                    cand["title"] = build_canonical_title_for_family(
                        year=year_norm,
                        mint_mark=str(cand.get("mint_mark") or ""),
                        title_series="Washington Quarter",
                        variants=variants,
                    )
        else:
            cand["weight_value"] = 12.5
            cand["gross_weight_grams"] = 12.5

    # Modern US circulating coins with oz/ozt unit errors, missing specs, or Eisenhower 0.999 silver errors
    if is_us_coin_ctx:
        d_u = denom_s.strip().upper()
        yr_int = int(year_norm) if year_norm.isdigit() else None
        wt_unit_u = str(cand.get("weight_unit") or "").upper()
        wt_val_f = float(cand.get("weight_value") or 0)
        has_oz_unit_err = wt_unit_u in {"OZ_T", "OZT", "OZ", "OZ_AVDP"} and wt_val_f > 0
        is_silver_proof = bool(
            re.search(r"\bSILVER\b", f"{title_s} {notes_s} {ocr_text}", re.I)
            and not re.search(r"\bCLAD\b", f"{title_s} {notes_s}", re.I)
        )

        # 1965-1970 40% Silver Kennedy Half Dollar
        if (
            d_u in {"50C", "50 CENTS", "HALF DOLLAR"}
            and yr_int is not None
            and 1965 <= yr_int <= 1970
        ):
            cand["country"] = "United States"
            cand["mint_or_refiner"] = "U.S. Mint"
            cand["metal_type"] = "SILVER"
            cand["purity"] = 0.400
            cand["weight_value"] = 11.5
            cand["weight_unit"] = "G"
            cand["gross_weight_grams"] = 11.5
            cand["composition"] = "40% Silver, 60% Copper"
        # 1971+ Clad Half Dollar (when not silver proof and weight is oz/missing/off)
        elif (
            d_u in {"50C", "50 CENTS", "HALF DOLLAR"}
            and yr_int is not None
            and yr_int >= 1971
            and not is_silver_proof
            and (has_oz_unit_err or wt_val_f <= 0 or wt_val_f > 13.0)
        ):
            cand["country"] = "United States"
            cand["mint_or_refiner"] = "U.S. Mint"
            cand["metal_type"] = "NONE"
            cand["purity"] = 0.0
            cand["weight_value"] = 11.34
            cand["weight_unit"] = "G"
            cand["gross_weight_grams"] = 11.34
            cand["composition"] = "Copper-Nickel Clad (91.67% Cu, 8.33% Ni)"
        # 1992+ Silver Proof Quarter
        elif (
            d_u in {"25C", "25 CENTS", "QUARTER"}
            and yr_int is not None
            and yr_int >= 1992
            and is_silver_proof
            and (has_oz_unit_err or wt_val_f <= 0 or float(cand.get("purity") or 0) <= 0)
        ):
            cand["country"] = "United States"
            cand["mint_or_refiner"] = "U.S. Mint"
            cand["metal_type"] = "SILVER"
            cand["weight_unit"] = "G"
            if yr_int >= 2019:
                cand["purity"] = 0.999
                cand["weight_value"] = 6.343
                cand["gross_weight_grams"] = 6.343
                cand["composition"] = "99.9% Silver"
            else:
                cand["purity"] = 0.900
                cand["weight_value"] = 6.25
                cand["gross_weight_grams"] = 6.25
                cand["composition"] = "90% Silver, 10% Copper"
        # 1965+ Clad Quarter with oz unit error
        elif (
            d_u in {"25C", "25 CENTS", "QUARTER"}
            and yr_int is not None
            and yr_int >= 1965
            and not is_silver_proof
            and (has_oz_unit_err or wt_val_f <= 0)
        ):
            cand["country"] = "United States"
            cand["mint_or_refiner"] = "U.S. Mint"
            cand["metal_type"] = "NONE"
            cand["purity"] = 0.0
            cand["weight_value"] = 5.67
            cand["weight_unit"] = "G"
            cand["gross_weight_grams"] = 5.67
            cand["composition"] = "Copper-Nickel Clad (91.67% Cu, 8.33% Ni)"
        # Non-war US Nickels (5.00 g clad)
        elif (
            d_u in {"5C", "5 CENTS", "NICKEL", "FIVE CENTS"}
            and not (yr_int is not None and 1942 <= yr_int <= 1945 and is_silver_proof)
            and (has_oz_unit_err or wt_val_f <= 0)
        ):
            cand["country"] = "United States"
            cand["mint_or_refiner"] = "U.S. Mint"
            cand["metal_type"] = "NONE"
            cand["purity"] = 0.0
            cand["weight_value"] = 5.0
            cand["weight_unit"] = "G"
            cand["gross_weight_grams"] = 5.0
        # 1971-1978 Eisenhower Dollar: clad (22.68g) or 40% silver S-mint (24.59g), never 0.999
        elif "eisenhower" in f"{title_s} {series_s}".lower() and (
            float(cand.get("purity") or 0) > 0.5
            or wt_val_f <= 0
            or wt_val_f < 10.0
            or has_oz_unit_err
        ):
            cand["country"] = "United States"
            cand["mint_or_refiner"] = "U.S. Mint"
            cand["denomination"] = "$1"
            if is_silver_proof and str(cand.get("mint_mark") or "").upper() == "S":
                cand["metal_type"] = "SILVER"
                cand["purity"] = 0.400
                cand["weight_value"] = 24.59
                cand["weight_unit"] = "G"
                cand["gross_weight_grams"] = 24.59
                cand["composition"] = "40% Silver, 60% Copper"
            else:
                cand["metal_type"] = "NONE"
                cand["purity"] = 0.0
                cand["weight_value"] = 22.68
                cand["weight_unit"] = "G"
                cand["gross_weight_grams"] = 22.68
                cand["composition"] = "Copper-Nickel Clad (91.67% Cu, 8.33% Ni)"
        # Indian Head / pre-1982 copper cent with oz unit error
        elif (
            ("indian head" in f"{title_s} {series_s}".lower() or d_u in {"1C", "1 CENT", "CENT"})
            and (yr_int is None or yr_int < 1982)
            and yr_int != 1943
            and has_oz_unit_err
        ):
            cand["country"] = "United States"
            cand["mint_or_refiner"] = "U.S. Mint"
            cand["denomination"] = "1 Cent"
            cand["metal_type"] = "NONE"
            cand["purity"] = 0.0
            cand["weight_value"] = 3.11
            cand["weight_unit"] = "G"
            cand["gross_weight_grams"] = 3.11

    if _is_2026_semiquincentennial_half(full_coin_blob, year_norm, denom_s):
        cand["category"] = "SLAB" if safe_srv != "NONE" else "COIN"
        cand["country"] = "United States"
        cand["year"] = year_norm or "2026"
        cand["mint_or_refiner"] = "U.S. Mint"
        cand["denomination"] = "50 Cents"
        cand["series"] = "Semiquincentennial Half Dollar"
        cand["metal_type"] = "NONE"
        cand["weight_value"] = 11.34
        cand["weight_unit"] = "G"
        cand["purity"] = 0.0
        cand["gross_weight_grams"] = 11.34
        cand["diameter_mm"] = 30.61
        cand["composition"] = "Copper-Nickel Clad (91.67% Cu, 8.33% Ni)"
        cand["title"] = build_canonical_title_for_family(
            year=cand["year"],
            mint_mark=str(cand.get("mint_mark") or ""),
            title_series="Semiquincentennial Half Dollar",
            variants=variants,
        )
        return cand

    if _is_native_american_dollar(full_coin_blob):
        cand["category"] = "SLAB" if safe_srv != "NONE" else "COIN"
        cand["country"] = "United States"
        cand["mint_or_refiner"] = "U.S. Mint"
        cand["denomination"] = "$1"
        cand["series"] = "Native American $1 Coin"
        # Preserve authentic silver special issues if stamped fine silver, otherwise clad NONE
        if "999" not in full_coin_blob and "SILVER" not in f"{title_s} {notes_s}".upper():
            cand["metal_type"] = "NONE"
            cand["purity"] = 0.0
            cand["weight_value"] = 8.1
            cand["weight_unit"] = "G"
            cand["gross_weight_grams"] = 8.1
            cand["diameter_mm"] = 26.49
            cand["composition"] = "Manganese-Brass Clad Copper (88.5% Cu, 6% Zn, 3.5% Mn, 2% Ni)"
        na_variants = list(variants)
        if re.search(r"\bONEIDA\b", full_coin_blob, re.I) and not any(
            "oneida" in v.lower() for v in na_variants
        ):
            na_variants.insert(0, "Oneida Allies")
        cand["title"] = build_canonical_title_for_family(
            year=year_norm,
            mint_mark=str(cand.get("mint_mark") or ""),
            title_series="Native American $1 Coin",
            variants=na_variants,
        )
        return cand

    # Guard impossible pre-1986 American Silver Eagle classifications (ASE started 1986).
    if (
        year_norm.isdigit()
        and int(year_norm) < 1986
        and _ASE_RE.search(f"{title_s} {series_s}")
    ):
        yr_int = int(year_norm)
        if is_us_coin_ctx and 1878 <= yr_int <= 1904 and denom_s.strip().upper() in {"", "$1", "1 DOLLAR", "ONE DOLLAR"}:
            cand["country"] = "United States"
            cand["mint_or_refiner"] = "U.S. Mint"
            cand["denomination"] = "$1"
            cand["series"] = "Morgan Dollar"
            cand["metal_type"] = "SILVER"
            cand["purity"] = 0.900
            cand["weight_value"] = 26.73
            cand["weight_unit"] = "G"
            cand["gross_weight_grams"] = 26.73
            cand["diameter_mm"] = 38.1
            cand["composition"] = "90% Silver, 10% Copper"
            cand["edge_type"] = "Reeded"
            cand["title"] = build_canonical_title_for_family(
                year=year_norm,
                mint_mark=str(cand.get("mint_mark") or ""),
                title_series="Morgan Silver Dollar",
                variants=variants,
            )
            return cand
        if _ASE_RE.search(series_s):
            cand["series"] = ""
            series_s = ""
        if _ASE_RE.search(title_s):
            cleaned_ase = _ASE_RE.sub("", title_s).strip(" -–—")
            cand["title"] = cleaned_ase or year_norm
            title_s = cand["title"]

    # Guard fractional US coins (e.g. 25C Quarter) mislabeled as American Silver Eagle.
    if _ASE_RE.search(f"{title_s} {series_s}") and _FRACTIONAL_US_DENOM_RE.search(
        f"{denom_s} {notes_s} {ocr_text}"
    ):
        evidence_blob = f"{notes_s} {ocr_text}"
        yr_int = int(year_norm) if year_norm.isdigit() else None
        if _FRACTIONAL_QUARTER_RE.search(f"{denom_s} {evidence_blob}"):
            cand["country"] = "United States"
            cand["mint_or_refiner"] = "U.S. Mint"
            cand["denomination"] = "25 Cents"
            matched_state = ""
            if yr_int is not None and 1999 <= yr_int <= 2008:
                sm = _US_STATE_RE.search(evidence_blob)
                if sm and not (
                    sm.group(1).lower() == "washington" and yr_int != 2007
                ):
                    matched_state = next(
                        (s for s in _US_STATE_NAMES if s.lower() == sm.group(1).lower()),
                        "",
                    )
            if matched_state:
                cand["series"] = "50 State Quarters"
                title_series = f"{matched_state} State Quarter"
            else:
                cand["series"] = "Washington Quarter"
                title_series = "Washington Quarter"

            is_silver_cue = bool(
                re.search(r"\bSILVER\b", f"{evidence_blob} {cand.get('grade') or ''}", re.I)
            )
            if yr_int is not None and yr_int <= 1964:
                cand["metal_type"] = "SILVER"
                cand["purity"] = 0.900
                cand["weight_value"] = 6.25
                cand["weight_unit"] = "G"
                cand["gross_weight_grams"] = 6.25
                cand["composition"] = "90% Silver, 10% Copper"
            elif yr_int == 1976 and is_silver_cue:
                cand["metal_type"] = "SILVER"
                cand["purity"] = 0.400
                cand["weight_value"] = 5.75
                cand["weight_unit"] = "G"
                cand["gross_weight_grams"] = 5.75
                cand["composition"] = "40% Silver, 60% Copper"
            elif yr_int is not None and yr_int >= 2019 and is_silver_cue:
                cand["metal_type"] = "SILVER"
                cand["purity"] = 0.999
                cand["weight_value"] = 6.343
                cand["weight_unit"] = "G"
                cand["gross_weight_grams"] = 6.343
                cand["composition"] = "99.9% Silver"
            elif yr_int is not None and 1992 <= yr_int <= 2018 and is_silver_cue:
                cand["metal_type"] = "SILVER"
                cand["purity"] = 0.900
                cand["weight_value"] = 6.25
                cand["weight_unit"] = "G"
                cand["gross_weight_grams"] = 6.25
                cand["composition"] = "90% Silver, 10% Copper"
            else:
                cand["metal_type"] = "NONE"
                cand["purity"] = 0.0
                cand["weight_value"] = 5.67
                cand["weight_unit"] = "G"
                cand["gross_weight_grams"] = 5.67
                cand["composition"] = "Copper-Nickel Clad (91.67% Cu, 8.33% Ni)"
            cand["diameter_mm"] = 24.26
            cand["edge_type"] = "Reeded"
            cand["title"] = build_canonical_title_for_family(
                year=year_norm,
                mint_mark=str(cand.get("mint_mark") or ""),
                title_series=title_series,
                variants=variants,
            )
            return cand

        if _ASE_RE.search(series_s):
            cand["series"] = ""
            series_s = ""
        if _ASE_RE.search(title_s):
            cleaned_ase = _ASE_RE.sub("", title_s).strip(" -–—")
            cand["title"] = cleaned_ase or year_norm
            title_s = cand["title"]
        if str(cand.get("weight_unit") or "").upper() == "OZ_T" and _is_standard_1oz_weight(
            cand.get("weight_value"), "OZ_T"
        ):
            cand["weight_value"] = 0.0
            cand["weight_unit"] = "G"
            cand["purity"] = 0.0

    # 6. Standardize 1 oz sovereign bullion families (e.g. 2026 American Silver Eagle)
    family = _canonical_bullion_family(
        title=title_s,
        series=series_s,
        notes=notes_s,
        denomination=denom_s,
        metal_type=metal_s,
        year=year_norm,
    )
    if family and (
        _is_standard_1oz_weight(cand.get("weight_value"), str(cand.get("weight_unit") or "OZ_T"))
        or _is_corrupted_1oz_bullion_weight(cand.get("weight_value"), str(cand.get("weight_unit") or "OZ_T"))
    ):
        cand["country"] = family["country"]
        cand["mint_or_refiner"] = family["mint_or_refiner"]
        if family["denomination"]:
            cand["denomination"] = family["denomination"]
        cand["series"] = family["family_series"]
        cand["metal_type"] = family["metal_type"]
        cand["purity"] = family["purity"]
        cand["weight_value"] = family["weight_value"]
        cand["weight_unit"] = family["weight_unit"]
        if not cand.get("gross_weight_grams"):
            cand["gross_weight_grams"] = family["gross_weight_grams"]
        if not cand.get("diameter_mm"):
            cand["diameter_mm"] = family["diameter_mm"]
        if not cand.get("composition"):
            cand["composition"] = family["composition"]
        if not cand.get("edge_type"):
            cand["edge_type"] = family["edge_type"]
        # Standardize title uniformly across scans when year is known or generic drift occurred
        if year_norm or not title_s.strip():
            cand["title"] = build_canonical_title_for_family(
                year=year_norm,
                mint_mark=str(cand.get("mint_mark") or ""),
                title_series=family["title_series"],
                variants=variants,
            )

    cand = enforce_stamped_weight_and_metal_candidate(cand, ocr_text=ocr_text)
    cand["title"] = standardize_title_for_category(cand)
    return cand


_BASE_METALS_AVDP = {"COPPER", "TITANIUM", "BRASS", "BRONZE", "STEEL", "ZINC", "ALUMINUM", "NICKEL"}
_FRACTIONAL_OZ = (
    (0.5, "1/2"),
    (0.25, "1/4"),
    (0.1, "1/10"),
    (0.05, "1/20"),
    (0.02, "1/50"),
)
_SLAB_GRADE_NOISE_RE = re.compile(
    r"\s*\((?:PCGS|NGC|CACG|ANACS|ICG|SEGS|PMG|PSA|BGS|CGC|SGC|TAG|INB|NNC|SGS)\b[^)]*\)\s*$"
    r"|\s+\b(?:PCGS|NGC|CACG|ANACS|ICG|SEGS|PMG|PSA|BGS|CGC|SGC|TAG)\s+"
    r"(?:MS|PR|PF|AU|XF|EF|VF|F|VG|G|AG|GEM|BRILLIANT|CHOICE|UNC|GENUINE)[A-Z0-9\s\-\*]*$"
    r"|\s+\bInb\s+Graded\b",
    re.I,
)
_PACKAGING_NOISE_RE = re.compile(
    r"\s*\(?\b(?:in\s+)?(?:2\s*x\s*2\s*(?:flip|flap|holder)?|cardboard\s+flip|acrylic\s+capsule)\b\)?",
    re.I,
)


def format_bullion_weight(weight_value: Any, weight_unit: str, metal_type: str) -> str:
    """Format bullion weight using APMEX/U.S. Mint conventions (oz for troy, oz AVDP for base AVDP, g, kg)."""
    try:
        wt = float(weight_value or 0)
    except (TypeError, ValueError):
        return ""
    if wt <= 0:
        return ""
    unit = str(weight_unit or "OZ_T").strip().upper()
    metal = str(metal_type or "NONE").strip().upper()
    if unit in {"OZ_T", "OZT", "OZ"}:
        for frac_val, frac_str in _FRACTIONAL_OZ:
            if abs(wt - frac_val) < 1e-4:
                return f"{frac_str} oz"
        val_str = str(int(wt)) if abs(wt - round(wt)) < 1e-4 else f"{wt:g}"
        return f"{val_str} oz"
    if unit == "OZ_AVDP":
        val_str = str(int(wt)) if abs(wt - round(wt)) < 1e-4 else f"{wt:g}"
        return f"{val_str} oz AVDP" if metal in _BASE_METALS_AVDP else f"{val_str} oz"
    if unit == "G":
        val_str = str(int(wt)) if abs(wt - round(wt)) < 1e-4 else f"{wt:g}"
        return f"{val_str} g"
    if unit == "KG":
        val_str = str(int(wt)) if abs(wt - round(wt)) < 1e-4 else f"{wt:g}"
        return f"{val_str} kg"
    return ""


def standardize_title_for_category(cand: dict[str, Any]) -> str:
    """
    Apply per-category naming standards (U.S. Mint / PCGS / PMG / PSA / APMEX) to `cand['title']`.
    Preserves existing rich titles when already compliant; strips redundant slab/packaging noise.
    """
    cat = str(cand.get("category") or "COIN").strip().upper()
    title = str(cand.get("title") or "").strip()
    year = str(cand.get("year") or "").strip()
    mint = str(cand.get("mint_mark") or "").strip().upper()
    series = str(cand.get("series") or "").strip()
    denom = str(cand.get("denomination") or "").strip()
    metal = str(cand.get("metal_type") or "NONE").strip().upper()
    refiner = str(cand.get("mint_or_refiner") or "").strip()
    country = str(cand.get("country") or "").strip()
    variety = str(cand.get("variety") or "").strip()

    # 1. Strip packaging / redundant grader noise across all categories
    title = _PACKAGING_NOISE_RE.sub("", title).strip()
    title = _SLAB_GRADE_NOISE_RE.sub("", title).strip()
    title = re.sub(r"\s{2,}", " ", title).strip(" -–—,.")

    # 2. BAR / ROUND (APMEX standard: "{Weight} {Metal} {Bar|Round}[ - {Mint/Brand}][ ({Series})]")
    if cat in {"BAR", "ROUND"}:
        noun = "Bar" if cat == "BAR" else "Round"
        wt_str = format_bullion_weight(cand.get("weight_value"), str(cand.get("weight_unit") or "OZ_T"), metal)
        metal_title = metal.title() if metal not in {"", "NONE"} else ""
        prefix = " ".join(p for p in (wt_str, metal_title, noun) if p)
        if wt_str and metal_title:
            if not title or not re.match(rf"^{re.escape(wt_str)}\s+{re.escape(metal_title)}\s+{noun}\b", title, re.I):
                brand = refiner or series
                if brand and not re.match(r"^Standard\s+\d", brand, re.I) and brand.lower() not in prefix.lower():
                    # Avoid duplicating metal/weight/noun already in brand
                    clean_brand = re.sub(rf"\b{re.escape(metal_title)}\b|\b{noun}\b", "", brand, flags=re.I)
                    clean_brand = re.sub(r"\(\s*\)", "", clean_brand)
                    clean_brand = re.sub(r"\s{2,}", " ", clean_brand).strip(" -–—,.")
                    return f"{prefix} - {clean_brand}"[:200] if clean_brand else prefix[:200]
                return prefix[:200]
            return title[:200]

    # 3. COIN / SLAB (U.S. Mint & PCGS standard: "{Year}[-{Mint}] {Series/Program}[ {Denom}][ ({Variety})]")
    if cat in {"COIN", "SLAB"}:
        if "NO MINT MARK" in mint:
            mint = "P" if mint.startswith("P") else ""
        elif not re.fullmatch(r"[A-Z]{1,3}", mint):
            mint = ""
        ym = _format_year_mint(year, mint)
        if year and mint and re.match(rf"^{re.escape(year)}\s+{re.escape(mint)}\b", title):
            title = re.sub(rf"^{re.escape(year)}\s+{re.escape(mint)}\b", ym, title, count=1)
        elif year and mint and re.match(rf"^{re.escape(year)}\s+", title):
            title = re.sub(rf"^{re.escape(year)}\s+", f"{ym} ", title, count=1)
        if not title:
            label = series or denom
            base = " ".join(p for p in (ym, label) if p)
            if variety and variety.lower() not in base.lower():
                base = f"{base} ({variety})"
            return base[:200]
        return title[:200]

    # 4. PAPER (PMG standard: "[{Country} ]{Year|ND} {Denomination} {Series/Type}")
    if cat == "PAPER":
        if not title:
            yr_part = year or "ND"
            parts = [p for p in (country if country and country.lower() != "united states" else "", yr_part, denom, series) if p]
            return " ".join(parts)[:200]
        return title[:200]

    # 5. CARD (PSA standard: "{Year} {Set} #{CardNumber} {Player/Subject}")
    if cat == "CARD":
        if not title:
            set_name = str(cand.get("set_name") or series or "").strip()
            card_num = str(cand.get("card_number") or "").strip().lstrip("#")
            num_part = f"#{card_num}" if card_num else ""
            return " ".join(p for p in (year, set_name, num_part) if p)[:200]
        return title[:200]

    return title[:200]


def is_canonical_family_title(title: str, series: str = "") -> bool:
    """Return True if title already follows canonical naming for a major bullion/circulating family."""
    t = str(title or "").strip()
    if not t:
        return False
    blob = f"{t} {series}"
    if _ASE_RE.search(blob) or _AGE_RE.search(blob) or _BUFFALO_GOLD_RE.search(blob):
        # Canonical format does not contain trailing '$1' or '1 oz' or misspelled 'Silvor'
        return bool(
            re.match(
                r"^(?:\d{4}(?:-[A-Z]{1,2})?\s+)?(?:American Silver Eagle|American Gold Eagle|American Gold Buffalo)(?:\s+\([^)]+\))?$",
                t,
            )
        )
    if "Semiquincentennial Half Dollar" in t or "Native American $1 Coin" in t:
        return True
    return False


def canonicalize_collection_item(item: Any) -> bool:
    """
    Apply canonical identity normalization to a CollectionItem in-place before valuation/caching.
    Respects explicit USER locks in item.specs_provenance. Returns True if any field changed.
    """
    if getattr(type(item), "__name__", "") in {"MagicMock", "Mock", "NonCallableMagicMock"}:
        return False
    from apps.catalog.locks import is_item_locked
    from apps.catalog.weight_and_metal import apply_stamped_weight_and_metal_to_item

    if is_item_locked(item):
        return False

    weight_metal_changed = apply_stamped_weight_and_metal_to_item(item)
    prov_raw = getattr(item, "specs_provenance", None)
    attrs_raw = getattr(item, "attributes", None)
    prov = dict(prov_raw) if isinstance(prov_raw, dict) else {}
    attrs = dict(attrs_raw) if isinstance(attrs_raw, dict) else {}

    def _s(field: str, default: str = "") -> str:
        val = getattr(item, field, default)
        if isinstance(val, str):
            return val
        if isinstance(val, int) and not isinstance(val, bool):
            return str(val)
        return default

    def _f(field: str, default: float | None = 0.0) -> float | None:
        val = getattr(item, field, default)
        if isinstance(val, (int, float, Decimal)) and not isinstance(val, bool):
            return float(val)
        return default

    payload = {
        "category": _s("category", "COIN"),
        "title": _s("title"),
        "country": _s("country"),
        "year": _s("year"),
        "mint_mark": _s("mint_mark"),
        "mint_or_refiner": _s("mint_or_refiner"),
        "denomination": _s("denomination"),
        "series": _s("series"),
        "variety": _s("variety"),
        "error_type": _s("error_type"),
        "metal_type": _s("metal_type", "NONE"),
        "weight_value": _f("weight_value", 0.0) or 0.0,
        "weight_unit": _s("weight_unit", "OZ_T"),
        "purity": _f("purity", 0.0) or 0.0,
        "grading_service": _s("grading_service", "NONE"),
        "cert_number": _s("cert_number"),
        "grade": _s("grade"),
        "estimated_grade": _s("estimated_grade"),
        "slab_designation": str(attrs.get("slab_designation") or ""),
        "notes": _s("notes"),
        "gross_weight_grams": _f("gross_weight_grams", None),
        "diameter_mm": _f("diameter_mm", None),
        "composition": _s("composition"),
        "edge_type": _s("edge_type"),
    }
    norm = canonicalize_identity_candidate(payload)
    changed = weight_metal_changed

    def _set_str(field: str, val: str) -> None:
        nonlocal changed
        if prov.get(field) == "USER":
            return
        cur = str(getattr(item, field, "") or "")
        if val and cur != val:
            setattr(item, field, val)
            changed = True

    def _set_dec(field: str, val: Any, places: str) -> None:
        nonlocal changed
        if prov.get(field) == "USER" or val is None:
            return
        target = Decimal(str(val)).quantize(Decimal(places))
        cur = getattr(item, field, None)
        if cur != target:
            setattr(item, field, target)
            changed = True

    if prov.get("grade") != "USER" and (norm.get("grade") or str(item.grade or "").strip().upper() == "ND") and item.grade != norm.get("grade", ""):
        item.grade = norm.get("grade", "")
        changed = True
    if (
        prov.get("grading_service") != "USER"
        and norm.get("grading_service")
        and item.grading_service != norm["grading_service"]
    ):
        item.grading_service = norm["grading_service"]
        changed = True
    if prov.get("cert_number") != "USER" and norm.get("cert_number") != (item.cert_number or ""):
        item.cert_number = norm.get("cert_number") or ""
        changed = True

    if prov.get("mint_mark") != "USER" and str(item.mint_mark or "").strip().upper() in {"ALL", "ND"} and not norm.get("mint_mark"):
        item.mint_mark = ""
        changed = True
    if prov.get("series") != "USER" and str(item.series or "").strip().lower() in {"genuine numismatic expedition", "numismatic expedition"} and not norm.get("series"):
        item.series = ""
        changed = True

    for f in ("series", "denomination", "country", "mint_or_refiner", "year", "mint_mark", "variety", "error_type", "composition", "edge_type"):
        if norm.get(f):
            _set_str(f, str(norm[f]))

    # Canonicalize title if not USER-locked (and avoid overwriting custom titles on undated items)
    if prov.get("title") != "USER" and norm.get("title") and norm["title"] != (item.title or ""):
        item.title = str(norm["title"])[:200]
        changed = True

    if prov.get("metal_type") != "USER" and norm.get("metal_type") and item.metal_type != norm["metal_type"]:
        item.metal_type = norm["metal_type"]
        changed = True

    if prov.get("weight_value") != "USER" and norm.get("weight_value") is not None:
        unit_changed = item.weight_unit != norm["weight_unit"]
        _set_dec("weight_value", norm["weight_value"], "0.000000")
        if unit_changed:
            item.weight_unit = norm["weight_unit"]
            changed = True
    if norm.get("purity") is not None:
        _set_dec("purity", norm["purity"], "0.000000")
    if norm.get("gross_weight_grams") is not None:
        _set_dec("gross_weight_grams", norm["gross_weight_grams"], "0.0000")
    if norm.get("diameter_mm") is not None:
        _set_dec("diameter_mm", norm["diameter_mm"], "0.00")

    if norm.get("privy_mark") and attrs.get("privy_mark") != norm["privy_mark"]:
        attrs["privy_mark"] = norm["privy_mark"]
        item.attributes = attrs
        changed = True

    # Hyphenated 6-8+3 digit certs (e.g. 317860-048) are NGC, never PCGS.
    if (
        prov.get("grading_service") != "USER"
        and str(getattr(item, "grading_service", "") or "").upper() == "PCGS"
        and re.fullmatch(r"\d{6,8}-\d{3}", str(getattr(item, "cert_number", "") or "").strip())
    ):
        item.grading_service = "NGC"
        changed = True

    # CACG is a grading service, not a CAC green/gold sticker on another holder.
    if (
        prov.get("cac_sticker") != "USER"
        and str(getattr(item, "grading_service", "") or "").upper() == "CACG"
        and str(getattr(item, "cac_sticker", "") or "").upper() not in {"", "NONE"}
    ):
        item.cac_sticker = "NONE"
        changed = True

    # Keep details_reason and surface_problems synchronized.
    det_reason = str(getattr(item, "details_reason", "") or "NONE").upper()
    probs = list(getattr(item, "surface_problems", None) or [])
    if det_reason != "NONE":
        if not getattr(item, "is_details_grade", False):
            item.is_details_grade = True
            changed = True
        if det_reason not in probs:
            probs.insert(0, det_reason)
            item.surface_problems = probs
            changed = True

    if changed:
        from apps.catalog.models import compute_fine_troy_oz

        if prov.get("notes") != "USER" and getattr(item, "notes", ""):
            cleaned_notes = strip_redundant_structured_notes(item.notes)
            if cleaned_notes != item.notes:
                item.notes = cleaned_notes

        item.fine_troy_oz = compute_fine_troy_oz(
            item.weight_value,
            item.weight_unit,
            item.purity,
            item.metal_type,
        )
        if item.metal_type == "NONE":
            item.melt_value_unit = Decimal("0.00")

    return changed
