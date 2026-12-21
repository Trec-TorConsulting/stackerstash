# Design

## Context

See `proposal.md` (Why) for motivation and `specs/` for behavioral contracts.

Currently:
- `backend/apps/vision/services.py` runs `_try_live_cert_identification()` only at Step 2 (pre-Vision) when `< 10s` have not been eaten from the `35.0s` deadline, and has no confirmation step after `OCR_TEXT` or Vision AI returns `grading_service` + `cert_number`.
- `backend/apps/valuation/providers.py` only implements HTTP lookups for `PCGS` (`lookup_pcgs_cert`, requiring workspace BYOK token and dropping responses when `PriceGuideValue` is `0`/`None`) and `PSA` (`lookup_psa_cert`, requiring workspace BYOK token and caching only in Django Redis). All other graders (`NGC`, `PMG`, `CACG`, `ANACS`, `ICG`, `PCGS_BANKNOTE`, `CGC`, `BGS`, `SGC`, `TAG`) only return static URLs from `build_cert_verification_url()`.
- `backend/apps/vision/cache.py` splits workspace-isolated `CertLookupCache` (prices + raw payloads) from deployment-wide `PublicCertIdentity` (safe non-price facts). `CollectionItem` has no dedicated cert verification fields.
- Hard constraints: Gunicorn `60s` timeout (`35.0s` identify budget), SSRF host allowlists, `config.safe_http.encode_cert_number` (`^[A-Za-z0-9-]{4,24}$`), `resilient_get` circuit breaking, strict prohibition on CAPTCHA/anti-bot bypass, `specs_provenance == "USER"` protection, and 100% backend line and branch coverage.

## Goals / Non-Goals

**Goals:**
- Centralize all grader verification behind a single typed registry (`backend/apps/valuation/cert_authorities.py`) with uniform `CertVerificationResult` normalization.
- Support tiered credential resolution (workspace BYOK > platform env token > sanctioned public endpoint) without leaking secrets or workspace-private prices.
- Confirm certs both pre-Vision (Stage A) and post-`OCR_TEXT`/post-Vision (Stage B), plus asynchronously on save/appraisal/backfill (Stage C).
- Persist verification status, timestamps, source, URL, and rich non-price facts on `CollectionItem`, `PublicCertIdentity`, and (for population) `StaticGradingReference`.
- Keep all failures, blocks, missing keys, and timeouts fast and non-blocking.

**Non-Goals:**
- Scraping protected portals via headless browsers, CAPTCHA solvers, or unofficial paid proxy services.
- Changing frontend/mobile visual layouts beyond exposing additive verification fields.
- Backfilling market prices across workspaces through `PublicCertIdentity`.

## Decisions

### 1. New `backend/apps/valuation/cert_authorities.py` registry and adapter protocol
Create a cohesive module defining:
- `CertVerificationStatus` enum: `VERIFIED`, `NOT_FOUND`, `MISMATCH`, `UNVERIFIED`.
- `CertVerificationResult` dataclass containing: `status`, `grading_service`, `cert_number`, `source`, `verification_url`, `title`, `year`, `denomination`, `mint_mark`, `series`, `variety`, `grade`, `designation`, `is_details_grade`, `country`, `composition`, `metal_type`, `weight`, `catalog_numbers`, `population`, `population_higher`, `official_images`, `market_value` (workspace-private only), `raw_payload` (workspace-private only), `discrepancies` (list of `{field, claimed, authoritative}`), `warnings` (list of strings), and `checked_at`.
- `CertAuthorityAdapter` protocol declaring `service_codes`, `allowed_hosts`, `supports_public_lookup`, and `verify(cert_number, *, token, timeout, deadline_remaining) -> CertVerificationResult`.
- `CertAuthorityRegistry` mapping canonical grader codes (`PCGS`, `NGC`, `CACG`, `PMG`, `PCGS_BANKNOTE`, `ANACS`, `ICG`, `PSA`, `CGC`, `BGS`, `SGC`, `TAG`) to concrete adapters.
  - **Active API / token-backed adapters**: `PCGS` (official PCGS Public API v3, retaining non-price fields even when `PriceGuideValue` is `0`/`None`), `PSA` (official PSA Public API v1, unifying cache writes into `CertLookupCache` + `PublicCertIdentity`), and `NGC` (when `NGC` BYOK or `PLATFORM_NGC_API_TOKEN` is configured, plus sanctioned public endpoint only where non-challenged).
  - **Sanctioned-public / graceful-fallback adapters**: `CACG`, `PMG`, `PCGS_BANKNOTE`, `ANACS`, `ICG`, `CGC`, `BGS`, `SGC`, `TAG` — each declares its HTTPS host allowlist and static verification URL builder; live calls are executed only against sanctioned public/API endpoints and degrade immediately to `UNVERIFIED` on 403/429/challenge/no endpoint.
- Existing `lookup_cert_metadata()` delegates to `CertAuthorityRegistry` to avoid duplicating dispatch logic.
- *Alternative considered*: Extending `if/elif` chains inside `providers.py`. Rejected because 12 graders with distinct allowlists, credential keys, and response schemas would quickly become unmaintainable and hard to branch-test to 100%.

### 2. Tiered credential resolution
For each grader supporting tokens, resolve credentials in strict order:
1. Workspace BYOK `ProviderCredential` (existing `PCGS`, `PSA_API_TOKEN`, plus optional `NGC` if enabled).
2. Platform environment fallback (`PLATFORM_PCGS_API_TOKEN`, `PLATFORM_PSA_API_TOKEN`, `PLATFORM_NGC_API_TOKEN`), mirroring `PLATFORM_GEMINI_API_KEY`.
3. Sanctioned public endpoint (when the adapter supports unauthenticated non-challenged access).
4. Otherwise return `UNVERIFIED` with static `verification_url`.

*Rationale*: Keeps BYOK semantics intact while letting workspaces without personal API keys benefit from platform-level verification. Platform tokens never leak into API responses, logs, or exceptions.

### 3. Three-stage execution and deadline budgets
- **Stage A (pre-Vision in `identify_images()`)**: Runs when OCR/barcode hints produce a valid `grading_service` + `cert_number` and `remaining >= 8.0s` (tightened from `10.0s`). Uses up to `min(6.0, remaining - 2.0)` seconds HTTP timeout. A `VERIFIED` result with grade plus core identity finishes as `CERT_LOOKUP` without invoking text or vision LLMs.
- **Stage B (post-`OCR_TEXT` / post-Vision in `identify_images()`)**: Runs whenever the extracted candidate carries a valid `grading_service` + `cert_number` not already queried in Stage A, provided `remaining >= 5.0s`. Uses up to `min(4.0, remaining - 1.0)` seconds HTTP timeout. On `VERIFIED`, authoritative fields merge over AI/OCR guesses, and `cert_verified = True` guards the candidate against downstream heuristic normalizers (e.g., circulating coin / Emerging Liberty heuristics).
- **Stage C (save / `appraise_item()` / workspace backfill)**: Persists Stage A/B metadata on item save; runs authority confirmation during `appraise_item()` or workspace backfill when a slab item is missing verification or `UNVERIFIED`/stale, with no tight `35s` request budget.
- *Alternative considered*: Only running Stage C asynchronously after save. Rejected because collectors need authoritative confirmation before clicking Save when scanning a slab in intake.

### 4. Storage, caching, and TTLs
- **`CollectionItem` additive columns**:
  - `cert_verification_status` (`CharField`, choices: `VERIFIED`, `NOT_FOUND`, `MISMATCH`, `UNVERIFIED`, nullable/blank default `""`).
  - `cert_verified_at` (`DateTimeField`, nullable).
  - `cert_verification_source` (`CharField`, blank default `""`, e.g., `PCGS_API`, `PSA_API`, `NGC_API`, `CACHE_PUBLIC`).
  - `cert_verification_url` (`URLField` or `CharField`, blank default `""`).
  - Existing `attributes` JSON stores extended authority metadata (`designation`, `variety`, `population`, `population_higher`, `official_images`, `cert_discrepancies`, `cert_warnings`).
- **`PublicCertIdentity` additive non-price fields**:
  - Extend safe non-price payload (`series`, `variety`, `composition`, `metal_type`, `weight`, `country`, `population`, `population_higher`, `official_images`, `verification_status`, `verification_source`, `verification_url`). Never store `market_value`, `PriceGuideValue`, or raw workspace responses.
- **Status-aware TTLs**:
  - `VERIFIED`: `30 days` in `PublicCertIdentity` (and `7 days` fresh-check threshold for price-bearing `CertLookupCache`).
  - `NOT_FOUND`: `24 hours` in `PublicCertIdentity` (`6 hours` in Redis fast-cache) so newly certified slabs recover within a day.
  - `UNVERIFIED`: Never persisted to `PublicCertIdentity` or `CertLookupCache` DB tables; only short-lived in-process/circuit-breaker backoff prevents hammering a failing endpoint.
- **`StaticGradingReference` rollup**: When `VERIFIED` returns numeric `population` / `population_higher` and matches a coin/grade reference row, update population metadata non-destructively (never overwriting non-null values with nulls).

### 5. Canonical discrepancy comparison (`MISMATCH`)
Normalize both claimed (OCR/Vision/user) and authoritative values before comparing:
- `grade`: strip spaces/hyphens, uppercase (`"MS65"` == `"MS 65"`, preserve `DETAILS`/`GENUINE` qualifiers).
- `year`: extract 4-digit year (`"2026-P"` → `"2026"`).
- `mint_mark`: single uppercase mint token (`"P"`, `"D"`, `"S"`, `"W"`, `"CC"`, etc.).
- `denomination`: canonical alias map (`"$1"` / `"One Dollar"` / `"Dollar"` → `"dollar"`, `"10C"` / `"Dime"` → `"dime"`).
Compare only fields present on **both** sides. Any conflict on `grade`, `year`, `denomination`, or `mint_mark` sets `status = MISMATCH` and appends structured discrepancy entries plus human-readable warnings. On saved items with `specs_provenance == "USER"` locks, preserve user values and still attach the `MISMATCH` status and warning.

## Risks / Trade-offs

- **[Risk] Upstream graders change endpoints or add Cloudflare/WAF challenges** → Mitigation: Strict per-adapter host allowlists, circuit breakers, zero anti-bot bypass, immediate graceful degradation to `UNVERIFIED` with static verification URL intact.
- **[Risk] Stage B adds latency to `identify_images()`** → Mitigation: Only runs for slabs with extracted grader + cert not verified in Stage A, skips when `< 5.0s` remain, and caps HTTP timeout at `min(4.0, remaining - 1.0)`.
- **[Risk] Shared `PublicCertIdentity` accidentally leaks workspace prices** → Mitigation: Explicit field allowlist serializer into `PublicCertIdentity` that strips `market_value`, `price`, and `raw_payload`, backed by dedicated isolation tests.
- **[Risk] False-positive `MISMATCH` warnings from formatting differences** → Mitigation: Canonical normalizers for grade, year, mint mark, and denomination plus unit tests for equivalent pairs.
- **[Risk] Coverage gate (100% line & branch) across 12 adapters** → Mitigation: Table-driven adapter specs with shared transport helper and parametrized mocked-HTTP tests covering every branch (success, zero-price, 404, 403/429/challenge, timeout, redirect blocked, malformed cert, circuit open).

## Migration Plan

1. Add additive nullable/defaulted Django migrations for `CollectionItem` (`cert_verification_*`) and `PublicCertIdentity` (extended non-price columns + `verification_status` / `expires_at` support). No destructive column changes or locks.
2. Deploy backend via normal `branch -> commit -> push -> PR -> merge` workflow and bump the HomeLab chart (`~/Projects/Personal/HomeLab-Redo/stackerstash`).
3. Configure optional platform tokens (`PLATFORM_PCGS_API_TOKEN`, `PLATFORM_PSA_API_TOKEN`, `PLATFORM_NGC_API_TOKEN`) as k8s secrets when available; system functions cleanly without them.
4. Rollback: Revert backend image tag; additive nullable columns are ignored safely by prior releases.
