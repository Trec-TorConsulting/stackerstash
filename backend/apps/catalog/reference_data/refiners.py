"""LBMA Good Delivery, sovereign mint, and boutique bullion refiner registry helper."""

from __future__ import annotations

import csv
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

_CANON_REFINERS_PATH = Path(__file__).resolve().parents[4] / "data" / "corpus" / "bullion_refiners.csv"
_FALLBACK_REFINERS_PATH = Path(__file__).resolve().parent / "bullion_refiners.csv"

_REFINER_ALIASES: dict[str, tuple[str, str, str, str]] = {
    "pamp": ("pamp_suisse", "PAMP Suisse", "LBMA_GD", "0.9999"),
    "valcambi": ("valcambi", "Valcambi Suisse", "LBMA_GD", "0.9999"),
    "perth mint": ("perth_mint", "Perth Mint", "SOVEREIGN", "0.9999"),
    "argor-heraeus": ("argor_heraeus", "Argor-Heraeus", "LBMA_GD", "0.9999"),
    "argor heraeus": ("argor_heraeus", "Argor-Heraeus", "LBMA_GD", "0.9999"),
    "argor": ("argor_heraeus", "Argor-Heraeus", "LBMA_GD", "0.9999"),
    "heraeus": ("heraeus", "Heraeus", "LBMA_GD", "0.9999"),
    "metalor": ("metalor", "Metalor", "LBMA_GD", "0.9999"),
    "royal canadian": ("rcm", "Royal Canadian Mint", "SOVEREIGN", "0.9999"),
    "credit suisse": ("credit_suisse", "Credit Suisse", "LBMA_GD", "0.9999"),
    "engelhard": ("engelhard", "Engelhard", "BOUTIQUE", "0.999"),
    "johnson matthey": ("johnson_matthey", "Johnson Matthey", "BOUTIQUE", "0.999"),
    "geiger": ("geiger_edelmetalle", "Geiger Edelmetalle", "BOUTIQUE", "0.999"),
    "sunshine": ("sunshine_minting", "Sunshine Minting", "BOUTIQUE", "0.999"),
    "scottsdale": ("scottsdale_mint", "Scottsdale Mint", "BOUTIQUE", "0.999"),
    "asahi": ("asahi_refining", "Asahi Refining", "LBMA_GD", "0.999"),
}
_SORTED_REFINER_ALIASES = tuple(
    sorted(_REFINER_ALIASES.items(), key=lambda kv: len(kv[0]), reverse=True)
)


def _match_alias_word(alias: str, text: str) -> bool:
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", text))


def _normalize_accreditation(raw: str) -> str:
    txt = (raw or "").upper()
    if any(tok in txt for tok in ("FORMER", "HISTORICAL", "DELISTED", "LEGACY", "DECOMMISSIONED", "SOLD TO", "INACTIVE")):
        return "FORMER_LBMA" if "LBMA" in txt else "FORMER"
    if "LBMA" in txt and "ASSOCIATE" not in txt:
        return "LBMA_GD"
    if "SOVEREIGN" in txt or "ROYAL" in txt or "PERTH" in txt or "US MINT" in txt:
        return "SOVEREIGN"
    if "BOUTIQUE" in txt or "PRIVATE" in txt or "ASSOCIATE" in txt:
        return "BOUTIQUE"
    return "NONE"


@lru_cache(maxsize=1)
def _load_compiled_refiner_index() -> list[dict[str, Any]]:
    path = _CANON_REFINERS_PATH if _CANON_REFINERS_PATH.exists() else _FALLBACK_REFINERS_PATH
    if not path.exists():
        return []
    compiled: list[dict[str, Any]] = []
    with path.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            rname = (row.get("refiner_name") or "").lower()
            brand_root = re.sub(r"[()]", " ", rname).strip()
            brand_root_clean = re.sub(r"\s+", " ", brand_root)
            brand_toks = tuple(
                t
                for t in re.split(r"[\s/-]+", brand_root_clean)
                if len(t) >= 5 and t not in ("metal", "precious", "refining", "silver", "gold", "copper")
            )
            kws = tuple(k.strip().lower() for k in re.split(r"[,;|]+", row.get("ocr_keywords") or "") if len(k.strip()) >= 3)
            compiled.append(
                {
                    "row": row,
                    "brand_root_clean": brand_root_clean,
                    "brand_toks": brand_toks,
                    "kws": kws,
                    "ptype": (row.get("product_type") or "").lower(),
                    "row_metal": (row.get("metal") or "").lower(),
                    "row_grams": _row_to_grams(row),
                }
            )
    return compiled


@lru_cache(maxsize=1)
def load_refiner_rows() -> list[dict[str, str]]:
    return [entry["row"] for entry in _load_compiled_refiner_index()]


def _parse_weight_tokens(text: str) -> tuple[float | None, str]:
    lower = (text or "").lower()
    # Evaluate fractional weights FIRST so "1/10 oz" never parses as "10 oz".
    m_frac = re.search(r"(?<![/\d.])(\d+)\s*/\s*(\d+)\s*(?:troy\s*)?(oz\s*avdp|ozt|oz|ounce|g|gram|grams|grain|grains|gr)\b", lower)
    if m_frac:
        num, den = float(m_frac.group(1)), float(m_frac.group(2))
        unit_raw = m_frac.group(3).replace(" ", "")
        if den > 0:
            val = num / den
            if unit_raw in ("grain", "grains", "gr"):
                return (val * 0.06479891, "g")
            if unit_raw in ("g", "gram", "grams"):
                return (val, "g")
            if "avdp" in unit_raw:
                return (val, "oz avdp")
            return (val, "ozt")
    m = re.search(r"(?<![/\d.])(\d+(?:\.\d+)?)\s*(kg|kilo|g|gram|grams|grain|grains|gr|oz\s*avdp|ozt|oz|troy\s*oz)\b", lower)
    if not m:
        return (None, "")
    val = float(m.group(1))
    unit_raw = m.group(2).replace(" ", "")
    if unit_raw in ("grain", "grains", "gr"):
        return (val * 0.06479891, "g")
    if unit_raw in ("kg", "kilo"):
        return (val * 1000.0, "g")
    if unit_raw in ("g", "gram", "grams"):
        return (val, "g")
    if "avdp" in unit_raw:
        return (val, "oz avdp")
    return (val, "ozt")


def _row_to_grams(row: dict[str, str]) -> float | None:
    try:
        wv = float(row.get("weight_value") or 0)
    except (TypeError, ValueError):
        return None
    if wv <= 0:
        return None
    wu = (row.get("weight_unit") or "").lower().strip()
    if wu == "kg":
        return wv * 1000.0
    if wu == "g":
        return wv
    if "avdp" in wu:
        return wv * 28.349523125
    return wv * 31.1034768


def lookup_refiner_stamp(text: str) -> dict[str, Any] | None:
    """Dynamically normalize an OCR/title bar stamp across ALL rows of bullion_refiners.csv."""
    lower = (text or "").strip().lower()
    if not lower:
        return None

    wt_val, wt_unit = _parse_weight_tokens(lower)
    target_g: float | None = None
    if wt_val is not None:
        if wt_unit == "g":
            target_g = wt_val
        elif wt_unit == "oz avdp":
            target_g = wt_val * 28.349523125
        else:
            target_g = wt_val * 31.1034768

    detected_metal = ""
    for mtok in ("titanium", "copper", "platinum", "palladium", "gold", "silver"):
        if mtok in lower:
            detected_metal = mtok
            break

    # 1. Score ALL CSV rows dynamically using pre-tokenized in-memory index
    best_row: dict[str, str] | None = None
    best_score = 0.0
    for entry in _load_compiled_refiner_index():
        brand_root_clean = entry["brand_root_clean"]
        brand_toks = entry["brand_toks"]
        kws = entry["kws"]
        ptype = entry["ptype"]
        score = 0.0

        # Direct brand/refiner name match (keep parenthetical descriptors like Titanium/Copper)
        if brand_root_clean and len(brand_root_clean) >= 4 and brand_root_clean in lower:
            score += 6.0
        elif brand_toks and any(t in lower for t in brand_toks):
            score += 4.5

        kw_hits = sum(1 for kw in kws if kw in lower)
        score += min(kw_hits * 1.4, 5.6)

        if score < 4.0:
            continue

        row_metal = entry["row_metal"]
        if detected_metal and row_metal:
            if detected_metal in row_metal:
                score += 2.0
            else:
                score -= 2.5

        rg = entry["row_grams"]
        if target_g is not None and rg is not None and rg > 0:
            rel_diff = abs(rg - target_g) / max(rg, target_g)
            if rel_diff <= 0.06:
                score += 3.0
            elif rel_diff <= 0.20:
                score += 0.5
            else:
                score -= 1.0

        if ptype and any(tok in lower for tok in ("square", "combbar", "combibar", "assay")):
            if any(tok in ptype for tok in ("square", "combibar", "assay")):
                score += 1.0

        if score > best_score:
            best_score = score
            best_row = entry["row"]

    if best_row is not None and best_score >= 5.0:
        purity = (best_row.get("purity") or "0.999").strip()
        if "999.9" in lower or ".9999" in lower:
            purity = "0.9999"
        # Preserve canonical alias refiner_id when matched, without clobbering row accreditation
        canon_rid = (best_row.get("refiner_id") or "").lower().replace("-", "_")
        accred = _normalize_accreditation(best_row.get("accreditation") or "")
        canon_name = best_row.get("refiner_name") or ""
        best_rname_l = canon_name.lower()
        # Match user input text first so "Heraeus" does not collapse into "Argor-Heraeus"
        # just because a combined assay-card CSV row lists both names.
        matched_alias = False
        for alias, (a_rid, a_canon, a_accred, _a_pur) in _SORTED_REFINER_ALIASES:
            if _match_alias_word(alias, lower):
                canon_rid = a_rid
                canon_name = a_canon
                if accred == "NONE":
                    accred = a_accred
                matched_alias = True
                break
        if not matched_alias:
            for alias, (a_rid, a_canon, a_accred, _a_pur) in _SORTED_REFINER_ALIASES:
                if _match_alias_word(alias, best_rname_l):
                    canon_rid = a_rid
                    canon_name = a_canon
                    if accred == "NONE":
                        accred = a_accred
                    break
        return {
            "refiner_id": canon_rid,
            "canonical_name": canon_name,
            "refiner_accreditation": accred,
            "standard_purity": purity,
            "bar_dimensions_mm": best_row.get("dimensions_mm") or "",
        }

    # 2. Fallback to concise known aliases (longest-first word-boundary matching)
    for alias, (ref_id, canonical, accred, default_purity) in _SORTED_REFINER_ALIASES:
        if _match_alias_word(alias, lower):
            purity = "0.9999" if ("999.9" in lower or ".9999" in lower) else ("0.999" if "999" in lower else default_purity)
            return {
                "refiner_id": ref_id,
                "canonical_name": canonical,
                "refiner_accreditation": accred,
                "standard_purity": purity,
                "bar_dimensions_mm": "",
            }
    return None
