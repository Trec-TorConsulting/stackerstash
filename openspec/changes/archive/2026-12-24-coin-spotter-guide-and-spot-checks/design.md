# Design: 15-Sheet Static Corpus Compiler, Spot-Checks, and Offline Cascade

## Context
`Inputs/` (gitignored) contains 15 Excel workbooks (667 data rows) covering US coins, varieties/VAMs/FS errors, counterfeit diagnostics, bullion refiners & poured bars, fractional cards, storage fit, banknotes, TCG/sports OCR indexes, world/ancient taxonomy, and collector set templates. Runtime code and tests must read exclusively from committed compiled outputs under `backend/apps/catalog/fixtures/reference/`.

## Decisions
1. **Stdlib-only build compiler (`scripts/compile_static_corpus.py`)**: Uses `zipfile` + `xml.etree.ElementTree` with coordinate-aware cell mapping (`r="G2"`) and `sqlite3` so builds require no `openpyxl`. Repairs unquoted commas deterministically (unclosed `{...}` regex quantifiers, unclosed `(...)` rule clauses, Part 9 anchor alignment via `gold_or_silver_backing` + `ocr_keywords`, and trailing free-text joins) and recovers Excel auto-date-mangled fractions (`46030.0` -> `1/8`, etc.) in Part 14 `labeled_weight` and Part 6 text without touching valid survival counts in Part 3.
2. **Additive packs + compiled offline bundle**:
   - Four new packs registered in `packs/manifest.json` (`us_spotter_guide.json`, `corpus_bullion_and_fractional.json`, `corpus_world_and_ancient.json`, `corpus_banknote_rules.json`) preserve every existing `ref_key` in `varieties_major.json` and classic packs.
   - Explicit `KEY_TIER_OVERRIDES` apply `is_key_date=True` and `key_tier` (`KEY_DATE` / `SEMI_KEY`) to existing Jefferson nickel (`1938-D/S`, `1939-D/S`, `1950-D`) and Mercury dime (`1919-D/S`) parent rows.
   - `compiled/` holds 14 normalized JSON chunks, `stackerstash_corpus.sqlite` (indexed + `_meta` table), and SHA-256 `manifest.json` for delta-synced IndexedDB/SQLite offline clients.
3. **Pure deterministic spot-checks engine (`apps/catalog/spot_checks.py`)**: Lazy-loads compiled JSON chunks with `lru_cache(maxsize=1)` and builds a deduplicated, priority-sorted `spot_checks` list from variety candidates + compiled `varieties_errors`, `key_dates`, transition-year metallurgy checks, `counterfeit_diagnostics`, and `banknotes`/`storage_fit` notes.
4. **Offline bundle endpoints**: `GET /api/v1/catalog/reference/offline-manifest` and `GET /api/v1/catalog/reference/offline-chunk/{chunk_name}` validate `chunk_name` strictly against `manifest["chunks"]` keys to eliminate path traversal.
5. **Non-persisted UI spot checks & TS cascade**: `spot_checks` is stored in separate React state in `ScanAddPage.tsx`, never on the item payload sent to `api.createItem`. `frontend/src/lib/offlineReferenceCascade.ts` mirrors the 6-stage deterministic lookup against IndexedDB-cached chunks.

## Risks / Trade-offs
- Raw `.xlsx` sheets contain unquoted commas; compiler asserts `len(repaired) == len(hdr)` for every row so silent column drift fails the build immediately.
- Excel converted fractional strings in Part 14 (`labeled_weight`); recovery is verified against `item_id` tokens when present and checked against `exact_troy_oz` / `exact_grams` math (<= 2% tolerance).
- Bundle size is checked after generation; SQLite + 14 chunks for 667 rows are well under 2 MB total.
