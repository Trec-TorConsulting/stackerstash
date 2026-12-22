# Proposal

## Why

When a graded slab is scanned in Stacker Stash and the backend obtains a `grading_service` and `cert_number`, the current pipeline only attempts a live lookup during the pre-Vision hint pass and only calls PCGS or PSA when a workspace has its own BYOK token. It skips live confirmation completely after `OCR_TEXT` or Vision AI extracts a grader and cert number, discards PCGS responses that have no `PriceGuideValue`, ignores most non-price authority fields (series, variety, designation, population, composition, official images), and performs zero verification for NGC, CACG, PMG, PCGS Banknote, ANACS, ICG, CGC, BGS, SGC, or TAG—allowing misidentifications (such as the 2026 President Donald J. Trump `$1` NGC slab misidentified from OCR/Vision) to slip through unverified without authoritative reconciliation.

## What Changes

- Introduce a unified backend `CertAuthorityRegistry` with per-grader adapters covering `PCGS`, `NGC`, `CACG`, `PMG`, `PCGS_BANKNOTE`, `ANACS`, `ICG`, `PSA`, `CGC`, `BGS`, `SGC`, and `TAG`, returning a normalized `CertVerificationResult` with explicit status (`VERIFIED`, `NOT_FOUND`, `MISMATCH`, `UNVERIFIED`) and authoritative numismatic/card/banknote facts (title, year, denomination, mint mark, series, variety, grade, designation, country, composition/metal/weight, catalog numbers, population & pop higher, official verification URL, and official slab/coin image URLs when sanctioned).
- Support tiered credential resolution (`workspace BYOK token > platform env token > sanctioned public endpoint`) with SSRF host allowlists, `cert_number` validation/percent-encoding, bounded timeouts, and circuit breaking—never bypassing CAPTCHAs, anti-bot challenges, or undocumented auth gates, and degrading gracefully to `UNVERIFIED` with the static `verification_url` intact.
- Fix PCGS cert lookup so valid identity/grade/spec responses are retained even when `PriceGuideValue` is `0` or absent, and unify PSA cert caching into `CertLookupCache` (workspace-isolated prices/raw payloads) and `PublicCertIdentity` (deployment-wide non-price identity/metadata) with status-aware TTLs (longer for `VERIFIED`, shorter for `NOT_FOUND`, none persisted for `UNVERIFIED`).
- Add dual-stage live cert confirmation in `identify_images()`:
  - **Stage A (pre-Vision)**: keep existing early cert lookup with an `>= 8.0s` remaining deadline guard (adjusted from `10.0s`) and richer normalized fields.
  - **Stage B (post-`OCR_TEXT` / post-Vision)**: whenever AI or OCR extraction yields a valid `grading_service` and `cert_number` not already verified in Stage A and `>= 5.0s` remain in the deadline, call the authority registry to confirm and authoritatively merge facts onto the candidate.
- Persist verification status and authoritative metadata on `CollectionItem` (`cert_verification_status`, `cert_verified_at`, `cert_verification_source`, `cert_verification_url`, plus extended non-price `attributes` such as population/designation/variety/official image references) and expose them in `IdentifyOut` / `ItemOut`.
- Reconcile verified facts authoritatively on save, appraisal (`appraise_item()`), and workspace backfill: authority facts override AI/OCR guesses and are guarded against heuristic normalizer clobbering (`cert_verified = True`), `specs_provenance == "USER"` locks are always preserved, population figures roll into `StaticGradingReference` where applicable, and `MISMATCH` / `NOT_FOUND` results surface clear non-blocking warnings.

## Capabilities

### New Capabilities
- `slab-cert-verification`: Defines the unified grader authority registry, normalized `CertVerificationResult` schema, tiered credential resolution, sanctioned-endpoint compliance (no anti-bot/CAPTCHA bypass), SSRF/encoding/circuit-breaker guardrails, workspace-isolated caching with status-aware TTLs, and `MISMATCH`/`NOT_FOUND` discrepancy detection.

### Modified Capabilities
- `vision-identification`: Updates `Multimodal Vision AI identification with fallback`, `Slab barcode, QR, and cert number extraction`, and `Live cert lookup before any LLM` to reflect the adjusted Stage A deadline guard, sanctioned public endpoint behavior, and normalized verification statuses; adds post-extraction Stage B slab cert confirmation and authoritative candidate merge.
- `item-reference-hydration`: Adds authoritative slab certification hydration on save, appraisal, and backfill, including `cert_verification_*` metadata persistence, `StaticGradingReference` population rollup, `USER` provenance lock preservation, and async confirmation for manually entered or CSV-imported slabs.

## Impact

- **Backend**: New `backend/apps/valuation/cert_authorities.py` registry and adapters; updates to `backend/apps/valuation/providers.py`, `backend/apps/valuation/services.py`, `backend/apps/vision/services.py`, `backend/apps/vision/cache.py`, `backend/apps/vision/models.py`, `backend/apps/vision/api.py`, `backend/apps/catalog/models.py`, `backend/apps/catalog/api.py`, and Django migrations.
- **Settings / Env**: Optional platform-level env tokens (`PLATFORM_PCGS_API_TOKEN`, `PLATFORM_PSA_API_TOKEN`, `PLATFORM_NGC_API_TOKEN`) mirroring `PLATFORM_GEMINI_API_KEY`; no required breaking config changes.
- **APIs**: Additive fields on `IdentifyOut` and `ItemOut` (`cert_verification_status`, `cert_verified_at`, `cert_verification_source`, `cert_verification_url`, population/warnings metadata). No breaking removals.
- **Security & Testing**: Strict host allowlists, `encode_cert_number` validation, workspace isolation on price/raw caches, no anti-bot/CAPTCHA circumvention, mocked-HTTP unit tests for every adapter and failure mode, and 100% backend line and branch coverage.
- **Out of Scope**: Frontend/mobile UI redesign beyond exposing additive verification fields, CAPTCHA/Cloudflare/anti-bot bypass, and paid unofficial third-party scraper proxies.
