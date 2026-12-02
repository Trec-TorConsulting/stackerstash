# Change: Fix Reference Catalog Matching, Sync Completeness, and Cross-Stack Drift

## Why
Audit Pod 4B (`pod4b_backend_reference.md`) uncovered silent runtime bugs, incomplete catalog syncs, timezone drift, deterministic misclassification rules, and severe backend/frontend constant drift:
1. **Disabled Numismatic DB Matches (`P4B-BUG-01`):** `backend/apps/catalog/reference_catalog.py:591-603` accesses `best_num.varieties`, which does not exist on `StaticNumismaticSpec` (`reference_models.py:9-62`), raising `AttributeError` on every DB match and silently swallowing it in `except Exception`.
2. **Truncated & Unchecked Syncs (`P4B-REL-02`, `P4B-REL-03`, `P4B-DATA-01`):** `backend/apps/catalog/reference_sync.py:238-320` slices `data[:15]`, discarding >95% of Scryfall, Pokémon TCG, and YGOProDeck sets; checks `if resp.status_code == 200:` without `raise_for_status()`, masking `429`/`5xx` failures as `SUCCESS`; lacks retries, `User-Agent`, and response-size caps; and mixes `date.today()` with `timezone.now()` (`lines 361, 382-383, 408`).
3. **Rule Misclassifications (`P4B-DATA-04`, `P4B-DATA-03`):** `constants.py:233` matches `"us"` as a substring inside `"australia"`, `"austria"`, and `"russia"`; `constants.py:303` misclassifies `"10 Cents"` (`numismatics.json:76`) and `"25 Cents"` as copper Lincoln Cents; `constants.py:330-355` misclassifies pre-1967 Canadian pennies/nickels as 80% silver; `storage_fit.py:16-17` misses 32.77mm Krugerrands; `authentication.py:174` leaves 3 mints unreachable; and `reference_catalog.py:566` collapses `VINTAGE_BAR` to `"COIN"`.
4. **Backend/Frontend Drift (`P4B-DRIFT-01`):** `frontend/src/lib/certPatterns.ts:1-60` and `frontend/src/data/specificationsCatalog.ts:43-279` drift from `cert_patterns.py:8-118`, `grading.py:45-60`, and `reference_catalog.py:22-32` on `PCGS_BANKNOTE`, `CAC`/`ANACS`/`ICG`/`SGC`/`TAG` URLs, NGC/PMG hyphen preservation (`certPatterns.ts:19`), barcode patterns, `UC`/`UCAM`, and `1/4`/`1/2`/`2` Goldbacks.
5. **API Hardening & Cache Safety (`P4B-PERF-02`, `P4B-PERF-03`, `P4B-SEC-01..03`, `P4B-REL-01`):** `reference_sync.py:328` uses blocking `cache.keys("ref:match:*")`, `reference_catalog.py:554` scans an unordered `[:200]` slice, and `reference_api.py` lacks rate limits, input `max_length` bounds, and `NaN`/`Inf` validation on `/grading-roi`.

## What Changes
- **MODIFIED (`numismatic-specs-enrichment`):**
  - Fix `best_num.varieties` `AttributeError` (`extra_specs.get("varieties")`), preserve `VINTAGE_BAR` -> `"BAR"` mapping, and fix `"us"`/`"10 Cents"`/`"25 Cents"`/Canada silver/capsule-tier/mint-security deterministic rules.
- **MODIFIED (`trading-card-specs-and-catalog`):**
  - Remove arbitrary `[:15]` truncation in `reference_sync.py` for Scryfall, Pokémon TCG, and YGOProDeck, enforce `resp.raise_for_status()`, add `User-Agent`/retries/size caps, and align `StaticCardSpec` sync completeness.
- **MODIFIED (`server-reference-cache`):**
  - Replace `date.today()` with `timezone.now().date()` / `timezone.localdate()` in `reference_sync.py`, replace `cache.keys` with versioned cache keys or `delete_pattern`, replace unordered `[:200]` DB scan, and unify cert URL templates, sanitization (preserving hyphens + `encodeURIComponent`), barcode patterns, grading designations, and Goldback denominations across backend and frontend, plus harden `reference_api.py` validation and rate limiting.

## Impact
- Affected capabilities: `numismatic-specs-enrichment`, `trading-card-specs-and-catalog`, `server-reference-cache`
- Affected files: `backend/apps/catalog/reference_catalog.py`, `backend/apps/catalog/reference_sync.py`, `backend/apps/catalog/reference_api.py`, `backend/apps/catalog/reference_data/*.py`, `frontend/src/lib/certPatterns.ts`, `frontend/src/data/specificationsCatalog.ts`
