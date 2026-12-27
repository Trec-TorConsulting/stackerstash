# Proposal

## Why

The static reference corpus currently spans **four overlapping, drifting layers** (`backend/apps/catalog/reference_data/*.py`, 50 JSON fixture packs, 14 compiled JSON chunks, and an 876 KB `stackerstash_corpus.sqlite` file storing generic `payload_json` blobs instead of typed relational tables). Worse:
- The source `Inputs/*.xlsx` workbooks are gitignored, preventing CI reproducibility and open-source PR contributions, and contain unquoted-comma/Excel-date corruptions that shifted rows in Parts 7, 9, 14, 15, and Extended, left all 21 Part 8 world/ancient rows with empty `keywords`/`diagnostics` due to a header mismatch, and embedded static USD prices in Part 4.
- `CollectionItem` has no indexed `static_ref_key` column linking back to `coin_master_catalog` for fast joins and re-hydration.
- `slab_and_barcode_rules` omits ICG, PMG, PCGS Banknote, PSA, BGS, CGC, SGC, and TAG, while `cert_patterns.py` contains dead `_BARCODE_PATTERNS`, misclassifies every 7–10 digit numeric barcode as `"PSA"`, and misclassifies every `\d{7,8}-\d{3}` barcode as `"NGC"` (breaking PMG).
- Binary `.sqlite` artifacts should be built deterministically in CI/release builds rather than committed to git.

## What Changes

- **Version-controlled clean-room CSV/YAML source of truth (`data/corpus/`):** Migrate and clean the corpus out of gitignored `Inputs/*.xlsx` into human-readable, PR-friendly CSV/YAML files under `data/corpus/` (strictly facts-only, with `data_source` and `license` provenance per table, zero copyrighted prose, zero static USD price columns). Fix all Part 7, 8, 9, 14, 15, and Extended corruptions permanently (including Part 8 header mapping `ocr_keywords_legends`/`local_id_and_attribution_rules`, Part 9 `NOTE-GB-001` `1/2 Goldback = 0.0005 ozt`, Part 14 `WALLET_SNAP_24X1G` vs `25x1` mismatch, and Extended Row 57 `DEALER_OPS`).
- **Typed relational SQLite + chunked JSON build compiler (`make compile-corpus`):** Compile `data/corpus/` into normalized relational tables (`coin_master_catalog`, `metallurgy_specs`, `varieties_and_errors`, `slab_and_barcode_rules`, plus asset-class tables) with strict foreign keys, B-tree indexes, derived `asw_ozt`/`agw_ozt` computation, gzipped `.sqlite.gz` bundle, content-addressed JSON chunks, and a SHA-256 `manifest.json`. Stop committing binary `.sqlite` files to git; publish compiled bundles as CI/release artifacts to CDN/object storage.
- **Indexed `static_ref_key` on `CollectionItem`:** Add `static_ref_key` (`CharField(120)`) with composite index `(workspace, static_ref_key)` enabling instant local/server lookup joins and deterministic re-hydration.
- **Complete, accurate `slab_and_barcode_rules` & `cert_patterns.py`:** Cover all 13 graders (`PCGS`, `NGC`, `CACG`, `ANACS` incl. 6-digit, `ICG`, `PMG`, `PCGS_BANKNOTE`, `PSA`, `BGS`, `CGC`, `SGC`, `TAG`, `CAC`), remove dead `_BARCODE_PATTERNS`, and eliminate blind `"PSA"`/`"NGC"` fallbacks — return disambiguation candidates (`UNKNOWN_NUMERIC` or candidate list) unless prefix, URL, or OCR label confirms the exact service.

## Capabilities

### Modified Capabilities
- `static-reference-completeness`: Establish `data/corpus/` CSV/YAML as the single version-controlled clean-room source of truth with normalized relational tables, mandatory `data_source`/`license` provenance, zero static USD prices, and reproducible CI build output.
- `slab-cert-verification`: Overhaul `slab_and_barcode_rules` and `parse_slab_barcode()` to cover all 13 services, eliminate blind `"PSA"`/`"NGC"` fallbacks, and return structured disambiguation candidates for ambiguous numeric barcodes.
- `catalog-inventory`: Add indexed `static_ref_key` column on `CollectionItem` with composite `(workspace, static_ref_key)` index.

## Impact

- **Repository / CI:** New `data/corpus/` CSV/YAML tree, refactored `scripts/compile_static_corpus.py`, `Makefile` `compile-corpus` target, CI artifact build & validation step, remove tracked binary `.sqlite` once CDN/build pipeline is live.
- **Backend:** `backend/apps/catalog/models.py` + migration (`static_ref_key`), `backend/apps/catalog/reference_data/cert_patterns.py`, `backend/apps/catalog/reference_models.py`, fixture generation pipeline.
- **Clients:** Shared `certPatterns.ts` on Web & Mobile aligned identically with backend rules.
