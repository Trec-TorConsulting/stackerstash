# slab-cert-verification Specification

## Purpose

Confirms graded slab certifications against authoritative grading-service sources of truth, normalizes returned identity, grade, population, and catalog facts, and surfaces verification status and discrepancies safely within workspace boundaries.

## Requirements

### Requirement: Unified grading authority registry and normalized result
The system SHALL dispatch slab verification through a unified registry covering `PCGS`, `NGC`, `CACG`, `PMG`, `PCGS_BANKNOTE`, `ANACS`, `ICG`, `PSA`, `CGC`, `BGS`, `SGC`, and `TAG`, returning a normalized result with explicit status (`VERIFIED`, `NOT_FOUND`, `MISMATCH`, or `UNVERIFIED`), source identifier, verification URL, and any returned identity, grade, designation, variety, composition, catalog, population, or image fields.

#### Scenario: Adapter returns rich non-price facts for verified slab
- **WHEN** a configured grader adapter successfully verifies a cert number and returns grade, series, variety, designation, population, population higher, catalog identifiers, and official image URLs
- **THEN** the normalized result carries status `VERIFIED`, sets the verification source and URL, and preserves all returned factual fields without dropping non-price metadata

#### Scenario: PCGS verification retained without price guide value
- **WHEN** the PCGS authority returns valid coin identity and grade facts with `PriceGuideValue` equal to `0` or omitted
- **THEN** the adapter still returns status `VERIFIED` with all identity, grade, population, and catalog fields and leaves market value unset

#### Scenario: Unregistered or unsupported grader returns unverified
- **WHEN** verification is requested for a grading service without an active live adapter or endpoint
- **THEN** the registry returns status `UNVERIFIED` with the static official verification URL (when known) and raises no error

### Requirement: Tiered credential resolution without anti-bot bypass
The system SHALL resolve grader credentials in precedence order: workspace BYOK credential, platform-level environment credential, then sanctioned public endpoint. Adapters SHALL NOT bypass CAPTCHAs, anti-bot challenges, or undocumented authentication gates, and SHALL degrade gracefully to `UNVERIFIED` with the verification URL preserved when blocked, rate-limited, or unauthorized.

#### Scenario: Workspace BYOK token takes precedence over platform token
- **WHEN** both a workspace BYOK token and a platform environment token are configured for the same grading service
- **THEN** the adapter uses the workspace BYOK token first

#### Scenario: Platform token serves workspace without BYOK key
- **WHEN** a workspace has no BYOK token for a grader but a matching platform environment token is configured
- **THEN** the adapter verifies the cert using the platform token without exposing the token or workspace-private caches

#### Scenario: Anti-bot challenge or HTTP 403/429 degrades gracefully
- **WHEN** a sanctioned grading endpoint responds with HTTP `403`, HTTP `429`, a CAPTCHA, or a bot-challenge page
- **THEN** the adapter stops without attempting circumvention, records no fabricated result, and returns status `UNVERIFIED` with the static verification URL preserved

### Requirement: Validated outbound requests and circuit-broken transport
The system SHALL validate and percent-encode every `cert_number` against `^[A-Za-z0-9-]{4,24}$`, restrict outbound requests to per-adapter HTTPS host allowlists, enforce bounded HTTP timeouts within the caller's remaining deadline, and route requests through circuit-broken transport so grader outages never stall intake.

#### Scenario: Malformed cert number never triggers outbound request
- **WHEN** verification is invoked with a `cert_number` containing whitespace, slashes, query delimiters, or length outside 4 to 24 characters
- **THEN** the registry rejects it before making any HTTP call and returns `UNVERIFIED`

#### Scenario: Redirect or host outside allowlist is rejected
- **WHEN** an adapter response attempts to redirect to a hostname outside that grader's allowlist
- **THEN** the request is blocked and the registry returns `UNVERIFIED` without fetching the disallowed host

#### Scenario: Open circuit breaker short-circuits retries
- **WHEN** a grading service circuit breaker is open after repeated upstream failures
- **THEN** verification skips outbound HTTP for that grader and returns `UNVERIFIED` immediately with the static verification URL

### Requirement: Workspace-isolated caching with status-aware TTLs
The system SHALL store workspace-private prices and raw payloads only in the workspace-scoped cert cache, store safe non-price authority facts in the deployment-wide public cert identity cache, apply distinct TTLs for `VERIFIED` versus `NOT_FOUND` results, and avoid persisting transient `UNVERIFIED` results to the database cache.

#### Scenario: Shared verified identity excludes another workspace's price
- **WHEN** workspace A receives a `VERIFIED` response containing a price guide value and workspace B later verifies the same grader and cert number
- **THEN** workspace B receives shared non-price identity, grade, designation, catalog, and population facts and does not receive workspace A's price or raw payload

#### Scenario: NOT_FOUND caches for a shorter TTL than VERIFIED
- **WHEN** an authority definitively reports a cert number does not exist
- **THEN** the `NOT_FOUND` outcome is cached with a shorter TTL than `VERIFIED` entries (24 hours vs 30 days) so newly certified slabs can be re-checked promptly

#### Scenario: Transient UNVERIFIED outcome is not persisted in database cache
- **WHEN** a grader lookup returns `UNVERIFIED` due to a timeout, HTTP `429`, HTTP `5xx`, or missing credential
- **THEN** the system does not write an `UNVERIFIED` row to the database cert caches

### Requirement: Discrepancy detection for NOT_FOUND and MISMATCH outcomes
The system SHALL compare authoritative `VERIFIED` facts against candidate or saved core fields (grade, year, denomination/issue, mint mark, and key identity tokens) after canonical normalization and emit `MISMATCH` status and non-blocking warnings when material conflicts exist, or `NOT_FOUND` warnings when the grader definitively rejects the cert number.

#### Scenario: Material grade or denomination conflict produces MISMATCH warning
- **WHEN** OCR or user input claims `MS 67` or `Dime` and the authority confirms `MS 65` or `Dollar` for that exact cert number
- **THEN** the verification result marks `MISMATCH` with human-readable discrepancy warnings listing the conflicting fields while keeping the authoritative facts available

#### Scenario: Equivalent formatting does not trigger false mismatch
- **WHEN** candidate text reads `MS65` and authority returns `MS 65`, or `2026-P` matches year `2026` with mint mark `P`
- **THEN** canonical normalization treats them as equivalent and keeps status `VERIFIED`

#### Scenario: Definitive NOT_FOUND surfaces non-blocking warning
- **WHEN** the authority definitively reports that a cert number is invalid or not found
- **THEN** the result sets status `NOT_FOUND`, attaches a non-blocking warning, and does not discard user photos or block saving the item

### Requirement: Complete 13-grader slab and barcode rules without blind fallbacks
`slab_and_barcode_rules` and `parse_slab_barcode()` (shared across backend, Web, and Mobile) SHALL document and parse rules for all 13 services (`PCGS`, `NGC`, `CACG`, `ANACS` including 6-digit certs, `ICG`, `PMG`, `PCGS_BANKNOTE`, `PSA`, `BGS`, `CGC`, `SGC`, `TAG`, `CAC`) and SHALL return `grading_service = null` plus `candidate_services` when a barcode format is ambiguous rather than defaulting blindly to `PSA` or `NGC`.

#### Scenario: Plain 8-digit barcode returns disambiguation candidates instead of PSA
- **WHEN** `parse_slab_barcode("41234567")` is called without label OCR text or URL context
- **THEN** it returns `grading_service = null`, `barcode_format = "NUMERIC_AMBIGUOUS"`, and `candidate_services` listing eligible graders (`PCGS`, `PSA`, `CGC`, `SGC`, `BGS`, etc.)

#### Scenario: Hyphenated NGC/PMG barcode disambiguates cleanly
- **WHEN** `parse_slab_barcode("1234567-001")` is called without category/OCR context
- **THEN** it returns `candidate_services = ["NGC", "PMG"]` instead of forcing `"NGC"`

### Requirement: Batch rate-limited slab cert-population sync command
The backend SHALL provide an idempotent `sync_cert_populations` Django management command supporting `--workspace-id`, `--limit`, `--dry-run`, `--force`, and `--sleep-ms` that confirms unverified/stale graded slabs via `confirm_slab_item_certification()` and rolls up population figures onto `StaticNumismaticSpec`.

#### Scenario: Dry-run reports eligible slabs without network mutations
- **WHEN** an operator runs `manage.py sync_cert_populations --dry-run`
- **THEN** the command prints the count of eligible graded slabs and exits cleanly without modifying the database

### Requirement: Multi-Service Population Sync Tracking
`sync_cert_populations` SHALL expose a reusable `sync_slab_cert_populations()` function covering `PCGS`, `NGC`, `CACG`, and `ANACS` certs and recording population, population-higher, and sync timestamp updates non-destructively.

#### Scenario: Scheduled sync updates multi-service slabs
- **WHEN** `sync_slab_cert_populations(limit=25)` executes
- **THEN** eligible slabs across supported grading services are processed without clobbering existing values on upstream failure

### Requirement: Zero-token cert lookup runs even when Ask before BYOK is enabled
On mobile `ScanReviewScreen`, when on-device Vision OCR or live barcode scanning detects a slab `cert_number` (or `prefilledCert` is present) and the device is online, the client SHALL NOT short-circuit to `LOCAL_OFFLINE_CORPUS` before attempting the server's zero-token `CERT_LOOKUP` stage, while still withholding paid BYOK Vision AI escalation when `Ask before BYOK` is enabled.

#### Scenario: Slab cert detected with Ask before BYOK enabled
- **WHEN** `Ask before BYOK` is enabled, the device is online, and on-device OCR/barcode detects a slab cert number
- **THEN** `ScanReviewScreen` calls `api.identifyImages` with `allowAiEscalation: false` and `barcodeHint` so the backend runs `CERT_LOOKUP` (0 AI tokens) instead of returning a local corpus guess
