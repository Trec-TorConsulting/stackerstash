from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from apps.catalog.models import TROY_OZ_GRAMS

# Canonical micro / fractional bullion dens (stamped troy-oz or gram weights).
# diameter_mm is a typical direct-fit capsule / round size used when specs are missing.
FRACTIONAL_METAL_CATALOG: dict[str, dict[str, Any]] = {
    "1/2000_OZ_T": {
        "weight_value": Decimal("0.000500"),
        "weight_unit": "OZ_T",
        "diameter_mm": Decimal("6.0"),
        "purity": Decimal("0.999900"),
        "label": "1/2000 ozt",
    },
    "1/1000_OZ_T": {
        "weight_value": Decimal("0.001000"),
        "weight_unit": "OZ_T",
        "diameter_mm": Decimal("7.0"),
        "purity": Decimal("0.999900"),
        "label": "1/1000 ozt",
    },
    "1/500_OZ_T": {
        "weight_value": Decimal("0.002000"),
        "weight_unit": "OZ_T",
        "diameter_mm": Decimal("8.0"),
        "purity": Decimal("0.999900"),
        "label": "1/500 ozt",
    },
    "1/400_OZ_T": {
        "weight_value": Decimal("0.002500"),
        "weight_unit": "OZ_T",
        "diameter_mm": Decimal("9.0"),
        "purity": Decimal("0.999900"),
        "label": "1/400 ozt",
    },
    "1/250_OZ_T": {
        "weight_value": Decimal("0.004000"),
        "weight_unit": "OZ_T",
        "diameter_mm": Decimal("10.0"),
        "purity": Decimal("0.999900"),
        "label": "1/250 ozt",
    },
    "1/200_OZ_T": {
        "weight_value": Decimal("0.005000"),
        "weight_unit": "OZ_T",
        "diameter_mm": Decimal("11.0"),
        "purity": Decimal("0.999900"),
        "label": "1/200 ozt",
    },
    "1/100_OZ_T": {
        "weight_value": Decimal("0.010000"),
        "weight_unit": "OZ_T",
        "diameter_mm": Decimal("12.0"),
        "purity": Decimal("0.999000"),
        "label": "1/100 ozt",
    },
    "1/50_OZ_T": {
        "weight_value": Decimal("0.020000"),
        "weight_unit": "OZ_T",
        "diameter_mm": Decimal("14.0"),
        "purity": Decimal("0.999000"),
        "label": "1/50 ozt",
    },
    "1/25_OZ_T": {
        "weight_value": Decimal("0.040000"),
        "weight_unit": "OZ_T",
        "diameter_mm": Decimal("15.0"),
        "purity": Decimal("0.999000"),
        "label": "1/25 ozt",
    },
    "1/20_OZ_T": {
        "weight_value": Decimal("0.050000"),
        "weight_unit": "OZ_T",
        "diameter_mm": Decimal("16.0"),
        "purity": Decimal("0.999000"),
        "label": "1/20 ozt",
    },
    "1/10_OZ_T": {
        "weight_value": Decimal("0.100000"),
        "weight_unit": "OZ_T",
        "diameter_mm": Decimal("16.5"),
        "purity": Decimal("0.999000"),
        "label": "1/10 ozt",
    },
    "1/4_OZ_T": {
        "weight_value": Decimal("0.250000"),
        "weight_unit": "OZ_T",
        "diameter_mm": Decimal("22.0"),
        "purity": Decimal("0.999000"),
        "label": "1/4 ozt",
    },
    "1/2_OZ_T": {
        "weight_value": Decimal("0.500000"),
        "weight_unit": "OZ_T",
        "diameter_mm": Decimal("27.0"),
        "purity": Decimal("0.999000"),
        "label": "1/2 ozt",
    },
    "1/10_G": {
        "weight_value": Decimal("0.100000"),
        "weight_unit": "G",
        "diameter_mm": Decimal("8.0"),
        "purity": Decimal("0.999000"),
        "label": "1/10 g",
    },
    "0.25_G": {
        "weight_value": Decimal("0.250000"),
        "weight_unit": "G",
        "diameter_mm": Decimal("9.5"),
        "purity": Decimal("0.999000"),
        "label": "0.25 g",
    },
    "0.5_G": {
        "weight_value": Decimal("0.500000"),
        "weight_unit": "G",
        "diameter_mm": Decimal("11.0"),
        "purity": Decimal("0.999000"),
        "label": "0.5 g",
    },
    "1_G": {
        "weight_value": Decimal("1.000000"),
        "weight_unit": "G",
        "diameter_mm": Decimal("13.0"),
        "purity": Decimal("0.999000"),
        "label": "1 g",
    },
    "2.5_G": {
        "weight_value": Decimal("2.500000"),
        "weight_unit": "G",
        "diameter_mm": Decimal("16.0"),
        "purity": Decimal("0.999900"),
        "label": "2.5 g",
    },
    "5_G": {
        "weight_value": Decimal("5.000000"),
        "weight_unit": "G",
        "diameter_mm": Decimal("19.0"),
        "purity": Decimal("0.999900"),
        "label": "5 g",
    },
    "10_G": {
        "weight_value": Decimal("10.000000"),
        "weight_unit": "G",
        "diameter_mm": Decimal("22.0"),
        "purity": Decimal("0.999900"),
        "label": "10 g",
    },
}

# Order matters: more specific / larger-denominator fractions first so 1/2000 beats 1/200, etc.
_FRACTION_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?<![/\d.])1\s*/\s*2[,.]?000\s*(?:th)?\s*(?:ozt|oz\.?t|troy\s*oz|oz\.?|ounce)?\b", re.I), "1/2000_OZ_T"),
    (re.compile(r"(?<![/\d.])1\s*/\s*1[,.]?000\s*(?:th)?\s*(?:ozt|oz\.?t|troy\s*oz|oz\.?|ounce)?\b", re.I), "1/1000_OZ_T"),
    (re.compile(r"(?<![/\d.])1\s*/\s*500\s*(?:th)?\s*(?:ozt|oz\.?t|troy\s*oz|oz\.?|ounce)?\b", re.I), "1/500_OZ_T"),
    (re.compile(r"(?<![/\d.])1\s*/\s*400\s*(?:th)?\s*(?:ozt|oz\.?t|troy\s*oz|oz\.?|ounce)?\b", re.I), "1/400_OZ_T"),
    (re.compile(r"(?<![/\d.])1\s*/\s*250\s*(?:th)?\s*(?:ozt|oz\.?t|troy\s*oz|oz\.?|ounce)?\b", re.I), "1/250_OZ_T"),
    (re.compile(r"(?<![/\d.])1\s*/\s*200\s*(?:th)?\s*(?:ozt|oz\.?t|troy\s*oz|oz\.?|ounce)?\b", re.I), "1/200_OZ_T"),
    (re.compile(r"(?<![/\d.])1\s*/\s*100\s*(?:th)?\s*(?:ozt|oz\.?t|troy\s*oz|oz\.?|ounce)\b", re.I), "1/100_OZ_T"),
    (re.compile(r"(?<![/\d.])1\s*/\s*50\s*(?:th)?\s*(?:ozt|oz\.?t|troy\s*oz|oz\.?|ounce)\b", re.I), "1/50_OZ_T"),
    (re.compile(r"(?<![/\d.])1\s*/\s*25\s*(?:th)?\s*(?:ozt|oz\.?t|troy\s*oz|oz\.?|ounce)\b", re.I), "1/25_OZ_T"),
    (re.compile(r"(?<![/\d.])1\s*/\s*20\s*(?:th)?\s*(?:ozt|oz\.?t|troy\s*oz|oz\.?|ounce)\b", re.I), "1/20_OZ_T"),
    (re.compile(r"(?<![/\d.])1\s*/\s*10\s*(?:th)?\s*(?:ozt|oz\.?t|troy\s*oz|oz\.?|ounce)\b", re.I), "1/10_OZ_T"),
    (re.compile(r"(?<![/\d.])1\s*/\s*4\s*(?:th)?\s*(?:ozt|oz\.?t|troy\s*oz|oz\.?|ounce)\b", re.I), "1/4_OZ_T"),
    (re.compile(r"(?<![/\d.])1\s*/\s*2\s*(?:ozt|oz\.?t|troy\s*oz|oz\.?|ounce)\b", re.I), "1/2_OZ_T"),
    (re.compile(r"(?<![/\d.])1\s*/\s*10\s*(?:g|gram|grams)\b", re.I), "1/10_G"),
    (re.compile(r"(?<![/\d.])0\.25\s*(?:g|gram|grams)\b", re.I), "0.25_G"),
    (re.compile(r"(?<![/\d.])0\.5\s*(?:g|gram|grams)\b", re.I), "0.5_G"),
    (re.compile(r"(?<![/\d.])2\.5\s*(?:g|gram|grams)\b", re.I), "2.5_G"),
    (re.compile(r"(?<![/\d.])10\s*(?:g|gram|grams)\b", re.I), "10_G"),
    (re.compile(r"(?<![/\d.])5\s*(?:g|gram|grams)\b", re.I), "5_G"),
    (re.compile(r"(?<![/\d.])1\s*(?:g|gram|grams)\b", re.I), "1_G"),
    (re.compile(r"(?<![/\d.])0\.005\s*(?:ozt|oz\.?t|troy\s*oz|oz)\b", re.I), "1/200_OZ_T"),
    (re.compile(r"(?<![/\d.])0\.0025\s*(?:ozt|oz\.?t|troy\s*oz|oz)\b", re.I), "1/400_OZ_T"),
    (re.compile(r"(?<![/\d.])0\.002\s*(?:ozt|oz\.?t|troy\s*oz|oz)\b", re.I), "1/500_OZ_T"),
    (re.compile(r"(?<![/\d.])0\.001\s*(?:ozt|oz\.?t|troy\s*oz|oz)\b", re.I), "1/1000_OZ_T"),
    (re.compile(r"(?<![/\d.])0\.0005\s*(?:ozt|oz\.?t|troy\s*oz|oz)\b", re.I), "1/2000_OZ_T"),
)

_MICRO_CONTEXT_RE = re.compile(
    r"\b(micro|capsule|air[\s-]?tite|fractional|tiny|mini|novelty|"
    r"420|cannabis|leaf|liquid\s*bullion|monarch)\b",
    re.I,
)
_PRECIOUS_METAL_RE = re.compile(r"\b(gold|silver|platinum|palladium|\.9999?|9999?)\b", re.I)
_GOLDBACK_RE = re.compile(r"\bgoldbacks?\b", re.I)

# Fine troy-oz threshold below which an item is treated as micro/fractional for appraisal clamps.
MICRO_FINE_OZT_MAX = Decimal("0.050000")


def _combined_text(*parts: str | None) -> str:
    return " ".join(p for p in parts if isinstance(p, str) and p)


def is_goldback_context(*parts: str | None) -> bool:
    return bool(_GOLDBACK_RE.search(_combined_text(*parts).lower()))


def _is_circulating_us_coin_text(*parts: str | None) -> bool:
    """Skip fractional inference for US circulating legends (ONE DIME, Emerging Liberty, etc.)."""
    from apps.catalog.us_circulating import is_circulating_us_coin_context, is_emerging_liberty_dime

    return is_emerging_liberty_dime(*parts) or is_circulating_us_coin_context(*parts)


def is_micro_fractional_context(*parts: str | None) -> bool:
    """True when text suggests a capsule / micro / novelty fractional metal piece."""
    text = _combined_text(*parts)
    if not text or is_goldback_context(text) or _is_circulating_us_coin_text(*parts):
        return False
    return bool(_MICRO_CONTEXT_RE.search(text) or _FRACTION_PATTERNS[0][0].search(text))


_EXPLICIT_GRAM_OR_FULL_OZ_RE = re.compile(
    r"(?<![/\d.])(?:\d+\.\d+\s*(?:g|gram|grams)\b|"
    r"(?:1|2|5|10)\s*(?:troy\s*oz|oz\.?\s*t|ozt|oz|ounce|ounces)\b)",
    re.I,
)
_EXPLICIT_FRACTION_STAMP_RE = re.compile(
    r"(?<![/\d.])1\s*/\s*(?:2[,.]?000|1[,.]?000|500|400|250|200|100|50|25|20|10|4|2)\b",
    re.I,
)


def parse_fractional_metal_key(
    *parts: str | None,
    skip_goldback: bool = True,
) -> str | None:
    """
    Extract a canonical FRACTIONAL_METAL_CATALOG key from stamped legends / titles / notes.
    Skips Goldback notes so their 1/500 / 1/1000 language is not misread as rounds.
    """
    text = _combined_text(*parts)
    if not text:
        return None
    if skip_goldback and is_goldback_context(text):
        return None
    if _is_circulating_us_coin_text(*parts):
        return None
    # Do not let 1.6g or 1 oz / 5 oz items be misclassified as 1/500 ozt unless a fraction is explicitly stamped.
    if _EXPLICIT_GRAM_OR_FULL_OZ_RE.search(text) and not _EXPLICIT_FRACTION_STAMP_RE.search(text):
        # Allow exact catalogued decimal grams (0.25g, 0.5g, 2.5g) to match their gram key, but skip 1.6g / 1 oz.
        for pat, key in _FRACTION_PATTERNS:
            if key.endswith("_G") and pat.search(text):
                return key
        return None
    for pat, key in _FRACTION_PATTERNS:
        if pat.search(text):
            return key
    return None


def get_fractional_spec(key: str | None) -> dict[str, Any] | None:
    if not key:
        return None
    return FRACTIONAL_METAL_CATALOG.get(key)


def fine_troy_oz_for_key(key: str | None, purity: Decimal | None = None) -> Decimal | None:
    spec = get_fractional_spec(key)
    if not spec:
        return None
    weight = Decimal(str(spec["weight_value"]))
    unit = str(spec["weight_unit"])
    eff_purity = purity if purity is not None else Decimal(str(spec["purity"]))
    if unit == "OZ_T":
        troy = weight
    elif unit == "G":
        troy = weight / TROY_OZ_GRAMS
    else:
        return None
    return (troy * eff_purity).quantize(Decimal("0.000001"))


def normalize_fractional_metal_candidate(candidate: dict[str, Any]) -> dict[str, Any]:
    """
    Deterministically enforce stamped fractional troy-oz / gram weight and typical diameter
    when Vision/OCR identifies a micro round or the legend is clearly present.
    Does not alter Goldbacks (handled separately).
    """
    title = str(candidate.get("title") or "")
    notes = str(candidate.get("notes") or "")
    series = str(candidate.get("series") or "")
    denomination = str(candidate.get("denomination") or "")
    mint = str(candidate.get("mint_or_refiner") or "")
    category = str(candidate.get("category") or "").upper()
    metal = str(candidate.get("metal_type") or "").upper()

    if is_goldback_context(title, notes, series, denomination, mint):
        return candidate
    if _is_circulating_us_coin_text(title, notes, series, denomination, mint):
        return candidate
    # Trading / sports cards are not fractional rounds (card numbers like 4/102).
    if category in {"CARD", "SLAB"} and (
        str(candidate.get("card_game") or "").strip()
        or str(candidate.get("card_number") or "").strip()
        or str(candidate.get("set_name") or "").strip()
    ):
        return candidate

    key = parse_fractional_metal_key(denomination, title, notes, series, mint)
    try:
        existing_weight = Decimal(str(candidate.get("weight_value") or 0))
    except Exception:
        existing_weight = Decimal("0")

    # Do NOT invent 1/500 ozt for cannabis/novelty assay cards without a stamped troy legend.
    # "12 BLARS", Dia de los Muertos assay cards, and gold-colored tokens were getting forced
    # into micro-gold rounds and polluting metal/purity/weight.
    novelty_assay = bool(
        re.search(
            r"\b(?:BLARS?|ASSAY\s+CARD|CERTIFICATE\s+OF\s+AUTHENTICITY|REPUBLIC\s+OF\s+UTOPIA|"
            r"THEMED\s+ROUND|NOVELTY|TOKEN)\b",
            _combined_text(title, notes, series, denomination),
            re.I,
        )
    )
    if key is None or novelty_assay:
        return candidate

    spec = get_fractional_spec(key)
    if not spec:
        return candidate

    # Only overwrite weight when missing/zero or differs from this stamped fraction (> 2%).
    stamped_weight = Decimal(str(spec["weight_value"]))
    stamped_unit = str(spec["weight_unit"])
    should_set_weight = existing_weight <= Decimal("0")
    cur_unit = str(candidate.get("weight_unit") or "OZ_T").upper()
    if not should_set_weight and stamped_unit == cur_unit:
        ratio = (existing_weight / stamped_weight) if stamped_weight > 0 else Decimal("0")
        if abs(ratio - Decimal("1")) > Decimal("0.02"):
            should_set_weight = True
    elif not should_set_weight:
        # Unit mismatch with stored weight vs stamped fraction
        should_set_weight = True

    if should_set_weight:
        candidate["weight_value"] = float(stamped_weight)
        candidate["weight_unit"] = stamped_unit

    from apps.catalog.weight_and_metal import parse_stamped_metal

    inferred_metal = parse_stamped_metal(_combined_text(title, notes, series, denomination))
    if metal in {"", "NONE"}:
        candidate["metal_type"] = inferred_metal or "GOLD"

    try:
        purity = Decimal(str(candidate.get("purity") or 0))
    except Exception:
        purity = Decimal("0")
    if purity <= Decimal("0") or purity < Decimal("0.9"):
        candidate["purity"] = float(spec["purity"])

    if category in {"", "OTHER"}:
        candidate["category"] = "ROUND"

    if not str(candidate.get("denomination") or "").strip():
        candidate["denomination"] = str(spec["label"])

    # Persist typical diameter for size determination when not already set.
    if not candidate.get("diameter_mm"):
        candidate["diameter_mm"] = float(spec["diameter_mm"])
    if not candidate.get("gross_weight_grams") and stamped_unit == "OZ_T":
        candidate["gross_weight_grams"] = float(
            (stamped_weight * TROY_OZ_GRAMS).quantize(Decimal("0.0001"))
        )
    elif not candidate.get("gross_weight_grams") and stamped_unit == "G":
        candidate["gross_weight_grams"] = float(stamped_weight)

    candidate["fractional_metal_key"] = key
    return candidate


def apply_fractional_specs_to_item(item: Any, text_parts: list[str] | None = None) -> bool:
    """
    Apply fractional catalog specs onto a CollectionItem when weight/diameter are missing.
    Returns True if any field was updated.
    """
    parts = text_parts or [
        getattr(item, "title", "") or "",
        getattr(item, "notes", "") or "",
        getattr(item, "series", "") or "",
        getattr(item, "denomination", "") or "",
        getattr(item, "mint_or_refiner", "") or "",
    ]
    if is_goldback_context(*parts) or _is_circulating_us_coin_text(*parts):
        return False

    from apps.catalog.weight_and_metal import parse_stamped_metal, parse_stamped_weight

    key = parse_fractional_metal_key(*parts)
    combined_parts = _combined_text(*parts)
    parsed_explicit = parse_stamped_weight(combined_parts)
    metal_cur = str(getattr(item, "metal_type", "") or "").upper()
    inferred_part_metal = parse_stamped_metal(combined_parts)
    if (
        key is None
        and parsed_explicit is None
        and is_micro_fractional_context(*parts)
        and metal_cur in {"", "NONE", "GOLD"}
        and (inferred_part_metal in {None, "GOLD"})
    ):
        if re.search(r"\b(420|cannabis)\b", combined_parts, re.I):
            key = "1/500_OZ_T"
    spec = get_fractional_spec(key)
    if not spec:
        return False

    changed = False
    prov = dict(getattr(item, "specs_provenance", None) or {})
    weight = getattr(item, "weight_value", None) or Decimal("0")
    stamped_weight = Decimal(str(spec["weight_value"]))
    stamped_unit = str(spec["weight_unit"])
    current_unit = str(getattr(item, "weight_unit", "") or "OZ_T").upper()
    should_set_weight = weight <= Decimal("0")
    if not should_set_weight and prov.get("weight_value") != "USER":
        if current_unit == stamped_unit:
            ratio = (weight / stamped_weight) if stamped_weight > 0 else Decimal("0")
            should_set_weight = abs(ratio - Decimal("1")) > Decimal("0.02")
        else:
            should_set_weight = True
    if should_set_weight and prov.get("weight_value") != "USER":
        item.weight_value = stamped_weight
        item.weight_unit = stamped_unit
        prov["weight_value"] = "FRACTIONAL_CATALOG"
        prov["weight_unit"] = "FRACTIONAL_CATALOG"
        changed = True

    if not getattr(item, "diameter_mm", None) and prov.get("diameter_mm") != "USER":
        item.diameter_mm = Decimal(str(spec["diameter_mm"]))
        prov["diameter_mm"] = "FRACTIONAL_CATALOG"
        changed = True

    if not getattr(item, "gross_weight_grams", None) and prov.get("gross_weight_grams") != "USER":
        if str(spec["weight_unit"]) == "OZ_T":
            item.gross_weight_grams = (
                Decimal(str(spec["weight_value"])) * TROY_OZ_GRAMS
            ).quantize(Decimal("0.0001"))
        else:
            item.gross_weight_grams = Decimal(str(spec["weight_value"]))
        prov["gross_weight_grams"] = "FRACTIONAL_CATALOG"
        changed = True

    purity = getattr(item, "purity", None) or Decimal("0")
    if purity <= Decimal("0") and prov.get("purity") != "USER":
        item.purity = Decimal(str(spec["purity"]))
        prov["purity"] = "FRACTIONAL_CATALOG"
        changed = True

    if not str(getattr(item, "denomination", "") or "").strip() and prov.get("denomination") != "USER":
        item.denomination = str(spec["label"])
        prov["denomination"] = "FRACTIONAL_CATALOG"
        changed = True

    metal = str(getattr(item, "metal_type", "") or "")
    if metal in {"", "NONE"} and prov.get("metal_type") != "USER":
        item.metal_type = inferred_part_metal or "GOLD"
        prov["metal_type"] = "FRACTIONAL_CATALOG"
        changed = True

    category = str(getattr(item, "category", "") or "")
    if category in {"", "OTHER"} and prov.get("category") != "USER":
        item.category = "ROUND"
        changed = True

    if changed:
        item.specs_provenance = prov
        attrs = dict(getattr(item, "attributes", None) or {})
        attrs["fractional_metal_key"] = key
        item.attributes = attrs
    return changed
