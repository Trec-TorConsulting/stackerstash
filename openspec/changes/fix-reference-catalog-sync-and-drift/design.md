# Design: Reference Catalog Matching, Sync Completeness, and Cross-Stack Drift

## Architectural Decisions

### 1. Fix `StaticNumismaticSpec` DB Matching & Item Kind Mapping (`P4B-BUG-01`, `P4B-DATA-03`)
- In `backend/apps/catalog/reference_catalog.py:591-603`, read `(best_num.extra_specs or {}).get("varieties")` instead of `best_num.varieties`. Narrow the `except` block to `(OperationalError, ProgrammingError)` so code regressions surface in tests and logs.
- Map `StaticNumismaticSpec.ItemKind.VINTAGE_BAR` to `"BAR"` (and `BULLION` to `"BAR"`/`"ROUND"`/`"COIN"` via `extra_specs` or title) instead of collapsing all non-`COIN`/`BAR`/`ROUND` kinds to `"COIN"`.
- Replace `StaticNumismaticSpec.objects.all()[:200]` (`reference_catalog.py:554`) with DB-side `Q` filtering / cached versioned index so records past row 200 are always searchable.

### 2. Complete, Resilient, Timezone-Safe Reference Sync (`P4B-REL-02`, `P4B-REL-03`, `P4B-DATA-01`, `P4B-PERF-02`)
- Remove `[:15]` truncation in `reference_sync.py:238-320`; paginate or sort deterministically and process full set lists inside per-source `transaction.atomic()` blocks.
- Call `resp.raise_for_status()` on every HTTP response (`Scryfall`, `Pokémon TCG`, `YGOProDeck`, `Frankfurter`) so non-2xx responses populate `errors` and set `ReferenceSyncLog.status` to `PARTIAL` or `FAILED`.
- Configure `httpx.Client` with `User-Agent: StackerStash-RefSync/1.0`, `Accept: application/json`, `httpx.HTTPTransport(retries=3)`, backoff on `429`/`5xx`, and a 10 MB streaming byte cap.
- Replace all `date.today()` calls (`reference_sync.py:361, 408`) with `timezone.now().date()` (UTC) so `ref_key` and `as_of_date` match `timezone.now()`.
- Replace `cache.keys("ref:match:*")` (`reference_sync.py:328`) with a monotonically incremented `ref:match:version` key included in `reference_catalog.py:624` cache keys (or `cache.delete_pattern`).

### 3. Deterministic Rule Fixes (`P4B-DATA-04`)
- In `backend/apps/catalog/reference_data/constants.py`:
  - Replace substring `"us"` check (`line 233`) with word-boundary/exact token matching (`\bus\b`, `"usa"`, `"united states"`, `"america"`) so `"australia"`, `"austria"`, `"russia"`, `"prussia"`, and `"belarus"` never match US coin rules.
  - Add `"10 cents"` / `"ten cents"` to dime matching and `"25 cents"` / `"quarter dollar"` to quarter matching before the `"cent"` / `"penny"` rule (`line 303`).
  - Restrict Canada pre-1967 80% silver rules (`lines 330-355`) to silver denominations (`10c`/`dime`, `25c`/`quarter`, `50c`/`half`, `dollar`).
- In `storage_fit.py:16-17, 136`, widen `H32.7` `max_mm` to `32.8`, add a `33.0–36.9 mm` capsule tier, and require full series phrase matching for mint tubes.
- In `authentication.py:158, 174`, wire all 5 `MINT_SECURITY_FEATURES` keys (`ROYAL_MINT_UK`, `GEIGER_EDELMETALLE`, `PAMP_SUISSE`, `ROYAL_CANADIAN_MINT`, `US_MINT`) and require multi-word/specific series tokens for ping matching.

### 4. Unifying Backend & Frontend Cert Patterns & Reference Constants (`P4B-DRIFT-01`)
- Canonicalize cert verification URLs in `backend/apps/catalog/reference_data/cert_patterns.py` and synchronize `frontend/src/lib/certPatterns.ts` and `frontend/src/data/specificationsCatalog.ts` (and expose canonical templates via `/api/v1/reference/cert-patterns` or a shared schema).
- Preserve hyphens in `buildCertVerificationUrl` (`replace(/[^A-Za-z0-9-]/g, "")` + `encodeURIComponent`) so NGC/PMG certs (`6023912-001`) are not corrupted, and port URL/TAG/7-digit barcode parsing to `certPatterns.ts`.
- Align `UC` / `FSB` grading designations and add `1/4`, `1/2`, `2` Goldback entries to `specificationsCatalog.ts:272-279`.

### 5. Reference API Hardening (`P4B-SEC-01..03`, `P4B-REL-01`)
- Apply `enforce_rate_limit` to `reference_router` endpoints (`reference_api.py:18-146`), enforce `max_length` on `q`, `term`, `serial_number`, `category`, and `year`, validate finite non-negative numbers (`allow_inf_nan=False, ge=0`) on `/grading-roi`, and sanitize `error_message` on `/sync-status` (or restrict to `ADMIN`/`OWNER`).
