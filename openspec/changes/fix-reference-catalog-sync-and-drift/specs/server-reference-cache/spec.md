# server-reference-cache Specification

## MODIFIED Requirements

### Requirement: Static certification verification patterns and client-side barcode decoding
The system SHALL maintain synchronized cert verification URL templates, hyphen-preserving sanitization, barcode parsers, grading designations, and Goldback denominations between backend `reference_data` and frontend `certPatterns.ts` / `specificationsCatalog.ts`.

#### Scenario: Direct cert verification link generation
- **WHEN** an item possesses a known grading service and certification number
- **THEN** both backend and frontend deterministically generate the official verification deep-link URL without third-party API lookups

#### Scenario: Client-side barcode decoding without AI
- **WHEN** a user scans or uploads a slab with a machine-readable barcode or DataMatrix encoding a cert number
- **THEN** the parser extracts the grading service and certification number deterministically with zero Vision AI invocations

#### Scenario: NGC hyphenated cert preserved in frontend verification URL
- **WHEN** `buildCertVerificationUrl("NGC", "6023912-001")` is called on the frontend
- **THEN** the hyphen is preserved and URL-encoded (`6023912-001`), matching backend `build_cert_verification_url`

#### Scenario: Frontend and backend cert URLs and catalogs match
- **WHEN** a user verifies `PCGS_BANKNOTE`, `CAC`, `ANACS`, `ICG`, `SGC`, or `TAG` certs or views Goldback denominations
- **THEN** frontend `certPatterns.ts` and `specificationsCatalog.ts` match backend `cert_patterns.py`, `grading.py` (`UC`/`FSB`), and `reference_catalog.py` (`1/4`, `1/2`, `2` Goldbacks)

### Requirement: Tiered periodic catalog synchronization
The system SHALL use UTC `timezone.now().date()` for daily FX and EOD GSR keys, validate non-2xx HTTP responses with retries and size caps, and invalidate reference match caches without blocking Redis `KEYS`.

#### Scenario: Weekly static catalog update
- **WHEN** the weekly scheduled sync task executes
- **THEN** the system upserts curated reference fixtures and free public catalog indexes into static tables and records a `ReferenceSyncLog` audit entry

#### Scenario: Daily baselines and population update
- **WHEN** the daily scheduled sync task executes
- **THEN** the system refreshes fiat FX rates, archives EOD historical spot and GSR baselines, indexes newly released sets, and rolls up cached grading population counts

#### Scenario: Hourly volatile benchmark rollup and upstream fault tolerance
- **WHEN** the hourly sync task executes and an upstream network call times out or fails schema validation
- **THEN** the system logs the failure in `ReferenceSyncLog`, retains previously persisted valid static records without data loss, and serves lookups cleanly from local DB and Redis cache

#### Scenario: Daily FX sync uses UTC date consistently
- **WHEN** `run_daily_reference_sync` executes on a host in a non-UTC timezone
- **THEN** `ref_key` and `as_of_date` use `timezone.now().date()` consistently with `as_of_timestamp`

#### Scenario: Cache invalidation avoids blocking KEYS command
- **WHEN** `run_weekly_static_sync` invalidates `ref:match:*` entries
- **THEN** it increments a versioned namespace key or uses `delete_pattern` instead of calling blocking `cache.keys()`

## ADDED Requirements

### Requirement: Reference API rate limiting and input validation
The system SHALL enforce rate limits and input length/numeric bounds on all `/api/v1/reference/*` endpoints and sanitize `/sync-status` error details.

#### Scenario: Non-finite grading ROI input rejected
- **WHEN** a client requests `/api/v1/reference/grading-roi?raw_value=nan&graded_value=100`
- **THEN** the endpoint rejects the request with HTTP `422` instead of raising `InvalidOperation` (`500`)
