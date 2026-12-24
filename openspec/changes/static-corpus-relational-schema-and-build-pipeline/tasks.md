# Tasks

## 1. Migrate & Clean `data/corpus/` Source of Truth

- [x] 1.1 Create one-time `scripts/import_legacy_xlsx_to_corpus.py` to export cleaned data from `Inputs/*.xlsx` into `data/corpus/*.csv` / `*.yaml` with `source_name` and `license` provenance.
- [x] 1.2 Repair all known defects during migration: Part 7 shifted bullion rows, Part 8 `ocr_keywords_legends`/`local_id_and_attribution_rules` mapping, Part 9 `NOTE-GB-001` (`0.0005 ozt`) & shifted signature rows, Part 14 `WALLET_SNAP_24X1G` / `GRAIN_TRIO_1GR` / scientific notation, Part 15 shifted rows & `2000-P` Cheerios, Extended Row 57 `DEALER_OPS`, and strip all static USD price columns.

## 2. Relational Compiler & CI Build Pipeline

- [x] 2.1 Refactor `scripts/compile_static_corpus.py` to read strictly from `data/corpus/` (zero Excel deps), compute derived `asw_ozt`/`agw_ozt`, validate FKs/regexes/math/years/no-prices, and emit typed relational SQLite tables (`coin_master_catalog`, `metallurgy_specs`, `varieties_and_errors`, `slab_and_barcode_rules`, plus asset-class tables) with indexes, `.sqlite.gz`, content-addressed chunks, and SHA-256 `manifest.json`.
- [x] 2.2 Add `make compile-corpus` target and CI workflow check; stop committing binary `.sqlite` artifacts to git.
- [x] 2.3 Reconcile `backend/apps/catalog/reference_data/*.py` and `packs/*.json` to consume the unified `data/corpus/` output so there is zero drift across layers.

## 3. Complete `slab_and_barcode_rules` & `CollectionItem.static_ref_key`

- [x] 3.1 Add `static_ref_key` column and composite `(workspace, static_ref_key)` index on `CollectionItem` + migration and hydration wiring.
- [x] 3.2 Update `backend/apps/catalog/reference_data/cert_patterns.py`, `frontend/src/lib/certPatterns.ts`, and Mobile parser from `slab_and_barcode_rules.csv`: cover all 13 graders, remove dead `_BARCODE_PATTERNS`, and return `candidate_services` instead of blind `"PSA"`/`"NGC"` fallbacks.

## 4. Verification

- [x] 4.1 Add CI/unit tests verifying clean-checkout `make compile-corpus`, relational FK integrity, Part 8 keywords populated, Part 9 `1/2 Goldback = 0.0005 ozt`, zero static USD price columns, and 13-grader barcode disambiguation.
- [x] 4.2 Document Postgres/Drizzle schema mappings for `static_ref_key` and `data/corpus/` consumption in `api-ts/`.
