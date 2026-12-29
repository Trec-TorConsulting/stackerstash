"""Deterministic, strict reference matching helpers (kb-fix-4).

Prefer no answer over a wrong or order-dependent answer on every lookup path.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any

KNOWN_US_MINTS: frozenset[str] = frozenset({"", "P", "D", "S", "O", "CC", "C", "W"})

_UNMARKED_MINT_TOKENS: frozenset[str] = frozenset({"", "PLAIN", "NONE", "NO MINT MARK"})

_DESIGN_QUALIFIERS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("vdb", ("vdb", "v.d.b.")),
    ("type_2", ("type 2", "type ii", "t2")),
    ("type_1", ("type 1", "type i", "t1")),
    ("high_relief", ("high relief",)),
    ("small_date", ("small date",)),
    ("large_date", ("large date",)),
    ("enhanced_rev_proof", ("enhanced reverse proof", "enhanced rev proof")),
    ("reverse_proof", ("reverse proof", "rev proof")),
    ("v75", ("v75",)),
    ("satin", ("satin",)),
    ("proof", ("proof", "pf", "pr")),
    ("silver", ("silver",)),
    ("clad", ("clad",)),
    ("steel", ("steel",)),
    ("copper", ("copper", "bronze")),
    ("zinc", ("zinc",)),
)

_COIN_FACT_FIELDS: tuple[str, ...] = (
    "original_mintage",
    "survival_estimate_total",
    "survival_estimate_ms",
    "key_date_tier",
)

_CARD_BRANDS: tuple[str, ...] = (
    "topps chrome",
    "panini prizm",
    "topps",
    "panini",
    "donruss",
    "bowman",
    "upper deck",
    "fleer",
    "score",
    "wizards",
    "wotc",
    "konami",
    "pokemon",
    "magic",
    "mtg",
    "yugioh",
    "yu-gi-oh",
)

_FRANCHISE_ALIASES: dict[str, str] = {
    "pokemon": "POKEMON",
    "pokémon": "POKEMON",
    "pikachu": "POKEMON",
    "charizard": "POKEMON",
    "magic": "MTG",
    "mtg": "MTG",
    "magic the gathering": "MTG",
    "yugioh": "YUGIOH",
    "yu-gi-oh": "YUGIOH",
    "nfl": "FOOTBALL",
    "football": "FOOTBALL",
    "mlb": "BASEBALL",
    "baseball": "BASEBALL",
    "nba": "BASKETBALL",
    "basketball": "BASKETBALL",
    "nhl": "HOCKEY",
    "hockey": "HOCKEY",
    "soccer": "SOCCER",
    "futbol": "SOCCER",
}

_FRB_CITY_TO_LETTER: dict[str, str] = {
    "BOSTON": "A",
    "NEW YORK": "B",
    "PHILADELPHIA": "C",
    "CLEVELAND": "D",
    "RICHMOND": "E",
    "ATLANTA": "F",
    "CHICAGO": "G",
    "ST. LOUIS": "H",
    "ST LOUIS": "H",
    "MINNEAPOLIS": "I",
    "KANSAS CITY": "J",
    "DALLAS": "K",
    "SAN FRANCISCO": "L",
}

_FRB_NUM_TO_LETTER: dict[str, str] = {
    "1": "A",
    "2": "B",
    "3": "C",
    "4": "D",
    "5": "E",
    "6": "F",
    "7": "G",
    "8": "H",
    "9": "I",
    "10": "J",
    "11": "K",
    "12": "L",
}


def norm_alnum(text: Any) -> str:
    return "".join(ch for ch in str(text or "").lower() if ch.isalnum())


def norm_words(text: Any) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


def normalize_mint_mark(mint_mark: Any) -> str:
    """Normalize blank/plain/none mint labels to ``""``; uppercase everything else."""
    mm = str(mint_mark or "").strip().upper()
    if mm in _UNMARKED_MINT_TOKENS:
        return ""
    return mm


def is_unmarked_philadelphia_era(series: str, year: int) -> bool:
    """Return True if Philadelphia coins of ``series`` carried no mint mark in ``year``."""
    s = norm_words(series)
    if not s:
        return False

    # Modern bullion issues: blank does not equate to 'P'.
    if any(
        tok in s
        for tok in (
            "silver eagle",
            "gold eagle",
            "platinum eagle",
            "palladium eagle",
            "gold buffalo",
            "american eagle",
        )
    ):
        return False

    # Cents: unmarked except 2017-P.
    if any(tok in s for tok in ("cent", "penny")):
        return year != 2017

    # Nickels: 1943-1945 war nickels and 1980+ carried 'P'.
    if "nickel" in s or "5 cent" in s:
        return year <= 1942 or (1946 <= year <= 1979)

    # Small dollars: SBA (1979+), Sacagawea, Native American, Presidential, Innovation carry 'P'.
    if any(
        tok in s
        for tok in ("susan b anthony", "sba", "sacagawea", "native american", "presidential", "innovation")
    ):
        return False

    # Dimes, quarters, half dollars: unmarked through 1979.
    if any(tok in s for tok in ("dime", "quarter", "half dollar", "half", "walker", "walking liberty", "franklin", "kennedy", "mercury", "roosevelt", "standing liberty", "washington", "wisconsin", "kansas", "minnesota", "delaware")):
        return year <= 1979

    # Classic dollars (Morgan, Peace, Trade, Seated, Bust, Eisenhower): unmarked through 1978.
    if any(tok in s for tok in ("morgan", "peace", "trade dollar", "eisenhower", "ike", "dollar")):
        return year <= 1978

    # Pre-1933 U.S. gold denominations.
    if any(tok in s for tok in ("double eagle", "half eagle", "quarter eagle", "saint gaudens", "eagle")):
        return year <= 1933

    return False


def _extract_design_qualifiers(text: str) -> set[str]:
    low = norm_words(text)
    found: set[str] = set()
    for canon, aliases in _DESIGN_QUALIFIERS:
        for alias in aliases:
            if re.search(rf"\b{re.escape(alias)}\b", low):
                found.add(canon)
                break
    return found


def _coin_fact_signature(row: dict[str, Any]) -> tuple[Any, ...]:
    return tuple(row.get(f) for f in _COIN_FACT_FIELDS)


def _row_sort_key(row: dict[str, Any]) -> str:
    return "|".join(str(row.get(k) or "") for k in ("series_name", "year", "mint_mark", "variety", "ref_key", "original_mintage"))


def _resolve_coin_candidates(candidates: list[dict[str, Any]], title: str) -> dict[str, Any] | None:
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]

    # Try narrowing strictly by explicit design qualifiers present in the query title.
    q_quals = _extract_design_qualifiers(title)
    if q_quals:
        narrowed = []
        for row in candidates:
            r_blob = f"{row.get('series_name') or ''} {row.get('variety') or ''} {row.get('mint_mark') or ''} {row.get('notes') or ''}"
            r_quals = _extract_design_qualifiers(r_blob)
            if q_quals.issubset(r_quals):
                narrowed.append(row)
        if len(narrowed) == 1:
            return narrowed[0]
        if narrowed:
            candidates = narrowed

    # If multiple rows still remain, accept only if all factual fields agree.
    sigs = {_coin_fact_signature(r) for r in candidates}
    if len(sigs) > 1:
        return None
    return sorted(candidates, key=_row_sort_key)[0]


def build_coin_master_index(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Build an order-independent coin master index storing candidate lists per key."""
    by_key: dict[tuple[str, int, str], list[dict[str, Any]]] = {}
    series_words_by_key: dict[str, str] = {}
    for row in rows:
        raw_series = str(row.get("series_name") or "").strip()
        ser_norm = norm_alnum(raw_series)
        yr_raw = str(row.get("year") or "").strip()
        if not ser_norm or not yr_raw.isdigit():
            continue
        yi = int(yr_raw)
        mm = normalize_mint_mark(row.get("mint_mark"))
        by_key.setdefault((ser_norm, yi, mm), []).append(row)
        series_words_by_key.setdefault(ser_norm, norm_words(raw_series))
    return {"by_key": by_key, "series_words": series_words_by_key}


def _collect_for_series_year_mint(
    by_key: dict[tuple[str, int, str], list[dict[str, Any]]],
    ser_norm: str,
    ser_words: str,
    year: int,
    mm: str,
) -> list[dict[str, Any]]:
    hits = list(by_key.get((ser_norm, year, mm)) or [])
    if mm == "" and is_unmarked_philadelphia_era(ser_words, year):
        hits.extend(by_key.get((ser_norm, year, "P")) or [])
    elif mm == "P" and is_unmarked_philadelphia_era(ser_words, year):
        hits.extend(by_key.get((ser_norm, year, "")) or [])
    return hits


def lookup_coin_master_candidate(
    index: dict[str, Any],
    *,
    series: str,
    title: str,
    year: Any,
    mint_mark: Any,
) -> dict[str, Any] | None:
    """Strictly look up a coin row requiring exact series, year, and mint."""
    m_yr = re.search(r"\b(1[7-9]\d{2}|20[0-2]\d)\b", str(year or title or ""))
    if not m_yr:
        return None
    yi = int(m_yr.group(1))

    mm = normalize_mint_mark(mint_mark)
    if mm not in KNOWN_US_MINTS:
        return None

    by_key: dict[tuple[str, int, str], list[dict[str, Any]]] = index["by_key"]
    series_words_map: dict[str, str] = index["series_words"]

    ser_norm = norm_alnum(series)
    if ser_norm:
        ser_words = series_words_map.get(ser_norm) or norm_words(series)
        hits = _collect_for_series_year_mint(by_key, ser_norm, ser_words, yi, mm)
        return _resolve_coin_candidates(hits, title)

    # Title-based lookup: match whole series names only; must leave exactly one series.
    t_words = norm_words(title)
    if not t_words:
        return None
    matched_series: dict[str, list[dict[str, Any]]] = {}
    for s_key, s_words in series_words_map.items():
        if not s_words:
            continue
        if not re.search(rf"\b{re.escape(s_words)}\b", t_words):
            continue
        hits = _collect_for_series_year_mint(by_key, s_key, s_words, yi, mm)
        if hits:
            matched_series[s_key] = hits

    if len(matched_series) != 1:
        return None
    only_hits = next(iter(matched_series.values()))
    return _resolve_coin_candidates(only_hits, title)


def variety_mint_matches(
    row_mint: Any,
    cand_mint: Any,
    *,
    series: str = "",
    year: int | None = None,
) -> bool:
    """Match a variety/key-date mint against a candidate coin mint.

    Blank ``row_mint`` means **unmarked** (not a wildcard). Only ``ANY``/``ALL``
    matches every mint.
    """
    raw = str(row_mint or "").strip().upper()
    cm = normalize_mint_mark(cand_mint)

    if raw in {"ANY", "ALL"}:
        return True

    tokens_raw = [t.strip() for t in re.split(r"[/,;\s]+", raw) if t.strip()]
    if not tokens_raw or raw in _UNMARKED_MINT_TOKENS:
        if cm == "":
            return True
        if cm == "P" and year is not None and is_unmarked_philadelphia_era(series, year):
            return True
        return False

    tokens = {normalize_mint_mark(t) for t in tokens_raw}
    if "ANY" in tokens or "ALL" in tokens:
        return True
    if cm in tokens:
        return True
    if year is not None and is_unmarked_philadelphia_era(series, year):
        if cm == "" and "P" in tokens:
            return True
        if cm == "P" and "" in tokens:
            return True
    return False


def _detect_brand(text: str) -> str:
    low = norm_words(text)
    for brand in _CARD_BRANDS:
        if re.search(rf"\b{re.escape(brand)}\b", low):
            return brand
    return ""


def _detect_franchise(text: str) -> str:
    low = norm_words(text)
    for alias, canon in _FRANCHISE_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", low):
            return canon
    return ""


def _extract_year_int(text: Any) -> int | None:
    m = re.search(r"\b(19\d{2}|20[0-3]\d)\b", str(text or ""))
    return int(m.group(1)) if m else None


def _extract_card_number(text: str) -> str:
    m = re.search(r"#\s*([A-Za-z0-9-]+)", str(text or ""))
    return m.group(1).strip().lower() if m else ""


def match_card_candidates(
    candidates: list[dict[str, Any]],
    *,
    card_game: str = "",
    set_code: str = "",
    set_name: str = "",
    card_number: str = "",
    year: Any = "",
    brand: str = "",
    query_text: str = "",
) -> dict[str, Any] | None:
    """Strictly match a trading/sports card candidate list.

    - With both ``set_code`` and ``card_number``: match within one franchise with
      zero conflicts and exactly one candidate.
    - Otherwise: require candidate ``card_name`` (whole-word match) PLUS at least
      two corroborated fields among {set, number, year, brand}, zero conflicts,
      and exactly one candidate.
    """
    if not candidates:
        return None

    q_game = str(card_game or "").strip().upper() or _detect_franchise(query_text)
    q_set_code = str(set_code or "").strip().lower()
    q_set_name = norm_words(set_name)
    q_num = str(card_number or "").strip().lower() or _extract_card_number(query_text)
    q_year = _extract_year_int(year) or _extract_year_int(query_text)
    q_brand = _detect_brand(brand) or _detect_brand(set_name) or _detect_brand(query_text)
    q_words = norm_words(query_text)

    # Case A: Both set_code and card_number supplied.
    if q_set_code and q_num:
        hits: list[dict[str, Any]] = []
        for cand in candidates:
            c_sc = str(cand.get("set_code") or "").strip().lower()
            c_cn = str(cand.get("card_number") or "").strip().lower()
            if c_sc != q_set_code or c_cn != q_num or c_cn == "set_index":
                continue
            c_game = str(cand.get("card_game") or "").strip().upper()
            if q_game and c_game and c_game != q_game:
                continue
            c_year = _extract_year_int(cand.get("release_year") or cand.get("year"))
            if q_year is not None and c_year is not None and c_year != q_year:
                continue
            c_brand = _detect_brand(f"{cand.get('set_name') or ''} {cand.get('brand') or ''}")
            if q_brand and c_brand and c_brand != q_brand:
                continue
            hits.append(cand)
        return hits[0] if len(hits) == 1 else None

    # Case B: Missing set_code or card_number -> require name + >=2 corroborated fields.
    if not q_words:
        return None
    hits = []
    for cand in candidates:
        if str(cand.get("card_number") or "").strip().lower() == "set_index":
            continue
        c_name = norm_words(cand.get("card_name") or "")
        if not c_name or not re.search(rf"\b{re.escape(c_name)}\b", q_words):
            continue

        c_game = str(cand.get("card_game") or "").strip().upper()
        if q_game and c_game and c_game != q_game:
            continue

        corroborated = 0
        conflict = False

        # Year
        c_year = _extract_year_int(cand.get("release_year") or cand.get("year"))
        if q_year is not None and c_year is not None:
            if q_year == c_year:
                corroborated += 1
            else:
                conflict = True

        # Brand
        c_brand = _detect_brand(f"{cand.get('set_name') or ''} {cand.get('brand') or ''}")
        if q_brand and c_brand:
            if q_brand == c_brand:
                corroborated += 1
            else:
                conflict = True

        # Set (code or name)
        c_sc = str(cand.get("set_code") or "").strip().lower()
        c_sn = norm_words(cand.get("set_name") or "")
        if q_set_code and c_sc:
            if q_set_code == c_sc:
                corroborated += 1
            else:
                conflict = True
        elif q_set_name and c_sn:
            if q_set_name == c_sn:
                corroborated += 1
            else:
                conflict = True
        elif c_sn and re.search(rf"\b{re.escape(c_sn)}\b", q_words):
            corroborated += 1

        # Card number
        c_cn = str(cand.get("card_number") or "").strip().lower()
        if q_num and c_cn:
            if q_num == c_cn:
                corroborated += 1
            else:
                conflict = True

        if not conflict and corroborated >= 2:
            hits.append(cand)

    return hits[0] if len(hits) == 1 else None


def normalize_star_series(series: Any) -> str:
    """Normalize series year preserving suffix letters (e.g. ``2017-A`` -> ``2017A``)."""
    return re.sub(r"[\s-]+", "", str(series or "").strip().upper())


def normalize_star_denomination(denomination: Any) -> Decimal | None:
    """Parse a banknote denomination to an exact numeric dollar value."""
    raw = str(denomination or "").strip().upper()
    if not raw:
        return None
    cleaned = raw.replace("$", "").replace(",", "").strip()
    cleaned = re.sub(r"\s*DOLLARS?$", "", cleaned).strip()
    if not cleaned:
        return None
    try:
        val = Decimal(cleaned)
    except (InvalidOperation, ValueError):
        return None
    return val if val > 0 else None


def normalize_frb_district(district: Any) -> str:
    """Normalize an FRB district (letter, code like ``A1``, number, or bank city) to ``A``-``L``."""
    raw = str(district or "").strip().upper()
    if not raw:
        return ""
    if raw in _FRB_CITY_TO_LETTER:
        return _FRB_CITY_TO_LETTER[raw]
    if raw in _FRB_NUM_TO_LETTER:
        return _FRB_NUM_TO_LETTER[raw]
    m = re.fullmatch(r"([A-L])(?:1[0-2]|[1-9])?", raw)
    if m:
        return m.group(1)
    return raw


def normalize_star_block(block: Any) -> str:
    """Normalize a star note serial block prefix (uppercase letters, stripping ``*``/spaces)."""
    raw = str(block or "").strip().upper().replace("*", "").replace(" ", "")
    return raw


def detect_banknote_catalog_query(
    catalog_number: str = "",
    ocr_text: str = "",
    *,
    pick_number: str = "",
    friedberg_number: str = "",
) -> tuple[str | None, str]:
    """Return ``(system, compact_key)`` where ``system`` is ``"pick"`` or ``"friedberg"``.

    Never mixes or falls back across catalog systems.
    """
    if pick_number and str(pick_number).strip():
        compact = "".join(ch for ch in str(pick_number).upper() if ch.isalnum())
        if compact.startswith("PICK"):
            compact = "P" + compact[4:]
        elif not compact.startswith("P"):
            compact = "P" + compact
        return "pick", compact

    if friedberg_number and str(friedberg_number).strip():
        compact = "".join(ch for ch in str(friedberg_number).upper() if ch.isalnum())
        if compact.startswith("FRIEDBERG"):
            compact = "FR" + compact[9:]
        elif not compact.startswith("FR"):
            compact = "FR" + compact
        return "friedberg", compact

    raw_cat = str(catalog_number or "").strip().upper()
    if raw_cat:
        m_pick = re.fullmatch(r"(?:PICK|P)[.\s#-]*(\d{1,5}[A-Z]?)", raw_cat)
        if m_pick:
            return "pick", f"P{m_pick.group(1)}"
        m_fr = re.fullmatch(r"(?:FRIEDBERG|FR)[.\s#-]*(\d{1,5}[A-Z]?)", raw_cat)
        if m_fr:
            return "friedberg", f"FR{m_fr.group(1)}"
        return None, ""

    upper = str(ocr_text or "").upper()
    m_fr = re.search(r"\b(?:FRIEDBERG|FR)[.\s#-]*(\d{1,5}[A-Z]?)\b", upper)
    if m_fr:
        return "friedberg", f"FR{m_fr.group(1)}"
    m_pick = re.search(r"\b(?:PICK|P)[.\s#-]*(\d{1,5}[A-Z]?)\b", upper)
    if m_pick:
        return "pick", f"P{m_pick.group(1)}"
    return None, ""
