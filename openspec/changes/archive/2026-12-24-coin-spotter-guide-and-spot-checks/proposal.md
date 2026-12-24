# Proposal: Compile 15-Sheet Static Corpus, Spot-Checks Engine, and Offline Cascade

## Why
1. **15 curated corpus workbooks in `Inputs/`** lock down metallurgy math, key dates and survival counts, Top 100 VAMs and FS varieties, counterfeit diagnostics (specific gravity, acoustic ping Hz, magnet/caliper tolerances), grading slab regexes, bullion refiners/bars, fractional cards (grain/micro-oz/sub-gram), storage/capsule sizing, banknotes, TCG/sports OCR indexes, world/ancient taxonomy, and collector set auto-assign rules — but they sit outside the runtime packs and compiled offline bundle.
2. **Data gaps in existing packs**: Modern and secondary US varieties/errors (1944 steel, 1969-S/1995 DDO, 1992 Close AM, 1998-2000 Wide AM, 1939 Doubled Monticello, 1942-D/Horizontal D, 1943/2-P, 2005-D Speared Bison, 1982 No P, 1996-W, No-S proofs, 2004-D Wisconsin Extra Leaf, 2005 Kansas "In God We Rust", 2005 Minnesota Extra Tree, 2019-W/2020-W quarters, 1974-D DDO, No FG Kennedys, 1987-P/D mint-set halves) and explicit `key_tier` tags on several semi-key dates are missing or incomplete.
3. **Knowledge is not surfaced at scan time**: Even where a variety row exists, its `diagnostics` ("how to spot it") and false-alarm PMD checks are dropped before reaching the user, and the frontend lacks a deterministic offline cascade backed by the compiled bundle before falling back to Vision AI.

## What Changes
- **Build-time compiler (`scripts/compile_static_corpus.py`)** using Python stdlib only:
  - Reads and repairs all 15 `.xlsx` workbooks in `Inputs/` (coordinate-aware XML parsing, regex/paren delimiter rejoin, Part 9 middle-column anchor alignment, trailing free-text rejoin, Excel auto-date fraction recovery for Part 14/Part 6).
  - Validates regex syntax (`re.compile`), troy-ounce/gram/grain math (`1 ozt = 31.1034768 g = 480 gr`), and unique `ref_key` across all fixture packs.
  - Outputs 4 additive Django fixture packs registered in `manifest.json` (`us_spotter_guide.json`, `corpus_bullion_and_fractional.json`, `corpus_world_and_ancient.json`, `corpus_banknote_rules.json`) plus explicit `key_tier` updates on existing Jefferson nickel and Mercury dime parent rows.
  - Outputs a versioned offline bundle under `backend/apps/catalog/fixtures/reference/compiled/` containing 14 normalized JSON chunks, a SQLite database (`stackerstash_corpus.sqlite`) with indexes and `_meta`, and a SHA-256 `manifest.json`.
- **Deterministic spot-checks engine (`backend/apps/catalog/spot_checks.py`)**: Builds an ordered `spot_checks` list from variety diagnostics, key dates/survival estimates, transition-year/metallurgy rules, counterfeit/physical diagnostics, PMD guardrails, and banknote/storage notes.
- **Backend wiring (`reference_catalog.py`, `vision/services.py`, `reference_api.py`)**:
  - Bumps `CATALOG_MATCHER_VERSION = 5`, attaches `spot_checks` to static catalog matches and Vision-enriched candidates.
  - Adds `GET /api/v1/catalog/reference/offline-manifest` and `GET /api/v1/catalog/reference/offline-chunk/{chunk_name}` (allowlisted against `manifest.json` keys).
- **Frontend offline cascade & "Check your coin" UI (`offlineReferenceCascade.ts`, `api.ts`, `ScanAddPage.tsx`, `ScanDetailsForm.tsx`)**:
  - IndexedDB manifest/chunk sync by SHA-256 hash and synchronous 6-stage local cascade before falling back to Vision AI.
  - "Check your coin" panel on Scan & Add showing ordered diagnostics, PMD callouts, and one-click "Confirm variety" (fills `variety`, `error_type`, and `fs_number`/`vam_number` without persisting `spot_checks`).

## Impact
- Build script: `scripts/compile_static_corpus.py`.
- Backend: `apps/catalog/fixtures/reference/{packs,compiled}/`, `apps/catalog/spot_checks.py`, `apps/catalog/reference_catalog.py`, `apps/catalog/reference_api.py`, `apps/vision/services.py`.
- Frontend: `src/lib/api.ts`, `src/lib/offlineReferenceCascade.ts`, `src/pages/ScanAddPage.tsx`, `src/components/scan/ScanDetailsForm.tsx`.
- OpenSpec: `coin-spotter-guide` (new) and `vision-identification` (delta).
- No database schema migrations; zero runtime network calls.
