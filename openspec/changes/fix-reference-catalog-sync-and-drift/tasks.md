# Tasks: Fix Reference Catalog Matching, Sync Completeness, and Cross-Stack Drift

## 1. Numismatic DB Match & Deterministic Rules
- [ ] 1.1 Fix `best_num.varieties` `AttributeError` in `backend/apps/catalog/reference_catalog.py:591-603` by reading `(best_num.extra_specs or {}).get("varieties")`, narrow the `except` clause, and map `VINTAGE_BAR` to `"BAR"`.
- [ ] 1.2 Replace `StaticNumismaticSpec.objects.all()[:200]` (`reference_catalog.py:554`) with DB-side filtered/indexed lookup or versioned full-index cache.
- [ ] 1.3 Fix word-boundary US country matching (`constants.py:233`), `"10 Cents"`/`"25 Cents"` denomination precedence (`constants.py:303`), and Canada silver denomination checks (`constants.py:330-355`).
- [ ] 1.4 Fix `AIR_TITE_CAPSULE_TABLE` 32.77mm gap and tube matching in `storage_fit.py:16-17, 136`, and wire all 5 mints in `authentication.py:158, 174`.

## 2. Reference Sync Completeness & Timezone Safety
- [ ] 2.1 Remove `[:15]` truncation in `backend/apps/catalog/reference_sync.py:238-320` for Scryfall, Pokémon TCG, and YGOProDeck and wrap per-source upserts in `transaction.atomic()`.
- [ ] 2.2 Call `resp.raise_for_status()` on all upstream sync requests (`reference_sync.py:238-391`), configure `User-Agent`/`Accept`, retries/backoff, and a 10 MB response size cap.
- [ ] 2.3 Replace `date.today()` with `timezone.now().date()` in `reference_sync.py:361, 408`, fix `CertLookupCache` ordering/rollup (`lines 433-453`), and replace `cache.keys("ref:match:*")` (`line 328`) with versioned cache invalidation.

## 3. Cross-Stack Cert & Catalog Unification + API Hardening
- [ ] 3.1 Synchronize `frontend/src/lib/certPatterns.ts` and `frontend/src/data/specificationsCatalog.ts` with `backend/apps/catalog/reference_data/cert_patterns.py`, `grading.py`, and `reference_catalog.py` (including `PCGS_BANKNOTE`, `CAC`/`ANACS`/`ICG`/`SGC`/`TAG` URLs, hyphen preservation, barcode patterns, `UC`/`FSB`, and `1/4`/`1/2`/`2` Goldbacks).
- [ ] 3.2 Add `enforce_rate_limit`, `max_length` input bounds, finite non-negative validation on `/grading-roi`, and `/sync-status` error sanitization in `backend/apps/catalog/reference_api.py`.

## 4. Verification
- [ ] 4.1 Add backend unit tests for `StaticNumismaticSpec` DB matches (`1916-D Mercury`, `Engelhard 10 oz`), `"10 Cents"`/`"Australia"`/`"Canada"` rules, full-set sync with non-200 error handling, and `/grading-roi` `NaN`/`Inf` rejection.
- [ ] 4.2 Add frontend unit tests verifying `certPatterns.ts` preserves NGC/PMG hyphens, supports `PCGS_BANKNOTE` and TAG/URL barcodes, and matches backend URL templates.
