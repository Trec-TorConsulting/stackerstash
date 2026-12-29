"""Trading card reference: open-feed normalizers, OCR set/number extraction, 5-grader standards, and storage dims."""

from __future__ import annotations

import re
from typing import Any

_GAME_ALIASES: dict[str, str] = {
    "POKEMON": "POKEMON",
    "POKÉMON": "POKEMON",
    "PKM": "POKEMON",
    "MTG": "MAGIC",
    "MAGIC": "MAGIC",
    "MAGIC: THE GATHERING": "MAGIC",
    "YGO": "YUGIOH",
    "YU-GI-OH!": "YUGIOH",
    "YUGIOH": "YUGIOH",
}

# Published grading centering standards for the 5 major trading-card graders.
CARD_GRADER_STANDARDS: dict[str, dict[str, Any]] = {
    "PSA": {"top_grade": "10 (Gem Mint)", "front_centering_max": "55/45", "back_centering_max": "75/25", "cert_regex": r"^\d{7,10}$"},
    "BGS": {"top_grade": "10 (Black Label)", "front_centering_max": "50/50", "back_centering_max": "50/50", "cert_regex": r"^\d{8,10}$"},
    "CGC": {"top_grade": "10 (Pristine)", "front_centering_max": "50/50", "back_centering_max": "50/50", "cert_regex": r"^\d{10}$"},
    "SGC": {"top_grade": "10 (Pristine Gold)", "front_centering_max": "50/50", "back_centering_max": "50/50", "cert_regex": r"^\d{7,8}$"},
    "TAG": {"top_grade": "10 (Pristine)", "front_centering_max": "55/45", "back_centering_max": "60/40", "cert_regex": r"^[A-Z0-9]{6,12}$"},
}

CARD_FORMAT_DIMENSIONS: dict[str, dict[str, Any]] = {
    "STANDARD": {"width_mm": 63.5, "height_mm": 88.9, "typical_pt": 35},
    "JAPANESE": {"width_mm": 59.0, "height_mm": 86.0, "typical_pt": 35},
    "VINTAGE_1952_TOPPS": {"width_mm": 66.7, "height_mm": 95.3, "typical_pt": 35},
    "RELIC_THICK": {"width_mm": 63.5, "height_mm": 88.9, "typical_pt": 130},
}

CARD_ERROR_AND_ALTERATION_CHECKS: dict[str, str] = {
    "TRIMMING": "Check edges against known true card dimensions for shaved borders.",
    "RECOLORED": "Inspect borders under UV/magnification for marker or ink touch-up.",
    "MISCUT": "Check for alignment dots or portions of an adjacent card on the border.",
    "ROSETTE_FAKE": "Inspect halftone print dot pattern under loupe for inkjet/offset reproduction.",
}

_SET_NUM_SLASH_RE = re.compile(r"\b([A-Z]{1,6}\d{0,3})?\s*#?(\d{1,4})\s*/\s*(\d{1,4})\b", re.I)
_YGO_CODE_RE = re.compile(r"\b([A-Z0-9]{3,5})-([A-Z]{2}\d{3}|\d{3})\b")


def normalize_game_identifier(raw: str) -> str:
    key = (raw or "").strip().upper()
    return _GAME_ALIASES.get(key, key)


def normalize_tcgdex_card(raw: dict[str, Any]) -> dict[str, Any]:
    set_info = raw.get("set") if isinstance(raw.get("set"), dict) else {}
    return {
        "game": "POKEMON",
        "external_id": str(raw.get("id") or ""),
        "set_code": str(set_info.get("id") or ""),
        "set_name": str(set_info.get("name") or ""),
        "card_number": str(raw.get("localId") or ""),
        "card_name": str(raw.get("name") or ""),
        "language": str(raw.get("language") or "en"),
        "source": "TCGDEX_PUBLIC",
    }


def normalize_scryfall_card(raw: dict[str, Any]) -> dict[str, Any]:
    return {
        "game": "MAGIC",
        "external_id": str(raw.get("id") or ""),
        "set_code": str(raw.get("set") or "").upper(),
        "set_name": str(raw.get("set_name") or ""),
        "card_number": str(raw.get("collector_number") or ""),
        "card_name": str(raw.get("name") or ""),
        "language": str(raw.get("lang") or "en"),
        "source": "SCRYFALL_PUBLIC",
    }


def normalize_ygoprodeck_card(raw: dict[str, Any]) -> dict[str, Any]:
    sets = raw.get("card_sets") if isinstance(raw.get("card_sets"), list) else []
    first = sets[0] if sets and isinstance(sets[0], dict) else {}
    return {
        "game": "YUGIOH",
        "external_id": str(raw.get("id") or ""),
        "set_code": str(first.get("set_code") or ""),
        "set_name": str(first.get("set_name") or ""),
        "card_number": str(first.get("set_code") or ""),
        "card_name": str(raw.get("name") or ""),
        "language": "en",
        "source": "YGOPRODECK_PUBLIC",
    }


def extract_card_set_and_number(ocr_text: str) -> dict[str, str] | None:
    text = (ocr_text or "").strip()
    if not text:
        return None
    m_ygo = _YGO_CODE_RE.search(text.upper())
    if m_ygo:
        return {"set_code": m_ygo.group(1), "card_number": f"{m_ygo.group(1)}-{m_ygo.group(2)}"}
    m = _SET_NUM_SLASH_RE.search(text)
    if m:
        set_code = (m.group(1) or "").upper()
        return {"set_code": set_code, "card_number": f"{m.group(2)}/{m.group(3)}"}
    return None


def is_complete_set_checklist(set_meta: dict[str, Any]) -> bool:
    expected = int(set_meta.get("expected_count") or 0)
    imported = int(set_meta.get("imported_count") or 0)
    return expected > 0 and imported >= expected and bool(set_meta.get("source_verified"))


def validate_card_cert_format(service: str, cert_number: str) -> bool:
    std = CARD_GRADER_STANDARDS.get((service or "").strip().upper())
    if std is None:
        return False
    return bool(re.fullmatch(std["cert_regex"], (cert_number or "").strip()))


def lookup_card_storage_fit(format_key: str, thickness_pt: int | None = None) -> dict[str, Any]:
    fmt = CARD_FORMAT_DIMENSIONS.get((format_key or "STANDARD").strip().upper(), CARD_FORMAT_DIMENSIONS["STANDARD"])
    pt = int(thickness_pt) if thickness_pt else int(fmt["typical_pt"])
    return {
        "width_mm": fmt["width_mm"],
        "height_mm": fmt["height_mm"],
        "thickness_pt": pt,
        "recommended_holder": f"{pt}pt magnetic/toploader" if pt > 35 else "penny sleeve + semi-rigid/toploader",
    }
