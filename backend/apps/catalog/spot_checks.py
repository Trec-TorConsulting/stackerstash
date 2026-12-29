"""Deterministic, offline spot-check engine backed by the compiled 15-sheet corpus."""

from __future__ import annotations

import functools
import json
import re
from pathlib import Path
from typing import Any

from apps.catalog.reference_matching import normalize_mint_mark, variety_mint_matches

COMPILED_DIR = Path(__file__).resolve().parent / "fixtures" / "reference" / "compiled"
CHUNKS_DIR = COMPILED_DIR / "chunks"


@functools.lru_cache(maxsize=1)
def _load_compiled_chunks() -> dict[str, list[dict[str, Any]]]:
    """Lazy-load compiled JSON chunks once per process."""
    out: dict[str, list[dict[str, Any]]] = {}
    if not CHUNKS_DIR.exists():
        return out
    for path in sorted(CHUNKS_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                out[path.stem] = data
        except Exception:
            out[path.stem] = []
    return out


def _norm_mint(mint: Any) -> str:
    m = str(mint or "").strip().upper()
    if m in {"ANY", "ALL"}:
        return "ANY"
    return normalize_mint_mark(m)


def _norm_series(text: Any) -> str:
    s = re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()
    return s


_SERIES_BOUNDARY_TOKENS = (
    "morgan",
    "peace",
    "buffalo nickel",
    "indian head nickel",
    "jefferson",
    "mercury",
    "roosevelt",
    "standing liberty",
    "washington",
    "wisconsin",
    "kansas",
    "minnesota",
    "delaware",
    "walking liberty",
    "capped bust",
    "early large cent",
    "large cent",
    "flowing hair",
    "draped bust",
    "franklin",
    "kennedy",
    "lincoln",
    "indian head cent",
)

_CIRCULATING_DENOM_TOKENS = ("nickel", "cent", "dime", "quarter", "half dollar")
_BULLION_SERIES_TOKENS = ("gold buffalo", "platinum", "palladium", "gold eagle", "silver eagle", "american buffalo")


@functools.lru_cache(maxsize=1)
def _load_year_indexed_chunks() -> dict[str, dict[Any, list[dict[str, Any]]]]:
    """Index varieties_errors and key_dates by integer year (plus None bucket for yearless rows)."""
    chunks = _load_compiled_chunks()
    out: dict[str, dict[Any, list[dict[str, Any]]]] = {}
    for key in ("varieties_errors", "key_dates"):
        buckets: dict[Any, list[dict[str, Any]]] = {}
        for row in chunks.get(key, []):
            raw_yr = row.get("year") if "year" in row else row.get("Year")
            s = str(raw_yr or "").strip()
            if s.endswith(".0"):
                s = s[:-2]
            bk: Any = int(s) if s.isdigit() else None
            buckets.setdefault(bk, []).append(row)
        out[key] = buckets
    return out


def _rows_for_year(key: str, year: int | None) -> list[dict[str, Any]]:
    idx = _load_year_indexed_chunks().get(key) or {}
    if year is None:
        return list(idx.get(None) or [])
    return list(idx.get(year) or []) + list(idx.get(None) or [])


def _has_token(text: str, token: str) -> bool:
    return bool(re.search(rf"\b{re.escape(token)}\b", text))


def _series_matches(row_series: str, cand_series: str, cand_title: str) -> bool:
    rs = _norm_series(row_series)
    if not rs:
        return False
    cs = _norm_series(cand_series)
    ct = _norm_series(cand_title)
    cand_blob = f"{cs} {ct}".strip()

    # Prevent circulating base-metal/silver series from cross-matching bullion series
    # (e.g. "Buffalo Nickel" must never match "2024 American Gold Buffalo").
    row_is_circulating = any(_has_token(rs, tok) for tok in _CIRCULATING_DENOM_TOKENS)
    cand_is_bullion_conflict = any(_has_token(cand_blob, tok) for tok in _BULLION_SERIES_TOKENS) and not any(
        _has_token(cand_blob, tok) for tok in ("nickel", "5 cent", "5 cents")
    )
    if row_is_circulating and cand_is_bullion_conflict:
        return False
    if "gold" in cand_blob.split() and "gold" not in rs.split() and row_is_circulating:
        return False

    if rs == cs or _has_token(cs, rs) or (cs and len(cs) >= 6 and _has_token(rs, cs)):
        return True
    if len(rs) >= 8 and _has_token(ct, rs):
        return True
    for token in _SERIES_BOUNDARY_TOKENS:
        if _has_token(rs, token) and (_has_token(cs, token) or _has_token(ct, token)):
            return True
    return False


def _extract_year_int(candidate: dict[str, Any]) -> int | None:
    yr = str(candidate.get("year") or "").strip()
    if yr.isdigit():
        return int(yr)
    m = re.search(r"\b(1[7-9]\d{2}|20[0-2]\d)\b", str(candidate.get("title") or ""))
    return int(m.group(1)) if m else None


def _extract_mint(candidate: dict[str, Any]) -> str:
    mm = str(candidate.get("mint_mark") or "").strip().upper()
    if mm:
        return _norm_mint(mm)
    m = re.search(r"\b(?:1[7-9]\d{2}|20[0-2]\d)[- ]([PDSW]|CC|O)\b", str(candidate.get("title") or "").upper())
    return m.group(1) if m else ""


def _row_year_matches(row_year: Any, cand_year: int | None) -> bool:
    s = str(row_year or "").strip()
    if not s or s.lower() == "any":
        return False
    if cand_year is None:
        return False
    if s.isdigit():
        return int(s) == cand_year
    m = re.match(r"^(\d{4})\.0+$", s)
    if m:
        return int(m.group(1)) == cand_year
    if "-" in s:
        parts = re.findall(r"\d{4}", s)
        if len(parts) == 2:
            return int(parts[0]) <= cand_year <= int(parts[1])
    return str(cand_year) in s


def _mint_matches(
    row_mint: Any,
    cand_mint: str,
    *,
    series: str = "",
    year: int | None = None,
) -> bool:
    return variety_mint_matches(row_mint, cand_mint, series=series, year=year)


def _make_check(
    *,
    kind: str,
    title: str,
    how_to_check: list[str],
    priority: int,
    pmd_check: str = "",
    ref_key: str = "",
    key_tier: str = "",
    error_type: str = "",
    catalog_code: str = "",
) -> dict[str, Any]:
    cleaned = [str(x).strip() for x in how_to_check if str(x or "").strip()]
    return {
        "kind": kind,
        "title": title.strip(),
        "how_to_check": cleaned,
        "pmd_check": str(pmd_check or "").strip(),
        "priority": int(priority),
        "ref_key": str(ref_key or "").strip(),
        "key_tier": str(key_tier or "").strip(),
        "error_type": str(error_type or "").strip(),
        "catalog_code": str(catalog_code or "").strip(),
    }


def _transition_and_metallurgy_checks(candidate: dict[str, Any], specs: dict[str, Any]) -> list[dict[str, Any]]:
    from apps.catalog.reference_data.constants import parse_canonical_denomination

    checks: list[dict[str, Any]] = []
    title_l = str(candidate.get("title") or "").lower()
    series_l = str(candidate.get("series") or "").lower()
    denom_l = str(candidate.get("denomination") or "").lower()
    country_l = str(candidate.get("country") or "").lower()
    metal_u = str(candidate.get("metal_type") or "").upper()
    year = _extract_year_int(candidate)
    is_us = bool(country_l) and bool(re.search(r"\b(?:united\s+states|u\.?s\.?a?|america)\b", country_l))

    if is_us and year is not None:
        denom_code = parse_canonical_denomination(denom_l, title_l, series_l)
        is_nickel = denom_code == "NICKEL"
        is_dime = denom_code == "DIME"
        is_quarter = denom_code == "QUARTER"
        is_half = denom_code == "HALF_DOLLAR"
        is_cent = denom_code == "CENT"

        if is_cent and year == 1943:
            checks.append(
                _make_check(
                    kind="COMPOSITION",
                    title="1943 Wartime Steel vs Off-Metal Copper Check",
                    how_to_check=[
                        "Normal 1943 cents are zinc-coated steel, stick to a magnet, and weigh ~2.70 g.",
                        "A non-magnetic 1943 cent weighing ~3.11 g is the famous copper off-metal rarity (requires certification).",
                    ],
                    pmd_check="Replated steel cents are common; genuine copper cents are non-magnetic.",
                    priority=2,
                )
            )
        elif is_cent and year == 1944:
            checks.append(
                _make_check(
                    kind="COMPOSITION",
                    title="1944 Bronze vs Wrong-Planchet Steel Check",
                    how_to_check=[
                        "Normal 1944 cents are 95% copper (bronze), non-magnetic, and weigh ~3.11 g.",
                        "Test with a magnet and 0.01 g scale: a magnetic 1944 cent weighing ~2.70 g is the rare 1944 steel wrong-planchet error.",
                    ],
                    pmd_check="Aftermarket plated bronze cents weigh ~3.11 g and will not stick to a magnet.",
                    priority=2,
                )
            )
        elif is_cent and year == 1982:
            checks.append(
                _make_check(
                    kind="COMPOSITION",
                    title="1982 Copper vs Zinc & Small/Large Date Check",
                    how_to_check=[
                        "Weigh on a 0.01 g scale: 95% copper weighs ~3.11 g; copper-plated zinc weighs ~2.50 g.",
                        "Compare date style: Small Date '2' has a curved middle stem and flat base; Large Date '2' is taller and straighter.",
                        "Key prize: 1982-D Small Date struck in copper (~3.11 g) is a major rarity.",
                    ],
                    priority=2,
                )
            )
        elif is_cent and 1864 <= year <= 1981 and year != 1943:
            checks.append(
                _make_check(
                    kind="COMPOSITION",
                    title="Pre-1982 95% Copper Cent Composition",
                    how_to_check=["Expected weight ~3.11 g (95% copper, 5% tin/zinc); non-magnetic."],
                    priority=4,
                )
            )
        elif is_nickel and 1942 <= year <= 1945:
            checks.append(
                _make_check(
                    kind="COMPOSITION",
                    title="1942–1945 35% Silver War Nickel Check",
                    how_to_check=[
                        "Look for a large P, D, or S mint mark positioned directly ABOVE the Monticello dome on the reverse.",
                        "Contains 35% silver (0.05626 ozt ASW, 5.00 g gross weight).",
                    ],
                    pmd_check="Early 1942 P/D nickels with mint mark to the RIGHT of Monticello are copper-nickel (0% silver).",
                    priority=2,
                )
            )
        elif (is_dime or is_quarter) and year <= 1964:
            checks.append(
                _make_check(
                    kind="COMPOSITION",
                    title="Pre-1965 90% Constitutional Silver",
                    how_to_check=[
                        "Verify silver edge (no solid copper stripe visible on reeded rim).",
                        "Dime: 2.50 g (0.07234 ozt ASW). Quarter: 6.25 g (0.18084 ozt ASW).",
                    ],
                    priority=2,
                )
            )
        elif is_half and year <= 1964:
            checks.append(
                _make_check(
                    kind="COMPOSITION",
                    title="Pre-1965 90% Silver Half Dollar",
                    how_to_check=["Verify solid silver edge, 12.50 g weight, and 0.36169 ozt ASW."],
                    priority=2,
                )
            )
        elif is_half and 1965 <= year <= 1970:
            checks.append(
                _make_check(
                    kind="COMPOSITION",
                    title="1965–1970 40% Silver Clad Kennedy Half",
                    how_to_check=[
                        "40% silver clad (11.50 g, 0.14792 ozt ASW) vs post-1970 cupronickel clad (11.34 g).",
                        "Edge shows a pale silvery-gray band rather than a bright copper stripe.",
                    ],
                    priority=2,
                )
            )
        elif year == 1979 and ("susan b" in title_l or "anthony" in title_l or "sba" in title_l or "dollar" in denom_l):
            checks.append(
                _make_check(
                    kind="VARIETY",
                    title="1979-P SBA Wide Rim (Near Date) vs Narrow Rim",
                    how_to_check=[
                        "Inspect the gap between the date '1979' and the bottom rim on the obverse.",
                        "WIDE_RIM (Near Date): the '1' in 1979 nearly touches the rim — significantly scarcer than standard Narrow Rim.",
                    ],
                    pmd_check="Rim hits or dents can distort spacing; verify uniform wide rim all around.",
                    priority=2,
                )
            )

    # Fractional grain / avoirdupois copper guardrails
    if "grain" in denom_l or "grain" in title_l:
        checks.append(
            _make_check(
                kind="COMPOSITION",
                title="Grain vs Gram Unit Guardrail",
                how_to_check=[
                    "1 grain = 0.06479891 grams = 1/480 troy oz (0.0020833 ozt).",
                    "Do NOT confuse labeled 'gr' (grains) with 'g' (grams).",
                ],
                priority=2,
            )
        )
    if metal_u == "COPPER" and str(candidate.get("category") or "").upper() in {"BAR", "ROUND"}:
        checks.append(
            _make_check(
                kind="COMPOSITION",
                title="Copper AVDP oz vs Troy oz Guardrail",
                how_to_check=[
                    "Most copper bullion is struck in Avoirdupois oz (28.35 g), NOT troy oz (31.103 g).",
                ],
                priority=2,
            )
        )

    # Also honor transition_metal dict from reference_data/constants.py if present.
    trans = specs.get("transition_metal")
    if isinstance(trans, dict) and trans.get("transition_note") and not checks:
        checks.append(
            _make_check(
                kind="COMPOSITION",
                title=str(trans["transition_note"]),
                how_to_check=[str(trans.get("composition") or "")],
                priority=2,
            )
        )
    return checks


def load_pmd_rules() -> list[dict[str, Any]]:
    """Load post-mint damage triage rules from the compiled pmd_rules corpus chunk."""
    from apps.catalog.corpus_runtime import load_compiled_chunk

    return load_compiled_chunk("pmd_rules")


def build_spot_checks(
    candidate: dict[str, Any],
    specs: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Build a deduplicated, priority-sorted spot_checks list for a matched candidate."""
    if not candidate or not (candidate.get("title") or candidate.get("series")):
        return []
    specs = specs or {}
    chunks = _load_compiled_chunks()

    title = str(candidate.get("title") or "")
    series = str(candidate.get("series") or "")
    year = _extract_year_int(candidate)
    mint = _extract_mint(candidate)
    cat = str(candidate.get("category") or "").upper()

    raw_checks: list[dict[str, Any]] = []

    # 1. Variety candidates already attached (from StaticNumismaticSpec pack)
    var_cands = list(specs.get("variety_candidates") or candidate.get("variety_candidates") or [])
    for vc in var_cands:
        if not isinstance(vc, dict):
            continue
        diags = vc.get("diagnostics") or []
        if isinstance(diags, str):
            diags = [diags]
        cat_nums = vc.get("catalog_numbers") or {}
        cat_code = str(
            vc.get("catalog_code")
            or cat_nums.get("FS")
            or cat_nums.get("VAM")
            or cat_nums.get("Overton")
            or cat_nums.get("O")
            or cat_nums.get("Sheldon")
            or cat_nums.get("S")
            or cat_nums.get("CONECA")
            or cat_nums.get("code")
            or ""
        )
        tier = str(vc.get("key_tier") or "")
        is_key = bool(vc.get("is_key_date")) or tier in {"KEY_DATE", "SEMI_KEY"}
        if diags:
            raw_checks.append(
                _make_check(
                    kind="VARIETY",
                    title=str(vc.get("title") or vc.get("ref_key") or "Variety"),
                    how_to_check=[str(d) for d in diags],
                    pmd_check=str(vc.get("pmd_check") or ""),
                    priority=1 if is_key else 3,
                    ref_key=str(vc.get("ref_key") or ""),
                    key_tier=tier,
                    error_type=str(vc.get("error_type") or ""),
                    catalog_code=cat_code,
                )
            )

    # 2. Compiled varieties_errors.json (normalized varieties_and_errors from data/corpus/)
    for row in _rows_for_year("varieties_errors", year):
        row_series = str(row.get("series_name") or row.get("Series_Name") or "")
        row_year = row.get("year") if "year" in row else row.get("Year")
        row_mint = row.get("mint_mark") if "mint_mark" in row else row.get("Mint_Mark", "")
        if not _row_year_matches(row_year, year):
            continue
        if not _mint_matches(row_mint, mint, series=row_series, year=year):
            continue
        if not _series_matches(row_series, series, title):
            continue
        vtitle = str(row.get("variety_title") or row.get("Variety_or_Error_Title") or "")
        cp = str(row.get("diagnostic_checkpoint") or row.get("diagnostic_text") or "")
        markers = str(row.get("distinguishing_markers") or "")
        pmd = str(row.get("pmd_check") or "")
        code = str(
            row.get("catalog_code")
            or row.get("fs_number")
            or row.get("vam_number")
            or row.get("overton_number")
            or row.get("sheldon_number")
            or row.get("coneca_number")
            or ""
        )
        rarity = str(row.get("rarity_tier") or "")
        is_top = any(t in rarity.upper() for t in ("TIER 1", "TOP 100", "KEY", "EXTREME"))
        raw_checks.append(
            _make_check(
                kind="VARIETY",
                title=f"{vtitle} ({code})" if code and code not in vtitle else vtitle,
                how_to_check=[x for x in (cp, markers) if x],
                pmd_check=pmd,
                priority=1 if is_top else 3,
                error_type=str(row.get("error_classification") or "variety").lower(),
                catalog_code=code,
            )
        )

    # 3. Key dates & survival estimates from Part 3
    for row in _rows_for_year("key_dates", year):
        row_series = str(row.get("series_name") or "")
        if not _row_year_matches(row.get("year"), year):
            continue
        if not _mint_matches(row.get("mint_mark", ""), mint, series=row_series, year=year):
            continue
        if not _series_matches(row_series, series, title):
            continue
        note = str(row.get("key_diagnostic_or_note") or "")
        surv_total = str(row.get("survival_estimate_total") or "").replace(".0", "")
        surv_ms = str(row.get("survival_estimate_ms") or "").replace(".0", "")
        rarity = str(row.get("key_date_tier") or row.get("rarity_tier") or "")
        bullets: list[str] = []
        if note:
            bullets.append(note)
        if surv_total and surv_total not in {"0", ""}:
            bullets.append(f"Est. surviving total: ~{surv_total}" + (f" (MS: ~{surv_ms})" if surv_ms and surv_ms not in {"0", ""} else ""))
        if bullets:
            raw_checks.append(
                _make_check(
                    kind="KEY_DATE",
                    title=f"{year} {row_series} — {rarity or 'Key Date'}",
                    how_to_check=bullets,
                    priority=1,
                    key_tier="KEY_DATE" if "KEY" in rarity.upper() else "",
                )
            )

    # 4. Transition-year & metallurgy checks
    raw_checks.extend(_transition_and_metallurgy_checks(candidate, specs))

    # 5. Counterfeit & physical diagnostics (authentication dict + Part 7)
    auth = specs.get("authentication")
    if isinstance(auth, dict) and (auth.get("has_counterfeit_alert") or auth.get("is_high_risk_counterfeit")):
        alert = auth.get("counterfeit_alert") if isinstance(auth.get("counterfeit_alert"), dict) else {}
        alert_target = alert.get("target") or auth.get("target") or title
        alert_diags = alert.get("diagnostics") or auth.get("diagnostics") or []
        raw_checks.append(
            _make_check(
                kind="AUTHENTICITY",
                title=f"Counterfeit Risk Check: {alert_target}",
                how_to_check=[str(d) for d in alert_diags],
                priority=1,
            )
        )
    for row in chunks.get("counterfeit_diagnostics", []):
        subj = str(row.get("subject_name") or "")
        if not _series_matches(subj, series, title):
            continue
        # For date-specific key-date counterfeit rows, require year match if row names a year.
        yr_m = re.search(r"\b(1[7-9]\d{2}|20[0-2]\d)\b", subj)
        if yr_m and year is not None and int(yr_m.group(1)) != year:
            continue
        bullets = []
        wt = row.get("expected_weight_g")
        tol = row.get("weight_tolerance_g")
        if wt and wt not in {"0", "0.0"}:
            bullets.append(f"Weight: {wt} g" + (f" ± {tol} g" if tol else ""))
        sg = row.get("specific_gravity_target")
        if sg and sg not in {"0", "0.0"}:
            bullets.append(f"Specific Gravity: {sg}")
        ping = row.get("ping_frequency_hz")
        if (
            ping
            and str(ping).strip().upper() not in {"N/A", "NONE"}
            and str(row.get("measurement_source") or "").strip()
        ):
            bullets.append(f"Acoustic ping target: {ping} Hz")
        if row.get("genuine_die_markers"):
            bullets.append(f"Genuine markers: {row['genuine_die_markers']}")
        if row.get("field_test_action"):
            bullets.append(f"Field test: {row['field_test_action']}")
        is_key_auth = "KEY DATE" in str(row.get("category") or "").upper()
        raw_checks.append(
            _make_check(
                kind="AUTHENTICITY",
                title=f"Authenticity: {subj}",
                how_to_check=bullets,
                pmd_check=str(row.get("common_counterfeit_tells") or ""),
                priority=1 if is_key_auth else 2,
            )
        )

    # 6. Banknote rules (Part 9) when category is PAPER
    if cat == "PAPER":
        for row in chunks.get("banknotes", []):
            ntype = str(row.get("note_or_series_type") or row.get("series_or_issuer") or "")
            if not ntype:
                continue
            if _norm_series(ntype) in _norm_series(title) or (
                "goldback" in title.lower() and "goldback" in ntype.lower()
            ):
                bullets = [
                    x
                    for x in (
                        row.get("district_or_code_rules"),
                        row.get("fancy_serial_or_rarity_rules"),
                        row.get("local_id_guardrails"),
                    )
                    if x
                ]
                if bullets:
                    raw_checks.append(
                        _make_check(
                            kind="NOTE",
                            title=f"Banknote Rule: {ntype}",
                            how_to_check=[str(b) for b in bullets],
                            priority=4,
                        )
                    )
                    break

    # Deduplicate by (kind, normalized title) and sort by (priority, title).
    seen: set[tuple[str, str]] = set()
    out: list[dict[str, Any]] = []
    for chk in raw_checks:
        if not chk["how_to_check"] or not chk["title"]:
            continue
        dedupe_key = (chk["kind"], chk["title"].lower())
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        out.append(chk)
    out.sort(key=lambda c: (c["priority"], c["title"].lower()))
    return out


def attach_spot_checks_to_candidate(
    candidate: dict[str, Any],
    specs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Attach deterministic spot_checks (and hydrate variety_candidates if empty) onto candidate."""
    if not isinstance(candidate, dict):
        return candidate
    checks = build_spot_checks(candidate, specs)
    candidate["spot_checks"] = checks
    if not candidate.get("variety_candidates"):
        var_cands = [
            {
                "ref_key": c["ref_key"],
                "title": c["title"],
                "catalog_code": c["catalog_code"],
                "error_type": c["error_type"],
                "diagnostics": c["how_to_check"],
                "pmd_check": c["pmd_check"],
                "key_tier": c["key_tier"],
            }
            for c in checks
            if c["kind"] == "VARIETY"
        ]
        if var_cands:
            candidate["variety_candidates"] = var_cands
    return candidate
