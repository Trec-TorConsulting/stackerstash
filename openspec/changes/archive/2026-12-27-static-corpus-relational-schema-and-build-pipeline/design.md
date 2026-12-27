# Design

## Context

The current repo stores static reference data across four competing locations (`reference_data/*.py`, `packs/*.json`, `compiled/chunks/*.json`, `stackerstash_corpus.sqlite`). `compile_static_corpus.py` reads private gitignored `Inputs/*.xlsx` files containing CSV-pasted commas and Excel date serials, emits generic `payload_json` tables in SQLite, and misses Part 8 headers entirely. Meanwhile, `cert_patterns.py` carries dead regexes and mislabels generic numeric barcodes as `PSA`.

## Goals / Non-Goals

**Goals:**
- Single reproducible, open-source-friendly `data/corpus/` CSV/YAML source tree in git, validated in CI with zero Excel dependencies.
- Normalized relational SQLite schema (typed columns, foreign keys, B-tree indexes) instead of generic `payload_json` blobs.
- Eliminate binary `.sqlite` churn from git by generating `.sqlite.gz` + content-addressed chunks + SHA-256 `manifest.json` at build/release time.
- Exact, ambiguity-honest slab barcode parsing across all 13 grading services.

**Non-Goals:**
- Hosting/delta-sync HTTP endpoints and client IndexedDB/`expo-sqlite` caching (covered in `offline-corpus-delta-sync-and-confidence-gate`).
- Bundling external proprietary catalogs (e.g., Numista API data, Red Book prose).

## Decisions

### 1. `data/corpus/` Normalized CSV/YAML Layout (Clean-Room & PR-Friendly)
```
data/corpus/
  manifest.yaml                  # schema_version, bundle_version, table sources & licenses
  coin_master_catalog.csv        # ref_key, series_id, country, year, mint_mark, denomination, mintage, survival_*, key_date_tier, spec_id
  metallurgy_specs.csv           # spec_id, weight_g, tolerance_g, diameter_mm, thickness_mm, edge_type, reed_count, alloy_breakdown, fineness, magnetic_response, sg_target, sg_tolerance, ping_f1_hz, ping_f2_hz, ping_f3_hz, ping_tol_pct
  varieties_and_errors.csv       # variety_id, parent_ref_key, fs_number, vam_number, overton_number, sheldon_number, coneca_number, breen_number, snow_number, error_classification, pmd_type, variety_title, rarity_tier, diagnostic_text, pmd_check
  slab_and_barcode_rules.csv     # service_code, prefix_regex, cert_regex, barcode_format, url_regex, verify_url_template, label_generation, notes
  us_series_master.csv           # canonical US series metadata 1793-present
  counterfeit_diagnostics.csv    # high-risk key dates & bullion diagnostics
  world_ancient_taxonomy.csv     # repaired Part 8 (ocr_keywords_legends & local_id_and_attribution_rules)
  banknote_series_signatures.csv # BEP FRN series/signature matrix + repaired Goldback math
  star_note_runs.csv             # BEP star-note print run rarity tiers
  bullion_refiners.csv           # LBMA Good Delivery + sovereign/boutique refiners & assay dims
  storage_fit.csv                # capsules, tubes, flips, pt toploaders
  fractional_cards.csv           # grains/micro-oz/sub-gram/wallet cards (repaired WALLET_SNAP)
  collector_sets.yaml            # unified canonical set templates (repaired Part 15 + 76-slot Dansco 7070)
```
Every row/table declares `source_name` (e.g., `US_MINT_PD`, `31_USC_5112`, `BEP_PD`, `LBMA_GD`, `ANS_NOMISMA`, `CC_BY_SA_WIKIPEDIA`, `STACKER_STASH_CLEAN_ROOM`) and `license`.

### 2. Build-Time Relational Compiler (`scripts/compile_static_corpus.py`)
- Reads ONLY `data/corpus/` (pure Python stdlib, deterministic sorted output).
- Computes derived fields (`asw_ozt`, `agw_ozt`, `fine_troy_oz` using `1 ozt = 31.1034768 g = 480 gr`).
- Validates: foreign keys (`parent_ref_key -> coin_master_catalog.ref_key`, `spec_id -> metallurgy_specs.spec_id`), unique primary keys, strict regex compilation (`re.compile`), troy-ounce/gram/grain math tolerance `<= 1%`, zero static USD price columns, zero scientific-notation floats, integer years.
- Emits to build output directory (gitignored `build/corpus/` or CI release artifact):
  - `stackerstash_corpus.sqlite` + `stackerstash_corpus.sqlite.gz` (with real typed columns, FKs, and indexes on `coin_master_catalog`, `metallurgy_specs`, `varieties_and_errors`, `slab_and_barcode_rules`, etc.)
  - Content-addressed JSON chunks (`chunks/<table_name>.<sha256_12>.json`)
  - `manifest.json` (version, schema_version, SHA-256 hashes, uncompressed/compressed sizes, row counts, license summary)
  - Optional fixture pack export for Django DB seeding during transition.

### 3. `CollectionItem.static_ref_key`
Add `static_ref_key` (`CharField(120)`, default `""`) with composite B-tree index `(workspace, static_ref_key)` so every identified item maintains a direct canonical foreign-key-style reference to `coin_master_catalog.ref_key`.

### 4. Ambiguity-Honest `slab_and_barcode_rules` & `cert_patterns.py`
- Remove dead `_BARCODE_PATTERNS`.
- Add complete URL/barcode/cert rules for all 13 services: `PCGS`, `NGC`, `CACG`, `ANACS` (6-to-7 digits), `ICG`, `PMG`, `PCGS_BANKNOTE`, `PSA`, `BGS`, `CGC`, `SGC`, `TAG`, `CAC`.
- Strict disambiguation:
  - Verification URLs, `PCGS` composite `spec.grade/cert`, and `TAG` 8-char alphanumeric identify exact service.
  - `\d{7,8}-\d{3}` returns `grading_service = None` with `candidate_services = ["NGC", "PMG"]` unless OCR label text/category confirms coin vs. banknote.
  - Plain 7–10 digit numeric barcodes return `grading_service = None` (`barcode_format = "NUMERIC_AMBIGUOUS"`) with `candidate_services` list (never blindly `"PSA"`!) unless OCR label text confirms the service.
  - Keep `frontend/src/lib/certPatterns.ts` and Mobile parser synchronized from the exact same `slab_and_barcode_rules` table.

### 5. Clean One-Time Migration from `Inputs/*.xlsx`
Provide a one-time maintainer import script (`scripts/import_legacy_xlsx_to_corpus.py`) that extracts and fixes Parts 1–15 + Extended into `data/corpus/`, repairing:
- Part 7 shifted `DIAG_BUL_BRITANNIA_AU` & `DIAG_BUL_GEIGER_BAR`
- Part 8 empty `keywords`/`diagnostics` (`ocr_keywords_legends` & `local_id_and_attribution_rules`)
- Part 9 `NOTE-GB-001` (`1/2 Goldback = 0.0005 ozt`, not `0.00025 ozt`) & shifted `NOTE-SIG-001`/`002`
- Part 14 `WALLET_SNAP_24X1G` vs `25x1` mismatch, `GRAIN_TRIO_1GR` math (`1+1+1 = 3 gr`), scientific-notation strings
- Part 15 8–9 shifted rows & `2000-P` Cheerios
- Extended Row 57 (`DEALER_OPS`) missing column

## Risks / Trade-offs

- **One-time migration effort:** Exporting and manually spot-checking the 667 rows from `Inputs/` into `data/corpus/` takes dedicated review, but permanently eliminates Excel mangling and enables open-source PRs.
- **No binary SQLite in git:** Local developers run `make compile-corpus` (<2 seconds with stdlib Python) during setup/Docker build.
