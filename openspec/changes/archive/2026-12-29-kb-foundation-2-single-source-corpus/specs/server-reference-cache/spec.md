# Spec Delta

## MODIFIED Requirements

### Requirement: Static certification verification patterns and client-side barcode decoding
The system SHALL generate from the corpus synchronized cert verification URL templates, hyphen-preserving sanitization, barcode parsers, grading designations, and Goldback denominations between backend `reference_data` and frontend `certPatterns.ts` / `specificationsCatalog.ts`.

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
