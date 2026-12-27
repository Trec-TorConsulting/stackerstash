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
    "argor": ("argor_heraeus", "Argor-Heraeus", "LBMA_GD", "0.9999"),
    "heraeus": ("argor_heraeus", "Argor-Heraeus", "LBMA_GD", "0.9999"),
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


def _normalize_accreditation(raw: str) -> str:
    txt = (raw or "").upper()
    if "LBMA" in txt and "ASSOCIATE" not in txt:
        return "LBMA_GD"
    if "SOVEREIGN" in txt or "ROYAL" in txt or "PERTH" in txt or "US MINT" in txt:
        return "SOVEREIGN"
    if "BOUTIQUE" in txt or "PRIVATE" in txt or "ASSOCIATE" in txt:
        return "BOUTIQUE"
    return "NONE"


@lru_cache(maxsize=1)
def load_refiner_rows() -> list[dict[str, str]]:
    path = _CANON_REFINERS_PATH if _CANON_REFINERS_PATH.exists() else _FALLBACK_REFINERS_PATH
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def lookup_refiner_stamp(text: str) -> dict[str, Any] | None:
    """Normalize an OCR bar stamp into refiner_id, accreditation, purity, and dimensions."""
    lower = (text or "").strip().lower()
    if not lower:
        return None
    for alias, (ref_id, canonical, accred, default_purity) in _REFINER_ALIASES.items():
        if alias in lower:
            purity = default_purity
            if "999.9" in lower or ".9999" in lower:
                purity = "0.9999"
            elif "999" in lower:
                purity = "0.999"
            elif "995" in lower:
                purity = "0.995"
            dims = ""
            m_wt = re.search(r"\b(1\s*g|5\s*g|10\s*g|20\s*g|50\s*g|100\s*g|1\s*oz|1\s*kg)\b", lower)
            wt_tok = m_wt.group(1).replace(" ", "") if m_wt else ""
            for row in load_refiner_rows():
                rname = (row.get("refiner_name") or "").lower()
                if alias in rname:
                    rwt = f"{row.get('weight_value', '').rstrip('.0')}{(row.get('weight_unit') or '').lower().replace('ozt', 'oz')}"
                    if not wt_tok or wt_tok == rwt:
                        dims = row.get("dimensions_mm") or ""
                        break
            return {
                "refiner_id": ref_id,
                "canonical_name": canonical,
                "refiner_accreditation": accred,
                "standard_purity": purity,
                "bar_dimensions_mm": dims,
            }
    return None
