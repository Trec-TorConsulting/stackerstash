# Tasks

## 1. Data Model, Migrations & API Schemas

- [x] 1.1 Add nullable/defaulted verification fields (`cert_verification_status`, `cert_verified_at`, `cert_verification_source`, `cert_verification_url`) to `CollectionItem` and non-price authority metadata fields (plus status-aware expiry support) to `PublicCertIdentity`, generate Django migrations, and verify `python backend/manage.py makemigrations --check --dry-run` passes on clean migrations.
- [x] 1.2 Add optional `PLATFORM_PCGS_API_TOKEN`, `PLATFORM_PSA_API_TOKEN`, and `PLATFORM_NGC_API_TOKEN` settings reading from env (mirroring `PLATFORM_GEMINI_API_KEY`) and optional `NGC` `ProviderCredential.Provider` choice if missing; verify settings load cleanly with and without tokens set via unit tests.
- [x] 1.3 Expose additive verification fields (`cert_verification_status`, `cert_verified_at`, `cert_verification_source`, `cert_verification_url`, plus population/warning metadata) on `IdentifyOut` and `ItemOut` schemas and verify serialization tests pass for `VERIFIED`, `NOT_FOUND`, `MISMATCH`, and `UNVERIFIED` items.

## 2. Unified Cert Authority Registry, Adapters & Caching

- [x] 2.1 Create `backend/apps/valuation/cert_authorities.py` defining `CertVerificationStatus`, `CertVerificationResult`, `CertAuthorityAdapter` protocol, canonical discrepancy comparator (`MISMATCH` rules for grade/year/mint mark/denomination), and `CertAuthorityRegistry` covering `PCGS`, `NGC`, `CACG`, `PMG`, `PCGS_BANKNOTE`, `ANACS`, `ICG`, `PSA`, `CGC`, `BGS`, `SGC`, and `TAG`; verify unit tests cover registry lookup, canonical equivalence pairs, mismatch detection, and unknown grader handling.
- [x] 2.2 Implement tiered credential resolution (`workspace BYOK > platform env > sanctioned public endpoint`), `encode_cert_number` validation, per-adapter HTTPS host allowlists, redirect blocking, bounded timeouts, and `resilient_get` circuit-breaker transport; verify mocked-HTTP tests cover malformed certs, disallowed redirects, open circuits, HTTP 403/429/CAPTCHA challenge degradation to `UNVERIFIED`, and token precedence without leaking secrets.
- [x] 2.3 Refactor `lookup_pcgs_cert()` to retain valid identity/grade/series/variety/designation/population/catalog/image fields even when `PriceGuideValue` is `0` or omitted, and refactor `lookup_psa_cert()` to persist through unified `CertLookupCache` (workspace-private) and `PublicCertIdentity` (non-price shared) instead of Redis-only caching; update `lookup_cert_metadata()` to delegate to `CertAuthorityRegistry` and verify mocked-HTTP tests pass for zero-price PCGS, PSA caching, and workspace price isolation.
- [x] 2.4 Implement status-aware cache TTLs (`VERIFIED`: 30d public / 7d price freshness, `NOT_FOUND`: 24h public / 6h Redis, `UNVERIFIED`: never persisted to DB cache) in `backend/apps/vision/cache.py` and verify cache unit tests confirm isolation and expiry behavior across two workspaces.

## 3. Vision Identification Pipeline Integration

- [x] 3.1 Update Stage A (`_try_live_cert_identification()` in `backend/apps/vision/services.py`) to call `CertAuthorityRegistry` when `remaining >= 8.0s` (timeout `min(6.0, remaining - 2.0)`), expand `_parsed_from_cert_lookup()` with all normalized authority fields, and verify tests confirm `CERT_LOOKUP` fast-path finishes with zero LLM calls on `VERIFIED` hits while continuing cascade on `UNVERIFIED` or `< 8.0s` remaining.
- [x] 3.2 Add Stage B post-`OCR_TEXT` / post-Vision cert confirmation in `identify_images()` when a valid `grading_service` + `cert_number` was not verified in Stage A and `remaining >= 5.0s` (timeout `min(4.0, remaining - 1.0)`), merge authoritative facts over AI/OCR guesses, and guard verified candidates (`cert_verified = True`) against heuristic normalizer overrides; verify tests cover Trump `$1` NGC slab confirmation, `NOT_FOUND` warning, `MISMATCH` override+warning, and Stage B timeout degradation to `UNVERIFIED`.
- [x] 3.3 Confirm authenticity checks still execute for Stage A/B verified slabs and verify existing authenticity tests continue to pass.

## 4. Save, Appraisal & Backfill Hydration

- [x] 4.1 Persist Stage A/B `cert_verification_*` fields, `cert_verified_at`, and extended authority `attributes` when saving identified items from intake, and verify save integration tests confirm fields persist and round-trip via `ItemOut`.
- [x] 4.2 Wire Stage C confirmation into `appraise_item()` and workspace re-hydration/backfill for unverified or stale slabs, ensuring `specs_provenance == "USER"` locks are never overwritten (emitting `MISMATCH` warnings instead) and verified population counts roll non-destructively into `StaticGradingReference`; verify unit/integration tests cover manual/CSV slab confirmation, `USER` lock protection, `StaticGradingReference` rollup, and non-blocking batch behavior on `NOT_FOUND`/`UNVERIFIED`.

## 5. Integration Checks & Quality Gate

- [x] 5.1 Run full backend security and coverage gate (`scripts/security_and_coverage.sh`), `ruff check`, `bandit`, and `python backend/manage.py check --deploy`, verifying 100% backend line and branch coverage on all changed/added modules with zero new lint or security issues.
- [x] 5.2 Commit on a feature branch, push, open a PR against `main`, and verify CI checks pass before merging and bumping `~/Projects/Personal/HomeLab-Redo/stackerstash` for production rollout.

## Workflow follow-up

- Archive `slab-cert-authority-verification` after implementation and review pass (`openspec archive`).
- Run `openspec validate` against the archived specs.
