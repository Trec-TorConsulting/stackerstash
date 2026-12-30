"""Canonical pricing keys, grade-bucket normalization, and deterministic local price lookup."""

from __future__ import annotations

import hashlib
import logging
import re
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.core.cache import cache
from django.db.models import Q
from django.utils import timezone

from apps.catalog.canonical_identity import normalize_grade_code
from apps.catalog.goldback import is_goldback_text, parse_goldback_denomination
from apps.catalog.reference_data.value_drivers import classify_grading_tier, detect_value_drivers
from apps.valuation.models import LocalPriceEntry

logger = logging.getLogger(__name__)
_CENT = Decimal("0.01")
_PRICE_CACHE_VERSION_KEY = "ref:price:version"
_PRICE_CACHE_TTL_SECONDS = 3600

# Ordered coin/note grade ladder for adjacent-bucket interpolation.
COIN_GRADE_LADDER: tuple[str, ...] = (
    "AG_G",
    "VG_F",
    "VF",
    "XF",
    "AU",
    "MS60_62",
    "MS63_64",
    "MS65_66",
    "MS67_68",
    "MS69",
    "MS70",
)

CARD_GRADE_LADDER: tuple[str, ...] = (
    "RAW_DMG",
    "RAW_HP",
    "RAW_MP",
    "RAW_LP",
    "RAW_NM",
    "GRADE_7",
    "GRADE_8",
    "GRADE_9",
    "GRADE_9_5",
    "GRADE_10",
)

_NON_GOLDBACK_NOVELTY_RE = re.compile(
    r"\b(?:liberia|cameroon|chad|samoa|niue|palau|solomon\s+islands|togo|"
    r"gold\s+bar\s+in\s+assay|1/1000\s+oz\s+gold\s+bar)\b",
    re.I,
)

_REFINERY_BRAND_RE = re.compile(
    r"\b(?:valcambi|pamp|suisse|perth|credit\s+suisse|argor|heraeus|"
    r"royal\s+canadian|rcm|sunshine|scottsdale|geiger|asahi|johnson\s+matthey|engelhard)\b",
    re.I,
)

_SOVEREIGN_BULLION_PATTERNS: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r"\b(?:american\s+silver\s+eagle|silver\s+eagle|ase)\b", re.I), "SILVER", "ase"),
    (re.compile(r"\b(?:american\s+gold\s+eagle|gold\s+eagle|age)\b", re.I), "GOLD", "age"),
    (re.compile(r"\b(?:gold\s+buffalo|american\s+buffalo)\b", re.I), "GOLD", "buffalo"),
    (re.compile(r"\b(?:maple\s+leaf|canadian\s+maple)\b", re.I), "", "maple"),
    (re.compile(r"\bbritannia\b", re.I), "", "britannia"),
    (re.compile(r"\bkrugerrand\b", re.I), "", "krugerrand"),
    (re.compile(r"\blibertad\b", re.I), "", "libertad"),
    (re.compile(r"\bphilharmonic\b", re.I), "", "philharmonic"),
)

_US_COIN_SERIES_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bmorgan\b", re.I), "morgan_dollar"),
    (re.compile(r"\bpeace\b", re.I), "peace_dollar"),
    (re.compile(r"\bstanding\s+liberty\b", re.I), "standing_liberty_quarter"),
    (re.compile(r"\bbarber\b.*\bquarter\b|\bquarter\b.*\bbarber\b", re.I), "barber_quarter"),
    (re.compile(r"\bbarber\b.*\bhalf\b|\bhalf\b.*\bbarber\b", re.I), "barber_half"),
    (re.compile(r"\bwalking\s+liberty\b", re.I), "walking_liberty_half"),
    (re.compile(r"\bfranklin\b", re.I), "franklin_half"),
    (re.compile(r"\bkennedy\b", re.I), "kennedy_half"),
    (re.compile(r"\bwashington\b|\bstate\s+quarters?\b|\bamerica\s+the\s+beautiful\b|\bamerican\s+women\b", re.I), "washington_quarter"),
    (re.compile(r"\bmercury\b", re.I), "mercury_dime"),
    (re.compile(r"\broosevelt\b|\bemerging\s+liberty\b", re.I), "roosevelt_dime"),
    (re.compile(r"\bbuffalo\b", re.I), "buffalo_nickel"),
    (re.compile(r"\bjefferson\b|\bwar(?:time)?\s+nickel\b", re.I), "jefferson_nickel"),
    (re.compile(r"\blincoln\b|\bwheat\s+cent\b|\bshield\s+cent\b|\bmemorial\s+cent\b", re.I), "lincoln_cent"),
    (re.compile(r"\bcapped\s+bust\b.*\bhalf\b", re.I), "capped_bust_half"),
    (re.compile(r"\beisenhower\b|\bsacagawea\b|\bnative\s+american\s+\$?1\b|\bpresidential\s+\$?1\b", re.I), "us_modern_dollar"),
)

_CARD_GAME_SLUGS: dict[str, str] = {
    "pokemon": "pokemon",
    "pokémon": "pokemon",
    "magic": "mtg",
    "magic: the gathering": "mtg",
    "mtg": "mtg",
    "yu-gi-oh": "yugioh",
    "yugioh": "yugioh",
    "lorcana": "lorcana",
    "disney lorcana": "lorcana",
    "one piece": "onepiece",
    "star wars": "starwars",
}


def _slugify(val: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "_", (val or "").strip().lower()).strip("_")
    return cleaned or "unknown"


def is_official_goldback(*parts: str | None) -> bool:
    """Return True when text represents a Goldback Aurum note rather than a foreign 1/1000 oz bar."""
    combined = " ".join(p for p in parts if p).strip()
    if not combined or not is_goldback_text(combined):
        return False
    if _NON_GOLDBACK_NOVELTY_RE.search(combined):
        return False
    return True


def normalize_grade_bucket(
    grade: str | None,
    *,
    is_card: bool = False,
    raw_condition: str = "",
) -> str:
    """Map raw or slabbed grade strings into canonical pricing buckets."""
    raw = str(grade or "").strip().upper()
    if is_card:
        cond = str(raw_condition or "").strip().upper()
        if cond in {"DMG", "HP", "MP", "LP", "NM"} and not raw:
            return f"RAW_{cond}"
        m_card = re.search(r"(10|9\.5|9|8|7)", raw)
        if m_card and any(tok in raw for tok in ("PSA", "BGS", "CGC", "SGC", "TAG", "GEM", "MINT", "MT")) or re.fullmatch(r"\s*(10|9\.5|9|8|7)\s*", raw):
            num = m_card.group(1).replace(".", "_") if m_card else ""
            if num:
                return f"GRADE_{num}"
        if cond in {"DMG", "HP", "MP", "LP", "NM"}:
            return f"RAW_{cond}"
        if raw in {"10", "9.5", "9", "8", "7"}:
            return f"GRADE_{raw.replace('.', '_')}"
        if re.search(r"\b(?:NM|MINT|MT|NEAR\s+MINT)\b", raw):
            return "RAW_NM"
        if re.search(r"\b(?:LP|LIGHT\s+PLAY)\b", raw):
            return "RAW_LP"
        if re.search(r"\b(?:MP|MODERATE)\b", raw):
            return "RAW_MP"
        if re.search(r"\b(?:HP|HEAVY)\b", raw):
            return "RAW_HP"
        if re.search(r"\b(?:DMG|DAMAGED|POOR)\b", raw):
            return "RAW_DMG"
        return "RAW_NM"

    if not raw:
        return "ANY"
    if any(tok in raw for tok in ("GENUINE", "DETAILS", "DAMAGED", "CLEANED", "CORRODED", "BENT")):
        return "GENUINE"
    if "GEM PROOF" in raw or "GEM UNCIRCULATED" in raw:
        return "MS65_66"
    if "BRILLIANT UNCIRCULATED" in raw or raw in {"BU", "UNC", "UNCIRCULATED"}:
        return "MS63_64"

    canon = normalize_grade_code(raw)
    m = re.match(r"^(PO|FR|AG|G|VG|F|VF|EF|XF|AU|MS|PR|PF|SP|PL)(\d{1,2})\b", canon, re.I)
    if not m:
        return "ANY"
    prefix = m.group(1).upper()
    num = int(m.group(2))
    if num == 70:
        return "MS70"
    if num == 69:
        return "MS69"
    if prefix in {"PR", "PF"}:
        return "PR_PF"
    if num <= 3:
        return "AG_G"
    if num <= 15:
        return "VG_F"
    if num <= 35:
        return "VF"
    if num <= 45:
        return "XF"
    if num <= 58:
        return "AU"
    if num <= 62:
        return "MS60_62"
    if num <= 64:
        return "MS63_64"
    if num <= 66:
        return "MS65_66"
    if num <= 68:
        return "MS67_68"
    return "ANY"


def normalize_grading_tier(item: Any) -> str:
    srv = str(getattr(item, "grading_service", "") or "NONE").upper()
    title = str(getattr(item, "title", "") or "")
    notes = str(getattr(item, "notes", "") or "")
    return classify_grading_tier(srv, f"{title} {notes}")


def _weight_token(fine_ozt: Decimal, weight_value: Decimal, weight_unit: str, text: str) -> str:
    if "1/2000" in text:
        return "1_2000ozt"
    if "1/1000" in text or "1/1,000" in text:
        return "1_1000ozt"
    if "1/500" in text:
        return "1_500ozt"
    if "1/400" in text:
        return "1_400ozt"
    if "1/250" in text:
        return "1_250ozt"
    if "1/200" in text:
        return "1_200ozt"
    if "1/10" in text or Decimal("0.095") <= fine_ozt <= Decimal("0.105"):
        return "1_10ozt"
    if "1/4" in text or Decimal("0.24") <= fine_ozt <= Decimal("0.26"):
        return "1_4ozt"
    if "1/2" in text or Decimal("0.49") <= fine_ozt <= Decimal("0.51"):
        return "1_2ozt"
    if weight_unit == "G":
        for g_val, tok in (
            (Decimal("0.5"), "0.5g"),
            (Decimal("1.0"), "1g"),
            (Decimal("2.5"), "2.5g"),
            (Decimal("5.0"), "5g"),
            (Decimal("10.0"), "10g"),
        ):
            if abs(weight_value - g_val) <= Decimal("0.05"):
                return tok
    if Decimal("0.015") <= fine_ozt <= Decimal("0.017"):
        return "0.5g"
    if Decimal("0.031") <= fine_ozt <= Decimal("0.033"):
        return "1g"
    if Decimal("0.079") <= fine_ozt <= Decimal("0.082"):
        return "2.5g"
    if Decimal("0.158") <= fine_ozt <= Decimal("0.163"):
        return "5g"
    if Decimal("0.318") <= fine_ozt <= Decimal("0.325"):
        return "10g"
    if weight_unit == "OZ_AVDP" and abs(weight_value - Decimal("1")) <= Decimal("0.05"):
        return "1oz_avdp"
    if Decimal("0.90") <= fine_ozt <= Decimal("1.05"):
        return "1ozt"
    return f"{fine_ozt.quantize(Decimal('0.0001'))}ozt"


def _extract_year_and_mint(item: Any) -> tuple[str, str]:
    year_raw = str(getattr(item, "year", "") or "").strip()
    mm_raw = str(getattr(item, "mint_mark", "") or "").strip().upper()
    title = str(getattr(item, "title", "") or "")
    ym = re.match(r"^(1[7-9]\d{2}|20[0-3]\d)-([A-Z]{1,2})$", year_raw, re.I)
    if ym:
        year_raw = ym.group(1)
        if not mm_raw:
            mm_raw = ym.group(2).upper()
    m_yr = re.search(r"\b(1[7-9]\d{2}|20[0-3]\d)\b", year_raw or title)
    year = m_yr.group(1) if m_yr else "nd"
    if not mm_raw and title:
        tm = re.search(r"\b(?:1[7-9]\d{2}|20[0-3]\d)-([PDWSOC]{1,2})\b", title, re.I)
        if tm:
            mm_raw = tm.group(1).upper()
    if mm_raw in {"NONE", "N/A"} or len(mm_raw) > 3:
        mm_raw = ""
    return year, (mm_raw or "none")


def _detect_us_denom_slug(title: str, denom: str) -> str:
    combined = f"{title} {denom}".lower()
    if re.search(r"\b(?:half\s+dollar|50c|50\s*cents?)\b", combined):
        return "half_dollar"
    if re.search(r"\b(?:quarter|25c|25\s*cents?)\b", combined):
        return "quarter"
    if re.search(r"\b(?:dime|10c|10\s*cents?)\b", combined):
        return "dime"
    if re.search(r"\b(?:nickel|5c|5\s*cents?)\b", combined):
        return "nickel"
    if re.search(r"\b(?:dollar|\$1)\b", combined):
        return "dollar"
    if re.search(r"\b(?:penny|1c|1\s*cent|cent)\b", combined):
        return "cent"
    return "coin"


def _is_post_1964_clad_us_coin(title: str, year: str, mint_mark: str, metal: str) -> bool:
    if not year.isdigit():
        return False
    yr = int(year)
    lower = title.lower()
    if any(tok in lower for tok in ("silver proof", "silver eagle", "90% silver", "40% silver", "silver dollar")):
        return False
    if mint_mark.upper() == "S" and "proof" in lower:
        return False
    if yr >= 1965 and re.search(r"\b(?:quarter|25c|25\s*cents?|dime|10c|10\s*cents?|nickel|5c|5\s*cents?|cent|1c|1\s*cent|penny)\b", lower):
        return True
    if yr >= 1971 and re.search(r"\b(?:half\s+dollar|50c|50\s*cents?|dollar|\$1)\b", lower) and metal in {"NONE", "CLAD", "COPPER", "NICKEL", ""}:
        return True
    return False


_SERIES_DENOM_MAP: dict[str, str] = {
    "morgan_dollar": "dollar",
    "peace_dollar": "dollar",
    "us_modern_dollar": "dollar",
    "standing_liberty_quarter": "quarter",
    "barber_quarter": "quarter",
    "washington_quarter": "quarter",
    "washington_silver_quarter": "quarter",
    "washington_silver_proof_quarter": "quarter",
    "barber_half": "half_dollar",
    "walking_liberty_half": "half_dollar",
    "franklin_half": "half_dollar",
    "kennedy_half": "half_dollar",
    "capped_bust_half": "half_dollar",
    "mercury_dime": "dime",
    "roosevelt_dime": "dime",
    "buffalo_nickel": "nickel",
    "jefferson_nickel": "nickel",
    "lincoln_cent": "cent",
}


def build_canonical_pricing_keys(item: Any) -> dict[str, Any]:
    """Build deterministic canonical pricing key and ordered fallback keys for a CollectionItem."""
    category = str(getattr(item, "category", "") or "COIN").upper()
    title = str(getattr(item, "title", "") or "").strip()
    series = str(getattr(item, "series", "") or "").strip()
    denom = str(getattr(item, "denomination", "") or "").strip()
    notes = str(getattr(item, "notes", "") or "").strip()
    country = str(getattr(item, "country", "") or "").strip()
    metal = str(getattr(item, "metal_type", "") or "NONE").upper()
    try:
        fine_ozt = Decimal(str(getattr(item, "fine_troy_oz", None) or 0))
    except Exception:
        fine_ozt = Decimal("0")
    try:
        wt_val = Decimal(str(getattr(item, "weight_value", None) or 0))
    except Exception:
        wt_val = Decimal("0")
    wt_unit = str(getattr(item, "weight_unit", "") or "OZ_T").upper()
    attrs = getattr(item, "attributes", None)
    attrs = attrs if isinstance(attrs, dict) else {}

    is_card = bool(getattr(item, "is_card_item", False)) or category == "CARD"
    grading_tier = normalize_grading_tier(item)
    raw_grade = str(getattr(item, "grade", "") or getattr(item, "estimated_grade", "") or "")
    grade_bucket = normalize_grade_bucket(
        raw_grade,
        is_card=is_card,
        raw_condition=str(attrs.get("raw_condition") or ""),
    )

    combined = f"{title} {series} {denom} {notes}".strip()
    lower = combined.lower()

    # 1. Trading cards
    if is_card:
        raw_game = str(attrs.get("card_game") or "").strip().lower()
        game_slug = "card"
        for k, v in _CARD_GAME_SLUGS.items():
            if k in raw_game or k in lower:
                game_slug = v
                break
        set_slug = _slugify(str(attrs.get("set_code") or attrs.get("set_name") or series or "base"))
        card_num = str(attrs.get("card_number") or "").strip().lower()
        if not card_num:
            m_num = re.search(r"#\s*([a-z0-9-]+)", title, re.I)
            card_num = m_num.group(1).lower() if m_num else _slugify(title)[:40]
        finish = str(attrs.get("card_finish") or "Normal").strip()
        primary = f"card:{game_slug}:{set_slug}:{card_num}"
        return {
            "asset_class": LocalPriceEntry.AssetClass.CARD,
            "primary_key": primary,
            "fallback_keys": [f"card:{game_slug}:{_slugify(title)[:60]}"],
            "grading_tier": grading_tier,
            "grade_bucket": grade_bucket,
            "finish_or_designation": finish,
        }

    # 2. Official Goldbacks (excluding non-Goldback novelty bars like Liberia)
    if is_official_goldback(title, series, denom, notes):
        gb_denom = parse_goldback_denomination(denom, title, notes) or "1"
        gb_tok = {"1/4": "0.25", "1/2": "0.5"}.get(gb_denom, gb_denom)
        return {
            "asset_class": LocalPriceEntry.AssetClass.GOLDBACK,
            "primary_key": f"goldback:{gb_tok}",
            "fallback_keys": [],
            "grading_tier": "RAW",
            "grade_bucket": "ANY",
            "finish_or_designation": "",
        }

    # 3. Paper Currency
    if category == "PAPER" or ("federal reserve note" in lower or "silver certificate" in lower or "dollar bill" in lower):
        if "silver certificate" in lower:
            yr, _ = _extract_year_and_mint(item)
            pk = f"paper:us:silver_cert:1:{yr}" if yr != "nd" else "paper:us:silver_cert:1"
            return {
                "asset_class": LocalPriceEntry.AssetClass.PAPER,
                "primary_key": pk,
                "fallback_keys": ["paper:us:silver_cert:1"],
                "grading_tier": grading_tier,
                "grade_bucket": grade_bucket,
                "finish_or_designation": "STAR" if "*" in str(getattr(item, "serial_number", "") or "") or "star" in lower else "",
            }
        if any(tok in lower for tok in ("federal reserve note", "one dollar", "1 dollar", "$100", "$2", "two dollar")):
            denom_num = "1"
            for pat, d_val in (
                (r"\b100\b|\$100\b|hundred", "100"),
                (r"\b50\b|\$50\b|fifty", "50"),
                (r"\b20\b|\$20\b|twenty", "20"),
                (r"\b10\b|\$10\b|ten", "10"),
                (r"\b5\b|\$5\b|five", "5"),
                (r"\b2\b|\$2\b|two", "2"),
                (r"\b1\b|\$1\b|one", "1"),
            ):
                if re.search(pat, f"{denom} {title}", re.I):
                    denom_num = d_val
                    break
            return {
                "asset_class": LocalPriceEntry.AssetClass.PAPER,
                "primary_key": f"paper:us:frn:{denom_num}",
                "fallback_keys": [],
                "grading_tier": grading_tier,
                "grade_bucket": grade_bucket,
                "finish_or_designation": "",
            }

    year, mint_mark = _extract_year_and_mint(item)
    w_tok = _weight_token(fine_ozt, wt_val, wt_unit, lower)
    drivers = detect_value_drivers(
        f"{title} {series} {notes}",
        variety=str(getattr(item, "variety", "") or ""),
        error_type=str(getattr(item, "error_type", "") or ""),
        slab_designation=str(attrs.get("slab_designation") or ""),
        grading_service=str(getattr(item, "grading_service", "") or ""),
    )
    finish_desig = str(drivers.get("privy_code") or "")
    if not finish_desig and ("proof" in lower or grade_bucket == "PR_PF"):
        finish_desig = "PROOF"

    # 4. Plated novelty coins
    if re.search(r"\b(?:gold[-\s]?plated|ruthenium[-\s]?plated|plated)\b", lower):
        return {
            "asset_class": LocalPriceEntry.AssetClass.COIN,
            "primary_key": "coin:us:plated_novelty:cent",
            "fallback_keys": [],
            "grading_tier": grading_tier,
            "grade_bucket": "ANY",
            "finish_or_designation": "",
        }

    # 5. Sovereign bullion coins
    _metal_codes = {"GOLD": "au", "SILVER": "ag", "PLATINUM": "pt", "PALLADIUM": "pd", "COPPER": "cu"}
    denom_slug_hint = _detect_us_denom_slug(title, denom)
    for pat, fixed_metal, prod_slug in _SOVEREIGN_BULLION_PATTERNS:
        if prod_slug == "ase" and denom_slug_hint in {"cent", "nickel", "dime", "quarter", "half_dollar"}:
            continue
        if pat.search(lower):
            eff_m_raw = (fixed_metal or metal or "SILVER").upper()
            if eff_m_raw == "NONE":
                eff_m_raw = "SILVER"
            eff_m = _metal_codes.get(eff_m_raw, eff_m_raw.lower())
            primary = f"bullion:{eff_m}:{prod_slug}:{w_tok}"
            return {
                "asset_class": LocalPriceEntry.AssetClass.BULLION,
                "primary_key": primary,
                "fallback_keys": [f"bullion:{eff_m}:{prod_slug}:1ozt"] if w_tok == "1ozt" else [],
                "grading_tier": grading_tier,
                "grade_bucket": grade_bucket,
                "finish_or_designation": finish_desig,
            }

    # 6. Copper bullion rounds / bars
    if metal == "COPPER" or ("copper" in lower and any(k in lower for k in ("round", "bar", "ingot", "avdp", "avdpo", ".999"))):
        prod = "generic_bar" if category == "BAR" or "bar" in lower else "generic_round"
        return {
            "asset_class": LocalPriceEntry.AssetClass.BULLION,
            "primary_key": f"bullion:cu:{prod}:{w_tok}",
            "fallback_keys": [f"bullion:cu:{prod}:1oz_avdp", "bullion:cu:generic_round:1oz_avdp"],
            "grading_tier": grading_tier,
            "grade_bucket": "ANY",
            "finish_or_designation": "",
        }

    # 7. Micro-fractional novelty & refinery bars/rounds
    if metal in {"GOLD", "SILVER", "PLATINUM", "PALLADIUM"}:
        m_code = {"GOLD": "au", "SILVER": "ag", "PLATINUM": "pt", "PALLADIUM": "pd"}[metal]
        is_refinery = bool(_REFINERY_BRAND_RE.search(lower))
        if fine_ozt > 0 and fine_ozt <= Decimal("0.050000") and category in {"BAR", "ROUND", "FLIPPER", "SLAB", "OTHER"} or (
            any(k in lower for k in ("1/1000", "1/500", "1/400", "1/250", "1/200", "1/2000", "0.5g", "0.5 g"))
        ):
            if "samoa" in lower and "1g" in lower:
                return {
                    "asset_class": LocalPriceEntry.AssetClass.COIN,
                    "primary_key": "coin:ws:samoa_1g_silver:common",
                    "fallback_keys": ["bullion:ag:refinery_bar:1g"],
                    "grading_tier": grading_tier,
                    "grade_bucket": grade_bucket,
                    "finish_or_designation": "",
                }
            if is_refinery or w_tok in {"0.5g", "1g", "2.5g", "5g", "10g"} and "cannabis" not in lower and "liberia" not in lower:
                prod = "valcambi_bar" if "valcambi" in lower else "refinery_bar"
                return {
                    "asset_class": LocalPriceEntry.AssetClass.BULLION,
                    "primary_key": f"bullion:{m_code}:{prod}:{w_tok}",
                    "fallback_keys": [f"bullion:{m_code}:refinery_bar:{w_tok}"],
                    "grading_tier": grading_tier,
                    "grade_bucket": "ANY",
                    "finish_or_designation": "",
                }
            return {
                "asset_class": LocalPriceEntry.AssetClass.BULLION,
                "primary_key": f"bullion:{m_code}:micro_novelty:{w_tok}",
                "fallback_keys": [f"bullion:{m_code}:micro_novelty:1_1000ozt"],
                "grading_tier": grading_tier,
                "grade_bucket": "ANY",
                "finish_or_designation": "",
            }
        if category in {"BAR", "ROUND"} and not any(pat.search(lower) for pat, _ in _US_COIN_SERIES_PATTERNS):
            prod = "rcm_bar" if "royal canadian" in lower else ("perth_bar" if "perth" in lower else ("generic_bar" if category == "BAR" else "generic_round"))
            return {
                "asset_class": LocalPriceEntry.AssetClass.BULLION,
                "primary_key": f"bullion:{m_code}:{prod}:{w_tok}",
                "fallback_keys": [f"bullion:{m_code}:generic_bar:{w_tok}", f"bullion:{m_code}:generic_round:{w_tok}"],
                "grading_tier": grading_tier,
                "grade_bucket": "ANY",
                "finish_or_designation": "",
            }

    # 8. Recognized world / special coins
    if "samoa" in lower and ("1g" in lower or w_tok == "1g" or Decimal("0.030") <= fine_ozt <= Decimal("0.035")):
        return {
            "asset_class": LocalPriceEntry.AssetClass.COIN,
            "primary_key": "coin:ws:samoa_1g_silver:common",
            "fallback_keys": ["bullion:ag:refinery_bar:1g"],
            "grading_tier": grading_tier,
            "grade_bucket": grade_bucket,
            "finish_or_designation": "",
        }
    if "mexico" in lower and "peso" in lower and ("1957" in lower or "1957" in year or "1967" in lower):
        return {
            "asset_class": LocalPriceEntry.AssetClass.COIN,
            "primary_key": "coin:mx:peso_1957_1967:common",
            "fallback_keys": [],
            "grading_tier": grading_tier,
            "grade_bucket": grade_bucket,
            "finish_or_designation": "",
        }
    if "spade guinea" in lower or "st. helena" in lower:
        return {
            "asset_class": LocalPriceEntry.AssetClass.COIN,
            "primary_key": f"coin:sh:spade_guinea_10p:{year}:none",
            "fallback_keys": ["coin:sh:spade_guinea_10p:common"],
            "grading_tier": grading_tier,
            "grade_bucket": grade_bucket,
            "finish_or_designation": "",
        }
    if "canada" in lower and "dollar" in lower and metal == "SILVER":
        return {
            "asset_class": LocalPriceEntry.AssetClass.COIN,
            "primary_key": f"coin:ca:silver_dollar_80:{year}:none",
            "fallback_keys": ["coin:ca:silver_dollar_80:common"],
            "grading_tier": grading_tier,
            "grade_bucket": grade_bucket,
            "finish_or_designation": "",
        }

    # 9. US classic & modern circulating coins
    is_key_or_variety = bool(
        getattr(item, "is_key_date", False)
        or str(getattr(item, "variety", "") or "").strip()
        or re.search(
            r"\b(small\s+date|doubled?\s+die|ddo|ddr|no\s+s|wide\s+am|close\s+am|"
            r"cheerios|extra\s+leaf|1922\s+no\s+d|1955\s+double|1972\s+double|1909-?s\s+vdb)\b",
            f"{title} {notes}",
            re.I,
        )
    )
    explicit_denom_slug = _detect_us_denom_slug("", denom)
    denom_slug = _detect_us_denom_slug(title, denom)
    for pat, series_slug in _US_COIN_SERIES_PATTERNS:
        if pat.search(lower):
            if (
                explicit_denom_slug != "coin"
                and series_slug in _SERIES_DENOM_MAP
                and _SERIES_DENOM_MAP[series_slug] != explicit_denom_slug
            ):
                continue
            if series_slug == "washington_quarter" and ("silver" in lower or (year.isdigit() and int(year) <= 1964)):
                series_slug = "washington_silver_quarter" if (year.isdigit() and int(year) <= 1964) else "washington_silver_proof_quarter"
            elif not is_key_or_variety and _is_post_1964_clad_us_coin(f"{title} {denom}", year, mint_mark, metal):
                return {
                    "asset_class": LocalPriceEntry.AssetClass.COIN,
                    "primary_key": f"coin:us:circulating_clad:{denom_slug}",
                    "fallback_keys": [],
                    "grading_tier": grading_tier,
                    "grade_bucket": grade_bucket,
                    "finish_or_designation": "",
                }
            exact_key = f"coin:us:{series_slug}:{year}:{mint_mark}"
            fallbacks = [] if is_key_or_variety else [f"coin:us:{series_slug}:common"]
            if not is_key_or_variety and year.isdigit() and int(year) >= 1965 and series_slug in {"washington_quarter", "roosevelt_dime", "jefferson_nickel", "lincoln_cent", "us_modern_dollar", "kennedy_half"}:
                fallbacks.append(f"coin:us:circulating_clad:{denom_slug}")
            return {
                "asset_class": LocalPriceEntry.AssetClass.COIN,
                "primary_key": exact_key,
                "fallback_keys": fallbacks,
                "grading_tier": grading_tier,
                "grade_bucket": grade_bucket,
                "finish_or_designation": finish_desig,
            }

    country_lower = country.lower()
    grading_svc = str(getattr(item, "grading_service", "") or "NONE").upper()
    is_us_coin = (
        country_lower in {"", "us", "usa", "united states", "united states of america"}
        or (
            grading_svc in {"PCGS", "NGC", "CACG", "ANACS", "ICG", "SEGS"}
            and not re.search(r"\b(?:pence|penny\s+black|euro|peso|yuan|yen|franc|mark|pound|shilling|krona|florin|rupee|canada|mexico|britain|uk|australia)\b", lower)
        )
    )
    if is_us_coin and denom_slug in {"cent", "nickel", "dime", "quarter", "half_dollar", "dollar"}:
        if denom_slug == "quarter" and year.isdigit() and int(year) <= 1964:
            return {
                "asset_class": LocalPriceEntry.AssetClass.COIN,
                "primary_key": f"coin:us:washington_silver_quarter:{year}:{mint_mark}",
                "fallback_keys": ["coin:us:washington_silver_quarter:common"],
                "grading_tier": grading_tier,
                "grade_bucket": grade_bucket,
                "finish_or_designation": finish_desig,
            }
        if denom_slug == "half_dollar" and year.isdigit() and int(year) <= 1964:
            return {
                "asset_class": LocalPriceEntry.AssetClass.COIN,
                "primary_key": f"coin:us:walking_liberty_half:{year}:{mint_mark}",
                "fallback_keys": ["coin:us:walking_liberty_half:common"],
                "grading_tier": grading_tier,
                "grade_bucket": grade_bucket,
                "finish_or_designation": finish_desig,
            }
        if not is_key_or_variety and _is_post_1964_clad_us_coin(f"{title} {denom}", year, mint_mark, metal):
            return {
                "asset_class": LocalPriceEntry.AssetClass.COIN,
                "primary_key": f"coin:us:circulating_clad:{denom_slug}",
                "fallback_keys": [],
                "grading_tier": grading_tier,
                "grade_bucket": grade_bucket,
                "finish_or_designation": "",
            }
        if denom_slug == "dollar" and year.isdigit() and int(year) >= 1971:
            return {
                "asset_class": LocalPriceEntry.AssetClass.COIN,
                "primary_key": f"coin:us:us_modern_dollar:{year}:{mint_mark}",
                "fallback_keys": ["coin:us:us_modern_dollar:common", "coin:us:circulating_clad:dollar"],
                "grading_tier": grading_tier,
                "grade_bucket": grade_bucket,
                "finish_or_designation": finish_desig,
            }

    country_iso = _slugify(country)[:8] if country else "world"
    if country_iso in {"united_states", "united_s", "usa", "us"}:
        country_iso = "us"
    base_slug = _slugify(series or title)[:64]
    return {
        "asset_class": LocalPriceEntry.AssetClass.COIN if category in {"COIN", "FLIPPER", "SLAB"} else LocalPriceEntry.AssetClass.OTHER,
        "primary_key": f"coin:{country_iso}:{base_slug}:{year}:{mint_mark}",
        "fallback_keys": [f"coin:{country_iso}:{base_slug}:common"],
        "grading_tier": grading_tier,
        "grade_bucket": grade_bucket,
        "finish_or_designation": finish_desig,
    }


def get_local_pricing_cache_version() -> int:
    try:
        ver = cache.get(_PRICE_CACHE_VERSION_KEY)
        if ver is None:
            cache.add(_PRICE_CACHE_VERSION_KEY, 1, timeout=None)
            return 1
        return int(ver)
    except Exception:
        return 1


def bump_local_pricing_cache_version() -> int:
    """Invalidate versioned local pricing cache entries without blocking Redis KEYS."""
    try:
        if not cache.add(_PRICE_CACHE_VERSION_KEY, 2, timeout=None):
            return int(cache.incr(_PRICE_CACHE_VERSION_KEY))
        return 2
    except Exception:
        return 1


def evaluate_entry_usd(
    entry: LocalPriceEntry,
    *,
    spot_map: dict[str, Decimal] | None = None,
    item_fine_ozt: Decimal = Decimal("0"),
    item_melt_usd: Decimal = Decimal("0"),
) -> tuple[Decimal, Decimal, Decimal]:
    """Evaluate a LocalPriceEntry into quantized (low, mid, high) USD bounds preserving 0 <= melt <= low <= mid <= high."""
    spots = spot_map or {}
    eff_metal = entry.metal_type if entry.metal_type not in {"", "NONE"} else ""
    eff_fine = item_fine_ozt if item_fine_ozt > 0 else (entry.fine_troy_oz or Decimal("0"))
    if eff_metal and eff_metal in spots and eff_fine > 0:
        eff_melt = (eff_fine * spots[eff_metal]).quantize(_CENT, rounding=ROUND_HALF_UP)
    else:
        eff_melt = item_melt_usd

    basis = entry.pricing_basis
    meta = entry.raw_meta if isinstance(entry.raw_meta, dict) else {}

    if basis == LocalPriceEntry.PricingBasis.SPOT_MULTIPLIER and eff_melt > Decimal("0"):
        mid_mult = entry.spot_multiplier or Decimal("1.00")
        low_mult = Decimal(str(meta.get("low_mult") or mid_mult))
        high_mult = Decimal(str(meta.get("high_mult") or mid_mult))
        low = (eff_melt * low_mult).quantize(_CENT, rounding=ROUND_HALF_UP)
        mid = (eff_melt * mid_mult).quantize(_CENT, rounding=ROUND_HALF_UP)
        high = (eff_melt * high_mult).quantize(_CENT, rounding=ROUND_HALF_UP)
    elif basis == LocalPriceEntry.PricingBasis.SPOT_PLUS_PREMIUM and eff_melt > Decimal("0"):
        pct = entry.premium_pct or Decimal("0")
        usd_add = entry.premium_usd or Decimal("0")
        mid = (eff_melt * (Decimal("1") + pct / Decimal("100")) + usd_add).quantize(_CENT, rounding=ROUND_HALF_UP)
        low_pct = Decimal(str(meta.get("low_premium_pct") if meta.get("low_premium_pct") is not None else pct))
        high_pct = Decimal(str(meta.get("high_premium_pct") if meta.get("high_premium_pct") is not None else pct))
        low = (eff_melt * (Decimal("1") + low_pct / Decimal("100")) + usd_add).quantize(_CENT, rounding=ROUND_HALF_UP)
        high = (eff_melt * (Decimal("1") + high_pct / Decimal("100")) + usd_add).quantize(_CENT, rounding=ROUND_HALF_UP)
    elif basis == LocalPriceEntry.PricingBasis.FACE_VALUE and entry.face_value_usd:
        fv = entry.face_value_usd
        low = max(fv, entry.low_usd or fv).quantize(_CENT, rounding=ROUND_HALF_UP)
        mid = max(fv, entry.mid_usd or fv).quantize(_CENT, rounding=ROUND_HALF_UP)
        high = max(mid, entry.high_usd or mid).quantize(_CENT, rounding=ROUND_HALF_UP)
    else:
        low = (entry.low_usd or Decimal("0.00")).quantize(_CENT, rounding=ROUND_HALF_UP)
        mid = (entry.mid_usd or Decimal("0.00")).quantize(_CENT, rounding=ROUND_HALF_UP)
        high = (entry.high_usd or Decimal("0.00")).quantize(_CENT, rounding=ROUND_HALF_UP)

    if eff_melt > Decimal("0"):
        low = max(low, eff_melt)
        mid = max(mid, low)
    low = max(low, Decimal("0.00"))
    mid = max(mid, low)
    high = max(high, mid)
    return low, mid, high


def _pick_best_entry(
    key: str,
    grading_tier: str,
    grade_bucket: str,
    finish: str,
    now: Any,
) -> tuple[LocalPriceEntry | None, bool]:
    """Return (entry, interpolated) for a canonical key using deterministic precedence."""
    base_qs = LocalPriceEntry.objects.filter(
        canonical_key=key,
        is_active=True,
    ).filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))

    # Tier preference: exact tier -> RAW (for Tier-3 or ungraded fallback)
    tier_order = [grading_tier]
    if grading_tier == "TIER_3":
        tier_order.append("RAW")
    elif grading_tier != "RAW":
        tier_order.append("RAW")

    finish_order = [finish, ""] if finish else [""]

    for tier in tier_order:
        tier_qs = base_qs.filter(grading_tier=tier)
        # 1. Exact grade bucket + finish
        for fin in finish_order:
            exact = tier_qs.filter(grade_bucket=grade_bucket, finish_or_designation=fin).order_by(
                "source_priority", "-as_of_date"
            ).first()
            if exact:
                return exact, False

        # 2. ANY grade bucket (e.g. bullion/face-value curves)
        for fin in finish_order:
            any_row = tier_qs.filter(grade_bucket="ANY", finish_or_designation=fin).order_by(
                "source_priority", "-as_of_date"
            ).first()
            if any_row:
                return any_row, False

        # 3. Adjacent grade bucket interpolation on COIN_GRADE_LADDER
        if grade_bucket in COIN_GRADE_LADDER:
            entries = list(tier_qs.filter(finish_or_designation__in=finish_order).order_by("source_priority", "-as_of_date"))
            if entries:
                by_bucket: dict[str, LocalPriceEntry] = {}
                for e in entries:
                    by_bucket.setdefault(e.grade_bucket, e)
                idx = COIN_GRADE_LADDER.index(grade_bucket)
                lower_idx = max((i for i in range(idx) if COIN_GRADE_LADDER[i] in by_bucket), default=None)
                upper_idx = min((i for i in range(idx + 1, len(COIN_GRADE_LADDER)) if COIN_GRADE_LADDER[i] in by_bucket), default=None)
                if lower_idx is not None and upper_idx is not None:
                    lo_e = by_bucket[COIN_GRADE_LADDER[lower_idx]]
                    hi_e = by_bucket[COIN_GRADE_LADDER[upper_idx]]
                    frac = Decimal(idx - lower_idx) / Decimal(upper_idx - lower_idx)
                    # Build synthetic interpolated copy (unsaved) inheriting higher-priority source
                    lo_e.low_usd = (lo_e.low_usd + (hi_e.low_usd - lo_e.low_usd) * frac).quantize(_CENT, rounding=ROUND_HALF_UP)
                    lo_e.mid_usd = (lo_e.mid_usd + (hi_e.mid_usd - lo_e.mid_usd) * frac).quantize(_CENT, rounding=ROUND_HALF_UP)
                    lo_e.high_usd = (lo_e.high_usd + (hi_e.high_usd - lo_e.high_usd) * frac).quantize(_CENT, rounding=ROUND_HALF_UP)
                    return lo_e, True
                nearest = lower_idx if lower_idx is not None else upper_idx
                if nearest is not None and abs(nearest - idx) <= 1:
                    return by_bucket[COIN_GRADE_LADDER[nearest]], True

        # 4. Baseline fallback for common/1943 series entries (covers PR_PF, ANY, GENUINE, MS60+)
        if key.endswith(":common") or key.startswith("coin:us:lincoln_cent:1943:"):
            baseline = (
                tier_qs.filter(
                    finish_or_designation__in=finish_order,
                    grade_bucket__in=["VF", "MS63_64", "ANY", "GENUINE"],
                )
                .order_by("source_priority", "-as_of_date")
                .first()
            )
            if baseline:
                return baseline, True

    return None, False


def lookup_local_price(
    item: Any,
    spot_map: dict[str, Decimal] | None = None,
) -> dict[str, Any] | None:
    """Resolve deterministic local price for an item from LocalPriceEntry, honoring spot & melt invariants."""
    keys = build_canonical_pricing_keys(item)
    spots = spot_map or {}
    fine_ozt = Decimal(str(getattr(item, "fine_troy_oz", None) or 0))
    melt_usd = Decimal(str(getattr(item, "melt_value_unit", None) or 0))
    metal = str(getattr(item, "metal_type", "") or "NONE").upper()
    if melt_usd <= Decimal("0") and metal in spots and fine_ozt > 0:
        melt_usd = (fine_ozt * spots[metal]).quantize(_CENT, rounding=ROUND_HALF_UP)

    ver = get_local_pricing_cache_version()
    is_details_item = bool(
        getattr(item, "is_details_grade", False)
        or (getattr(item, "surface_problems", None) or [])
    )
    eff_grade_bucket = keys["grade_bucket"]
    eff_grading_tier = keys["grading_tier"]
    details_suppressed = False
    if is_details_item and eff_grade_bucket in {"MS60_62", "MS63_64", "MS65_66", "MS67_68", "MS69", "MS70", "MS69_70", "MS60+", "PR_PF", "AU", "AU50_58", "GRADE_9", "GRADE_9_5", "GRADE_10"}:
        # Suppress straight-grade MS/PF price-guide premiums on Details/problem coins.
        eff_grade_bucket = "ANY"
        eff_grading_tier = "RAW"
        details_suppressed = True
    spot_sig = "|".join(f"{k}:{spots[k]}" for k in sorted(spots))
    raw_sig = (
        f"v{ver}|{keys['primary_key']}|{','.join(keys['fallback_keys'])}|"
        f"{eff_grading_tier}|{eff_grade_bucket}|{keys['finish_or_designation']}|"
        f"{int(is_details_item)}|{fine_ozt}|{melt_usd}|{spot_sig}"
    )
    cache_key = f"ref:price:v{ver}:{hashlib.sha256(raw_sig.encode()).hexdigest()[:24]}"
    try:
        cached = cache.get(cache_key)
        if isinstance(cached, dict) and cached.get("market_value"):
            out = dict(cached)
            out["market_value"] = Decimal(str(out["market_value"]))
            out["value"] = Decimal(str(out["value"]))
            return out
        if cached is False:
            return None
    except Exception as exc:
        logger.debug("Local pricing cache read skipped: %s", exc)

    now = timezone.now()
    is_key_date = bool(getattr(item, "is_key_date", False))
    candidate_keys = [keys["primary_key"], *keys["fallback_keys"]]

    matched_entry: LocalPriceEntry | None = None
    interpolated = False
    for idx, ckey in enumerate(candidate_keys):
        # Never substitute a generic `:common` baseline for a flagged key-date coin unless exact key matched first.
        if idx > 0 and is_key_date and ckey.endswith(":common"):
            continue
        entry, was_interp = _pick_best_entry(
            ckey,
            eff_grading_tier,
            eff_grade_bucket,
            keys["finish_or_designation"],
            now,
        )
        if entry is not None:
            matched_entry = entry
            interpolated = was_interp
            break

    if matched_entry is None:
        try:
            cache.set(cache_key, False, timeout=300)
        except Exception as exc:
            logger.debug("Local pricing miss cache write skipped: %s", exc)
        return None

    low, mid, high = evaluate_entry_usd(
        matched_entry,
        spot_map=spots,
        item_fine_ozt=fine_ozt,
        item_melt_usd=melt_usd,
    )
    if mid <= Decimal("0"):
        return None

    res = {
        "source": "LOCAL_PRICE_REGISTRY",
        "entry_source": matched_entry.source_name,
        "canonical_key": matched_entry.canonical_key,
        "grading_tier": matched_entry.grading_tier,
        "grade_bucket": matched_entry.grade_bucket,
        "pricing_basis": matched_entry.pricing_basis,
        "market_value": mid,
        "value": mid,
        "low_usd": str(low),
        "mid_usd": str(mid),
        "high_usd": str(high),
        "as_of_date": matched_entry.as_of_date.isoformat(),
        "sample_count": matched_entry.sample_count,
        "source_priority": matched_entry.source_priority,
        "is_live_synced": matched_entry.source_priority < 70,
        "interpolated": interpolated,
        "details_suppressed": details_suppressed,
        "label": f"{matched_entry.source_name} ({matched_entry.canonical_key})",
    }
    try:
        cache_payload = dict(res)
        cache_payload["market_value"] = str(mid)
        cache_payload["value"] = str(mid)
        cache.set(cache_key, cache_payload, timeout=_PRICE_CACHE_TTL_SECONDS)
    except Exception as exc:
        logger.debug("Local pricing cache read skipped: %s", exc)
    return res
