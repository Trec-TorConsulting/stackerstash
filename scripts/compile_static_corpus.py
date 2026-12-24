#!/usr/bin/env python3
"""Build-time compiler for the 15 Stacker Stash static corpus Excel workbooks.

Uses Python standard library only (no openpyxl required).

Inputs:
    Inputs/*.xlsx (15 workbooks, gitignored)

Outputs:
    backend/apps/catalog/fixtures/reference/packs/
        - numismatics/us_spotter_guide.json
        - numismatics/corpus_bullion_and_fractional.json
        - numismatics/corpus_world_and_ancient.json
        - banknotes/corpus_banknote_rules.json
        - manifest.json (updated)
        - key_tier updates in us_jefferson_nickels.json & us_mercury_dimes.json
    backend/apps/catalog/fixtures/reference/compiled/
        - chunks/<14 normalized JSON chunks>
        - stackerstash_corpus.sqlite (indexed SQLite DB + _meta table)
        - manifest.json (SHA-256 hashes, byte sizes, row counts)
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import sqlite3
import sys
import xml.etree.ElementTree as ET
import zipfile
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
INPUTS_DIR = ROOT / "Inputs"
PACKS_DIR = ROOT / "backend" / "apps" / "catalog" / "fixtures" / "reference" / "packs"
COMPILED_DIR = ROOT / "backend" / "apps" / "catalog" / "fixtures" / "reference" / "compiled"
CHUNKS_DIR = COMPILED_DIR / "chunks"

SCHEMA_VERSION = "1.0.0"
BUNDLE_VERSION = "2026.12.24"
GRAMS_PER_OZT = Decimal("31.1034768")
GRAINS_PER_OZT = Decimal("480")
GRAMS_PER_AVDP_OZ = Decimal("28.349523125")

XLSX_NS = {
    "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "pkgrel": "http://schemas.openxmlformats.org/package/2006/relationships",
}
EXCEL_EPOCH = dt.date(1899, 12, 30)

# Workbook filename fragment -> (chunk_name, logical_key)
WORKBOOK_MATCHERS: list[tuple[str, str]] = [
    ("Master Static Knowledge Corpus", "master"),
    ("Extended Static Corpus", "extended"),
    ("Part 3 ", "part3"),
    ("Part 4 ", "part4"),
    ("Part 5 ", "part5"),
    ("Part 6 ", "part6"),
    ("Part 7 ", "part7"),
    ("Part 8 ", "part8"),
    ("Part 9 ", "part9"),
    ("Part 10 ", "part10"),
    ("Part 11 ", "part11"),
    ("Part 12 ", "part12"),
    ("Part 13 ", "part13"),
    ("Part 14 ", "part14"),
    ("Part 15 ", "part15"),
]

# Explicit key-tier overrides on existing parent fixture rows.
KEY_TIER_OVERRIDES: dict[str, tuple[str, str]] = {
    # (file_rel, ref_key) -> key_tier
    "us_jefferson_1938_d": ("numismatics/us_jefferson_nickels.json", "SEMI_KEY"),
    "us_jefferson_1938_s": ("numismatics/us_jefferson_nickels.json", "SEMI_KEY"),
    "us_jefferson_1939_d": ("numismatics/us_jefferson_nickels.json", "SEMI_KEY"),
    "us_jefferson_1939_s": ("numismatics/us_jefferson_nickels.json", "SEMI_KEY"),
    "us_jefferson_1950_d": ("numismatics/us_jefferson_nickels.json", "KEY_DATE"),
    "us_mercury_1919_d": ("numismatics/us_mercury_dimes.json", "SEMI_KEY"),
    "us_mercury_1919_s": ("numismatics/us_mercury_dimes.json", "SEMI_KEY"),
}


# ---------------------------------------------------------------------------
# Coordinate-aware XLSX Reader + Deterministic Row Repair
# ---------------------------------------------------------------------------
def _col_to_idx(col_ref: str) -> int:
    letters = re.sub(r"[^A-Z]", "", col_ref)
    idx = 0
    for ch in letters:
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1


def _read_xlsx_rows(path: Path) -> list[list[str]]:
    with zipfile.ZipFile(path) as z:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            sroot = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in sroot.findall("main:si", XLSX_NS):
                shared.append(
                    "".join(
                        t.text or ""
                        for t in si.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")
                    )
                )
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        rid_map = {
            r.attrib["Id"]: r.attrib["Target"]
            for r in rels.findall("pkgrel:Relationship", XLSX_NS)
        }
        sheet = wb.findall(".//main:sheet", XLSX_NS)[0]
        rid = sheet.attrib[
            "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
        ]
        target = rid_map[rid]
        if not target.startswith("xl/"):
            target = "xl/" + target.lstrip("/")
        sroot = ET.fromstring(z.read(target))
        rows: list[list[str]] = []
        for row in sroot.findall(".//main:sheetData/main:row", XLSX_NS):
            cells: dict[int, str] = {}
            for c in row.findall("main:c", XLSX_NS):
                ref = c.attrib.get("r", "")
                idx = _col_to_idx(ref) if ref else len(cells)
                t = c.attrib.get("t")
                v = c.find("main:v", XLSX_NS)
                if t == "s" and v is not None:
                    val = shared[int(v.text or "0")]
                elif t == "inlineStr":
                    val = "".join(
                        x.text or ""
                        for x in c.iter(
                            "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t"
                        )
                    )
                elif v is not None:
                    val = v.text or ""
                else:
                    val = ""
                cells[idx] = val.strip() if isinstance(val, str) else str(val)
            if cells:
                arr = [cells.get(i, "") for i in range(max(cells) + 1)]
                if any(x.strip() for x in arr):
                    rows.append(arr)
        return rows


def _excel_serial_to_fraction(val: str) -> str:
    s = str(val or "").strip()
    if re.fullmatch(r"4[56]\d{3}(?:\.0+)?", s):
        days = int(float(s))
        d = EXCEL_EPOCH + dt.timedelta(days=days)
        return f"{d.month}/{d.day}"
    return s


def _rejoin_unbalanced_delimiters(cells: list[str]) -> list[str]:
    """Rejoin cells split on unquoted commas inside {...} or (...)."""
    out: list[str] = []
    i = 0
    while i < len(cells):
        cur = cells[i]
        brace_bal = cur.count("{") - cur.count("}")
        paren_bal = cur.count("(") - cur.count(")")
        while (brace_bal > 0 or paren_bal > 0) and i + 1 < len(cells):
            i += 1
            nxt = cells[i]
            cur = f"{cur},{nxt}"
            brace_bal = cur.count("{") - cur.count("}")
            paren_bal = cur.count("(") - cur.count(")")
        out.append(cur)
        i += 1
    return out


_PART9_BACKING_RE = re.compile(
    r"(?:fiat|legal tender|silver|gold|24k|backed|\bozt\b|varies by type|none)",
    re.I,
)


def _repair_part9_row(cells: list[str], ncols: int) -> list[str]:
    if len(cells) == ncols:
        return cells
    if len(cells) < ncols:
        return cells + [""] * (ncols - len(cells))

    # First 8 columns (0..7) are cleanly structured.
    prefix = cells[:8]
    tail = cells[8:]

    # Locate ocr_keywords (index 11 in final row): contains ';' and mostly uppercase tokens.
    ocr_idx = None
    for idx in range(len(tail) - 1, -1, -1):
        val = tail[idx]
        if ";" in val and val == val.upper() and any(ch.isalpha() for ch in val):
            ocr_idx = idx
            break
    if ocr_idx is None:
        # Fallback: find last cell with ';' before the last cell.
        for idx in range(len(tail) - 2, -1, -1):
            if ";" in tail[idx]:
                ocr_idx = idx
                break
    if ocr_idx is None:
        ocr_idx = len(tail) - 2

    ocr_keywords = tail[ocr_idx]
    local_guardrails = ", ".join(x for x in tail[ocr_idx + 1 :] if x != "")
    middle = tail[:ocr_idx]

    # Locate gold_or_silver_backing inside middle.
    backing_idx = None
    for idx, val in enumerate(middle):
        if _PART9_BACKING_RE.search(val) and len(val) <= 64:
            # Prefer exact-looking backing cell rather than a long rule sentence.
            if (
                idx >= 1
                and (
                    "ozt" in val.lower()
                    or "fiat" in val.lower()
                    or "varies by type" in val.lower()
                    or "legal tender" in val.lower()
                    or "historical gold" in val.lower()
                    or "backed" in val.lower()
                )
            ):
                backing_idx = idx
                break
    if backing_idx is None:
        # Fallback: 2nd element if middle has >= 2, else index 1.
        backing_idx = 1 if len(middle) >= 2 else 0

    district_rules = ", ".join(x for x in middle[:backing_idx] if x != "")
    backing = middle[backing_idx] if backing_idx < len(middle) else ""
    fancy_rules = ", ".join(x for x in middle[backing_idx + 1 :] if x != "")
    return prefix + [district_rules, backing, fancy_rules, ocr_keywords, local_guardrails]


def _repair_part10_row(cells: list[str], ncols: int) -> list[str]:
    if len(cells) == ncols:
        return cells
    if len(cells) < ncols:
        return cells + [""] * (ncols - len(cells))
    return cells[: ncols - 1] + [", ".join(cells[ncols - 1 :])]


def _repair_row(key: str, raw_cells: list[str], ncols: int) -> list[str]:
    cells = _rejoin_unbalanced_delimiters(list(raw_cells))
    if key == "part9":
        repaired = _repair_part9_row(cells, ncols)
    elif key == "part10":
        repaired = _repair_part10_row(cells, ncols)
    elif len(cells) > ncols:
        repaired = cells[: ncols - 1] + [", ".join(cells[ncols - 1 :])]
    elif len(cells) < ncols:
        repaired = cells + [""] * (ncols - len(cells))
    else:
        repaired = cells

    # Part 14: restore Excel-mangled fractional labeled_weight (col 6).
    if key == "part14" and len(repaired) > 6:
        recovered = _excel_serial_to_fraction(repaired[6])
        if recovered != repaired[6]:
            # Sanity-check against item_id like GRAIN_1_8_AU / SUBGRAM_1_15_G_AU
            m = re.search(r"_(\d+)_(\d+)(?:_|$)", repaired[1])
            if m and f"{m.group(1)}/{m.group(2)}" != recovered:
                raise ValueError(
                    f"Part 14 fraction mismatch for {repaired[1]}: recovered {recovered}, id says {m.group(1)}/{m.group(2)}"
                )
            repaired[6] = recovered

    # Part 6: restore Excel-mangled fraction inside free text (e.g. '46026.0' -> '1/4').
    if key == "part6":
        repaired = [
            re.sub(
                r"\b(4[56]\d{3}\.0+)\b",
                lambda m: _excel_serial_to_fraction(m.group(1)),
                cell,
            )
            for cell in repaired
        ]

    # Strict invariant: every repaired row matches header width exactly.
    if len(repaired) != ncols:
        raise ValueError(f"[{key}] Row alignment failed: got {len(repaired)}, expected {ncols}: {raw_cells[:4]}")
    return repaired


def _load_all_workbooks() -> dict[str, list[dict[str, str]]]:
    files = sorted(INPUTS_DIR.glob("*.xlsx"))
    if len(files) < 15:
        raise SystemExit(f"Expected 15 xlsx files in {INPUTS_DIR}, found {len(files)}")
    parsed: dict[str, list[dict[str, str]]] = {}
    for path in files:
        matched_key = None
        for frag, key in WORKBOOK_MATCHERS:
            if frag in path.name:
                matched_key = key
                break
        if matched_key is None:
            raise ValueError(f"Unrecognized workbook in Inputs/: {path.name}")
        rows = _read_xlsx_rows(path)
        headers = [h.strip() for h in rows[0]]
        ncols = len(headers)
        records: list[dict[str, str]] = []
        for row_num, raw in enumerate(rows[1:], start=2):
            repaired = _repair_row(matched_key, raw, ncols)
            rec = {headers[i]: repaired[i] for i in range(ncols)}
            rec["_source_file"] = path.name
            rec["_source_row"] = str(row_num)
            records.append(rec)
        parsed[matched_key] = records
        print(f"  loaded {matched_key:8s} ({len(records):3d} rows, {ncols:2d} cols) <- {path.name}")
    return parsed


# ---------------------------------------------------------------------------
# Helpers & Validation
# ---------------------------------------------------------------------------
def _slug(val: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", str(val or "").lower()).strip("_")
    return s or "item"


def _clamp(val: str, limit: int) -> str:
    s = str(val or "").strip()
    return s[:limit].strip() if len(s) > limit else s


def _to_dec(val: Any, default: str = "0") -> Decimal | None:
    s = str(val or "").strip()
    if not s or s.upper() in {"N/A", "NONE", "VARIES", "MIXED"}:
        return Decimal(default) if default != "" else None
    m = re.search(r"-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?", s.replace(",", ""))
    if not m:
        return Decimal(default) if default != "" else None
    try:
        return Decimal(m.group(0))
    except InvalidOperation:
        return Decimal(default) if default != "" else None


def _parse_int(val: Any) -> int | None:
    s = str(val or "").strip().replace(",", "")
    m = re.search(r"\d+(?:\.\d+)?", s)
    if not m:
        return None
    try:
        return int(float(m.group(0)))
    except ValueError:
        return None


def _parse_fraction_or_dec(val: str) -> Decimal | None:
    s = str(val or "").strip()
    m = re.fullmatch(r"(\d+)\s*/\s*(\d+)", s)
    if m and int(m.group(2)) != 0:
        return Decimal(m.group(1)) / Decimal(m.group(2))
    return _to_dec(s, default="")


def _normalize_metal(raw: str) -> str:
    u = str(raw or "").upper()
    if any(k in u for k in ("GOLD", "AU", "24K", "22K")):
        return "GOLD"
    if any(k in u for k in ("SILVER", "AG")):
        return "SILVER"
    if any(k in u for k in ("PLATINUM", "PT")):
        return "PLATINUM"
    if any(k in u for k in ("PALLADIUM", "PD")):
        return "PALLADIUM"
    if any(k in u for k in ("COPPER", "CU", "BRONZE")):
        return "COPPER"
    if "STEEL" in u:
        return "STEEL"
    if "NICKEL" in u:
        return "NICKEL"
    if "ZINC" in u:
        return "ZINC"
    if "CLAD" in u:
        return "CLAD"
    return "NONE"


def _normalize_unit(raw: str) -> str:
    u = str(raw or "").strip().lower()
    if u in {"g", "gram", "grams"}:
        return "G"
    if u in {"kg", "kilogram", "kilograms"}:
        return "KG"
    if "avdp" in u:
        return "OZ_AVDP"
    return "OZ_T"


def _validate_workbooks(wb: dict[str, list[dict[str, str]]]) -> list[str]:
    warnings: list[str] = []
    # 1. Regex validation (Part 10 collector_number_regex + Master slab_rule attribution_code).
    for rec in wb["part10"]:
        pat = rec.get("collector_number_regex", "").strip()
        if pat:
            try:
                re.compile(pat)
            except re.error as exc:
                raise ValueError(f"Invalid regex in Part 10 {rec.get('record_id')}: {pat!r} -> {exc}")
    for rec in wb["master"]:
        if rec.get("table_type") == "slab_rule":
            pat = rec.get("attribution_code", "").strip()
            if pat and any(ch in pat for ch in "^$[]()+?\\"):
                try:
                    re.compile(pat)
                except re.error as exc:
                    raise ValueError(f"Invalid slab regex in Master {rec.get('record_id')}: {pat!r} -> {exc}")

    # 2. Troy-ounce math validation (Part 11 & Part 14).
    for rec in wb["part11"]:
        wv = _to_dec(rec.get("weight_value"), default="")
        ozt = _to_dec(rec.get("troy_oz_exact"), default="")
        unit = rec.get("weight_unit", "").strip().lower()
        if wv and ozt and wv > 0 and ozt > 0:
            if unit in {"g", "gram", "grams"}:
                expected = wv / GRAMS_PER_OZT
            elif unit in {"kg", "kilogram"}:
                expected = (wv * Decimal("1000")) / GRAMS_PER_OZT
            elif "avdp" in unit:
                expected = (wv * GRAMS_PER_AVDP_OZ) / GRAMS_PER_OZT
            else:
                expected = wv
            rel_err = abs(expected - ozt) / ozt
            if rel_err > Decimal("0.02"):
                warnings.append(
                    f"Part 11 math variance {rec.get('refiner_id')}: expected {expected:.6f} ozt vs {ozt}"
                )

    for rec in wb["part14"]:
        if rec.get("category") == "OCR_Conversion_Guardrails":
            continue
        wv = _parse_fraction_or_dec(rec.get("labeled_weight", ""))
        ozt = _to_dec(rec.get("exact_troy_oz"), default="")
        grams = _to_dec(rec.get("exact_grams"), default="")
        unit = rec.get("unit_type", "").strip().lower()
        if wv and ozt and wv > 0 and ozt > 0:
            if "grain" in unit:
                expected_ozt = wv / GRAINS_PER_OZT
            elif "gram" in unit or unit == "g":
                expected_ozt = wv / GRAMS_PER_OZT
            elif "mg" in unit:
                expected_ozt = (wv / Decimal("1000")) / GRAMS_PER_OZT
            else:
                expected_ozt = wv
            rel_err = abs(expected_ozt - ozt) / ozt
            if rel_err > Decimal("0.02"):
                warnings.append(
                    f"Part 14 math variance {rec.get('item_id')} ({rec.get('labeled_weight')} {unit}): "
                    f"expected {expected_ozt:.6f} ozt vs {ozt}"
                )
        if ozt and grams and ozt > 0 and grams > 0:
            exp_g = ozt * GRAMS_PER_OZT
            if abs(exp_g - grams) / grams > Decimal("0.02"):
                warnings.append(
                    f"Part 14 g/ozt variance {rec.get('item_id')}: expected {exp_g:.6f} g vs {grams}"
                )
    return warnings


# ---------------------------------------------------------------------------
# Existing Pack Loader + Key-Tier Overrides
# ---------------------------------------------------------------------------
def _apply_key_tier_overrides() -> dict[str, dict[str, Any]]:
    by_file: dict[str, list[tuple[str, str]]] = {}
    for ref_key, (rel, tier) in KEY_TIER_OVERRIDES.items():
        by_file.setdefault(rel, []).append((ref_key, tier))

    for rel, updates in by_file.items():
        path = PACKS_DIR / rel
        rows = json.loads(path.read_text(encoding="utf-8"))
        changed = False
        update_map = dict(updates)
        for row in rows:
            rk = row.get("ref_key")
            if rk in update_map:
                tier = update_map[rk]
                extra = dict(row.get("extra_specs") or {})
                if not row.get("is_key_date") or extra.get("key_tier") != tier:
                    row["is_key_date"] = True
                    extra["key_tier"] = tier
                    row["extra_specs"] = extra
                    changed = True
        if changed:
            path.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"  updated key_tier overrides in {rel}")

    # Index all existing non-generated packs so we can inherit parent specs and prevent dup ref_keys.
    generated_files = {
        "numismatics/us_spotter_guide.json",
        "numismatics/corpus_bullion_and_fractional.json",
        "numismatics/corpus_world_and_ancient.json",
        "banknotes/corpus_banknote_rules.json",
    }
    existing_by_key: dict[str, dict[str, Any]] = {}
    for path in sorted(PACKS_DIR.rglob("*.json")):
        if path.name == "manifest.json" or path.name.startswith("_"):
            continue
        rel = str(path.relative_to(PACKS_DIR))
        if rel in generated_files:
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            for row in data:
                rk = row.get("ref_key")
                if rk:
                    existing_by_key[rk] = row
    return existing_by_key


def _make_variety_row(
    *,
    ref_key: str,
    title: str,
    series: str,
    denomination: str,
    year: int | None,
    mint_mark: str,
    parent_ref_key: str,
    diagnostics: list[str],
    pmd_check: str,
    error_type: str,
    catalog_numbers: dict[str, Any],
    key_tier: str = "",
    rarity_tier: str = "",
    est_value_range: str = "",
    parent_row: dict[str, Any] | None = None,
    keywords_extra: list[str] | None = None,
    mintage: int | None = None,
    high_cf_risk: bool = False,
) -> dict[str, Any]:
    mm_label = "" if mint_mark in {"", "P", "Any"} else mint_mark
    kw_set: list[str] = []
    for k in [
        title.upper(),
        f"{year or ''} {series}".strip().upper(),
        f"{year or ''}-{mm_label} {series}".strip().upper() if mm_label else "",
        *(k.upper() for k in (keywords_extra or [])),
    ]:
        if k and k not in kw_set:
            kw_set.append(k)

    extra: dict[str, Any] = {
        "parent_ref_key": parent_ref_key,
        "diagnostics": [d.strip() for d in diagnostics if d and d.strip()],
        "error_type": error_type,
    }
    if pmd_check.strip():
        extra["pmd_check"] = pmd_check.strip()
    if key_tier:
        extra["key_tier"] = key_tier
    if rarity_tier:
        extra["rarity_tier"] = rarity_tier
    if est_value_range:
        extra["estimated_raw_value_range_usd"] = est_value_range

    mint_names = {
        "": "U.S. Mint (Philadelphia)",
        "P": "U.S. Mint (Philadelphia)",
        "D": "U.S. Mint (Denver)",
        "S": "U.S. Mint (San Francisco)",
        "W": "U.S. Mint (West Point)",
        "CC": "U.S. Mint (Carson City)",
        "O": "U.S. Mint (New Orleans)",
    }
    valid_marks = [mint_mark] if mint_mark and mint_mark != "Any" else []
    base = parent_row or {}
    return {
        "ref_key": _clamp(ref_key, 120),
        "item_kind": "VARIETY",
        "title": _clamp(title, 200),
        "country": _clamp(base.get("country") or "United States", 100),
        "series": _clamp(base.get("series") or series, 120),
        "denomination": _clamp(base.get("denomination") or denomination, 64),
        "year_start": year,
        "year_end": year,
        "mint_or_refiner": _clamp(
            base.get("mint_or_refiner") or mint_names.get(mint_mark, "U.S. Mint"), 120
        ),
        "valid_mint_marks": valid_marks,
        "metal_type": _clamp(base.get("metal_type") or "NONE", 16),
        "purity": str(base.get("purity") or "0.000000"),
        "weight_value": str(base.get("weight_value") or "0.000000"),
        "weight_unit": _clamp(base.get("weight_unit") or "OZ_T", 12),
        "fine_troy_oz": str(base.get("fine_troy_oz") or "0.000000"),
        "gross_weight_grams": base.get("gross_weight_grams"),
        "diameter_mm": base.get("diameter_mm"),
        "thickness_mm": base.get("thickness_mm"),
        "edge_type": _clamp(base.get("edge_type") or "", 64),
        "composition": _clamp(base.get("composition") or "", 120),
        "mintage": mintage,
        "is_key_date": key_tier in {"KEY_DATE", "SEMI_KEY"},
        "is_high_counterfeit_risk": bool(high_cf_risk),
        "catalog_numbers": catalog_numbers,
        "keywords": kw_set,
        "secondary_keywords": ["VARIETY", "ERROR"],
        "extra_specs": extra,
        "sync_tier": "STATIC",
        "source_name": "STACKER_STASH_CURATED",
    }


def _resolve_parent_key(series: str, year: int | None, mint: str, existing: dict[str, dict[str, Any]]) -> str:
    if year is None:
        return ""
    s = series.lower()
    m = "" if mint in {"", "P", "Any"} else mint.lower()
    suffix = f"_{m}" if m else ""
    candidates: list[str] = []
    if "morgan" in s:
        candidates.append(f"us_morgan_{year}{suffix}")
    elif "peace" in s:
        candidates.append(f"us_peace_{year}{suffix}")
    elif "lincoln" in s:
        candidates.append(f"us_lincoln_{year}{suffix}")
        candidates.append(f"us_lincoln_mem_{year}{suffix}")
    elif "indian" in s and "cent" in s:
        candidates.append(f"us_indian_cent_{year}{suffix}")
    elif "buffalo" in s:
        candidates.append(f"us_buffalo_{year}{suffix}")
    elif "jefferson" in s:
        if 1942 <= year <= 1945 and mint in {"P", "D", "S", ""}:
            candidates.append(f"us_jefferson_{year}_{mint.lower() or 'p'}_war")
        candidates.append(f"us_jefferson_{year}{suffix}")
    elif "mercury" in s:
        candidates.append(f"us_mercury_{year}{suffix}")
    elif "roosevelt" in s:
        candidates.append(f"us_roosevelt_{year}{suffix}")
        candidates.append("us_roosevelt_clad")
    elif "standing liberty" in s:
        candidates.append(f"us_slq_{year}{suffix}")
    elif "wisconsin" in s:
        candidates.append(f"us_state_q_wi_{year}_{mint.lower() or 'p'}")
    elif "kansas" in s:
        candidates.append(f"us_state_q_ks_{year}_{mint.lower() or 'p'}")
    elif "minnesota" in s:
        candidates.append(f"us_state_q_mn_{year}_{mint.lower() or 'p'}")
    elif "delaware" in s:
        candidates.append(f"us_state_q_de_{year}_{mint.lower() or 'p'}")
    elif "washington" in s:
        candidates.append(f"us_washington_{year}{suffix}")
    elif "walking" in s:
        candidates.append(f"us_walking_{year}{suffix}")
    elif "franklin" in s:
        candidates.append(f"us_franklin_{year}{suffix}")
    elif "kennedy" in s:
        candidates.append(f"us_kennedy_{year}{suffix}")
        candidates.append("us_kennedy_clad_circulation")
    for c in candidates:
        if c in existing:
            return c
    return candidates[0] if candidates else ""


def _infer_denomination(series: str) -> str:
    s = series.lower()
    if "half cent" in s:
        return "1/2 Cent"
    if "cent" in s or "lincoln" in s:
        return "1 Cent"
    if "nickel" in s or "buffalo" in s or "jefferson" in s:
        return "5 Cents"
    if "dime" in s or "mercury" in s or "roosevelt" in s:
        return "10 Cents"
    if "quarter" in s or "slq" in s or "wisconsin" in s or "kansas" in s or "minnesota" in s or "delaware" in s:
        return "25 Cents"
    if "half" in s or "walking" in s or "franklin" in s or "kennedy" in s:
        return "50 Cents"
    if "dollar" in s or "morgan" in s or "peace" in s or "eagle" in s:
        return "$1"
    return ""


def _build_spotter_guide_pack(
    wb: dict[str, list[dict[str, str]]],
    existing: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen_keys: set[str] = set(existing.keys())

    def add(row: dict[str, Any]) -> None:
        rk = row["ref_key"]
        if rk in seen_keys:
            return
        seen_keys.add(rk)
        rows.append(row)

    # 1. Missing parent date rows referenced by varieties / user table.
    roos_clad = existing.get("us_roosevelt_clad", {})
    kenn_clad = existing.get("us_kennedy_clad_circulation", {})
    atb_2019 = existing.get("us_atb_2019_p", {})
    atb_2020 = existing.get("us_atb_2020_p", {})

    def coin_row(
        ref_key: str,
        title: str,
        series: str,
        denom: str,
        year: int,
        mint: str,
        base: dict[str, Any],
        mintage: int | None = None,
        key_tier: str = "",
        extra_note: str = "",
        metal_override: tuple[str, str, str, str] | None = None,
    ) -> dict[str, Any]:
        mint_map = {
            "": "U.S. Mint (Philadelphia)",
            "P": "U.S. Mint (Philadelphia)",
            "D": "U.S. Mint (Denver)",
            "S": "U.S. Mint (San Francisco)",
            "W": "U.S. Mint (West Point)",
        }
        extra: dict[str, Any] = {}
        if key_tier:
            extra["key_tier"] = key_tier
        if extra_note:
            extra["notes"] = extra_note
        metal_type, purity, weight_val, composition = metal_override or (
            base.get("metal_type") or "CLAD",
            str(base.get("purity") or "0.000000"),
            str(base.get("weight_value") or "0.000000"),
            base.get("composition") or "Copper-nickel clad",
        )
        return {
            "ref_key": ref_key,
            "item_kind": "COIN",
            "title": title,
            "country": "United States",
            "series": series,
            "denomination": denom,
            "year_start": year,
            "year_end": year,
            "mint_or_refiner": mint_map.get(mint, "U.S. Mint"),
            "valid_mint_marks": [mint] if mint else [""],
            "metal_type": metal_type,
            "purity": purity,
            "weight_value": weight_val,
            "weight_unit": "OZ_T",
            "fine_troy_oz": weight_val if metal_type == "SILVER" else "0.000000",
            "gross_weight_grams": base.get("gross_weight_grams"),
            "diameter_mm": base.get("diameter_mm"),
            "thickness_mm": base.get("thickness_mm"),
            "edge_type": base.get("edge_type") or "Reeded",
            "composition": composition,
            "mintage": mintage,
            "is_key_date": key_tier in {"KEY_DATE", "SEMI_KEY"},
            "is_high_counterfeit_risk": False,
            "catalog_numbers": {},
            "keywords": [
                title.upper(),
                f"{year}-{mint} {series}".strip().upper() if mint else f"{year} {series}".upper(),
                f"{year} {series}".upper(),
            ],
            "secondary_keywords": [series.upper()],
            "extra_specs": extra,
            "sync_tier": "STATIC",
            "source_name": "STACKER_STASH_CURATED",
        }

    missing_parents = [
        coin_row("us_roosevelt_1982_p", "1982-P Roosevelt Dime", "Roosevelt Dime", "10 Cents", 1982, "P", roos_clad, None, "", "Host date for 1982 No P error."),
        coin_row("us_roosevelt_1996_w", "1996-W Roosevelt Dime", "Roosevelt Dime", "10 Cents", 1996, "W", roos_clad, 1457000, "KEY_DATE", "Mint Set only 50th anniversary West Point issue."),
        coin_row("us_roosevelt_1968_s_proof", "1968-S Proof Roosevelt Dime", "Roosevelt Dime", "10 Cents", 1968, "S", roos_clad, 3041506, "", "Host date for 1968 No S Proof error."),
        coin_row("us_roosevelt_1970_s_proof", "1970-S Proof Roosevelt Dime", "Roosevelt Dime", "10 Cents", 1970, "S", roos_clad, 2632810, "", "Host date for 1970 No S Proof error."),
        coin_row("us_roosevelt_1975_s_proof", "1975-S Proof Roosevelt Dime", "Roosevelt Dime", "10 Cents", 1975, "S", roos_clad, 2845450, "", "Host date for ultra-rare 1975 No S Proof error."),
        coin_row("us_roosevelt_1983_s_proof", "1983-S Proof Roosevelt Dime", "Roosevelt Dime", "10 Cents", 1983, "S", roos_clad, 3279126, "", "Host date for 1983 No S Proof error."),
        coin_row("us_atb_2019_w", "2019-W America the Beautiful Quarter", "America the Beautiful Quarters", "25 Cents", 2019, "W", atb_2019, 2000000, "SEMI_KEY", "Low-mintage (2M per design) West Point circulation release."),
        coin_row("us_atb_2020_w", "2020-W America the Beautiful Quarter", "America the Beautiful Quarters", "25 Cents", 2020, "W", atb_2020, 2000000, "SEMI_KEY", "Low-mintage (2M per design) West Point circulation release with V75 privy mark."),
        coin_row("us_kennedy_1972_d", "1972-D Kennedy Half Dollar", "Kennedy Half Dollar", "50 Cents", 1972, "D", kenn_clad, 141890000, "", "Host date for 1972-D No FG variety."),
        coin_row("us_kennedy_1974_d", "1974-D Kennedy Half Dollar", "Kennedy Half Dollar", "50 Cents", 1974, "D", kenn_clad, 79066300, "", "Host date for 1974-D Doubled Die Obverse."),
        coin_row("us_kennedy_1982_p", "1982-P Kennedy Half Dollar", "Kennedy Half Dollar", "50 Cents", 1982, "P", kenn_clad, 10819000, "", "Host date for 1982-P No FG variety."),
        coin_row("us_kennedy_1987_p", "1987-P Kennedy Half Dollar", "Kennedy Half Dollar", "50 Cents", 1987, "P", kenn_clad, 2890758, "SEMI_KEY", "Mint Set only release; not issued for circulation."),
        coin_row("us_kennedy_1987_d", "1987-D Kennedy Half Dollar", "Kennedy Half Dollar", "50 Cents", 1987, "D", kenn_clad, 2890758, "SEMI_KEY", "Mint Set only release; not issued for circulation."),
        coin_row("us_kennedy_1998_s_matte", "1998-S Matte Proof Kennedy Half Dollar", "Kennedy Half Dollar", "50 Cents", 1998, "S", kenn_clad, 62000, "KEY_DATE", "Issued in 2-coin Kennedy Collector's Set; sandblasted matte finish.", ("SILVER", "0.900000", "0.361690", "90% Silver matte collector finish")),
    ]
    for p in missing_parents:
        add(p)
        existing[p["ref_key"]] = p

    # 2. Curated spotter varieties covering every item in the user's table & follow-up research.
    curated_specs: list[dict[str, Any]] = [
        # Cents
        {"rk": "us_spot_lincoln_1944_steel", "t": "1944 Steel Lincoln Cent (Wrong Planchet)", "s": "Lincoln Wheat Cent", "d": "1 Cent", "y": 1944, "m": "", "err": "wrong_planchet", "tier": "KEY_DATE", "cf": True, "diag": ["Sticks to a magnet and weighs ~2.70 g (normal 1944 bronze cent is non-magnetic and weighs 3.11 g).", "Verify genuine 1944 date with no altered 1943 digit; plating fakes fail the magnet/weight test."], "pmd": "Plated copper cents weigh ~3.11 g and are non-magnetic."},
        {"rk": "us_spot_lincoln_1944_d_steel", "t": "1944-D Steel Lincoln Cent (Wrong Planchet)", "s": "Lincoln Wheat Cent", "d": "1 Cent", "y": 1944, "m": "D", "err": "wrong_planchet", "tier": "KEY_DATE", "cf": True, "diag": ["Sticks to a magnet and weighs ~2.70 g instead of 3.11 g bronze.", "Check D mint mark position and verify non-plated steel planchet."], "pmd": "Aftermarket plated 1944-D cents fail the magnet and weight test."},
        {"rk": "us_spot_lincoln_1944_s_steel", "t": "1944-S Steel Lincoln Cent (Wrong Planchet)", "s": "Lincoln Wheat Cent", "d": "1 Cent", "y": 1944, "m": "S", "err": "wrong_planchet", "tier": "KEY_DATE", "cf": True, "diag": ["Sticks to a magnet and weighs ~2.70 g instead of 3.11 g bronze.", "Extremely rare error; requires third-party certification."], "pmd": "Plated normal bronze cents weigh ~3.11 g and are non-magnetic."},
        {"rk": "us_spot_lincoln_1969_s_ddo", "t": "1969-S Doubled Die Obverse Lincoln Cent", "s": "Lincoln Memorial Cent", "d": "1 Cent", "y": 1969, "m": "S", "err": "doubled_die_obverse", "tier": "KEY_DATE", "cf": True, "cat": {"FS": "FS-101"}, "diag": ["Strong, raised doubling on LIBERTY, IN GOD WE TRUST, and the date 1969.", "True die doubling shows rounded separation; mint mark S is not doubled on genuine die."], "pmd": "Machine doubling appears flat and shelf-like, often affecting the S mint mark too."},
        {"rk": "us_spot_lincoln_1982_d_small_date_copper", "t": "1982-D Small Date Copper Lincoln Cent", "s": "Lincoln Memorial Cent", "d": "1 Cent", "y": 1982, "m": "D", "err": "wrong_planchet", "tier": "KEY_DATE", "cf": True, "diag": ["Weigh on a 0.01 g scale: rare copper weighs ~3.11 g (normal 1982-D Small Date zinc weighs ~2.50 g).", "Small Date '2' has a flat baseline loop and curved middle stem; Large Date '2' is taller and straighter."], "pmd": "Normal 1982-D Large Date copper weighs 3.11 g; normal 1982-D Small Date zinc weighs 2.50 g."},
        {"rk": "us_spot_lincoln_1983_ddr", "t": "1983 Doubled Die Reverse Lincoln Cent", "s": "Lincoln Memorial Cent", "d": "1 Cent", "y": 1983, "m": "", "err": "doubled_die_reverse", "tier": "SEMI_KEY", "cat": {"FS": "FS-801"}, "diag": ["Bold, raised doubling on UNITED STATES OF AMERICA, E PLURIBUS UNUM, and ONE CENT.", "Strongest spread appears toward the outer edges of the reverse legend."], "pmd": "Obverse doubling on 1983 cents is typically minor machine doubling."},
        {"rk": "us_spot_lincoln_1984_doubled_ear", "t": "1984 Doubled Ear Lincoln Cent", "s": "Lincoln Memorial Cent", "d": "1 Cent", "y": 1984, "m": "", "err": "doubled_die_obverse", "tier": "SEMI_KEY", "cat": {"FS": "FS-101"}, "diag": ["Distinct second earlobe protruding directly below Lincoln's primary ear.", "Subtle doubling also shows on beard and bowtie under 10x loupe."], "pmd": "Plating bubbles near the ear can mimic doubling but look blistered or uneven."},
        {"rk": "us_spot_lincoln_1992_close_am", "t": "1992 Close AM Lincoln Cent", "s": "Lincoln Memorial Cent", "d": "1 Cent", "y": 1992, "m": "", "err": "reverse_die_variety", "tier": "KEY_DATE", "cat": {"FS": "FS-901"}, "diag": ["Reverse A and M in AMERICA nearly touch (normal 1992 business strike is Wide AM).", "Designer initials FG sit noticeably farther from the base of the Lincoln Memorial."], "pmd": "Die wear can narrow the gap slightly; confirm FG spacing from the memorial base."},
        {"rk": "us_spot_lincoln_1992_d_close_am", "t": "1992-D Close AM Lincoln Cent", "s": "Lincoln Memorial Cent", "d": "1 Cent", "y": 1992, "m": "D", "err": "reverse_die_variety", "tier": "KEY_DATE", "cat": {"FS": "FS-901"}, "diag": ["Reverse A and M in AMERICA nearly touch (normal 1992-D is Wide AM).", "Designer initials FG are positioned farther from the memorial base than on Wide AM."], "pmd": "Verify both touching AM spacing and wider FG-to-memorial gap."},
        {"rk": "us_spot_lincoln_1995_ddo", "t": "1995 Doubled Die Obverse Lincoln Cent", "s": "Lincoln Memorial Cent", "d": "1 Cent", "y": 1995, "m": "", "err": "doubled_die_obverse", "tier": "SEMI_KEY", "cat": {"FS": "FS-101"}, "diag": ["Clear, naked-eye raised doubling on LIBERTY and IN GOD WE TRUST shifted left/east.", "Look for split serifs on L, I, B, E, R, T, Y and crisp separation in TRUST."], "pmd": "Machine doubling creates flat, recessed shelves rather than rounded doubled letters."},
        {"rk": "us_spot_lincoln_1998_wide_am", "t": "1998 Wide AM Lincoln Cent", "s": "Lincoln Memorial Cent", "d": "1 Cent", "y": 1998, "m": "", "err": "reverse_die_variety", "tier": "SEMI_KEY", "cat": {"FS": "FS-901"}, "diag": ["Proof-style reverse die: wide gap between A and M in AMERICA (normal 1998 is Close AM).", "Designer initials FG sit closer to the memorial base."], "pmd": "Check Philadelphia business strike only (no mint mark)."},
        {"rk": "us_spot_lincoln_1999_wide_am", "t": "1999 Wide AM Lincoln Cent", "s": "Lincoln Memorial Cent", "d": "1 Cent", "y": 1999, "m": "", "err": "reverse_die_variety", "tier": "KEY_DATE", "cat": {"FS": "FS-901"}, "diag": ["Scarcest of the 1998-2000 Wide AM trio: distinct wide gap between A and M in AMERICA.", "FG initials sit closer to the memorial base than on normal Close AM reverses."], "pmd": "Verify no S mint mark (1999-S proofs normally use Wide AM)."},
        {"rk": "us_spot_lincoln_2000_wide_am", "t": "2000 Wide AM Lincoln Cent", "s": "Lincoln Memorial Cent", "d": "1 Cent", "y": 2000, "m": "", "err": "reverse_die_variety", "tier": "SEMI_KEY", "cat": {"FS": "FS-901"}, "diag": ["Wide gap between A and M in AMERICA on a Philadelphia business strike (normal 2000 is Close AM).", "FG initials sit closer to the memorial base."], "pmd": "Check Philadelphia business strike only; 2000-S proofs normally use Wide AM."},
        # Nickels
        {"rk": "us_spot_jefferson_1939_doubled_monticello", "t": "1939 Doubled Monticello Jefferson Nickel", "s": "Jefferson Nickel", "d": "5 Cents", "y": 1939, "m": "", "err": "doubled_die_reverse", "tier": "SEMI_KEY", "cat": {"FS": "FS-801"}, "diag": ["Strong raised doubling on MONTICELLO and FIVE CENTS on the reverse.", "Visible separation on building letters and horizontal offset on FIVE CENTS."], "pmd": "Distinct from flat mechanical doubling; rounded raised secondary letters."},
        {"rk": "us_spot_jefferson_1942_d_horiz_d", "t": "1942-D Over Horizontal D Jefferson Nickel", "s": "Jefferson Nickel", "d": "5 Cents", "y": 1942, "m": "D", "err": "repunched_mint_mark", "tier": "KEY_DATE", "cat": {"FS": "FS-501"}, "diag": ["Examine the D mint mark right of Monticello under 10x loupe.", "A second D lies horizontally (on its side) underneath the upright D."], "pmd": "Non-silver copper-nickel issue only (mint mark right of Monticello, not above dome)."},
        {"rk": "us_spot_jefferson_1943_p_3_over_2", "t": "1943-P 3 Over 2 Jefferson War Nickel", "s": "Jefferson Nickel", "d": "5 Cents", "y": 1943, "m": "P", "err": "overdate", "tier": "SEMI_KEY", "cat": {"FS": "FS-101"}, "diag": ["Large P mint mark above Monticello dome (35% silver wartime planchet).", "Bottom loop and flat bar of an underlying 2 peek beneath the 3 in 1943."], "pmd": "Die scratches around the 3 are straight/incuse rather than a curved raised loop."},
        {"rk": "us_spot_jefferson_1949_d_over_s", "t": "1949-D/S Over-Mintmark Jefferson Nickel", "s": "Jefferson Nickel", "d": "5 Cents", "y": 1949, "m": "D", "err": "over_mint_mark", "tier": "SEMI_KEY", "cat": {"FS": "FS-501"}, "diag": ["Curved loop remnants of an underlying S protrude inside/beside the D mint mark right of Monticello."], "pmd": "Heavy wear or contact marks can flatten mint marks."},
        {"rk": "us_spot_jefferson_1954_s_over_d", "t": "1954-S/D Over-Mintmark Jefferson Nickel", "s": "Jefferson Nickel", "d": "5 Cents", "y": 1954, "m": "S", "err": "over_mint_mark", "tier": "SEMI_KEY", "cat": {"FS": "FS-501"}, "diag": ["Straight vertical bar and serif of an underlying D show behind/below the S mint mark."], "pmd": "Requires 10x magnification; confirm raised metal over-punch."},
        {"rk": "us_spot_jefferson_1971_no_s_proof", "t": "1971 No S Proof Jefferson Nickel", "s": "Jefferson Nickel", "d": "5 Cents", "y": 1971, "m": "S", "err": "missing_mint_mark", "tier": "KEY_DATE", "cf": True, "diag": ["ONLY on Proof strikes from 1971-S Proof Sets (mirror fields, frosted cameo devices).", "Missing S mint mark above the date near Jefferson's ponytail."], "pmd": "Regular 1971 Philadelphia circulation nickels normally have no mint mark and are common."},
        {"rk": "us_spot_jefferson_2005_d_speared_bison", "t": "2005-D Speared Bison Jefferson Nickel", "s": "Jefferson Nickel", "d": "5 Cents", "y": 2005, "m": "D", "err": "die_gouge", "tier": "", "diag": ["Prominent raised diagonal die gouge/spear running through the body of the bison on the reverse.", "Must be a raised line of metal (die gouge), not a depressed post-mint scratch."], "pmd": "Scratches cut into the surface post-mint are incuse rather than raised."},
        # Dimes
        {"rk": "us_spot_roosevelt_1982_no_p", "t": "1982 No P Roosevelt Dime", "s": "Roosevelt Dime", "d": "10 Cents", "y": 1982, "m": "P", "err": "missing_mint_mark", "tier": "KEY_DATE", "cf": True, "diag": ["Missing P mint mark above the date on a 1982 Philadelphia business-strike dime.", "Starting in 1980 Philadelphia dimes carry a P; confirm clean field with no abrasion."], "pmd": "Tooling/polishing to remove P leaves flattened or scratched metal above the date."},
        {"rk": "us_spot_roosevelt_1968_no_s_proof", "t": "1968 No S Proof Roosevelt Dime", "s": "Roosevelt Dime", "d": "10 Cents", "y": 1968, "m": "S", "err": "missing_mint_mark", "tier": "KEY_DATE", "cf": True, "diag": ["Proof strike with mirror fields and frosted devices completely missing the S mint mark."], "pmd": "Business-strike 1968 Philadelphia dimes naturally lack a mint mark and are common."},
        {"rk": "us_spot_roosevelt_1970_no_s_proof", "t": "1970 No S Proof Roosevelt Dime", "s": "Roosevelt Dime", "d": "10 Cents", "y": 1970, "m": "S", "err": "missing_mint_mark", "tier": "KEY_DATE", "cf": True, "diag": ["Mirror-field Proof strike missing the S mint mark above the date."], "pmd": "Regular 1970 Philadelphia business strikes normally lack a mint mark."},
        {"rk": "us_spot_roosevelt_1975_no_s_proof", "t": "1975 No S Proof Roosevelt Dime", "s": "Roosevelt Dime", "d": "10 Cents", "y": 1975, "m": "S", "err": "missing_mint_mark", "tier": "KEY_DATE", "cf": True, "diag": ["Ultra-rare Proof strike (only 2 known) missing the S mint mark above the date."], "pmd": "Circulation 1975 Philadelphia dimes normally have no mint mark."},
        {"rk": "us_spot_roosevelt_1983_no_s_proof", "t": "1983 No S Proof Roosevelt Dime", "s": "Roosevelt Dime", "d": "10 Cents", "y": 1983, "m": "S", "err": "missing_mint_mark", "tier": "SEMI_KEY", "diag": ["Proof strike with mirror fields missing the S mint mark above the date."], "pmd": "1983-P circulation dimes correctly carry a P mint mark."},
        # Quarters
        {"rk": "us_spot_sq_1999_p_delaware_spitting_horse", "t": "1999-P Delaware Spitting Horse Quarter", "s": "50 State Quarters", "d": "25 Cents", "y": 1999, "m": "P", "err": "die_crack", "tier": "", "diag": ["Raised die crack/gouge extending downward from the mouth of Caesar Rodney's horse toward the lettering."], "pmd": "Confirm the line is raised metal from a cracked die, not a scratched groove."},
        {"rk": "us_spot_sq_2004_d_wi_extra_leaf_high", "t": "2004-D Wisconsin Extra Leaf High Quarter", "s": "50 State Quarters", "d": "25 Cents", "y": 2004, "m": "D", "err": "die_gouge", "tier": "SEMI_KEY", "cat": {"FS": "FS-901"}, "diag": ["Extra raised corn leaf curving UPWARD on the left side of the corn husk on the reverse.", "Denver (D) mint mark only."], "pmd": "Post-mint scratches are recessed; true Extra Leaf is raised and rounded."},
        {"rk": "us_spot_sq_2004_d_wi_extra_leaf_low", "t": "2004-D Wisconsin Extra Leaf Low Quarter", "s": "50 State Quarters", "d": "25 Cents", "y": 2004, "m": "D", "err": "die_gouge", "tier": "SEMI_KEY", "cat": {"FS": "FS-902"}, "diag": ["Extra raised corn leaf curving DOWNWARD on the lower-left side of the corn husk on the reverse.", "Denver (D) mint mark only."], "pmd": "Check under 10x loupe to verify raised curved leaf rather than contact mark."},
        {"rk": "us_spot_sq_2005_p_kansas_in_god_we_rust", "t": "2005-P Kansas 'In God We Rust' Quarter", "s": "50 State Quarters", "d": "25 Cents", "y": 2005, "m": "P", "err": "struck_through_grease", "tier": "", "diag": ["Grease-filled die obliterates the first T in TRUST so the motto reads 'IN GOD WE RUST'.", "Found on Philadelphia (P) strikes; surface where T belongs is smooth and undisturbed."], "pmd": "Acid or filed alterations leave pitted/scratched metal where the T was removed."},
        {"rk": "us_spot_sq_2005_p_mn_extra_tree", "t": "2005-P Minnesota Extra Tree Quarter", "s": "50 State Quarters", "d": "25 Cents", "y": 2005, "m": "P", "err": "doubled_die_reverse", "tier": "", "diag": ["Extra tree silhouette appears inside or just right of the treeline beside the state outline on reverse."], "pmd": "Compare tree spacing against normal 2005-P Minnesota reverse."},
        {"rk": "us_spot_sq_2005_d_mn_extra_tree", "t": "2005-D Minnesota Extra Tree Quarter", "s": "50 State Quarters", "d": "25 Cents", "y": 2005, "m": "D", "err": "doubled_die_reverse", "tier": "", "diag": ["Extra tree element appears inside the treeline beside the state outline on reverse."], "pmd": "Verify raised doubled tree impression vs die chip/bag mark."},
        # Half Dollars
        {"rk": "us_spot_kennedy_1964_accented_hair", "t": "1964 Accented Hair Proof Kennedy Half Dollar", "s": "Kennedy Half Dollar", "d": "50 Cents", "y": 1964, "m": "", "err": "design_variety", "tier": "SEMI_KEY", "cat": {"FS": "FS-401"}, "diag": ["Extra sharp hair lines above Kennedy's ear on early 1964 Philadelphia Proof strikes.", "Lower-left serif of the I in LIBERTY is missing/blunted; reverse eagle rays near star are broken."], "pmd": "Applies to 1964 Proof strikes only, not business strikes."},
        {"rk": "us_spot_kennedy_1966_no_fg", "t": "1966 No FG Kennedy Half Dollar", "s": "Kennedy Half Dollar", "d": "50 Cents", "y": 1966, "m": "", "err": "abraded_die", "tier": "SEMI_KEY", "diag": ["Over-polished die removes Frank Gasparro's 'FG' initials between the eagle's left leg and tail feathers."], "pmd": "Verify zero trace of FG under 10x angled light; heavily worn/weakly struck coins often retain faint remnants."},
        {"rk": "us_spot_kennedy_1972_d_no_fg", "t": "1972-D No FG Kennedy Half Dollar", "s": "Kennedy Half Dollar", "d": "50 Cents", "y": 1972, "m": "D", "err": "abraded_die", "tier": "SEMI_KEY", "diag": ["Frank Gasparro's 'FG' initials completely polished off beside the eagle's left leg on reverse."], "pmd": "Tilt under 10x loupe; any partial ghost of F or G disqualifies strict No FG attribution."},
        {"rk": "us_spot_kennedy_1974_d_ddo", "t": "1974-D Doubled Die Obverse Kennedy Half Dollar", "s": "Kennedy Half Dollar", "d": "50 Cents", "y": 1974, "m": "D", "err": "doubled_die_obverse", "tier": "SEMI_KEY", "cat": {"FS": "FS-101"}, "diag": ["Bold doubling visible on IN GOD WE TRUST (especially TRUST), LIBERTY, and date 1974."], "pmd": "Check rounded hub doubling vs flat mechanical doubling."},
        {"rk": "us_spot_kennedy_1982_p_no_fg", "t": "1982-P No FG Kennedy Half Dollar", "s": "Kennedy Half Dollar", "d": "50 Cents", "y": 1982, "m": "P", "err": "abraded_die", "tier": "SEMI_KEY", "cat": {"FS": "FS-901"}, "diag": ["Most famous No FG Kennedy: over-polished die completely removes 'FG' initials near eagle's left leg."], "pmd": "Strict grading requires zero trace of FG under 5x-10x angled lighting."},
    ]

    for spec in curated_specs:
        pk = _resolve_parent_key(spec["s"], spec["y"], spec["m"], existing)
        add(
            _make_variety_row(
                ref_key=spec["rk"],
                title=spec["t"],
                series=spec["s"],
                denomination=spec["d"],
                year=spec["y"],
                mint_mark=spec["m"],
                parent_ref_key=pk,
                diagnostics=spec["diag"],
                pmd_check=spec.get("pmd", ""),
                error_type=spec["err"],
                catalog_numbers=spec.get("cat", {}),
                key_tier=spec.get("tier", ""),
                parent_row=existing.get(pk),
                high_cf_risk=bool(spec.get("cf", False)),
            )
        )

    # 3. Compile all 102 Part 4 rows (VAMs, FS varieties, mint errors).
    for rec in wb["part4"]:
        rtype = rec.get("Record_Type", "").strip()
        code = rec.get("Catalog_Code", "").strip()
        series = rec.get("Series_Name", "").strip()
        yr_raw = rec.get("Year", "").strip()
        yr = _parse_int(yr_raw) if yr_raw.lower() != "any" else None
        mint = rec.get("Mint_Mark", "").strip()
        vtitle = rec.get("Variety_or_Error_Title", "").strip()
        rarity = rec.get("Rarity_Tier", "").strip()
        cp = rec.get("Diagnostic_Checkpoint", "").strip()
        markers = rec.get("Distinguishing_Markers", "").strip()
        pmd = rec.get("False_Alarm_PMD_Check", "").strip()
        val_rng = rec.get("Estimated_Raw_Value_Range_USD", "").strip()

        rk = _clamp(f"corpus_p4_{_slug(code)}_{_slug(series)}_{yr or 'any'}_{_slug(mint)}_{_slug(vtitle)[:28]}", 120)
        pk = _resolve_parent_key(series, yr, mint, existing)
        cat_nums: dict[str, Any] = {}
        if code.upper().startswith("VAM"):
            cat_nums["VAM"] = code
        elif code.upper().startswith("FS"):
            cat_nums["FS"] = code
        elif code:
            cat_nums["code"] = code

        err_type = "mint_error" if rtype == "MINT_ERROR" else ("vam_variety" if rtype == "VAM_VARIETY" else "fs_variety")
        full_title = (
            f"{yr}{'-' + mint if mint and mint not in {'P', 'Any'} else ''} {series} {vtitle} ({code})"
            if yr and code
            else f"{series} {vtitle} ({code})" if code else vtitle
        )
        add(
            _make_variety_row(
                ref_key=rk,
                title=full_title,
                series=series,
                denomination=_infer_denomination(series),
                year=yr,
                mint_mark=mint,
                parent_ref_key=pk,
                diagnostics=[cp, markers],
                pmd_check=pmd,
                error_type=err_type,
                catalog_numbers=cat_nums,
                rarity_tier=rarity,
                est_value_range=val_rng,
                parent_row=existing.get(pk),
                keywords_extra=[code, vtitle],
            )
        )

    return rows


def _build_bullion_and_fractional_pack(
    wb: dict[str, list[dict[str, str]]],
    existing: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen: set[str] = set(existing.keys())

    def add(row: dict[str, Any]) -> None:
        if row["ref_key"] in seen:
            return
        seen.add(row["ref_key"])
        rows.append(row)

    # Part 11: Major Bullion Mints, Refiners & Security Features (51 rows)
    for rec in wb["part11"]:
        rid = rec.get("refiner_id", "")
        rk = _clamp(f"corpus_bul_{_slug(rid)}", 120)
        brand = rec.get("brand_name", "")
        pline = rec.get("product_line", "")
        wv = _to_dec(rec.get("weight_value"), default="0") or Decimal("0")
        unit = _normalize_unit(rec.get("weight_unit", "ozt"))
        ozt = _to_dec(rec.get("troy_oz_exact"), default="0") or Decimal("0")
        fineness = _to_dec(rec.get("fineness"), default="0.999") or Decimal("0.999")
        kws = [k.strip().upper() for k in rec.get("ocr_keywords", "").split(",") if k.strip()]
        add({
            "ref_key": rk,
            "item_kind": "BULLION",
            "title": _clamp(f"{brand} {pline} {rec.get('weight_value', '')}{rec.get('weight_unit', '')}".strip(), 200),
            "country": _clamp(rec.get("country", ""), 100),
            "series": _clamp(pline, 120),
            "denomination": _clamp(f"{rec.get('weight_value', '')} {rec.get('weight_unit', '')}".strip(), 64),
            "year_start": None,
            "year_end": None,
            "mint_or_refiner": _clamp(brand, 120),
            "valid_mint_marks": [],
            "metal_type": _normalize_metal(rec.get("metal", "")),
            "purity": f"{fineness:.6f}",
            "weight_value": f"{wv:.6f}",
            "weight_unit": unit,
            "fine_troy_oz": f"{ozt:.6f}",
            "gross_weight_grams": f"{(ozt * GRAMS_PER_OZT):.4f}" if ozt > 0 else None,
            "diameter_mm": None,
            "thickness_mm": None,
            "edge_type": "",
            "composition": _clamp(f"{rec.get('metal', '')} {rec.get('fineness', '')}".strip(), 120),
            "mintage": None,
            "is_key_date": False,
            "is_high_counterfeit_risk": False,
            "catalog_numbers": {"refiner_id": rid},
            "keywords": kws[:20],
            "secondary_keywords": ["BULLION", _clamp(brand.upper(), 40)],
            "extra_specs": {
                "accreditation": rec.get("accreditation", ""),
                "shape_type": rec.get("shape_type", ""),
                "dimensions_mm": rec.get("dimensions_mm", ""),
                "security_features": rec.get("security_features", ""),
                "assay_packaging": rec.get("assay_packaging", ""),
                "notes": rec.get("notes_and_premium_tier", ""),
            },
            "sync_tier": "STATIC",
            "source_name": "STACKER_STASH_CURATED",
        })

    # Part 12: Boutique Poured Mints, World Sovereign Bars & Assay Card Dimensions (25 rows)
    for rec in wb["part12"]:
        eid = rec.get("entity_id", "")
        rk = _clamp(f"corpus_boutique_{_slug(eid)}", 120)
        mint = rec.get("mint_or_refiner", "")
        pline = rec.get("product_line", "")
        kws = [k.strip().upper() for k in re.split(r"[;,]", rec.get("ocr_keywords", "")) if k.strip()]
        fineness = _to_dec(rec.get("fineness"), default="0.999") or Decimal("0.999")
        cat = rec.get("category", "")
        add({
            "ref_key": rk,
            "item_kind": "VINTAGE_BAR" if "POURED" in cat.upper() or "VINTAGE" in cat.upper() else "BULLION",
            "title": _clamp(f"{mint} — {pline}".strip(" —"), 200),
            "country": _clamp(rec.get("country", ""), 100),
            "series": _clamp(pline, 120),
            "denomination": "",
            "year_start": None,
            "year_end": None,
            "mint_or_refiner": _clamp(mint, 120),
            "valid_mint_marks": [],
            "metal_type": _normalize_metal(rec.get("metal", "")),
            "purity": f"{fineness:.6f}",
            "weight_value": "0.000000",
            "weight_unit": "OZ_T",
            "fine_troy_oz": "0.000000",
            "gross_weight_grams": None,
            "diameter_mm": None,
            "thickness_mm": None,
            "edge_type": "",
            "composition": _clamp(f"{rec.get('metal', '')} {rec.get('fineness', '')}".strip(), 120),
            "mintage": None,
            "is_key_date": False,
            "is_high_counterfeit_risk": False,
            "catalog_numbers": {"entity_id": eid},
            "keywords": kws[:20],
            "secondary_keywords": [cat.upper()],
            "extra_specs": {
                "standard_weights": rec.get("standard_weights_g_or_ozt", ""),
                "bar_dimensions_mm": rec.get("bar_dimensions_mm", ""),
                "assay_card_dimensions_mm": rec.get("assay_card_dimensions_mm", ""),
                "security_features": rec.get("security_features", ""),
                "notes": rec.get("valuation_and_ui_notes", ""),
            },
            "sync_tier": "STATIC",
            "source_name": "STACKER_STASH_CURATED",
        })

    # Part 14: Fractional Metals in Cards (exclude guardrail summary row)
    for rec in wb["part14"]:
        if rec.get("category") == "OCR_Conversion_Guardrails":
            continue
        iid = rec.get("item_id", "")
        rk = _clamp(f"corpus_frac_{_slug(iid)}", 120)
        brand = rec.get("brand_or_issuer", "").replace("_", " ")
        pline = rec.get("product_line", "").replace("_", " ")
        lw = rec.get("labeled_weight", "")
        ut = rec.get("unit_type", "")
        ozt = _to_dec(rec.get("exact_troy_oz"), default="0") or Decimal("0")
        grams = _to_dec(rec.get("exact_grams"), default="0") or Decimal("0")
        fineness = _to_dec(rec.get("purity"), default="0.9999") or Decimal("0.9999")
        kws = [k.strip().upper() for k in re.split(r"[;,|]", rec.get("ocr_keywords", "")) if k.strip()]
        add({
            "ref_key": rk,
            "item_kind": "BULLION",
            "title": _clamp(f"{brand} {lw} {ut} {rec.get('metal', '')} {pline}".strip(), 200),
            "country": "United States",
            "series": _clamp(pline, 120),
            "denomination": _clamp(f"{lw} {ut}".strip(), 64),
            "year_start": None,
            "year_end": None,
            "mint_or_refiner": _clamp(brand, 120),
            "valid_mint_marks": [],
            "metal_type": _normalize_metal(rec.get("metal", "")),
            "purity": f"{fineness:.6f}",
            "weight_value": f"{ozt:.6f}",
            "weight_unit": "OZ_T",
            "fine_troy_oz": f"{ozt:.6f}",
            "gross_weight_grams": f"{grams:.4f}" if grams > 0 else None,
            "diameter_mm": None,
            "thickness_mm": None,
            "edge_type": "",
            "composition": _clamp(f"{rec.get('metal', '')} {rec.get('purity', '')}".strip(), 120),
            "mintage": None,
            "is_key_date": False,
            "is_high_counterfeit_risk": False,
            "catalog_numbers": {"item_id": iid},
            "keywords": kws[:20],
            "secondary_keywords": ["FRACTIONAL", rec.get("category", "").upper()],
            "extra_specs": {
                "labeled_weight": lw,
                "unit_type": ut,
                "exact_troy_oz": str(ozt),
                "exact_grams": str(grams),
                "card_format": rec.get("card_format", ""),
                "card_dimensions_mm": rec.get("card_dimensions_mm", ""),
                "security_and_verification_notes": rec.get("security_and_verification_notes", ""),
            },
            "sync_tier": "STATIC",
            "source_name": "STACKER_STASH_CURATED",
        })

    # Extended WORLD_BULLION & REFINER_BAR rows
    for rec in wb["extended"]:
        rt = rec.get("record_type", "")
        if rt not in {"WORLD_BULLION", "REFINER_BAR"}:
            continue
        code = rec.get("item_code", "")
        rk = _clamp(f"corpus_ext_{_slug(code)}", 120)
        ozt = _to_dec(rec.get("fine_weight_ozt"), default="0") or Decimal("0")
        gw = _to_dec(rec.get("gross_weight_g"), default="0") or Decimal("0")
        fineness = _to_dec(rec.get("purity_or_spec"), default="0.999") or Decimal("0.999")
        if fineness > Decimal("1"):
            fineness = Decimal("0.999")
        add({
            "ref_key": rk,
            "item_kind": "VINTAGE_BAR" if "VINTAGE" in rec.get("category_code", "").upper() else "BULLION",
            "title": _clamp(rec.get("item_name", ""), 200),
            "country": _clamp(rec.get("country_or_issuer", ""), 100),
            "series": _clamp(rec.get("category_code", ""), 120),
            "denomination": "",
            "year_start": _parse_int(rec.get("year_start")),
            "year_end": _parse_int(rec.get("year_end")),
            "mint_or_refiner": _clamp(rec.get("attribute_code_2", ""), 120),
            "valid_mint_marks": [],
            "metal_type": _normalize_metal(rec.get("metal_or_medium", "")),
            "purity": f"{fineness:.6f}",
            "weight_value": f"{ozt:.6f}",
            "weight_unit": "OZ_T",
            "fine_troy_oz": f"{ozt:.6f}",
            "gross_weight_grams": f"{gw:.4f}" if gw > 0 else None,
            "diameter_mm": None,
            "thickness_mm": None,
            "edge_type": _clamp(rec.get("edge_or_finish", ""), 64),
            "composition": _clamp(f"{rec.get('metal_or_medium', '')} {rec.get('purity_or_spec', '')}".strip(), 120),
            "mintage": None,
            "is_key_date": False,
            "is_high_counterfeit_risk": False,
            "catalog_numbers": {"item_code": code, "ref": rec.get("attribute_code_1", "")},
            "keywords": [rec.get("item_name", "").upper(), code.upper()],
            "secondary_keywords": [rt],
            "extra_specs": {"diagnostic_or_rule_text": rec.get("diagnostic_or_rule_text", "")},
            "sync_tier": "STATIC",
            "source_name": "STACKER_STASH_CURATED",
        })

    return rows


def _build_world_and_ancient_pack(
    wb: dict[str, list[dict[str, str]]],
    existing: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen: set[str] = set(existing.keys())

    def add(row: dict[str, Any]) -> None:
        if row["ref_key"] in seen:
            return
        seen.add(row["ref_key"])
        rows.append(row)

    for rec in wb["part8"]:
        cid = rec.get("corpus_id", "")
        is_anc = "ANCIENT" in rec.get("asset_class", "").upper() or cid.startswith("ANC")
        rk = _clamp(f"corpus_{'anc' if is_anc else 'wld'}_{_slug(cid)}", 120)
        fineness = _to_dec(rec.get("fineness"), default="0") or Decimal("0")
        if fineness > Decimal("1"):
            fineness = fineness / Decimal("1000") if fineness <= Decimal("1000") else Decimal("0")
        gw = _to_dec(rec.get("weight_g"), default="0") or Decimal("0")
        kws = [k.strip().upper() for k in re.split(r"[;,]", rec.get("ocr_keywords", "")) if k.strip()]
        add({
            "ref_key": rk,
            "item_kind": "ANCIENT" if is_anc else "COIN",
            "title": _clamp(f"{rec.get('issuing_authority', '')} {rec.get('denomination_or_type', '')}".strip(), 200),
            "country": _clamp(rec.get("region_era", ""), 100),
            "series": _clamp(rec.get("issuing_authority", ""), 120),
            "denomination": _clamp(rec.get("denomination_or_type", ""), 64),
            "year_start": None,
            "year_end": None,
            "mint_or_refiner": _clamp(rec.get("mintmarks_or_mints", ""), 120),
            "valid_mint_marks": [],
            "metal_type": _normalize_metal(rec.get("metal_alloy", "")),
            "purity": f"{fineness:.6f}",
            "weight_value": f"{gw:.6f}",
            "weight_unit": "G",
            "fine_troy_oz": f"{((gw * fineness) / GRAMS_PER_OZT):.6f}" if gw > 0 and fineness > 0 else "0.000000",
            "gross_weight_grams": f"{gw:.4f}" if gw > 0 else None,
            "diameter_mm": None,
            "thickness_mm": None,
            "edge_type": "",
            "composition": _clamp(rec.get("metal_alloy", ""), 120),
            "mintage": None,
            "is_key_date": False,
            "is_high_counterfeit_risk": False,
            "catalog_numbers": {"corpus_id": cid},
            "keywords": kws[:20],
            "secondary_keywords": [rec.get("asset_class", "").upper()],
            "extra_specs": {
                "date_range": rec.get("date_range", ""),
                "diagnostics": rec.get("identification_and_diagnostics", ""),
                "raw_record": {k: v for k, v in rec.items() if not k.startswith("_")},
            },
            "sync_tier": "STATIC",
            "source_name": "STACKER_STASH_CURATED",
        })

    for rec in wb["extended"]:
        rt = rec.get("record_type", "")
        if rt not in {"WORLD_COIN", "ANCIENT_COIN"}:
            continue
        code = rec.get("item_code", "")
        is_anc = rt == "ANCIENT_COIN"
        rk = _clamp(f"corpus_ext_{'anc' if is_anc else 'wld'}_{_slug(code)}", 120)
        gw = _to_dec(rec.get("gross_weight_g"), default="0") or Decimal("0")
        ozt = _to_dec(rec.get("fine_weight_ozt"), default="0") or Decimal("0")
        fineness = _to_dec(rec.get("purity_or_spec"), default="0") or Decimal("0")
        if fineness > Decimal("1"):
            fineness = Decimal("0")
        add({
            "ref_key": rk,
            "item_kind": "ANCIENT" if is_anc else "COIN",
            "title": _clamp(rec.get("item_name", ""), 200),
            "country": _clamp(rec.get("country_or_issuer", ""), 100),
            "series": _clamp(rec.get("category_code", ""), 120),
            "denomination": "",
            "year_start": _parse_int(rec.get("year_start")),
            "year_end": _parse_int(rec.get("year_end")),
            "mint_or_refiner": _clamp(rec.get("country_or_issuer", ""), 120),
            "valid_mint_marks": [],
            "metal_type": _normalize_metal(rec.get("metal_or_medium", "")),
            "purity": f"{fineness:.6f}",
            "weight_value": f"{gw:.6f}",
            "weight_unit": "G",
            "fine_troy_oz": f"{ozt:.6f}",
            "gross_weight_grams": f"{gw:.4f}" if gw > 0 else None,
            "diameter_mm": None,
            "thickness_mm": None,
            "edge_type": _clamp(rec.get("edge_or_finish", ""), 64),
            "composition": _clamp(rec.get("metal_or_medium", ""), 120),
            "mintage": None,
            "is_key_date": False,
            "is_high_counterfeit_risk": False,
            "catalog_numbers": {"item_code": code},
            "keywords": [rec.get("item_name", "").upper(), code.upper()],
            "secondary_keywords": [rt],
            "extra_specs": {"diagnostic_or_rule_text": rec.get("diagnostic_or_rule_text", "")},
            "sync_tier": "STATIC",
            "source_name": "STACKER_STASH_CURATED",
        })
    return rows


def _build_banknote_rules_pack(
    wb: dict[str, list[dict[str, str]]],
    existing: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen: set[str] = set(existing.keys())

    def add(row: dict[str, Any]) -> None:
        if row["ref_key"] in seen:
            return
        seen.add(row["ref_key"])
        rows.append(row)

    for rec in wb["part9"]:
        rid = rec.get("record_id", "")
        ac = rec.get("asset_class", "").upper()
        rk = _clamp(f"corpus_note_{_slug(rid)}", 120)
        kind = "GOLDBACK" if "GOLDBACK" in ac else "BANKNOTE"
        years = rec.get("years_or_series", "")
        size_class = "LARGE" if "LARGE" in rec.get("note_or_series_type", "").upper() else "SMALL"
        kws = [k.strip().upper() for k in re.split(r"[;,]", rec.get("ocr_keywords", "")) if k.strip()]
        add({
            "ref_key": rk,
            "record_kind": kind,
            "country": _clamp(rec.get("country_or_issuer", "United States"), 100),
            "title": _clamp(f"{rec.get('note_or_series_type', '')} {rec.get('denomination', '')}".strip(), 200),
            "series": _clamp(years, 64),
            "denomination": _clamp(rec.get("denomination", ""), 64),
            "friedberg_number": "",
            "pick_number": "",
            "charter_number": None,
            "frb_district": "",
            "seal_color": _clamp(rec.get("seal_color", ""), 32),
            "size_class": size_class,
            "width_mm": "189.00" if size_class == "LARGE" else "156.00",
            "height_mm": "79.00" if size_class == "LARGE" else "66.30",
            "signatures": [],
            "serial_range_start": None,
            "serial_range_end": None,
            "print_run_size": None,
            "is_scarce_run": "scarce" in rec.get("fancy_serial_or_rarity_rules", "").lower(),
            "keywords": kws[:20],
            "extra_specs": {
                "serial_prefix_or_format": rec.get("serial_prefix_or_format", ""),
                "district_or_code_rules": rec.get("district_or_code_rules", ""),
                "gold_or_silver_backing": rec.get("gold_or_silver_backing", ""),
                "fancy_serial_or_rarity_rules": rec.get("fancy_serial_or_rarity_rules", ""),
                "local_id_guardrails": rec.get("local_id_guardrails", ""),
            },
            "sync_tier": "STATIC",
            "source_name": "STACKER_STASH_CURATED",
        })

    for rec in wb["extended"]:
        if rec.get("record_type") != "CURRENCY_NOTE":
            continue
        code = rec.get("item_code", "")
        rk = _clamp(f"corpus_ext_note_{_slug(code)}", 120)
        add({
            "ref_key": rk,
            "record_kind": "BANKNOTE",
            "country": _clamp(rec.get("country_or_issuer", "United States"), 100),
            "title": _clamp(rec.get("item_name", ""), 200),
            "series": _clamp(f"{rec.get('year_start', '')}-{rec.get('year_end', '')}".strip("-"), 64),
            "denomination": _clamp(rec.get("item_name", ""), 64),
            "friedberg_number": _clamp(rec.get("attribute_code_1", ""), 32) if "FR" in rec.get("attribute_code_1", "").upper() else "",
            "pick_number": "",
            "charter_number": None,
            "frb_district": "",
            "seal_color": "",
            "size_class": "LARGE" if "LARGE" in rec.get("item_name", "").upper() else "SMALL",
            "width_mm": None,
            "height_mm": None,
            "signatures": [],
            "serial_range_start": None,
            "serial_range_end": None,
            "print_run_size": None,
            "is_scarce_run": False,
            "keywords": [rec.get("item_name", "").upper(), code.upper()],
            "extra_specs": {"diagnostic_or_rule_text": rec.get("diagnostic_or_rule_text", "")},
            "sync_tier": "STATIC",
            "source_name": "STACKER_STASH_CURATED",
        })
    return rows


# ---------------------------------------------------------------------------
# Pack Manifest + Compiled Bundle (14 JSON Chunks + SQLite + SHA-256 Manifest)
# ---------------------------------------------------------------------------
def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _update_packs_manifest(new_pack_meta: list[dict[str, Any]]) -> None:
    manifest_path = PACKS_DIR / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    sources = set(manifest.get("source_names") or [])
    sources.add("STACKER_STASH_CURATED")
    manifest["source_names"] = sorted(sources)

    new_files = {p["file"] for p in new_pack_meta}
    kept = [p for p in (manifest.get("packs") or []) if p.get("file") not in new_files]
    manifest["packs"] = kept + new_pack_meta
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _verify_all_pack_ref_keys_unique() -> int:
    seen: dict[str, str] = {}
    for path in sorted(PACKS_DIR.rglob("*.json")):
        if path.name == "manifest.json" or path.name.startswith("_"):
            continue
        rel = str(path.relative_to(PACKS_DIR))
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            continue
        for row in data:
            rk = row.get("ref_key")
            if not rk:
                continue
            if rk in seen:
                raise ValueError(f"Duplicate ref_key {rk!r} in {seen[rk]} and {rel}")
            seen[rk] = rel
    return len(seen)


def _strip_meta(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows]


def _write_compiled_bundle(wb: dict[str, list[dict[str, str]]]) -> dict[str, Any]:
    CHUNKS_DIR.mkdir(parents=True, exist_ok=True)
    chunks: dict[str, list[dict[str, Any]]] = {
        "metallurgy": _strip_meta([r for r in wb["master"] if r.get("table_type") in {"metallurgy_spec", "bullion_asset"}]),
        "key_dates": _strip_meta(wb["part3"]),
        "varieties_errors": _strip_meta(
            wb["part4"] + [r for r in wb["master"] if r.get("table_type") == "variety_error"]
        ),
        "us_series": _strip_meta(wb["part5"] + [r for r in wb["extended"] if r.get("record_type") == "EARLY_US_TYPE"]),
        "modern_bullion": _strip_meta(wb["part6"]),
        "counterfeit_diagnostics": _strip_meta(wb["part7"]),
        "world_ancient": _strip_meta(
            wb["part8"] + [r for r in wb["extended"] if r.get("record_type") in {"WORLD_COIN", "ANCIENT_COIN"}]
        ),
        "banknotes": _strip_meta(
            wb["part9"]
            + [r for r in wb["master"] if r.get("table_type") == "currency_rule"]
            + [r for r in wb["extended"] if r.get("record_type") == "CURRENCY_NOTE"]
        ),
        "cards_ocr": _strip_meta(
            wb["part10"] + [r for r in wb["extended"] if r.get("record_type") in {"TRADING_CARD", "CARD_SLAB"}]
        ),
        "bullion_refiners": _strip_meta(
            wb["part11"] + wb["part12"] + [r for r in wb["extended"] if r.get("record_type") in {"WORLD_BULLION", "REFINER_BAR"}]
        ),
        "storage_fit": _strip_meta(wb["part13"]),
        "fractional_cards": _strip_meta(wb["part14"]),
        "collector_sets": _strip_meta(wb["part15"]),
        "pmd_and_slab_rules": _strip_meta(
            [r for r in wb["master"] if r.get("table_type") in {"pmd_filter", "slab_rule"}]
            + [r for r in wb["extended"] if r.get("record_type") == "DEALER_OPS"]
        ),
    }

    manifest_chunks: dict[str, dict[str, Any]] = {}
    for name, rows in chunks.items():
        raw = (json.dumps(rows, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        out_path = CHUNKS_DIR / f"{name}.json"
        out_path.write_bytes(raw)
        manifest_chunks[name] = {
            "file": f"chunks/{name}.json",
            "sha256": _sha256_bytes(raw),
            "bytes": len(raw),
            "row_count": len(rows),
        }

    # Build indexed SQLite database.
    sqlite_path = COMPILED_DIR / "stackerstash_corpus.sqlite"
    if sqlite_path.exists():
        sqlite_path.unlink()
    conn = sqlite3.connect(str(sqlite_path))
    try:
        cur = conn.cursor()
        cur.execute("CREATE TABLE _meta (key TEXT PRIMARY KEY, value TEXT)")
        for name, rows in chunks.items():
            cur.execute(
                f'CREATE TABLE "{name}" ('
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "record_id TEXT, "
                "asset_class TEXT, "
                "series_name TEXT, "
                "year TEXT, "
                "catalog_code TEXT, "
                "payload_json TEXT NOT NULL"
                ")"
            )
            for row in rows:
                record_id = (
                    row.get("record_id")
                    or row.get("refiner_id")
                    or row.get("entity_id")
                    or row.get("item_id")
                    or row.get("set_id")
                    or row.get("series_id")
                    or row.get("corpus_id")
                    or row.get("diagnostic_id")
                    or row.get("item_code")
                    or row.get("Catalog_Code")
                    or ""
                )
                asset_class = (
                    row.get("asset_class")
                    or row.get("domain")
                    or row.get("category")
                    or row.get("Record_Type")
                    or row.get("table_type")
                    or ""
                )
                series_name = (
                    row.get("series_name")
                    or row.get("Series_Name")
                    or row.get("series_or_issuer")
                    or row.get("subject_name")
                    or row.get("product_line")
                    or row.get("set_name")
                    or row.get("note_or_series_type")
                    or row.get("item_name")
                    or ""
                )
                year = str(row.get("year") or row.get("Year") or row.get("year_start") or "")
                catalog_code = (
                    row.get("Catalog_Code")
                    or row.get("attribution_code")
                    or row.get("attribute_code_1")
                    or row.get("holder_code")
                    or row.get("set_code_or_prefix")
                    or ""
                )
                cur.execute(
                    f'INSERT INTO "{name}" (record_id, asset_class, series_name, year, catalog_code, payload_json) '
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        str(record_id),
                        str(asset_class),
                        str(series_name),
                        year,
                        str(catalog_code),
                        json.dumps(row, ensure_ascii=False),
                    ),
                )
            for col in ("record_id", "asset_class", "series_name", "year", "catalog_code"):
                cur.execute(f'CREATE INDEX "idx_{name}_{col}" ON "{name}" ("{col}")')
        bundle_hash_input = json.dumps(manifest_chunks, sort_keys=True).encode("utf-8")
        cur.execute("INSERT INTO _meta VALUES (?, ?)", ("version", BUNDLE_VERSION))
        cur.execute("INSERT INTO _meta VALUES (?, ?)", ("schema_version", SCHEMA_VERSION))
        cur.execute("INSERT INTO _meta VALUES (?, ?)", ("manifest_sha256", _sha256_bytes(bundle_hash_input)))
        conn.commit()
    finally:
        conn.close()

    sqlite_bytes = sqlite_path.read_bytes()
    manifest = {
        "version": BUNDLE_VERSION,
        "schema_version": SCHEMA_VERSION,
        "source_workbook_count": len(wb),
        "total_source_rows": sum(len(v) for v in wb.values()),
        "sqlite": {
            "file": "stackerstash_corpus.sqlite",
            "sha256": _sha256_bytes(sqlite_bytes),
            "bytes": len(sqlite_bytes),
        },
        "chunks": manifest_chunks,
    }
    manifest_path = COMPILED_DIR / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    print(f"Reading 15 workbooks from {INPUTS_DIR} ...")
    wb = _load_all_workbooks()
    total_rows = sum(len(v) for v in wb.values())
    print(f"Loaded {len(wb)} workbooks, {total_rows} total data rows.")

    warnings = _validate_workbooks(wb)
    for w in warnings:
        print(f"  [WARN] {w}")

    existing = _apply_key_tier_overrides()
    print(f"Indexed {len(existing)} existing pack ref_keys.")

    spotter_rows = _build_spotter_guide_pack(wb, existing)
    bullion_rows = _build_bullion_and_fractional_pack(wb, existing)
    world_rows = _build_world_and_ancient_pack(wb, existing)
    banknote_rows = _build_banknote_rules_pack(wb, existing)

    packs_to_write = [
        (
            "numismatics/us_spotter_guide.json",
            spotter_rows,
            {
                "file": "numismatics/us_spotter_guide.json",
                "domain": "varieties",
                "tier": "EXTENDED",
                "record_model": "StaticNumismaticSpec",
                "row_count": len(spotter_rows),
                "summary": "US coin spotter guide: missing key/semi-key dates, curated errors, and Part 4 VAM/FS/mint errors",
            },
        ),
        (
            "numismatics/corpus_bullion_and_fractional.json",
            bullion_rows,
            {
                "file": "numismatics/corpus_bullion_and_fractional.json",
                "domain": "bullion",
                "tier": "EXTENDED",
                "record_model": "StaticNumismaticSpec",
                "row_count": len(bullion_rows),
                "summary": "Bullion refiners, boutique poured bars, world sovereign bars, and fractional metal cards (Parts 11, 12, 14, Extended)",
            },
        ),
        (
            "numismatics/corpus_world_and_ancient.json",
            world_rows,
            {
                "file": "numismatics/corpus_world_and_ancient.json",
                "domain": "world_coins",
                "tier": "EXTENDED",
                "record_model": "StaticNumismaticSpec",
                "row_count": len(world_rows),
                "summary": "World circulating coins and ancient coinage taxonomy (Part 8 & Extended)",
            },
        ),
        (
            "banknotes/corpus_banknote_rules.json",
            banknote_rows,
            {
                "file": "banknotes/corpus_banknote_rules.json",
                "domain": "banknotes",
                "tier": "EXTENDED",
                "record_model": "StaticBanknoteSpec",
                "row_count": len(banknote_rows),
                "summary": "Paper banknote series rules, Goldback specs, and world currency guardrails (Part 9 & Extended)",
            },
        ),
    ]

    meta_list: list[dict[str, Any]] = []
    for rel, data, meta in packs_to_write:
        out_path = PACKS_DIR / rel
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        meta_list.append(meta)
        print(f"  wrote pack {rel} ({len(data)} rows)")

    _update_packs_manifest(meta_list)
    unique_count = _verify_all_pack_ref_keys_unique()
    print(f"Verified {unique_count} unique ref_keys across all fixture packs.")

    manifest = _write_compiled_bundle(wb)
    chunk_bytes = sum(c["bytes"] for c in manifest["chunks"].values())
    sqlite_bytes = manifest["sqlite"]["bytes"]
    total_bytes = chunk_bytes + sqlite_bytes
    print(
        f"Compiled offline bundle: 14 chunks ({chunk_bytes / 1024:.1f} KB) + "
        f"SQLite ({sqlite_bytes / 1024:.1f} KB) = {total_bytes / 1024:.1f} KB total."
    )
    if warnings:
        print(f"Completed with {len(warnings)} math warning(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
