# Spec Delta

## MODIFIED Requirements

### Requirement: Slab barcode, QR, and cert number extraction
The system SHALL extract certification numbers from slab barcodes/QR codes and validate `barcode_hint` form inputs against `^[A-Za-z0-9._/-]{1,32}$`, returning only matched certification numbers from `extract_barcode_hint()` rather than arbitrary QR text, and validating and URL-encoding `cert_number` (`^[A-Za-z0-9-]{4,24}$`) before querying cert identity and the workspace price cache or external grading APIs.

#### Scenario: Arbitrary QR payload does not inject into prompts or PCGS URLs
- **WHEN** an uploaded image contains a QR code with non-cert text or path traversal characters (`../../other`)
- **THEN** `extract_barcode_hint()` returns an empty string, `barcode_hint` validation rejects invalid characters with HTTP 400/422, and PCGS API calls percent-encode `cert_number` after regex validation

#### Scenario: Workspace-isolated cert cache lookup during identification
- **WHEN** `identify_images()` checks the cert cache for an extracted grading service and cert number
- **THEN** price and raw provider fields come only from that workspace's non-expired cache, and identity fields may come from the shared public cert cache

#### Scenario: Scan or extract PCGS/NGC cert number
- **WHEN** an image contains a readable slab barcode, QR code, or cert label
- **THEN** the system extracts the exact grading service and certification number and surfaces a verification link

#### Scenario: Bounded identification deadline and OCR fallback guard
- **WHEN** upstream vision providers fail or cascade near the request budget
- **THEN** `identify_images` enforces a `35.0s` total deadline (safely below Gunicorn's `60s` production worker timeout), preprocesses local `RapidOCR` inputs at `800px` max dimension, and skips `RapidOCR` when fewer than `10.0s` remain—returning a structured `MANUAL_FALLBACK` response instead of a worker-timeout `500`

#### Scenario: Shared identity does not include another vault's price
- **WHEN** identification uses a shared cert identity hit and this workspace has no price cache for that cert
- **THEN** the candidate includes grade and identity facts and does not include a market value from another workspace
