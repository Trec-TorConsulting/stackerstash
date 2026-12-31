# api-first-platform-standard Specification

## Purpose
Establishes the backend API as the single authoritative source of truth for image processing, identification normalization, validation rules, duplicate detection, barcode parsing, and physical verification verdicts across Web PWA, iOS Native, Android Native, and future clients.

## Requirements

### Requirement: Single backend-authoritative image processing pipeline
The system SHALL perform all authoritative collectible image processing exclusively on the backend across every ingestion channel (Web PWA, iOS Native, Android Native, direct upload, and bulk/API). Clients SHALL upload upright, EXIF-stripped full-frame images (`<= 2048px` long edge) without applying destructive client-side background removal or aspect-ratio cropping prior to upload.

#### Scenario: Identical vault image regardless of ingestion client
- **WHEN** the same raw coin, slab, bar, card, or banknote photo is ingested via Web PWA, iOS Native, or Android Native with auto-crop enabled
- **THEN** each client uploads the uncropped normalized full-frame photo with `clean_cutout=true`, `remove_background=true`, `auto_crop=true`, and the resolved `shape_hint`, and the backend produces the same canonical cutout, upright orientation, and sibling-aligned dimensions

#### Scenario: Manual user crop overrides automatic backend processing
- **WHEN** a user explicitly submits a manual crop on any client (during intake review or item detail re-crop)
- **THEN** the client sends `auto_crop=false` and `clean_cutout=false` so the backend preserves the user-defined framing without re-cropping or altering edges

### Requirement: Authoritative Vision identification normalization and validation contract
`POST /api/v1/vision/identify` SHALL return additive API-first metadata alongside the candidate payload: canonical `category`, `recommended_shape_hint`, `required_fields`, `validation_warnings`, and `duplicate_match`. Clients SHALL consume these server-provided decisions rather than re-implementing category inference, Geiger bar detection, or shape-hint mapping locally.

#### Scenario: Geiger Silver Bar identified without back serial
- **WHEN** any client submits photos of a Geiger Silver Bar lacking a readable stamped serial number to `/api/v1/vision/identify`
- **THEN** the response includes `recommended_shape_hint: "bar"`, `required_fields: ["serial_number"]`, and a missing-serial validation warning, enabling Web PWA, iOS, and Android to display identical guidance and save blocking

#### Scenario: Raw coin in flip returns coin shape hint
- **WHEN** `/api/v1/vision/identify` identifies an ungraded raw coin in a square holder with no cert number or grade
- **THEN** the response returns `category: "COIN"`, `grading_service: "NONE"`, and `recommended_shape_hint: "coin"` so clients never force slab processing

### Requirement: Centralized workspace-scoped duplicate-check endpoint
The backend SHALL expose `POST /api/v1/catalog/items/check-duplicate` accepting `cert_number`, `serial_number`, `assay_serial`, `category`, `title`, and optional `exclude_item_id`, returning normalized duplicate matches across the caller's workspace (including `CARD` title-scoping rules). Web PWA, iOS Native, and Android Native SHALL use this endpoint for live pre-save duplicate warnings instead of maintaining divergent client-side comparison rules.

#### Scenario: Normalized bar serial duplicate detected across spacing and case
- **WHEN** a client checks `serial_number: "a-123 4567"` and an existing vault item stores `assay_serial: "A1234567"`
- **THEN** `POST /api/v1/catalog/items/check-duplicate` returns the matching item metadata (`id`, `title`, `matched_field`, `matched_value`) identically across all platforms

#### Scenario: Non-matching card title avoids false duplicate
- **WHEN** a client checks a trading card serial number matching a different card title in the same workspace
- **THEN** the endpoint applies the canonical card-scoping rule and returns no duplicate match

### Requirement: Centralized slab barcode and QR parsing contract
The backend SHALL expose `POST /api/v1/vision/parse-code` accepting a raw barcode/QR payload and optional context text, returning canonical parsed certificate metadata (`grading_service`, `cert_number`, `grade`, `verification_url`, `barcode_format`) using the single server parser across NGC, PCGS, PSA, CGC, SGC, BGS, ANACS, ICG, PMG, PCGS Banknote, and TAG.

#### Scenario: Live QR code resolved identically across platforms
- **WHEN** Web PWA, iOS Native, or Android Native scans a slab QR URL or linear barcode and submits it to `POST /api/v1/vision/parse-code`
- **THEN** the backend returns the identical normalized `grading_service`, `cert_number`, and `verification_url` regardless of client platform

### Requirement: Backend-authoritative verification profiles and verdicts
The backend SHALL serve canonical measured acoustic ping profiles and physical authenticity tolerance tables through the reference API and compiled offline corpus delta sync. Final pass/fail/suspicious verification verdicts SHALL be computed exclusively by the backend verification evaluator (`apps/verification/evaluator.py`), and clients SHALL NOT maintain divergent static tolerance JSON files as the authoritative source.

#### Scenario: Acoustic ping profile retrieved from backend reference source
- **WHEN** Web PWA, iOS Native, or Android Native performs an acoustic ping test on an item with a measured profile
- **THEN** target frequency profiles originate from the backend reference data (or synced offline corpus snapshot), and submitting measurements produces the canonical backend verdict

### Requirement: Cross-platform thin-client workflow consistency
Web PWA, iOS Native, Android Native, and future API clients SHALL share identical intake state ordering, payload schemas, validation errors, and `Idempotency-Key` retry semantics. Platform-specific code SHALL be limited to OS hardware adapters (camera streams, torch, haptics, accelerometers, NFC, and secure storage).

#### Scenario: Retrying interrupted upload uses identical idempotency contract
- **WHEN** any client retries a timed-out `POST /api/v1/catalog/items/{item_id}/photos` request with the same `Idempotency-Key`
- **THEN** the backend returns the already-stored photo without creating a duplicate record

### Requirement: Uniform cross-platform item identity, weight, and cert standard
Backend (`POST /api/v1/vision/identify`, `POST /api/v1/catalog/items`, and valuation/repair), Web PWA, and iOS Native SHALL enforce a single uniform canonical standard for item identity, weight units, metal purity, slab category, and PCGS composite cert extraction:
1. Sovereign bullion series (`American Silver Eagle`, `American Gold Eagle`, `American Gold Buffalo`) SHALL be rejected whenever fractional U.S. coin cues (`25C`, `10C`, `50C`, `5C`, `1C`, `Quarter`, `Dime`, `Half Dollar`, `Nickel`, `Cent`) appear in denomination, notes, or OCR; `25C` mislabels SHALL re-route to `50 State Quarters` (1999–2008 with state name) or `Washington Quarter` with accurate silver/clad specs.
2. Corrupted 1 oz sovereign bullion weights (`0.01 ozt`, `1 oz AVDP`, `36 g`) SHALL normalize to `1.0 OZ_T` (`0.999` silver for ASE).
3. U.S. circulating and silver proof coins SHALL use gram (`G`) weights and era-accurate purities (pre-1965 90% silver; 1965–1970 40% halves `11.5 g`; 1992–2018 silver proof quarters `6.25 g` `0.900`; 2019+ `6.343 g` `0.999`; clad quarters `5.67 g`; non-war nickels `5.0 g`; clad halves `11.34 g`; Eisenhower dollars `22.68 g` clad or `24.59 g` `0.400` S-mint silver, never `0.999` silver; pre-1982 copper cents `3.11 g` when mis-entered in `oz`).
4. PCGS composite strings `<spec>.<grade>/<cert>` SHALL extract only the post-slash `<cert>` digits across all platforms.
5. Items with a valid `grading_service` other than `NONE` SHALL default to `category: "SLAB"` unless explicitly `PAPER` or `CARD`.

#### Scenario: Identical canonicalization across Backend, Web, and iOS
- **WHEN** a `1999-S` PCGS `25C` Pennsylvania Silver Proof slab candidate is processed by backend canonicalization, Web offline/identify merge, or iOS scan review
- **THEN** all three platforms produce `1999-S Pennsylvania State Quarter`, `series: "50 State Quarters"`, `denomination: "25 Cents"`, `weight_value: 6.25`, `weight_unit: "G"`, `purity: 0.9`, `metal_type: "SILVER"`, and `category: "SLAB"`
