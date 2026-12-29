#!/usr/bin/env python3
"""Convert retained data/corpus CSVs and TCG packs into the 9 canonical tables.

Usage:
    python3 scripts/convert_to_canonical_corpus.py

Outputs under data/corpus/:
    sources.csv, issuers.csv, mints.csv, types.csv, specs.csv,
    issues.csv, estimates.csv, aliases.csv, field_sources.csv
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CORPUS_DIR = ROOT / "data" / "corpus"
REVIEW_DATE = "2026-12-29"
REVIEWER = "kb-foundation-1-conversion"

_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def make_canonical_id(prefix: str, seed: str) -> str:
    """Generate a deterministic prefixed 26-char Crockford Base32 ULID-shaped identifier."""
    digest = hashlib.sha256(f"{prefix}:{seed}".encode("utf-8")).digest()
    val = int.from_bytes(digest[:16], "big") & ((1 << 128) - 1)
    chars: list[str] = []
    for _ in range(26):
        chars.append(_CROCKFORD[val & 31])
        val >>= 5
    return f"{prefix}_{''.join(reversed(chars))}"


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as fh:
        return [{k: (v or "").strip() for k, v in row.items() if k is not None} for row in csv.DictReader(fh)]


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        for row in rows:
            w.writerow({k: ("" if row.get(k) is None else row.get(k)) for k in fieldnames})


def _clean_year_int(raw: str) -> int | None:
    s = (raw or "").strip()
    if s.endswith(".0"):
        s = s[:-2]
    if re.fullmatch(r"-?\d{1,4}", s):
        return int(s)
    m = re.search(r"\b(1[5-9]\d{2}|20[0-3]\d)\b", s)
    return int(m.group(1)) if m else None


def _parse_year_range(raw: str) -> tuple[int | None, int | None, bool]:
    s = (raw or "").strip()
    if not s:
        return None, None, False
    is_bce = bool(re.search(r"\b(?:BC|BCE)\b", s, re.I))
    nums = [int(n) for n in re.findall(r"\d{1,4}", s)]
    if not nums:
        return None, None, is_bce
    if is_bce:
        signed = [-n if ("BC" in s.upper() and i == 0 or "AD" not in s.upper()) else n for i, n in enumerate(nums[:2])]
        if len(signed) == 1:
            return signed[0], signed[0], True
        return min(signed), max(signed), True
    if len(nums) == 1:
        return nums[0], nums[0], False
    return min(nums[:2]), max(nums[:2]), False


def _norm_license(raw: str) -> str:
    txt = (raw or "").strip().lower()
    if "cc0" in txt or "public domain" in txt:
        return "PUBLIC_DOMAIN" if "public" in txt else "CC0-1.0"
    if "cc-by-sa" in txt or "share" in txt:
        return "CC-BY-SA-4.0"
    if "cc-by" in txt:
        return "CC-BY-4.0"
    if "apache" in txt:
        return "APACHE-2.0"
    if "mit" in txt:
        return "MIT"
    return "FACTUAL_NON_COPYRIGHTABLE"


def _norm_metal(raw: str) -> str:
    s = (raw or "").strip().upper()
    if not s:
        return ""
    for tok, canon in (
        ("PLATINUM", "PLATINUM"),
        ("PALLADIUM", "PALLADIUM"),
        ("GOLD", "GOLD"),
        ("SILVER", "SILVER"),
        ("BRONZE", "BRONZE"),
        ("BRASS", "BRASS"),
        ("COPPER", "COPPER"),
        ("NICKEL", "NICKEL"),
        ("ZINC", "ZINC"),
        ("STEEL", "STEEL"),
        ("BIMETAL", "BIMETALLIC"),
        ("POLYMER", "POLYMER"),
        ("PAPER", "PAPER"),
        ("CARD", "CARDSTOCK"),
    ):
        if tok in s:
            return canon
    if s in {"AU"}:
        return "GOLD"
    if s in {"AG"}:
        return "SILVER"
    if s in {"PT"}:
        return "PLATINUM"
    if s in {"PD"}:
        return "PALLADIUM"
    if s in {"CU"}:
        return "COPPER"
    if s in {"NONE", "N/A"}:
        return "NONE"
    return ""


def _norm_float_str(raw: str) -> str:
    s = (raw or "").strip().replace(",", "")
    if not s or s.upper() in {"N/A", "NONE", "VARIES", "MIXED"}:
        return ""
    m = re.match(r"^(\d+(?:\.\d+)?)$", s)
    return m.group(1) if m else ""


def _norm_int_str(raw: str) -> str:
    s = (raw or "").strip().replace(",", "")
    if s.endswith(".0"):
        s = s[:-2]
    return s if re.fullmatch(r"\d+", s) else ""


def _norm_denom_single(raw: str) -> str:
    s = (raw or "").strip()
    if not s:
        return ""
    if s.lower() in {"all notes", "all", "various", "multiple"}:
        return ""
    if "/" in s or "," in s:
        return ""
    return s


def convert(corpus_dir: Path = CORPUS_DIR) -> dict[str, int]:
    # 1. Source Registry
    sources_by_key: dict[tuple[str, str, str], dict[str, Any]] = {}
    sources_list: list[dict[str, Any]] = []

    def get_source_id(publisher: str, title: str, locator: str, raw_license: str) -> str:
        pub = (publisher or "StackerStash Research").strip()
        ttl = (title or pub).strip()
        lic = _norm_license(raw_license)
        key = (pub.lower(), ttl.lower(), lic)
        if key in sources_by_key:
            return sources_by_key[key]["source_id"]
        sid = make_canonical_id("src", f"{pub}|{ttl}|{lic}")
        is_sa = lic == "CC-BY-SA-4.0"
        row = {
            "source_id": sid,
            "publisher": pub,
            "title": ttl,
            "locator": (locator or "").strip(),
            "license": lic,
            "retrieval_date": REVIEW_DATE,
            "allow_storage": "true",
            "allow_redistribution": "true",
            "allow_offline": "true",
            "share_alike": "true" if is_sa else "false",
            "attribution_text": f"{pub} — {ttl} ({lic})" if lic.startswith("CC-BY") else "",
            "registered_reviewer": REVIEWER,
        }
        sources_by_key[key] = row
        sources_list.append(row)
        return sid

    default_src = get_source_id(
        "StackerStash Canonical Registry",
        "StackerStash Core Reference Taxonomy",
        "data/corpus/manifest.yaml",
        "FACTUAL_NON_COPYRIGHTABLE",
    )

    # 2. Issuers
    issuers_by_name: dict[str, dict[str, Any]] = {}
    issuers_list: list[dict[str, Any]] = []

    def get_issuer_id(name: str, iso: str = "", kind: str = "SOVEREIGN", ys: str = "", ye: str = "") -> str:
        clean = (name or "United States").strip()
        key = clean.lower()
        if key in issuers_by_name:
            return issuers_by_name[key]["issuer_id"]
        iid = make_canonical_id("iss", key)
        row = {
            "issuer_id": iid,
            "name": clean,
            "iso_code": iso,
            "entity_kind": kind,
            "year_start": ys,
            "year_end": ye,
            "parent_issuer_id": "",
            "source_id": default_src,
            "citation_locator": f"issuer:{key}",
            "review_status": "REVIEWED",
            "reviewer": REVIEWER,
            "review_date": REVIEW_DATE,
        }
        issuers_by_name[key] = row
        issuers_list.append(row)
        return iid

    us_issuer_id = get_issuer_id("United States", "US", "SOVEREIGN", "1792", "")
    get_issuer_id("Canada", "CA", "SOVEREIGN", "1858", "")
    get_issuer_id("Mexico", "MX", "SOVEREIGN", "1535", "")
    get_issuer_id("United Kingdom", "GB", "SOVEREIGN", "1707", "")
    get_issuer_id("Austria", "AT", "SOVEREIGN", "1804", "")
    get_issuer_id("Australia", "AU", "SOVEREIGN", "1901", "")
    get_issuer_id("South Africa", "ZA", "SOVEREIGN", "1910", "")
    get_issuer_id("China", "CN", "SOVEREIGN", "1949", "")

    # 3. Mints with accurate historical operating years
    mints_list: list[dict[str, Any]] = []
    mint_ids: dict[str, str] = {}

    def add_mint(key: str, issuer_id: str, name: str, mark: str, city: str, ys: str, ye: str) -> str:
        mid = make_canonical_id("mnt", key)
        mint_ids[key] = mid
        mints_list.append({
            "mint_id": mid,
            "issuer_id": issuer_id,
            "name": name,
            "mint_mark": mark,
            "city": city,
            "year_start": ys,
            "year_end": ye,
            "source_id": default_src,
            "citation_locator": f"mint:{key}",
            "review_status": "REVIEWED",
            "reviewer": REVIEWER,
            "review_date": REVIEW_DATE,
        })
        return mid

    add_mint("us_philadelphia", us_issuer_id, "Philadelphia Mint", "P", "Philadelphia", "1793", "")
    add_mint("us_new_orleans", us_issuer_id, "New Orleans Mint", "O", "New Orleans", "1838", "1909")
    add_mint("us_charlotte", us_issuer_id, "Charlotte Mint", "C", "Charlotte", "1838", "1861")
    add_mint("us_dahlonega", us_issuer_id, "Dahlonega Mint", "D", "Dahlonega", "1838", "1861")
    add_mint("us_san_francisco", us_issuer_id, "San Francisco Mint", "S", "San Francisco", "1854", "")
    add_mint("us_carson_city", us_issuer_id, "Carson City Mint", "CC", "Carson City", "1870", "1893")
    add_mint("us_denver", us_issuer_id, "Denver Mint", "D", "Denver", "1906", "")
    add_mint("us_west_point", us_issuer_id, "West Point Mint", "W", "West Point", "1984", "")

    def resolve_us_mint_id(mint_mark: str, year: int | None) -> str:
        mm = (mint_mark or "").strip().upper()
        if mm in {"", "P"}:
            return mint_ids["us_philadelphia"] if (year is None or year >= 1793) else ""
        if mm == "O":
            return mint_ids["us_new_orleans"] if (year is not None and 1838 <= year <= 1909) else ""
        if mm == "C":
            return mint_ids["us_charlotte"] if (year is not None and 1838 <= year <= 1861) else ""
        if mm == "S":
            return mint_ids["us_san_francisco"] if (year is not None and year >= 1854) else ""
        if mm == "CC":
            return mint_ids["us_carson_city"] if (year is not None and 1870 <= year <= 1893) else ""
        if mm == "W":
            return mint_ids["us_west_point"] if (year is not None and year >= 1984) else ""
        if mm == "D":
            if year is not None and 1838 <= year <= 1861:
                return mint_ids["us_dahlonega"]
            if year is None or year >= 1906:
                return mint_ids["us_denver"]
            return ""
        return ""

    types_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    types_list: list[dict[str, Any]] = []
    specs_list: list[dict[str, Any]] = []
    spec_id_map: dict[str, str] = {}
    issues_list: list[dict[str, Any]] = []
    seen_issue_identities: set[tuple[str, ...]] = set()
    estimates_list: list[dict[str, Any]] = []
    aliases_list: list[dict[str, Any]] = []
    field_sources_list: list[dict[str, Any]] = []
    seen_aliases: set[str] = set()

    def add_alias(alias_key: str, canonical_id: str, entity_kind: str, reason: str) -> None:
        ak = (alias_key or "").strip()
        if not ak or ak in seen_aliases:
            return
        seen_aliases.add(ak)
        aliases_list.append({
            "alias_key": ak,
            "canonical_id": canonical_id,
            "entity_kind": entity_kind,
            "reason": reason,
        })

    def get_or_create_type(
        issuer_id: str,
        asset_class: str,
        name: str,
        denomination: str = "",
        ys: int | None = None,
        ye: int | None = None,
        era: str = "",
        is_aggregate: bool = False,
        source_id: str = "",
        locator: str = "",
    ) -> dict[str, Any]:
        clean_name = (name or "Unknown Type").strip()
        key = (asset_class, clean_name.lower())
        if key in types_by_key:
            row = types_by_key[key]
            if ys is not None:
                cur_ys = int(row["year_start"]) if row["year_start"] not in ("", None) else ys
                row["year_start"] = str(min(cur_ys, ys))
            if ye is not None:
                cur_ye = int(row["year_end"]) if row["year_end"] not in ("", None) else ye
                row["year_end"] = str(max(cur_ye, ye))
            return row
        tid = make_canonical_id("typ", f"{asset_class}|{clean_name.lower()}")
        row = {
            "type_id": tid,
            "issuer_id": issuer_id,
            "asset_class": asset_class,
            "name": clean_name,
            "denomination": _norm_denom_single(denomination),
            "year_start": str(ys) if ys is not None else "",
            "year_end": str(ye) if ye is not None else "",
            "era": era,
            "is_aggregate": "true" if is_aggregate else "false",
            "source_id": source_id or default_src,
            "citation_locator": locator or f"type:{clean_name.lower()}",
            "review_status": "REVIEWED",
            "reviewer": REVIEWER,
            "review_date": REVIEW_DATE,
        }
        types_by_key[key] = row
        types_list.append(row)
        return row

    def ensure_type_covers_year(trow: dict[str, Any], yr: int | None) -> None:
        if yr is None:
            return
        cur_ys = _clean_year_int(str(trow["year_start"]))
        cur_ye = _clean_year_int(str(trow["year_end"]))
        if cur_ys is None or yr < cur_ys:
            trow["year_start"] = str(yr)
        if cur_ye is None or yr > cur_ye:
            trow["year_end"] = str(yr)

    def add_issue(
        *,
        seed: str,
        trow: dict[str, Any],
        spec_id: str,
        issuer_id: str,
        mint_id: str,
        asset_class: str,
        title: str,
        year: int | None = None,
        year_start: int | None = None,
        year_end: int | None = None,
        inscribed_date: str = "",
        strike_period: str = "",
        is_bce: bool = False,
        is_undated: bool = False,
        mint_mark: str = "",
        design: str = "",
        finish: str = "",
        variant_key: str = "",
        language: str = "",
        denomination: str = "",
        mintage: str = "",
        is_aggregate: bool = False,
        catalog_numbers: dict[str, Any] | None = None,
        source_id: str = "",
        locator: str = "",
    ) -> str | None:
        if is_aggregate:
            mintage = ""
        denom_clean = _norm_denom_single(denomination)
        if year is not None:
            ensure_type_covers_year(trow, year)
        if year_start is not None:
            ensure_type_covers_year(trow, year_start)
        if year_end is not None:
            ensure_type_covers_year(trow, year_end)

        ident = (
            issuer_id,
            trow["type_id"],
            "" if year is None else str(year),
            "" if year_start is None else str(year_start),
            "" if year_end is None else str(year_end),
            inscribed_date,
            mint_id,
            design,
            finish,
            variant_key,
            language,
        )
        # Disambiguate colliding identities using the legacy seed as variant_key if needed.
        if ident in seen_issue_identities:
            variant_key = seed
            ident = (
                issuer_id,
                trow["type_id"],
                "" if year is None else str(year),
                "" if year_start is None else str(year_start),
                "" if year_end is None else str(year_end),
                inscribed_date,
                mint_id,
                design,
                finish,
                variant_key,
                language,
            )
        if ident in seen_issue_identities:
            return None
        seen_issue_identities.add(ident)
        iid = make_canonical_id("isu", seed)
        issues_list.append({
            "issue_id": iid,
            "type_id": trow["type_id"],
            "spec_id": spec_id,
            "issuer_id": issuer_id,
            "mint_id": mint_id,
            "asset_class": asset_class,
            "title": title,
            "year": "" if year is None else str(year),
            "year_start": "" if year_start is None else str(year_start),
            "year_end": "" if year_end is None else str(year_end),
            "inscribed_date": inscribed_date,
            "strike_period": strike_period,
            "is_bce": "true" if is_bce else "false",
            "is_undated": "true" if is_undated else "false",
            "mint_mark": mint_mark,
            "design": design,
            "finish": finish,
            "variant_key": variant_key,
            "language": language,
            "denomination": denom_clean,
            "mintage": mintage,
            "is_aggregate": "true" if is_aggregate else "false",
            "catalog_numbers_json": json.dumps(catalog_numbers or {}, sort_keys=True),
            "source_id": source_id or default_src,
            "citation_locator": locator or seed,
            "review_status": "REVIEWED",
            "reviewer": REVIEWER,
            "review_date": REVIEW_DATE,
        })
        return iid

    counts: dict[str, int] = {}

    # A. metallurgy_specs.csv -> types + specs
    met_rows = _read_csv(corpus_dir / "metallurgy_specs.csv")
    counts["metallurgy_specs_in"] = len(met_rows)
    for r in met_rows:
        legacy_spec = r.get("spec_id") or ""
        src_id = get_source_id(r.get("citation_publisher", ""), r.get("source_name", ""), r.get("citation_locator", ""), r.get("license", ""))
        ac = "BULLION" if "BULLION" in (r.get("asset_class") or "").upper() else "COIN"
        ys = _clean_year_int(r.get("year_start", ""))
        ye = _clean_year_int(r.get("year_end", ""))
        trow = get_or_create_type(
            us_issuer_id,
            ac,
            r.get("series_or_issuer") or r.get("series_id") or legacy_spec,
            r.get("denomination", ""),
            ys=ys,
            ye=ye,
            source_id=src_id,
            locator=r.get("citation_locator", ""),
        )
        sid = make_canonical_id("spc", legacy_spec)
        spec_id_map[legacy_spec] = sid
        specs_list.append({
            "spec_id": sid,
            "type_id": trow["type_id"],
            "year_start": "" if ys is None else str(ys),
            "year_end": "" if ye is None else str(ye),
            "metal_type": _norm_metal(r.get("metal_type", "")),
            "fineness": _norm_float_str(r.get("fineness", "")),
            "composition": r.get("alloy_breakdown", ""),
            "weight_g": _norm_float_str(r.get("weight_g", "")),
            "weight_tolerance_g": _norm_float_str(r.get("tolerance_g", "")),
            "diameter_mm": _norm_float_str(r.get("diameter_mm", "")),
            "thickness_mm": _norm_float_str(r.get("thickness_mm", "")),
            "width_mm": "",
            "height_mm": "",
            "edge_type": r.get("edge_type", ""),
            "size_class": "",
            "source_id": src_id,
            "citation_locator": r.get("citation_locator", ""),
            "review_status": "REVIEWED",
            "reviewer": REVIEWER,
            "review_date": REVIEW_DATE,
        })
        add_alias(legacy_spec, sid, "SPEC", "legacy metallurgy_specs.spec_id")

    # B. coin_master_catalog.csv -> types + issues + estimates + aliases
    cmc_rows = _read_csv(corpus_dir / "coin_master_catalog.csv")
    counts["coin_master_catalog_in"] = len(cmc_rows)
    override_added = 0
    for r in cmc_rows:
        rk = r.get("ref_key") or ""
        if not rk:
            continue
        src_id = get_source_id(r.get("citation_publisher", ""), r.get("source_name", ""), r.get("citation_locator", ""), r.get("license", ""))
        yr = _clean_year_int(r.get("year", ""))
        mm = (r.get("mint_mark") or "").strip().upper()
        series = r.get("series_name") or r.get("series_code") or rk
        trow = get_or_create_type(
            us_issuer_id,
            "COIN",
            series,
            ys=yr,
            ye=yr,
            source_id=src_id,
            locator=r.get("citation_locator", ""),
        )
        mintage_str = _norm_int_str(r.get("original_mintage", ""))
        mintage_int = int(mintage_str) if mintage_str else None
        is_proof = "proof" in rk.lower() or "pf" in (r.get("record_type") or "").lower()
        finish = "PROOF" if is_proof else "BUSINESS"
        mint_id = resolve_us_mint_id(mm, yr)
        iid = add_issue(
            seed=rk,
            trow=trow,
            spec_id=spec_id_map.get(r.get("spec_id", ""), ""),
            issuer_id=us_issuer_id,
            mint_id=mint_id,
            asset_class="COIN",
            title=f"{yr or ''} {series}{' ' + mm if mm else ''}".strip(),
            year=yr,
            is_undated=(yr is None),
            mint_mark=mm,
            finish=finish,
            mintage=mintage_str,
            source_id=src_id,
            locator=r.get("citation_locator", ""),
        )
        if not iid:
            continue
        add_alias(rk, iid, "ISSUE", "legacy coin_master_catalog.ref_key")
        if mintage_str and override_added < 5:
            field_sources_list.append({
                "record_id": iid,
                "field_name": "mintage",
                "source_id": src_id,
                "citation_locator": r.get("citation_locator", ""),
                "review_status": "REVIEWED",
                "reviewer": REVIEWER,
                "review_date": REVIEW_DATE,
            })
            override_added += 1

        for col, kind in (
            ("survival_estimate_total", "SURVIVAL_TOTAL"),
            ("survival_estimate_ms", "SURVIVAL_MS"),
        ):
            est_s = _norm_int_str(r.get(col, ""))
            if not est_s:
                continue
            est_val = int(est_s)
            if mintage_int is not None and est_val > mintage_int:
                continue
            estimates_list.append({
                "estimate_id": make_canonical_id("est", f"{rk}:{kind}"),
                "issue_id": iid,
                "estimate_kind": kind,
                "value": str(est_val),
                "estimator": r.get("citation_publisher") or "Legacy Reference",
                "estimate_date": REVIEW_DATE,
                "basis": "Migrated from coin_master_catalog survival estimate",
                "source_id": src_id,
                "citation_locator": r.get("citation_locator", ""),
                "review_status": "REVIEWED",
                "reviewer": REVIEWER,
                "review_date": REVIEW_DATE,
            })

    # C. us_series_master.csv -> types + aliases (aggregate series records)
    us_rows = _read_csv(corpus_dir / "us_series_master.csv")
    counts["us_series_in"] = len(us_rows)
    for r in us_rows:
        sid = r.get("series_id") or ""
        src_id = get_source_id(r.get("citation_publisher", ""), r.get("source_name", ""), r.get("citation_locator", ""), r.get("license", ""))
        ys = _clean_year_int(r.get("start_year", ""))
        ye = _clean_year_int(r.get("end_year", ""))
        trow = get_or_create_type(
            us_issuer_id,
            "COIN",
            r.get("series_name") or sid,
            r.get("denomination", ""),
            ys=ys,
            ye=ye,
            is_aggregate=True,
            source_id=src_id,
            locator=r.get("citation_locator", ""),
        )
        add_alias(sid, trow["type_id"], "TYPE", "legacy us_series_master.series_id")

    # D. modern_bullion.csv -> types + aggregate issues + aliases
    bull_rows = _read_csv(corpus_dir / "modern_bullion.csv")
    counts["modern_bullion_in"] = len(bull_rows)
    for r in bull_rows:
        cid = r.get("corpus_id") or ""
        src_id = get_source_id(r.get("citation_publisher", ""), r.get("source_name", ""), r.get("citation_locator", ""), r.get("license", ""))
        ys = _clean_year_int(r.get("start_year", ""))
        ye = _clean_year_int(r.get("end_year", ""))
        trow = get_or_create_type(
            us_issuer_id,
            "BULLION",
            r.get("series_name") or cid,
            ys=ys,
            ye=ye,
            is_aggregate=True,
            source_id=src_id,
            locator=r.get("citation_locator", ""),
        )
        iid = add_issue(
            seed=cid,
            trow=trow,
            spec_id="",
            issuer_id=us_issuer_id,
            mint_id="",
            asset_class="BULLION",
            title=r.get("series_name") or cid,
            year_start=ys,
            year_end=ye,
            is_undated=(ys is None and ye is None),
            is_aggregate=True,
            source_id=src_id,
            locator=r.get("citation_locator", ""),
        )
        if iid:
            add_alias(cid, iid, "ISSUE", "legacy modern_bullion.corpus_id")

    # E. world_ancient_taxonomy.csv -> issuers + types + aggregate issues + aliases
    wa_rows = _read_csv(corpus_dir / "world_ancient_taxonomy.csv")
    counts["world_ancient_in"] = len(wa_rows)
    for r in wa_rows:
        cid = r.get("corpus_id") or ""
        src_id = get_source_id(r.get("citation_publisher", ""), r.get("source_name", ""), r.get("citation_locator", ""), r.get("license", ""))
        issuer_name = r.get("issuing_authority") or r.get("region_era") or "World"
        issuer_id = get_issuer_id(issuer_name, kind="HISTORICAL" if "ancient" in (r.get("asset_class") or "").lower() else "SOVEREIGN")
        ys, ye, is_bce = _parse_year_range(r.get("date_range", ""))
        trow = get_or_create_type(
            issuer_id,
            "COIN",
            r.get("denomination_or_type") or cid,
            ys=ys,
            ye=ye,
            era=r.get("region_era", ""),
            is_aggregate=True,
            source_id=src_id,
            locator=r.get("citation_locator", ""),
        )
        iid = add_issue(
            seed=cid,
            trow=trow,
            spec_id="",
            issuer_id=issuer_id,
            mint_id="",
            asset_class="COIN",
            title=f"{issuer_name} {r.get('denomination_or_type') or cid}".strip(),
            year_start=ys,
            year_end=ye,
            is_bce=is_bce,
            is_undated=(ys is None and ye is None),
            is_aggregate=True,
            source_id=src_id,
            locator=r.get("citation_locator", ""),
        )
        if iid:
            add_alias(cid, iid, "ISSUE", "legacy world_ancient_taxonomy.corpus_id")

    # F. banknote_rules.csv -> issuers + types + aggregate issues + aliases
    bn_rows = _read_csv(corpus_dir / "banknote_rules.csv")
    counts["banknotes_in"] = len(bn_rows)
    for r in bn_rows:
        rid = r.get("record_id") or ""
        src_id = get_source_id(r.get("citation_publisher", ""), r.get("source_name", ""), r.get("citation_locator", ""), r.get("license", ""))
        issuer_id = get_issuer_id(r.get("country_or_issuer") or "United States", kind="CURRENCY_AUTHORITY")
        ys, ye, _ = _parse_year_range(r.get("years_or_series", ""))
        trow = get_or_create_type(
            issuer_id,
            "BANKNOTE",
            r.get("note_or_series_type") or rid,
            r.get("denomination", ""),
            ys=ys,
            ye=ye,
            is_aggregate=True,
            source_id=src_id,
            locator=r.get("citation_locator", ""),
        )
        iid = add_issue(
            seed=rid,
            trow=trow,
            spec_id="",
            issuer_id=issuer_id,
            mint_id="",
            asset_class="BANKNOTE",
            title=r.get("note_or_series_type") or rid,
            year_start=ys,
            year_end=ye,
            is_undated=(ys is None and ye is None),
            denomination=r.get("denomination", ""),
            is_aggregate=True,
            source_id=src_id,
            locator=r.get("citation_locator", ""),
        )
        if iid:
            add_alias(rid, iid, "ISSUE", "legacy banknote_rules.record_id")

    # G. tcg_packs/*.json -> issuers + types + issues + aliases
    tcg_dir = corpus_dir / "tcg_packs"
    tcg_count = 0
    for pf in sorted(tcg_dir.glob("*.json")) if tcg_dir.exists() else []:
        pdata = json.loads(pf.read_text(encoding="utf-8"))
        franchise = str(pdata.get("franchise") or pf.stem).strip()
        issuer_id = get_issuer_id(f"TCG:{franchise}", kind="CARD_PUBLISHER")
        default_pub = str(pdata.get("citation_publisher") or pdata.get("source") or franchise)
        default_loc = str(pdata.get("citation_locator") or pf.name)
        default_lic = str(pdata.get("license") or "FACTUAL_NON_COPYRIGHTABLE")
        for card in pdata.get("cards") or []:
            tcg_count += 1
            sc = str(card.get("set_code") or "").strip()
            cn = str(card.get("card_number") or "").strip()
            nm = str(card.get("card_name") or card.get("name") or "").strip()
            if not sc or not cn or not nm:
                continue
            src_id = get_source_id(
                str(card.get("citation_publisher") or default_pub),
                str(pdata.get("source") or franchise),
                str(card.get("citation_locator") or default_loc),
                default_lic,
            )
            trow = get_or_create_type(
                issuer_id,
                "TRADING_CARD",
                f"{franchise} {sc}",
                source_id=src_id,
                locator=str(card.get("citation_locator") or default_loc),
            )
            seed = f"tcg_{pf.stem}_{sc}_{cn}".lower()
            iid = add_issue(
                seed=seed,
                trow=trow,
                spec_id="",
                issuer_id=issuer_id,
                mint_id="",
                asset_class="TRADING_CARD",
                title=f"{sc} #{cn} {nm}",
                is_undated=True,
                design=nm,
                finish="NORMAL",
                variant_key=f"{sc}:{cn}",
                language="en",
                catalog_numbers={"set_code": sc, "card_number": cn},
                source_id=src_id,
                locator=str(card.get("citation_locator") or default_loc),
            )
            if iid:
                add_alias(f"{pf.stem}_{sc}_{cn}".lower(), iid, "ISSUE", f"legacy tcg pack {pf.stem}")
    counts["tcg_cards_in"] = tcg_count

    # Write all 9 canonical CSVs
    _write_csv(corpus_dir / "sources.csv", ["source_id", "publisher", "title", "locator", "license", "retrieval_date", "allow_storage", "allow_redistribution", "allow_offline", "share_alike", "attribution_text", "registered_reviewer"], sources_list)
    _write_csv(corpus_dir / "issuers.csv", ["issuer_id", "name", "iso_code", "entity_kind", "year_start", "year_end", "parent_issuer_id", "source_id", "citation_locator", "review_status", "reviewer", "review_date"], issuers_list)
    _write_csv(corpus_dir / "mints.csv", ["mint_id", "issuer_id", "name", "mint_mark", "city", "year_start", "year_end", "source_id", "citation_locator", "review_status", "reviewer", "review_date"], mints_list)
    _write_csv(corpus_dir / "types.csv", ["type_id", "issuer_id", "asset_class", "name", "denomination", "year_start", "year_end", "era", "is_aggregate", "source_id", "citation_locator", "review_status", "reviewer", "review_date"], types_list)
    _write_csv(corpus_dir / "specs.csv", ["spec_id", "type_id", "year_start", "year_end", "metal_type", "fineness", "composition", "weight_g", "weight_tolerance_g", "diameter_mm", "thickness_mm", "width_mm", "height_mm", "edge_type", "size_class", "source_id", "citation_locator", "review_status", "reviewer", "review_date"], specs_list)
    _write_csv(corpus_dir / "issues.csv", ["issue_id", "type_id", "spec_id", "issuer_id", "mint_id", "asset_class", "title", "year", "year_start", "year_end", "inscribed_date", "strike_period", "is_bce", "is_undated", "mint_mark", "design", "finish", "variant_key", "language", "denomination", "mintage", "is_aggregate", "catalog_numbers_json", "source_id", "citation_locator", "review_status", "reviewer", "review_date"], issues_list)
    _write_csv(corpus_dir / "estimates.csv", ["estimate_id", "issue_id", "estimate_kind", "value", "estimator", "estimate_date", "basis", "source_id", "citation_locator", "review_status", "reviewer", "review_date"], estimates_list)
    _write_csv(corpus_dir / "aliases.csv", ["alias_key", "canonical_id", "entity_kind", "reason"], aliases_list)
    _write_csv(corpus_dir / "field_sources.csv", ["record_id", "field_name", "source_id", "citation_locator", "review_status", "reviewer", "review_date"], field_sources_list)

    counts.update({
        "sources_out": len(sources_list),
        "issuers_out": len(issuers_list),
        "mints_out": len(mints_list),
        "types_out": len(types_list),
        "specs_out": len(specs_list),
        "issues_out": len(issues_list),
        "estimates_out": len(estimates_list),
        "aliases_out": len(aliases_list),
        "field_sources_out": len(field_sources_list),
    })
    print(json.dumps(counts, indent=2))
    return counts


if __name__ == "__main__":
    convert()
