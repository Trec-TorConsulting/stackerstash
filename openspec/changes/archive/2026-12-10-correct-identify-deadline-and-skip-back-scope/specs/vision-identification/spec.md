# Spec Delta

## MODIFIED Requirements

### Requirement: Slab barcode, QR, and cert number extraction
The system SHALL extract certification numbers from slab barcodes/QR codes and validate `barcode_hint` form inputs against `^[A-Za-z0-9._/-]{1,32}$`, returning only matched certification numbers from `extract_barcode_hint()` rather than arbitrary QR text, and validating and URL-encoding `cert_number` (`^[A-Za-z0-9-]{4,24}$`) before querying `CertLookupCache` (scoped strictly to the active `workspace`) or external grading APIs.

#### Scenario: Arbitrary QR payload does not inject into prompts or PCGS URLs
- **WHEN** an uploaded image contains a QR code with non-cert text or path traversal characters (`../../other`)
- **THEN** `extract_barcode_hint()` returns an empty string, `barcode_hint` validation rejects invalid characters with HTTP 400/422, and PCGS API calls percent-encode `cert_number` after regex validation

#### Scenario: Workspace-isolated cert cache lookup during identification
- **WHEN** `identify_images()` checks `CertLookupCache` for an extracted grading service and cert number
- **THEN** `lookup_cert_cache()` requires a non-null `workspace` and queries only that workspace's non-expired (`expires_at > now`) cache entries

#### Scenario: Scan or extract PCGS/NGC cert number
- **WHEN** an image contains a readable slab barcode, QR code, or cert label
- **THEN** the system extracts the exact grading service and certification number and surfaces a verification link

#### Scenario: Bounded identification deadline and OCR fallback guard
- **WHEN** upstream vision providers fail or cascade near the request budget
- **THEN** `identify_images` enforces a `35.0s` total deadline (safely below Gunicorn's `60s` production worker timeout), preprocesses local `RapidOCR` inputs at `800px` max dimension, and skips `RapidOCR` when fewer than `10.0s` remain—returning a structured `MANUAL_FALLBACK` response instead of a worker-timeout `500`

### Requirement: Skip Back option for single-sided photo upload intake
The system SHALL allow users uploading a single Front (Obverse) photo in the Scan & Add upload flow to skip adding a Back (Reverse) photo for Coins and Paper Notes, the two categories whose Web upload flow requires a Back (Reverse) photo, unlocking AI identification and item saving without requiring a second photo.

#### Scenario: Prompt for Back photo with Skip Back action on single-sided upload
- **WHEN** a user uploads a single Front (Obverse) photo of a Coin or Paper Note in the Web Scan & Add upload flow
- **THEN** the system displays an optional prompt to add a Back (Reverse) photo alongside an explicit **Skip Back** button rather than permanently blocking identification and saving

#### Scenario: Clicking Skip Back triggers identification and unlocks Save
- **WHEN** a user with only a Front (Obverse) photo staged on upload clicks **Skip Back**
- **THEN** the system clears the missing-back gate, triggers AI identification on the staged Front photo (when not already identifying), and enables saving the item with a single photo

#### Scenario: Other categories are not gated by a Back photo
- **WHEN** a user uploads a single photo of a slab, card, bar, round, or other item in the Web Scan & Add upload flow
- **THEN** the system shows no Back (Reverse) prompt or Skip Back button, and **Identify with AI** is not blocked by a missing Back photo

#### Scenario: Adding a Back photo or clearing photos resets Skip Back state
- **WHEN** a user who clicked **Skip Back** later uploads a Back (Reverse) photo or removes all staged photos
- **THEN** the system clears the skip-back state so subsequent uploads follow normal two-sided prompting
