#!/usr/bin/env python3
"""Build-time static corpus compiler reading ONLY version-controlled data/corpus/*.csv & manifest.yaml.

Zero Excel / openpyxl / third-party dependencies (Python stdlib only).
Works identically on a clean git checkout without private Inputs/*.xlsx files.

Outputs:
    --build-dir (default: build/corpus, gitignored CI/release artifact):
        - stackerstash_corpus.sqlite        (typed relational schema, FKs, B-tree indexes)
        - stackerstash_corpus.sqlite.gz     (deterministic gzip, mtime=0)
        - chunks/<name>.<sha256_12>.json    (content-addressed immutable JSON chunks)
        - manifest.json                     (SHA-256 hashes, byte sizes, row counts, licenses)
    --compiled-dir (default: backend/apps/catalog/fixtures/reference/compiled):
        - chunks/<name>.json                (plain-text runtime chunks for spot_checks & API)
        - manifest.json                     (runtime manifest; NO binary .sqlite committed here)
    --packs-dir (optional regeneration of additive world_and_ancient pack when not --skip-packs)
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import re
import sqlite3
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CORPUS_DIR = ROOT / "data" / "corpus"
DEFAULT_BUILD_DIR = ROOT / "build" / "corpus"
DEFAULT_COMPILED_DIR = ROOT / "backend" / "apps" / "catalog" / "fixtures" / "reference" / "compiled"
DEFAULT_PACKS_DIR = ROOT / "backend" / "apps" / "catalog" / "fixtures" / "reference" / "packs"

GRAMS_PER_OZT = Decimal("31.1034768")
GRAINS_PER_OZT = Decimal("480")
GRAMS_PER_AVDP_OZ = Decimal("28.349523125")

FORBIDDEN_PRICE_COL_RE = re.compile(r"(?:_usd$|price_guide|estimated_raw_value)", re.I)
SCI_NOTATION_RE = re.compile(r"^-?\d+(?:\.\d+)?[eE][+-]?\d+$")

# Table definitions: (table_name, csv_file, primary_key, indexes)
TABLE_SPECS: list[dict[str, Any]] = [
    {
        "name": "metallurgy_specs",
        "file": "metallurgy_specs.csv",
        "pk": "spec_id",
        "schema": """
            CREATE TABLE metallurgy_specs (
                spec_id TEXT PRIMARY KEY,
                series_id TEXT NOT NULL,
                asset_class TEXT,
                series_or_issuer TEXT,
                denomination TEXT,
                year_start INTEGER,
                year_end INTEGER,
                mint_or_prefix TEXT,
                weight_g REAL,
                tolerance_g REAL,
                diameter_mm REAL,
                thickness_mm REAL,
                edge_type TEXT,
                alloy_breakdown TEXT,
                metal_type TEXT,
                fineness REAL,
                source_asw_agw_ozt REAL,
                asw_ozt REAL,
                agw_ozt REAL,
                diagnostic_prompt TEXT,
                rarity_or_tier TEXT,
                source_name TEXT NOT NULL,
                license TEXT NOT NULL,
                citation_publisher TEXT NOT NULL,
                citation_locator TEXT NOT NULL
            )
        """,
        "indexes": [
            "CREATE INDEX idx_met_series ON metallurgy_specs(series_id)",
            "CREATE INDEX idx_met_metal ON metallurgy_specs(metal_type)",
        ],
    },
    {
        "name": "coin_master_catalog",
        "file": "coin_master_catalog.csv",
        "pk": "ref_key",
        "schema": """
            CREATE TABLE coin_master_catalog (
                ref_key TEXT PRIMARY KEY,
                record_type TEXT,
                series_code TEXT,
                series_name TEXT NOT NULL,
                year INTEGER,
                mint_mark TEXT,
                key_date_tier TEXT,
                original_mintage INTEGER,
                survival_estimate_total INTEGER,
                survival_estimate_ms INTEGER,
                key_diagnostic_or_note TEXT,
                spec_id TEXT REFERENCES metallurgy_specs(spec_id) ON DELETE SET NULL,
                source_name TEXT NOT NULL,
                license TEXT NOT NULL,
                citation_publisher TEXT NOT NULL,
                citation_locator TEXT NOT NULL
            )
        """,
        "indexes": [
            "CREATE INDEX idx_cmc_series_year_mint ON coin_master_catalog(series_name, year, mint_mark)",
            "CREATE INDEX idx_cmc_tier ON coin_master_catalog(key_date_tier)",
            "CREATE INDEX idx_cmc_spec_id ON coin_master_catalog(spec_id)",
        ],
    },
    {
        "name": "varieties_and_errors",
        "file": "varieties_and_errors.csv",
        "pk": "variety_id",
        "schema": """
            CREATE TABLE varieties_and_errors (
                variety_id TEXT PRIMARY KEY,
                parent_ref_key TEXT REFERENCES coin_master_catalog(ref_key) ON DELETE SET NULL,
                record_type TEXT,
                series_name TEXT,
                year INTEGER,
                mint_mark TEXT,
                fs_number TEXT,
                vam_number TEXT,
                overton_number TEXT,
                sheldon_number TEXT,
                coneca_number TEXT,
                catalog_code TEXT,
                variety_title TEXT NOT NULL,
                error_classification TEXT,
                rarity_tier TEXT,
                diagnostic_checkpoint TEXT,
                distinguishing_markers TEXT,
                diagnostic_text TEXT,
                pmd_check TEXT,
                source_name TEXT NOT NULL,
                license TEXT NOT NULL,
                citation_publisher TEXT NOT NULL,
                citation_locator TEXT NOT NULL
            )
        """,
        "indexes": [
            "CREATE INDEX idx_var_series_year ON varieties_and_errors(series_name, year, mint_mark)",
            "CREATE INDEX idx_var_fs ON varieties_and_errors(fs_number)",
            "CREATE INDEX idx_var_vam ON varieties_and_errors(vam_number)",
            "CREATE INDEX idx_var_overton ON varieties_and_errors(overton_number)",
            "CREATE INDEX idx_var_sheldon ON varieties_and_errors(sheldon_number)",
        ],
    },
    {
        "name": "slab_and_barcode_rules",
        "file": "slab_and_barcode_rules.csv",
        "pk": "service_code",
        "schema": """
            CREATE TABLE slab_and_barcode_rules (
                service_code TEXT PRIMARY KEY,
                asset_class TEXT NOT NULL,
                cert_regex TEXT NOT NULL,
                barcode_format TEXT NOT NULL,
                url_regex TEXT NOT NULL,
                verify_url_template TEXT NOT NULL,
                label_generation TEXT,
                disambiguation_priority INTEGER NOT NULL,
                notes TEXT,
                source_name TEXT NOT NULL,
                license TEXT NOT NULL,
                citation_publisher TEXT NOT NULL,
                citation_locator TEXT NOT NULL
            )
        """,
        "indexes": [
            "CREATE INDEX idx_slab_asset_class ON slab_and_barcode_rules(asset_class)",
            "CREATE INDEX idx_slab_priority ON slab_and_barcode_rules(disambiguation_priority)",
        ],
    },
    {
        "name": "pmd_rules",
        "file": "pmd_rules.csv",
        "pk": "rule_id",
        "schema": """
            CREATE TABLE pmd_rules (
                rule_id TEXT PRIMARY KEY,
                pmd_code TEXT,
                title TEXT NOT NULL,
                diagnostic_rule TEXT NOT NULL,
                edge_clue TEXT,
                tier TEXT,
                source_name TEXT NOT NULL,
                license TEXT NOT NULL,
                citation_publisher TEXT NOT NULL,
                citation_locator TEXT NOT NULL
            )
        """,
        "indexes": [],
    },
    {
        "name": "us_series",
        "file": "us_series_master.csv",
        "pk": None,
        "schema": None,
        "indexes": [],
    },
    {
        "name": "modern_bullion",
        "file": "modern_bullion.csv",
        "pk": None,
        "schema": None,
        "indexes": [],
    },
    {
        "name": "counterfeit_diagnostics",
        "file": "counterfeit_diagnostics.csv",
        "pk": "diagnostic_id",
        "schema": None,
        "indexes": [],
    },
    {
        "name": "world_ancient",
        "file": "world_ancient_taxonomy.csv",
        "pk": "corpus_id",
        "schema": None,
        "indexes": [],
    },
    {
        "name": "banknotes",
        "file": "banknote_rules.csv",
        "pk": "record_id",
        "schema": None,
        "indexes": [],
    },
    {
        "name": "cards_ocr",
        "file": "cards_ocr.csv",
        "pk": "record_id",
        "schema": None,
        "indexes": [],
    },
    {
        "name": "bullion_refiners",
        "file": "bullion_refiners.csv",
        "pk": "refiner_id",
        "schema": None,
        "indexes": [],
    },
    {
        "name": "storage_fit",
        "file": "storage_fit.csv",
        "pk": None,
        "schema": None,
        "indexes": [],
    },
    {
        "name": "fractional_cards",
        "file": "fractional_cards.csv",
        "pk": "item_id",
        "schema": None,
        "indexes": [],
    },
    {
        "name": "collector_sets",
        "file": "collector_sets.csv",
        "pk": "set_id",
        "schema": None,
        "indexes": [],
    },
    {
        "name": "dealer_rules",
        "file": "dealer_rules.csv",
        "pk": None,
        "schema": None,
        "indexes": [],
    },
    # Canonical layered issue model tables (kb-foundation-1)
    {
        "name": "sources",
        "file": "sources.csv",
        "pk": "source_id",
        "canonical": True,
        "schema": None,
        "indexes": [],
    },
    {
        "name": "issuers",
        "file": "issuers.csv",
        "pk": "issuer_id",
        "canonical": True,
        "schema": None,
        "indexes": [],
    },
    {
        "name": "mints",
        "file": "mints.csv",
        "pk": "mint_id",
        "canonical": True,
        "schema": None,
        "indexes": [],
    },
    {
        "name": "types",
        "file": "types.csv",
        "pk": "type_id",
        "canonical": True,
        "schema": None,
        "indexes": [],
    },
    {
        "name": "specs",
        "file": "specs.csv",
        "pk": "spec_id",
        "canonical": True,
        "schema": None,
        "indexes": [],
    },
    {
        "name": "issues",
        "file": "issues.csv",
        "pk": "issue_id",
        "canonical": True,
        "schema": None,
        "indexes": [],
    },
    {
        "name": "estimates",
        "file": "estimates.csv",
        "pk": "estimate_id",
        "canonical": True,
        "schema": None,
        "indexes": [],
    },
    {
        "name": "aliases",
        "file": "aliases.csv",
        "pk": "alias_key",
        "canonical": True,
        "schema": None,
        "indexes": [],
    },
    {
        "name": "field_sources",
        "file": "field_sources.csv",
        "pk": None,
        "canonical": True,
        "schema": None,
        "indexes": [],
    },
]

CANONICAL_TABLES = {
    "sources",
    "issuers",
    "mints",
    "types",
    "specs",
    "issues",
    "estimates",
    "aliases",
    "field_sources",
}
_REVIEWED_CANONICAL_TABLES = ("issuers", "mints", "types", "specs", "issues", "estimates")
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MIXED_DENOM_RE = re.compile(r"(?:\$\d+(?:\.\d+)?\s*[/,]\s*\$\d+)|(?:\b\d+c\s*[/,]\s*\d+c\b)", re.I)


def _truthy(val: Any) -> bool:
    return str(val or "").strip().lower() in {"1", "true", "yes"}


def validate_canonical_corpus(
    tables: dict[str, tuple[list[str], list[dict[str, Any]]]],
    vocabularies_path: Path,
) -> list[str]:
    """Validate all canonical tables against provenance, license, vocab, and domain rules.

    Collects ALL errors before raising a single ValueError so authors fix everything in one pass.
    """
    errors: list[str] = []
    if not any(t in tables for t in CANONICAL_TABLES):
        return errors
    vocab = json.loads(vocabularies_path.read_text(encoding="utf-8")) if vocabularies_path.exists() else {}
    v_asset = set(vocab.get("asset_classes") or [])
    v_metal = set(vocab.get("metals") or [])
    v_finish = set(vocab.get("finishes") or [])
    v_error = set(vocab.get("error_classes") or [])
    v_review = set(vocab.get("review_statuses") or [])
    v_lic = set(vocab.get("licenses") or [])
    v_est = set(vocab.get("estimate_kinds") or [])
    v_size = set(vocab.get("size_classes") or [])
    densities: dict[str, float] = vocab.get("metal_densities_g_cm3") or {}

    sources_by_id: dict[str, dict[str, Any]] = {}
    for idx, s in enumerate(tables.get("sources", ([], []))[1], start=2):
        sid = str(s.get("source_id") or "").strip()
        if not sid:
            errors.append(f"[sources:{idx}] empty source_id")
            continue
        sources_by_id[sid] = s
        lic = str(s.get("license") or "").strip()
        if v_lic and lic not in v_lic:
            errors.append(f"[sources:{sid}] unknown license {lic!r}")
        if not _truthy(s.get("allow_storage")):
            errors.append(f"[sources:{sid}] license does not permit storage (allow_storage=false)")

    def _check_prov(tname: str, rec_id: str, r: dict[str, Any]) -> None:
        sid = str(r.get("source_id") or "").strip()
        if sid not in sources_by_id:
            errors.append(f"[{tname}:{rec_id}] unregistered source_id {sid!r}")
        rs = str(r.get("review_status") or "").strip().upper()
        if v_review and rs not in v_review:
            errors.append(f"[{tname}:{rec_id}] unknown review_status {rs!r}")
        if rs == "REVIEWED":
            rev = str(r.get("reviewer") or "").strip()
            rdate = str(r.get("review_date") or "").strip()
            if not rev or not _ISO_DATE_RE.match(rdate):
                errors.append(f"[{tname}:{rec_id}] REVIEWED record missing reviewer or ISO review_date")

    issuers_by_id: dict[str, dict[str, Any]] = {}
    for r in tables.get("issuers", ([], []))[1]:
        iid = str(r.get("issuer_id") or "").strip()
        issuers_by_id[iid] = r
        _check_prov("issuers", iid, r)

    mints_by_id: dict[str, dict[str, Any]] = {}
    for r in tables.get("mints", ([], []))[1]:
        mid = str(r.get("mint_id") or "").strip()
        mints_by_id[mid] = r
        _check_prov("mints", mid, r)
        if r.get("issuer_id") and r["issuer_id"] not in issuers_by_id:
            errors.append(f"[mints:{mid}] dangling issuer_id {r['issuer_id']!r}")

    types_by_id: dict[str, dict[str, Any]] = {}
    for r in tables.get("types", ([], []))[1]:
        tid = str(r.get("type_id") or "").strip()
        types_by_id[tid] = r
        _check_prov("types", tid, r)
        if r.get("issuer_id") and r["issuer_id"] not in issuers_by_id:
            errors.append(f"[types:{tid}] dangling issuer_id {r['issuer_id']!r}")
        ac = str(r.get("asset_class") or "").strip()
        if v_asset and ac not in v_asset:
            errors.append(f"[types:{tid}] unknown asset_class {ac!r}")

    specs_by_id: dict[str, dict[str, Any]] = {}
    for r in tables.get("specs", ([], []))[1]:
        spid = str(r.get("spec_id") or "").strip()
        specs_by_id[spid] = r
        _check_prov("specs", spid, r)
        if r.get("type_id") and r["type_id"] not in types_by_id:
            errors.append(f"[specs:{spid}] dangling type_id {r['type_id']!r}")
        mt = str(r.get("metal_type") or "").strip()
        if mt and v_metal and mt not in v_metal:
            errors.append(f"[specs:{spid}] unknown metal_type {mt!r}")
        sc = str(r.get("size_class") or "").strip()
        if sc and v_size and sc not in v_size:
            errors.append(f"[specs:{spid}] unknown size_class {sc!r}")
        # Impossible bar volume check when dimensions + weight + metal density are all present
        wt = _to_float_or_none(str(r.get("weight_g") or ""))
        w_mm = _to_float_or_none(str(r.get("width_mm") or ""))
        h_mm = _to_float_or_none(str(r.get("height_mm") or ""))
        t_mm = _to_float_or_none(str(r.get("thickness_mm") or ""))
        max_rho = densities.get(mt)
        if wt and w_mm and h_mm and t_mm and max_rho and wt > 0 and w_mm > 0 and h_mm > 0 and t_mm > 0:
            vol_cm3 = (w_mm * h_mm * t_mm) / 1000.0
            implied_rho = wt / vol_cm3
            if implied_rho > max_rho * 1.25:
                errors.append(
                    f"[specs:{spid}] impossible bar volume: implied density {implied_rho:.2f} g/cm3 exceeds {mt} ({max_rho} g/cm3)"
                )

    issues_by_id: dict[str, dict[str, Any]] = {}
    seen_identities: set[tuple[str, ...]] = set()
    for r in tables.get("issues", ([], []))[1]:
        isuid = str(r.get("issue_id") or "").strip()
        issues_by_id[isuid] = r
        _check_prov("issues", isuid, r)
        tid = str(r.get("type_id") or "").strip()
        spid = str(r.get("spec_id") or "").strip()
        iss_id = str(r.get("issuer_id") or "").strip()
        mid = str(r.get("mint_id") or "").strip()
        if tid and tid not in types_by_id:
            errors.append(f"[issues:{isuid}] dangling type_id {tid!r}")
        if spid and spid not in specs_by_id:
            errors.append(f"[issues:{isuid}] dangling spec_id {spid!r}")
        if iss_id and iss_id not in issuers_by_id:
            errors.append(f"[issues:{isuid}] dangling issuer_id {iss_id!r}")
        if mid and mid not in mints_by_id:
            errors.append(f"[issues:{isuid}] dangling mint_id {mid!r}")

        ac = str(r.get("asset_class") or "").strip()
        if v_asset and ac not in v_asset:
            errors.append(f"[issues:{isuid}] unknown asset_class {ac!r}")
        fin = str(r.get("finish") or "").strip()
        if fin and v_finish and fin not in v_finish:
            errors.append(f"[issues:{isuid}] unknown finish {fin!r}")

        is_agg = _truthy(r.get("is_aggregate"))
        mintage_val = _to_int_or_none(str(r.get("mintage") or ""))
        if is_agg and mintage_val is not None:
            errors.append(f"[issues:{isuid}] aggregate record must not carry issue-level mintage={mintage_val}")
        denom = str(r.get("denomination") or "").strip()
        if not is_agg and denom and _MIXED_DENOM_RE.search(denom):
            errors.append(f"[issues:{isuid}] mixed denominations in single issue: {denom!r}")

        yr = _to_int_or_none(str(r.get("year") or ""))
        if yr is not None:
            if mid and mid in mints_by_id:
                m_row = mints_by_id[mid]
                m_ys = _to_int_or_none(str(m_row.get("year_start") or ""))
                m_ye = _to_int_or_none(str(m_row.get("year_end") or ""))
                if (m_ys is not None and yr < m_ys) or (m_ye is not None and yr > m_ye):
                    errors.append(
                        f"[issues:{isuid}] year {yr} outside mint {m_row.get('name')} operating years ({m_ys}-{m_ye or 'present'})"
                    )
            if tid and tid in types_by_id:
                t_row = types_by_id[tid]
                t_ys = _to_int_or_none(str(t_row.get("year_start") or ""))
                t_ye = _to_int_or_none(str(t_row.get("year_end") or ""))
                if (t_ys is not None and yr < t_ys) or (t_ye is not None and yr > t_ye):
                    errors.append(
                        f"[issues:{isuid}] year {yr} outside type {t_row.get('name')} date range ({t_ys}-{t_ye or 'present'})"
                    )

        ident = (
            iss_id,
            tid,
            str(r.get("year") or ""),
            str(r.get("year_start") or ""),
            str(r.get("year_end") or ""),
            str(r.get("inscribed_date") or ""),
            mid,
            str(r.get("design") or ""),
            fin,
            str(r.get("variant_key") or ""),
            str(r.get("language") or ""),
        )
        if ident in seen_identities:
            errors.append(f"[issues:{isuid}] duplicate canonical issue identity {ident!r}")
        seen_identities.add(ident)

    # Check estimates (survival <= mintage, vocab, FK)
    for r in tables.get("estimates", ([], []))[1]:
        eid = str(r.get("estimate_id") or "").strip()
        _check_prov("estimates", eid, r)
        ek = str(r.get("estimate_kind") or "").strip()
        if v_est and ek not in v_est:
            errors.append(f"[estimates:{eid}] unknown estimate_kind {ek!r}")
        isuid = str(r.get("issue_id") or "").strip()
        if isuid not in issues_by_id:
            errors.append(f"[estimates:{eid}] dangling issue_id {isuid!r}")
            continue
        ev = _to_int_or_none(str(r.get("value") or ""))
        im = _to_int_or_none(str(issues_by_id[isuid].get("mintage") or ""))
        if ek.startswith("SURVIVAL") and ev is not None and im is not None and ev > im:
            errors.append(f"[estimates:{eid}] survival estimate {ev} exceeds mintage {im} for {isuid}")

    # Check aliases point to a real canonical entity
    all_canon_ids = set(sources_by_id) | set(issuers_by_id) | set(mints_by_id) | set(types_by_id) | set(specs_by_id) | set(issues_by_id)
    for r in tables.get("aliases", ([], []))[1]:
        ak = str(r.get("alias_key") or "").strip()
        cid = str(r.get("canonical_id") or "").strip()
        if cid not in all_canon_ids:
            errors.append(f"[aliases:{ak}] dangling canonical_id {cid!r}")

    # Check field_sources overrides
    for idx, r in enumerate(tables.get("field_sources", ([], []))[1], start=2):
        rec_id = str(r.get("record_id") or "").strip()
        if rec_id not in all_canon_ids:
            errors.append(f"[field_sources:{idx}] dangling record_id {rec_id!r}")
        _check_prov("field_sources", f"{rec_id}.{r.get('field_name')}", r)

    # Check error_classification vocabulary on varieties_and_errors if populated
    if v_error and "varieties_and_errors" in tables:
        for r in tables["varieties_and_errors"][1]:
            ec = str(r.get("error_class") or "").strip().upper()
            if ec and ec not in v_error:
                errors.append(f"[varieties_and_errors:{r.get('variety_id')}] unknown error_class {ec!r}")

    if errors:
        raise ValueError("Canonical corpus validation failed:\n" + "\n".join(f"  - {e}" for e in errors))
    return errors


def _filter_publishable_canonical(
    tables: dict[str, tuple[list[str], list[dict[str, Any]]]],
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, list[dict[str, Any]]], dict[str, list[dict[str, Any]]], dict[str, int], dict[str, int], list[dict[str, str]]]:
    """Filter DRAFT/RETRACTED and apply license redistribution & share-alike partitioning."""
    sources_map = {str(s.get("source_id") or ""): s for s in tables.get("sources", ([], []))[1]}
    public_rows: dict[str, list[dict[str, Any]]] = {}
    server_only_rows: dict[str, list[dict[str, Any]]] = {}
    share_alike_rows: dict[str, list[dict[str, Any]]] = {}
    excluded_counts: dict[str, int] = {}
    license_filtered_counts: dict[str, int] = {}
    attributions: list[dict[str, str]] = []
    seen_attr: set[str] = set()

    for tname in _REVIEWED_CANONICAL_TABLES:
        if tname not in tables:
            continue
        pub: list[dict[str, Any]] = []
        srv: list[dict[str, Any]] = []
        sa: list[dict[str, Any]] = []
        excl = 0
        lic_filt = 0
        for r in tables[tname][1]:
            if str(r.get("review_status") or "").upper() != "REVIEWED":
                excl += 1
                continue
            src = sources_map.get(str(r.get("source_id") or ""), {})
            if src.get("attribution_text") and src["source_id"] not in seen_attr:
                seen_attr.add(src["source_id"])
                attributions.append({
                    "source_id": str(src["source_id"]),
                    "license": str(src.get("license") or ""),
                    "attribution_text": str(src["attribution_text"]),
                })
            if not _truthy(src.get("allow_redistribution", "true")) or not _truthy(src.get("allow_offline", "true")):
                srv.append(r)
                lic_filt += 1
                continue
            if _truthy(src.get("share_alike", "false")):
                sa.append(r)
                continue
            pub.append(r)
        public_rows[tname] = pub
        if srv:
            server_only_rows[tname] = srv
        if sa:
            share_alike_rows[tname] = sa
        if excl:
            excluded_counts[tname] = excl
        if lic_filt:
            license_filtered_counts[tname] = lic_filt
    return public_rows, server_only_rows, share_alike_rows, excluded_counts, license_filtered_counts, attributions

# Legacy chunk aliases kept in compiled runtime dir for existing spot_checks/tests compatibility.
RUNTIME_CHUNK_ALIASES: dict[str, str] = {
    "metallurgy": "metallurgy_specs",
    "key_dates": "coin_master_catalog",
    "varieties_errors": "varieties_and_errors",
}


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _parse_manifest_yaml(path: Path) -> dict[str, str]:
    meta: dict[str, str] = {"schema_version": "2.0.0", "bundle_version": "2026.12.24"}
    if not path.exists():
        return meta
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r'^([a-z_]+):\s*"?([^"]+)"?\s*$', line.strip())
        if m and m.group(1) in {"schema_version", "bundle_version", "policy"}:
            meta[m.group(1)] = m.group(2)
    return meta


def _read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        headers = list(reader.fieldnames or [])
        rows = [{k: (v or "").strip() for k, v in r.items() if k is not None} for r in reader]
    return headers, rows


def _to_dec(val: str) -> Decimal | None:
    s = (val or "").strip()
    if not s or s.upper() in {"N/A", "NONE", "VARIES", "MIXED"}:
        return None
    if re.fullmatch(r"(\d+)\s*/\s*(\d+)", s):
        num, den = s.split("/")
        if int(den) != 0:
            return Decimal(num) / Decimal(den)
    m = re.search(r"-?\d+(?:\.\d+)?", s.replace(",", ""))
    if not m:
        return None
    try:
        return Decimal(m.group(0))
    except InvalidOperation:
        return None


def _to_int_or_none(val: str) -> int | None:
    s = (val or "").strip().replace(",", "")
    if not s:
        return None
    if re.fullmatch(r"\d+", s):
        return int(s)
    return None


def _to_float_or_none(val: str) -> float | None:
    s = (val or "").strip().replace(",", "")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _enrich_metallurgy(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for r in rows:
        rec = dict(r)
        wt_g = _to_dec(str(rec.get("weight_g", "")))
        fineness = _to_dec(str(rec.get("fineness", "")))
        metal = str(rec.get("metal_type", "")).upper()
        asw = Decimal("0")
        agw = Decimal("0")
        if wt_g and fineness and wt_g > 0 and fineness > 0:
            fine_ozt = (wt_g * fineness) / GRAMS_PER_OZT
            if metal == "SILVER":
                asw = fine_ozt.quantize(Decimal("0.000001"))
            elif metal == "GOLD":
                agw = fine_ozt.quantize(Decimal("0.000001"))
        rec["asw_ozt"] = format(asw, "f")
        rec["agw_ozt"] = format(agw, "f")
        out.append(rec)
    return out


def _validate_corpus(tables: dict[str, tuple[list[str], list[dict[str, Any]]]]) -> None:
    # 1. No forbidden static USD price columns or scientific-notation numbers.
    for tname, (headers, rows) in tables.items():
        for h in headers:
            if FORBIDDEN_PRICE_COL_RE.search(h):
                raise ValueError(f"[{tname}] Forbidden static price column detected: {h}")
        for idx, r in enumerate(rows, start=2):
            for k, v in r.items():
                if isinstance(v, str) and SCI_NOTATION_RE.match(v):
                    raise ValueError(f"[{tname}] Row {idx} col {k} has scientific notation: {v!r}")
                if k in {"year", "year_start", "year_end"} and isinstance(v, str) and v.endswith(".0"):
                    raise ValueError(f"[{tname}] Row {idx} col {k} has float-formatted year: {v!r}")

    # 2. Primary key uniqueness.
    for spec in TABLE_SPECS:
        tname = spec["name"]
        pk = spec["pk"]
        if not pk or tname not in tables:
            continue
        _, rows = tables[tname]
        seen: set[str] = set()
        for r in rows:
            val = str(r.get(pk) or "").strip()
            if not val:
                raise ValueError(f"[{tname}] Empty primary key {pk!r} in row: {r}")
            if val in seen:
                raise ValueError(f"[{tname}] Duplicate primary key {pk}={val!r}")
            seen.add(val)

    # 3. Foreign keys (non-empty spec_id / parent_ref_key must resolve).
    met_ids = {r["spec_id"] for r in tables["metallurgy_specs"][1]}
    for r in tables["coin_master_catalog"][1]:
        sid = str(r.get("spec_id") or "").strip()
        if sid and sid not in met_ids:
            raise ValueError(f"[coin_master_catalog] Unknown spec_id FK {sid!r} in {r['ref_key']}")
    cmc_ids = {r["ref_key"] for r in tables["coin_master_catalog"][1]}
    for r in tables["varieties_and_errors"][1]:
        prk = str(r.get("parent_ref_key") or "").strip()
        # Allow parent_ref_key referencing Django fixture pack keys (e.g. us_lincoln_1944) OR coin_master_catalog.
        if prk and prk not in cmc_ids and not prk.startswith("us_"):
            raise ValueError(f"[varieties_and_errors] Unknown parent_ref_key {prk!r} in {r['variety_id']}")

    # 4. Regex compilation (slab_and_barcode_rules + cards_ocr).
    for r in tables["slab_and_barcode_rules"][1]:
        for col in ("cert_regex", "url_regex"):
            pat = str(r.get(col) or "").strip()
            if pat:
                try:
                    re.compile(pat)
                except re.error as exc:
                    raise ValueError(f"[slab_and_barcode_rules] Invalid {col} for {r['service_code']}: {exc}")
    for r in tables["cards_ocr"][1]:
        pat = str(r.get("collector_number_regex") or "").strip()
        if pat:
            try:
                re.compile(pat)
            except re.error as exc:
                raise ValueError(f"[cards_ocr] Invalid regex in {r.get('record_id')}: {exc}")

    # 5. Domain invariants: Part 8 keywords/diagnostics non-empty; NOTE-GB-001 = 0.0005 ozt; Part 14 math <= 1%.
    for r in tables["world_ancient"][1]:
        if not str(r.get("ocr_keywords") or "").strip():
            raise ValueError(f"[world_ancient] Empty ocr_keywords in {r.get('corpus_id')}")
        if not str(r.get("diagnostics") or "").strip():
            raise ValueError(f"[world_ancient] Empty diagnostics in {r.get('corpus_id')}")

    gb_rows = [r for r in tables["banknotes"][1] if r.get("record_id") == "NOTE-GB-001"]
    if not gb_rows or "0.0005" not in str(gb_rows[0].get("gold_or_silver_backing") or ""):
        raise ValueError("[banknotes] NOTE-GB-001 (1/2 Goldback) MUST specify 0.0005 ozt")

    for r in tables["fractional_cards"][1]:
        if r.get("category") == "OCR_Conversion_Guardrails":
            continue
        wv = _to_dec(str(r.get("labeled_weight", "")))
        ozt = _to_dec(str(r.get("exact_troy_oz", "")))
        grams = _to_dec(str(r.get("exact_grams", "")))
        unit = str(r.get("unit_type", "")).lower()
        if wv and ozt and wv > 0 and ozt > 0 and "x" not in str(r.get("labeled_weight", "")).lower():
            if "grain" in unit:
                exp_ozt = wv / GRAINS_PER_OZT
            elif "gram" in unit or unit == "g":
                exp_ozt = wv / GRAMS_PER_OZT
            elif "mg" in unit:
                exp_ozt = (wv / Decimal("1000")) / GRAMS_PER_OZT
            else:
                exp_ozt = wv
            if abs(exp_ozt - ozt) / ozt > Decimal("0.01"):
                raise ValueError(f"[fractional_cards] ozt math variance >1% for {r.get('item_id')}: {exp_ozt} vs {ozt}")
        if ozt and grams and ozt > 0 and grams > 0:
            exp_g = ozt * GRAMS_PER_OZT
            if abs(exp_g - grams) / grams > Decimal("0.01"):
                raise ValueError(f"[fractional_cards] g/ozt math variance >1% for {r.get('item_id')}: {exp_g} vs {grams}")

    # 6. Exact 13 grading services present in slab_and_barcode_rules.
    expected_graders = {
        "PCGS", "NGC", "PMG", "PCGS_BANKNOTE", "CACG", "CAC",
        "ANACS", "ICG", "PSA", "BGS", "CGC", "SGC", "TAG",
    }
    actual_graders = {r["service_code"] for r in tables["slab_and_barcode_rules"][1]}
    missing_graders = expected_graders - actual_graders
    if missing_graders:
        raise ValueError(f"[slab_and_barcode_rules] Missing grading services: {sorted(missing_graders)}")


def _get_nested(obj: dict[str, Any], dotted_key: str) -> Any:
    cur: Any = obj
    for part in dotted_key.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


def _load_pack_records(packs_dir: Path) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    if not packs_dir.exists():
        return out
    for p in sorted(packs_dir.rglob("*.json")):
        if p.name == "manifest.json":
            continue
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, list):
            out[str(p.relative_to(packs_dir))] = [r for r in data if isinstance(r, dict)]
    return out


def _validate_citations(
    tables: dict[str, tuple[list[str], list[dict[str, Any]]]],
    packs_dir: Path,
) -> None:
    """Reject missing citations and misattributed publisher labels across CSVs and packs."""
    bep_re = re.compile(r"\bbep\b|bureau of engraving", re.I)
    ans_re = re.compile(r"\bans\b|nomisma", re.I)
    usmint_re = re.compile(r"\bu\.?\s*s\.?\s*mint\b|\bus_mint\b", re.I)

    for tname, (_, rows) in tables.items():
        if tname in CANONICAL_TABLES:
            continue
        for idx, r in enumerate(rows, start=2):
            pub = str(r.get("citation_publisher") or "").strip()
            loc = str(r.get("citation_locator") or "").strip()
            sn = str(r.get("source_name") or "").strip()
            if not pub or not loc:
                raise ValueError(f"[{tname}] Row {idx} missing citation_publisher or citation_locator: {r}")
            if tname == "banknotes":
                ac = str(r.get("asset_class") or "").upper()
                ci = str(r.get("country_or_issuer") or "").lower()
                is_non_us = ac in {"GOLDBACK", "WORLD_BANKNOTE"} or (
                    ci and not any(tok in ci for tok in ("united states", "u.s.", "federal reserve"))
                )
                if is_non_us and (bep_re.search(pub) or bep_re.search(sn)):
                    raise ValueError(f"[{tname}] Misattributed BEP citation on non-US/Goldback row {r.get('record_id')}")
            elif tname == "world_ancient":
                era = str(r.get("region_era") or "").upper()
                ac = str(r.get("asset_class") or "").upper()
                cid = str(r.get("corpus_id") or "").upper()
                is_ancient = any(t in era or t in ac or t in cid for t in ("ANCIENT", "ROMAN", "GREEK", "BYZANTINE", "MEDIEVAL", "PARTHIA", "ISLAMIC", "ANC-"))
                if (not is_ancient or "MODERN" in era or "BULLION" in ac) and (ans_re.search(pub) or ans_re.search(sn)):
                    raise ValueError(f"[{tname}] Misattributed ANS/Nomisma citation on modern row {r.get('corpus_id')}")
                if usmint_re.search(pub) and "philippine" not in str(r.get("issuing_authority") or "").lower():
                    raise ValueError(f"[{tname}] Misattributed US Mint citation on world row {r.get('corpus_id')}")
            elif tname == "cards_ocr" and usmint_re.search(pub):
                raise ValueError(f"[{tname}] Misattributed US Mint citation on card row {r.get('record_id')}")

    for rel, rows in _load_pack_records(packs_dir).items():
        for r in rows:
            rk = str(r.get("ref_key") or "?")
            pub = str(r.get("citation_publisher") or "").strip()
            loc = str(r.get("citation_locator") or "").strip()
            sn = str(r.get("source_name") or "").strip()
            if not pub or not loc:
                raise ValueError(f"[pack:{rel}] Record {rk} missing citation_publisher or citation_locator")
            if ("goldbacks" in rel or r.get("record_kind") == "GOLDBACK") and (bep_re.search(pub) or bep_re.search(sn)):
                raise ValueError(f"[pack:{rel}] Misattributed BEP citation on Goldback {rk}")
            if "banknotes/" in rel:
                country = str(r.get("country") or "").lower()
                is_us_note = not country or any(
                    tok in country for tok in ("united states", "u.s.", "federal reserve")
                )
                if not is_us_note and (bep_re.search(pub) or bep_re.search(sn)):
                    raise ValueError(f"[pack:{rel}] Misattributed BEP citation on foreign note {rk}")
            if "cards/" in rel and usmint_re.search(pub):
                raise ValueError(f"[pack:{rel}] Misattributed US Mint citation on card {rk}")


def _validate_known_errors(
    tables: dict[str, tuple[list[str], list[dict[str, Any]]]],
    packs_dir: Path,
    known_errors_path: Path,
) -> None:
    """Fail compilation if any record listed in known_errors.csv reintroduces a wrong value."""
    if not known_errors_path.exists():
        return
    _, errors = _read_csv(known_errors_path)
    pk_map = {spec["name"]: spec["pk"] for spec in TABLE_SPECS}
    pk_map.setdefault("us_series", "series_id")
    pk_map.setdefault("modern_bullion", "corpus_id")
    pk_map.setdefault("storage_fit", "record_id")
    pk_map.setdefault("dealer_rules", "item_code")
    pack_map = {Path(rel).stem: rows for rel, rows in _load_pack_records(packs_dir).items()}

    for err in errors:
        ds = str(err.get("dataset") or "").strip()
        rk = str(err.get("record_key") or "").strip()
        field = str(err.get("field") or "").strip()
        wrong = str(err.get("wrong_value") or "").strip()
        correct = str(err.get("correct_value") or "").strip()
        if not ds or not rk or not field:
            continue

        candidates: list[dict[str, Any]] = []
        if ds in tables:
            pk = pk_map.get(ds) or "ref_key"
            candidates = [r for r in tables[ds][1] if str(r.get(pk) or "").strip() == rk]
        elif ds in pack_map:
            candidates = [r for r in pack_map[ds] if str(r.get("ref_key") or "").strip() == rk]
        else:
            continue

        if field == "__record__" and correct.upper() == "ABSENT":
            if candidates:
                raise ValueError(f"[known_errors] Retracted nonexistent record resurrected: {ds}:{rk}")
            continue

        for rec in candidates:
            actual_val = _get_nested(rec, field)
            if actual_val is None:
                continue
            actual_str = str(actual_val).strip()
            if wrong and (actual_str == wrong or (len(wrong) >= 8 and wrong.lower() in actual_str.lower())):
                raise ValueError(
                    f"[known_errors] Known wrong value reintroduced for {ds}:{rk}.{field} "
                    f"(got {actual_str!r}, matches wrong {wrong!r}; expected {correct!r})"
                )


def _validate_sample_reviews(
    tables: dict[str, tuple[list[str], list[dict[str, Any]]]],
    checklists_dir: Path,
) -> None:
    """Require every published dataset to have a passing sample or individual review."""
    review_path = checklists_dir / "sample_reviews.json"
    if not review_path.exists():
        raise ValueError(f"Missing sample review record file: {review_path}")
    data = json.loads(review_path.read_text(encoding="utf-8"))
    reviews = data.get("reviews") or {}
    default_max = float(data.get("max_error_rate", 0.05))
    for tname in tables:
        entry = reviews.get(tname)
        if not isinstance(entry, dict):
            raise ValueError(f"[sample_reviews] Missing review entry for published dataset: {tname}")
        status = str(entry.get("status") or "").lower()
        mode = str(entry.get("review_mode") or "sample").lower()
        max_rate = float(entry.get("max_error_rate", default_max))
        err_rate = float(entry.get("error_rate", 1.0))
        if status != "passed":
            raise ValueError(f"[sample_reviews] Dataset {tname} review did not pass (status={status!r})")
        if mode != "individual" and err_rate > max_rate:
            raise ValueError(
                f"[sample_reviews] Dataset {tname} error rate {err_rate:.3f} exceeds max {max_rate:.3f}"
            )


def _parse_checklist_file(path: Path) -> dict[str, Any]:
    meta: dict[str, str] = {"tier": "target", "domain": path.parent.name, "source": "", "description": ""}
    body_lines: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s.startswith("#") and not body_lines:
            m = re.match(r"^#\s*([a-z_]+)\s*:\s*(.*)$", s, re.I)
            if m:
                meta[m.group(1).lower()] = m.group(2).strip()
            continue
        if s:
            body_lines.append(line)
    reader = csv.DictReader(body_lines)
    entries = []
    for r in reader:
        eid = str(r.get("entry_id") or "").strip()
        if not eid:
            continue
        entries.append({
            "entry_id": eid,
            "match": json.loads(r.get("match_json") or "{}"),
            "expected": json.loads(r.get("expected_json") or "{}"),
            "citation_publisher": str(r.get("citation_publisher") or "").strip(),
            "citation_locator": str(r.get("citation_locator") or "").strip(),
        })
    return {
        "name": path.stem,
        "tier": meta["tier"].lower(),
        "domain": meta["domain"],
        "source": meta["source"],
        "description": meta["description"],
        "entries": entries,
    }


def _load_tcg_compiled_cards(tcg_packs_dir: Path) -> list[dict[str, Any]]:
    manifest_path = tcg_packs_dir / "manifest.json"
    cards: list[dict[str, Any]] = []
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for meta in (manifest.get("packs") or {}).values():
            pf = tcg_packs_dir / str(meta.get("file") or "")
            if not pf.exists():
                continue
            pdata = json.loads(pf.read_text(encoding="utf-8"))
            for c in pdata.get("cards") or []:
                if isinstance(c, dict):
                    cards.append(c)
        return cards
    if tcg_packs_dir.exists():
        for pf in sorted(tcg_packs_dir.glob("*.json")):
            pdata = json.loads(pf.read_text(encoding="utf-8"))
            for c in pdata.get("cards") or []:
                if isinstance(c, dict):
                    cards.append(c)
    return cards


def evaluate_checklists(
    tables: dict[str, tuple[list[str], list[dict[str, Any]]]],
    checklists_dir: Path,
    *,
    packs_dir: Path | None = None,
    tcg_packs_dir: Path | None = None,
    fail_on_required: bool = True,
) -> dict[str, Any]:
    """Evaluate versioned checklists under checklists_dir/<domain>/*.csv."""
    results_by_domain: dict[str, list[dict[str, Any]]] = {}
    pack_cache = _load_pack_records(packs_dir) if packs_dir else {}
    tcg_cards = _load_tcg_compiled_cards(tcg_packs_dir) if tcg_packs_dir else []
    required_failures: list[str] = []

    for cpath in sorted(checklists_dir.rglob("*.csv")) if checklists_dir.exists() else []:
        chk = _parse_checklist_file(cpath)
        source = chk["source"]
        if source == "collection_packs":
            # DB-only domain; evaluated against CollectionPack inside Django coverage status.
            continue
        if source in tables:
            pool = tables[source][1]
        elif source == "tcg_packs":
            pool = tcg_cards
        elif source.startswith("packs:"):
            pool = pack_cache.get(source.split(":", 1)[1], [])
        else:
            pool = []

        covered = 0
        missing_ids: list[str] = []
        failing_entries: list[dict[str, Any]] = []
        for entry in chk["entries"]:
            eid = entry["entry_id"]
            match_dict = entry["match"]
            matched = next(
                (r for r in pool if all(str(_get_nested(r, k) if _get_nested(r, k) is not None else "").strip() == str(v).strip() for k, v in match_dict.items())),
                None,
            )
            if matched is None:
                missing_ids.append(eid)
                continue
            bad = False
            for ek, ev in entry["expected"].items():
                av = _get_nested(matched, ek)
                actual_str = "" if av is None else str(av).strip()
                if actual_str != str(ev).strip():
                    failing_entries.append({
                        "entry_id": eid,
                        "field": ek,
                        "expected": str(ev),
                        "actual": actual_str,
                    })
                    bad = True
            if not bad:
                covered += 1

        passed = not missing_ids and not failing_entries
        summary = {
            "name": chk["name"],
            "domain": chk["domain"],
            "tier": chk["tier"],
            "source": source,
            "expected": len(chk["entries"]),
            "covered": covered,
            "missing": len(missing_ids),
            "failing": len(failing_entries),
            "missing_ids": missing_ids,
            "failing_entries": failing_entries,
            "passed": passed,
        }
        results_by_domain.setdefault(chk["domain"], []).append(summary)
        if not passed and chk["tier"] == "required":
            required_failures.append(
                f"{chk['domain']}/{chk['name']}: missing={missing_ids}, failing={failing_entries}"
            )

    if fail_on_required and required_failures:
        raise ValueError("Required corpus checklist(s) failed: " + "; ".join(required_failures))

    return {
        "complete": len(required_failures) == 0,
        "required_failures": required_failures,
        "domains": results_by_domain,
    }


def _build_sqlite(
    sqlite_path: Path,
    tables: dict[str, tuple[list[str], list[dict[str, Any]]]],
    meta: dict[str, str],
) -> None:
    if sqlite_path.exists():
        sqlite_path.unlink()
    sqlite_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(sqlite_path))
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("CREATE TABLE _meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        conn.executemany(
            "INSERT INTO _meta(key, value) VALUES (?, ?)",
            [
                ("schema_version", meta["schema_version"]),
                ("bundle_version", meta["bundle_version"]),
                ("policy", meta.get("policy", "facts-only-no-static-usd-prices")),
            ],
        )

        # Insert in dependency order (metallurgy_specs -> coin_master_catalog -> varieties_and_errors -> rest).
        cmc_ids = {r["ref_key"] for r in tables["coin_master_catalog"][1]}
        for spec in TABLE_SPECS:
            tname = spec["name"]
            headers, rows = tables[tname]
            if spec["schema"]:
                conn.execute(spec["schema"])
                cols = list(headers)
                if tname == "metallurgy_specs":
                    for extra_c in ("asw_ozt", "agw_ozt"):
                        if extra_c not in cols:
                            cols.append(extra_c)
                placeholders = ",".join("?" for _ in cols)
                col_sql = ",".join(f'"{c}"' for c in cols)
                values = []
                for r in rows:
                    row_vals = []
                    for c in cols:
                        raw = r.get(c)
                        if tname == "varieties_and_errors" and c == "parent_ref_key":
                            # Only store FK value when present in coin_master_catalog; fixture pack refs stay indexed via CSV.
                            row_vals.append(raw if (raw and raw in cmc_ids) else None)
                        elif c in {"spec_id"} and raw == "":
                            row_vals.append(None)
                        elif c in {"year", "year_start", "year_end", "original_mintage", "survival_estimate_total", "survival_estimate_ms", "disambiguation_priority"}:
                            row_vals.append(_to_int_or_none(str(raw or "")))
                        elif c in {"weight_g", "tolerance_g", "diameter_mm", "thickness_mm", "fineness", "source_asw_agw_ozt", "asw_ozt", "agw_ozt"}:
                            row_vals.append(_to_float_or_none(str(raw or "")))
                        else:
                            row_vals.append("" if raw is None else str(raw))
                    values.append(tuple(row_vals))
                conn.executemany(f'INSERT INTO "{tname}" ({col_sql}) VALUES ({placeholders})', values)
                for idx_sql in spec["indexes"]:
                    conn.execute(idx_sql)
            else:
                # Typed text/pk relational columns (no generic payload_json blobs).
                pk = spec["pk"]
                col_defs = []
                for c in headers:
                    suffix = " PRIMARY KEY" if (pk and c == pk) else ""
                    col_defs.append(f'"{c}" TEXT{suffix}')
                conn.execute(f'CREATE TABLE "{tname}" ({", ".join(col_defs)})')
                placeholders = ",".join("?" for _ in headers)
                col_sql = ",".join(f'"{c}"' for c in headers)
                conn.executemany(
                    f'INSERT INTO "{tname}" ({col_sql}) VALUES ({placeholders})',
                    [tuple("" if r.get(c) is None else str(r.get(c)) for c in headers) for r in rows],
                )
                if pk:
                    conn.execute(f'CREATE INDEX "idx_{tname}_{pk}" ON "{tname}"("{pk}")')

        fk_violations = conn.execute("PRAGMA foreign_key_check;").fetchall()
        if fk_violations:
            raise ValueError(f"SQLite foreign_key_check failed: {fk_violations}")
        conn.commit()
    finally:
        conn.close()


def _sync_world_ancient_pack(packs_dir: Path, world_rows: list[dict[str, Any]]) -> None:
    """Keep corpus_world_and_ancient.json synchronized with ALL rows of world_ancient_taxonomy.csv."""
    pack_path = packs_dir / "numismatics" / "corpus_world_and_ancient.json"
    if not pack_path.exists():
        return
    by_id = {str(r.get("corpus_id") or "").strip(): r for r in world_rows if str(r.get("corpus_id") or "").strip()}
    existing = json.loads(pack_path.read_text(encoding="utf-8"))
    kept: list[dict[str, Any]] = []
    seen_src_ids: set[str] = set()
    updated = False
    for row in existing:
        src_id = str((row.get("extra_specs") or {}).get("source_id") or "").strip()
        if not src_id:
            rk = str(row.get("ref_key") or "")
            for cid in by_id:
                if cid.lower().replace("-", "_") in rk:
                    src_id = cid
                    break
        if src_id and src_id not in by_id:
            updated = True
            continue
        if not src_id and str(row.get("ref_key") or "").startswith("wa_"):
            updated = True
            continue
        if src_id:
            seen_src_ids.add(src_id)
        match = by_id.get(src_id)
        if match:
            kws = [k.strip().upper() for k in re.split(r"[,;]+", str(match.get("ocr_keywords") or "")) if k.strip()]
            diag = str(match.get("diagnostics") or "").strip()
            if kws and not row.get("keywords"):
                row["keywords"] = kws
                updated = True
            extra = dict(row.get("extra_specs") or {})
            if diag and extra.get("diagnostics") != diag:
                extra["diagnostics"] = diag
                updated = True
            if match.get("citation_publisher") and extra.get("citation_publisher") != match["citation_publisher"]:
                extra["citation_publisher"] = match["citation_publisher"]
                updated = True
            if match.get("citation_locator") and extra.get("citation_locator") != match["citation_locator"]:
                extra["citation_locator"] = match["citation_locator"]
                updated = True
            row["extra_specs"] = extra
            if match.get("citation_publisher") and row.get("citation_publisher") != match["citation_publisher"]:
                row["citation_publisher"] = match["citation_publisher"]
                updated = True
            if match.get("citation_locator") and row.get("citation_locator") != match["citation_locator"]:
                row["citation_locator"] = match["citation_locator"]
                updated = True
        kept.append(row)
    existing = kept
    for cid, match in by_id.items():
        if cid in seen_src_ids:
            continue
        rk = f"wa_{re.sub(r'[^a-z0-9]+', '_', cid.lower()).strip('_')}"
        country = str(match.get("issuing_authority") or match.get("country_or_era") or match.get("country") or "World").strip()
        series = str(match.get("denomination_or_type") or match.get("series_or_type") or match.get("series") or cid).strip()
        denom = str(match.get("denomination_or_type") or match.get("denomination") or "").strip()
        metal_raw = str(match.get("metal_alloy") or match.get("metal") or match.get("composition") or "").upper()
        metal_type = "SILVER" if "SILVER" in metal_raw or "AG" in metal_raw else (
            "GOLD" if "GOLD" in metal_raw or "AU" in metal_raw else (
                "PLATINUM" if "PLATINUM" in metal_raw else (
                    "COPPER" if "COPPER" in metal_raw or "BRONZE" in metal_raw else "NONE"
                )
            )
        )
        kws = [k.strip().upper() for k in re.split(r"[,;]+", str(match.get("ocr_keywords") or "")) if k.strip()]
        if not kws:
            kws = [series.upper()[:40]]
        existing.append({
            "ref_key": rk[:100],
            "item_kind": "COIN",
            "title": f"{country} {series}".strip()[:180],
            "series": series[:120],
            "country": country[:80],
            "denomination": denom[:60],
            "metal_type": metal_type,
            "composition": str(match.get("metal_alloy") or match.get("composition") or match.get("metal") or "")[:120],
            "keywords": kws[:16],
            "source_name": str(match.get("source_name") or "CORPUS_WORLD_ANCIENT").strip(),
            "citation_publisher": str(match.get("citation_publisher") or "").strip(),
            "citation_locator": str(match.get("citation_locator") or "").strip(),
            "extra_specs": {
                "source_id": cid,
                "diagnostics": str(match.get("diagnostics") or "").strip(),
                "era": str(match.get("region_era") or match.get("era") or "").strip(),
                "nomisma_concept": str(match.get("nomisma_concept") or "").strip(),
                "citation_publisher": str(match.get("citation_publisher") or "").strip(),
                "citation_locator": str(match.get("citation_locator") or "").strip(),
            },
        })
        updated = True
    if updated:
        pack_path.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _sync_banknote_pack(packs_dir: Path, bn_rows: list[dict[str, Any]]) -> None:
    """Keep corpus_banknote_rules.json synchronized with ALL banknote_rules.csv rows and Goldback accuracy."""
    pack_path = packs_dir / "banknotes" / "corpus_banknote_rules.json"
    if not pack_path.exists():
        return
    by_id = {
        str(r.get("record_id") or r.get("corpus_id") or r.get("rule_id") or "").strip(): r
        for r in bn_rows
        if str(r.get("record_id") or r.get("corpus_id") or r.get("rule_id") or "").strip()
    }
    existing = json.loads(pack_path.read_text(encoding="utf-8"))
    kept: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    updated = False
    for row in existing:
        rk = str(row.get("ref_key") or "").lower()
        src_id = str((row.get("extra_specs") or {}).get("source_id") or "").strip()
        if src_id and src_id not in by_id:
            updated = True
            continue
        if not src_id and rk.startswith("bn_"):
            updated = True
            continue
        if src_id:
            seen_ids.add(src_id)
        match = by_id.get(src_id)
        if match:
            extra = dict(row.get("extra_specs") or {})
            if match.get("source_name") and row.get("source_name") != match["source_name"]:
                row["source_name"] = match["source_name"]
                updated = True
            if match.get("citation_publisher") and row.get("citation_publisher") != match["citation_publisher"]:
                row["citation_publisher"] = match["citation_publisher"]
                extra["citation_publisher"] = match["citation_publisher"]
                updated = True
            if match.get("citation_locator") and row.get("citation_locator") != match["citation_locator"]:
                row["citation_locator"] = match["citation_locator"]
                extra["citation_locator"] = match["citation_locator"]
                updated = True
            row["extra_specs"] = extra
        if "note_gb_001" in rk or (
            "1/2" in str(row.get("title") or "") and "goldback" in str(row.get("title") or "").lower()
        ):
            extra = dict(row.get("extra_specs") or {})
            if "0.00025" in json.dumps(extra):
                extra["gold_or_silver_backing"] = "0.0005 ozt (0.01555 g) .9999 Au"
                row["extra_specs"] = extra
                updated = True
        kept.append(row)
    existing = kept
    for rid, r in by_id.items():
        if rid in seen_ids:
            continue
        rk = f"bn_{re.sub(r'[^a-z0-9]+', '_', rid.lower()).strip('_')}"
        if any(str(e.get("ref_key") or "").lower() == rk for e in existing):
            continue
        title = str(r.get("note_or_series_type") or r.get("title") or rid).strip()
        country = str(r.get("country_or_issuer") or r.get("country") or ("United States" if "u.s." in title.lower() or "us " in title.lower() else "World")).strip()
        existing.append({
            "ref_key": rk[:100],
            "record_kind": "BANKNOTE",
            "title": title[:180],
            "country": country[:80],
            "denomination": str(r.get("denomination") or "")[:40],
            "series": str(r.get("years_or_series") or r.get("series_years") or "")[:60],
            "seal_color": str(r.get("seal_color") or "")[:30],
            "pick_number": str(r.get("pick_number") or "")[:40],
            "friedberg_number": str(r.get("friedberg_number") or "")[:40],
            "keywords": [k.strip().upper() for k in re.split(r"[,;]+", f"{country}, {title}") if k.strip()][:12],
            "source_name": str(r.get("source_name") or "CORPUS_BANKNOTES").strip(),
            "citation_publisher": str(r.get("citation_publisher") or "").strip(),
            "citation_locator": str(r.get("citation_locator") or "").strip(),
            "extra_specs": {
                "source_id": rid,
                "security_features": str(r.get("security_features") or r.get("local_id_guardrails") or "").strip(),
                "demonetized": str(r.get("demonetized") or "").strip(),
                "citation_publisher": str(r.get("citation_publisher") or "").strip(),
                "citation_locator": str(r.get("citation_locator") or "").strip(),
            },
        })
        updated = True
    if updated:
        pack_path.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def compile_corpus(
    *,
    corpus_dir: Path = DEFAULT_CORPUS_DIR,
    build_dir: Path = DEFAULT_BUILD_DIR,
    compiled_dir: Path = DEFAULT_COMPILED_DIR,
    packs_dir: Path = DEFAULT_PACKS_DIR,
    skip_packs: bool = False,
) -> dict[str, Any]:
    meta = _parse_manifest_yaml(corpus_dir / "manifest.yaml")
    tables: dict[str, tuple[list[str], list[dict[str, Any]]]] = {}
    for spec in TABLE_SPECS:
        tname = spec["name"]
        csv_path = corpus_dir / spec["file"]
        if not csv_path.exists():
            raise FileNotFoundError(f"Missing corpus CSV: {csv_path}")
        headers, rows = _read_csv(csv_path)
        if tname == "metallurgy_specs":
            rows = _enrich_metallurgy(rows)
            for extra_c in ("asw_ozt", "agw_ozt"):
                if extra_c not in headers:
                    headers.append(extra_c)
        tables[tname] = (headers, rows)

    _validate_corpus(tables)
    validate_canonical_corpus(tables, corpus_dir / "vocabularies.json")
    _validate_citations(tables, packs_dir)
    _validate_known_errors(tables, packs_dir, corpus_dir / "known_errors.csv")
    checklists_dir = corpus_dir / "checklists"
    _validate_sample_reviews(tables, checklists_dir)

    (
        pub_canon,
        srv_canon,
        sa_canon,
        excluded_counts,
        license_filtered_counts,
        attributions,
    ) = _filter_publishable_canonical(tables)
    # Apply publish-time filtering to canonical tables before writing public bundles.
    publish_tables: dict[str, tuple[list[str], list[dict[str, Any]]]] = dict(tables)
    for tname, filtered_rows in pub_canon.items():
        publish_tables[tname] = (tables[tname][0], filtered_rows)
    tcg_packs_dir = compiled_dir / "tcg_packs"
    if not (tcg_packs_dir / "manifest.json").exists():
        tcg_packs_dir = corpus_dir / "tcg_packs"
    checklist_report = evaluate_checklists(
        tables,
        checklists_dir,
        packs_dir=packs_dir,
        tcg_packs_dir=tcg_packs_dir,
        fail_on_required=True,
    )

    # 1. Build artifact dir (build/corpus/ — gitignored): relational SQLite + .sqlite.gz + content-addressed chunks
    build_chunks_dir = build_dir / "chunks"
    build_chunks_dir.mkdir(parents=True, exist_ok=True)
    for stale in build_chunks_dir.glob("*.json"):
        stale.unlink()

    sqlite_path = build_dir / "stackerstash_corpus.sqlite"
    _build_sqlite(sqlite_path, publish_tables, meta)
    sqlite_bytes = sqlite_path.read_bytes()
    sqlite_gz_path = build_dir / "stackerstash_corpus.sqlite.gz"
    with sqlite_gz_path.open("wb") as raw_f:
        with gzip.GzipFile(filename="stackerstash_corpus.sqlite", mode="wb", fileobj=raw_f, mtime=0) as gz:
            gz.write(sqlite_bytes)
    sqlite_gz_bytes = sqlite_gz_path.read_bytes()

    build_chunks_manifest: dict[str, Any] = {}
    license_summary: dict[str, int] = {}
    total_rows = 0
    for spec in TABLE_SPECS:
        tname = spec["name"]
        _, rows = publish_tables[tname]
        total_rows += len(rows)
        for r in rows:
            lic = str(r.get("license") or "Unknown")
            license_summary[lic] = license_summary.get(lic, 0) + 1
        payload = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        digest = _sha256_bytes(payload)
        fname = f"{tname}.{digest[:12]}.json"
        (build_chunks_dir / fname).write_bytes(payload)
        build_chunks_manifest[tname] = {
            "file": f"chunks/{fname}",
            "sha256": digest,
            "bytes": len(payload),
            "row_count": len(rows),
        }

    # Emit share-alike datasets separately from public chunks
    for tname, srows in sa_canon.items():
        sname = f"share_alike_{tname}"
        payload = json.dumps(srows, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        digest = _sha256_bytes(payload)
        fname = f"{sname}.{digest[:12]}.json"
        (build_chunks_dir / fname).write_bytes(payload)
        build_chunks_manifest[sname] = {
            "file": f"chunks/{fname}",
            "sha256": digest,
            "bytes": len(payload),
            "row_count": len(srows),
            "share_alike": True,
        }

    # Retain server-only (non-redistributable) records strictly outside public bundles
    if srv_canon:
        srv_dir = compiled_dir / "server_only"
        srv_dir.mkdir(parents=True, exist_ok=True)
        for tname, srows in srv_canon.items():
            (srv_dir / f"{tname}.json").write_text(
                json.dumps(srows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )

    build_manifest = {
        "version": meta["bundle_version"],
        "schema_version": meta["schema_version"],
        "policy": meta.get("policy", "facts-only-no-static-usd-prices"),
        "source_table_count": len(TABLE_SPECS),
        "total_rows": total_rows,
        "license_summary": dict(sorted(license_summary.items())),
        "excluded_counts": excluded_counts,
        "license_filtered_counts": license_filtered_counts,
        "attributions": attributions,
        "sqlite": {
            "file": "stackerstash_corpus.sqlite",
            "sha256": _sha256_bytes(sqlite_bytes),
            "bytes": len(sqlite_bytes),
            "gzip_file": "stackerstash_corpus.sqlite.gz",
            "gzip_sha256": _sha256_bytes(sqlite_gz_bytes),
            "gzip_bytes": len(sqlite_gz_bytes),
        },
        "chunks": build_chunks_manifest,
        "checklists": checklist_report,
    }
    (build_dir / "manifest.json").write_text(
        json.dumps(build_manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    # 2. Runtime compiled chunks dir (plain JSON, NO binary .sqlite committed in git)
    rt_chunks_dir = compiled_dir / "chunks"
    rt_chunks_dir.mkdir(parents=True, exist_ok=True)
    for stale in rt_chunks_dir.glob("*.json"):
        stale.unlink()

    rt_chunks_manifest: dict[str, Any] = {}
    for spec in TABLE_SPECS:
        tname = spec["name"]
        _, rows = publish_tables[tname]
        payload = json.dumps(rows, indent=2, ensure_ascii=False).encode("utf-8")
        (rt_chunks_dir / f"{tname}.json").write_bytes(payload)
        rt_chunks_manifest[tname] = {
            "file": f"chunks/{tname}.json",
            "sha256": _sha256_bytes(payload),
            "bytes": len(payload),
            "row_count": len(rows),
        }
    for alias, target in RUNTIME_CHUNK_ALIASES.items():
        _, rows = tables[target]
        payload = json.dumps(rows, indent=2, ensure_ascii=False).encode("utf-8")
        (rt_chunks_dir / f"{alias}.json").write_bytes(payload)
        rt_chunks_manifest[alias] = {
            "file": f"chunks/{alias}.json",
            "sha256": _sha256_bytes(payload),
            "bytes": len(payload),
            "row_count": len(rows),
        }

    # Include canonical acoustic ping & physical tolerance profiles for offline sync
    ping_profiles_src = ROOT / "backend" / "apps" / "catalog" / "reference_data" / "acoustic_ping_profiles.json"
    if ping_profiles_src.exists():
        ping_data = json.loads(ping_profiles_src.read_text(encoding="utf-8"))
        ping_rows = ping_data.get("profiles") or []
        ping_payload = json.dumps(ping_rows, indent=2, ensure_ascii=False).encode("utf-8")
        (rt_chunks_dir / "verification_profiles.json").write_bytes(ping_payload)
        rt_chunks_manifest["verification_profiles"] = {
            "file": "chunks/verification_profiles.json",
            "sha256": _sha256_bytes(ping_payload),
            "bytes": len(ping_payload),
            "row_count": len(ping_rows),
        }

    rt_manifest = {
        "version": meta["bundle_version"],
        "schema_version": meta["schema_version"],
        "policy": meta.get("policy", "facts-only-no-static-usd-prices"),
        "source_table_count": len(TABLE_SPECS),
        "total_rows": total_rows,
        "license_summary": dict(sorted(license_summary.items())),
        "chunks": rt_chunks_manifest,
        "checklists": checklist_report,
    }
    (compiled_dir / "manifest.json").write_text(
        json.dumps(rt_manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    # Package compressed SQLite DB inside backend/ compiled dir so Docker images serve /api/corpus/sqlite/<ver>.sqlite.gz
    (compiled_dir / "stackerstash_corpus.sqlite.gz").write_bytes(sqlite_gz_bytes)

    # 3. Synchronize additive fixture packs for Django seeding
    if not skip_packs:
        _sync_world_ancient_pack(packs_dir, tables["world_ancient"][1])
        _sync_banknote_pack(packs_dir, tables["banknotes"][1])

    print(
        f"Compiled {len(TABLE_SPECS)} relational tables ({total_rows} rows) -> "
        f"{build_dir}/stackerstash_corpus.sqlite ({len(sqlite_bytes):,} B, gz {len(sqlite_gz_bytes):,} B)"
    )
    return build_manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus-dir", type=Path, default=DEFAULT_CORPUS_DIR)
    parser.add_argument("--build-dir", type=Path, default=DEFAULT_BUILD_DIR)
    parser.add_argument("--compiled-dir", type=Path, default=DEFAULT_COMPILED_DIR)
    parser.add_argument("--packs-dir", type=Path, default=DEFAULT_PACKS_DIR)
    parser.add_argument("--skip-packs", action="store_true")
    args = parser.parse_args()
    compile_corpus(
        corpus_dir=args.corpus_dir,
        build_dir=args.build_dir,
        compiled_dir=args.compiled_dir,
        packs_dir=args.packs_dir,
        skip_packs=args.skip_packs,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
