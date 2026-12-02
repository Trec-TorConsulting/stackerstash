# unified-intake-pipeline Specification

## Purpose
Unifies Camera Capture, File Upload, and CSV/Bulk Import so every newly added item automatically receives title normalization and a background multi-source appraisal.

## Requirements

### Requirement: Automatic title normalization on all intake paths
The system SHALL apply deterministic title cleanup (and AI title normalization when available) on items created via Camera Capture, File Upload, or CSV/Bulk Import unless locked by `"USER"` provenance.

#### Scenario: Importing messy titles via CoinSnap CSV
- **WHEN** a user confirms a CSV import containing titles like `"1921 morgan silver dollar RARE!!"`
- **THEN** the system normalizes the saved item title to `"1921 Morgan Silver Dollar"`

### Requirement: Automatic background appraisal after Camera or Upload intake
The system SHALL automatically enqueue a background `AppraisalJob` when an item is saved from Camera Capture or File Upload, and surface its progress on the resulting `ItemDetailPage`.

#### Scenario: Saving an item from Scan & Add
- **WHEN** a user completes Camera or Upload intake and saves the new item
- **THEN** the backend starts an `AppraisalJob` in the background and returns the `appraisal_job_id` so the UI immediately shows live appraisal progress

### Requirement: Automatic background appraisal for CSV/Bulk imports
The system SHALL enqueue background `AppraisalJob` runs for newly imported CSV items so imported collections receive melt, specs, market range, and raw grade estimates uniformly.

#### Scenario: Confirming a multi-row CSV import
- **WHEN** a user confirms a CSV import creating 10 items
- **THEN** the importer creates the items with normalized titles, queues background appraisal jobs for each item, and reports the queued appraisal count in the import summary

### Requirement: Intake source provenance tracking
The system SHALL record `intake_source` (`CAMERA`, `UPLOAD`, `CSV`, `MANUAL`) on each `CollectionItem` for auditability and uniform downstream handling.

#### Scenario: Inspecting intake provenance
- **WHEN** an item is created via Guided Camera, File Upload, or CSV Import
- **THEN** `item.intake_source` reflects the exact intake channel used

### Requirement: Extended image format and HEIC intake support
The system SHALL accept and process collectible photos in modern smartphone and desktop formats, including HEIC/HEIF (`.heic`, `.heif`, `.hif`), AVIF (`.avif`), TIFF (`.tif`, `.tiff`), BMP (`.bmp`), WebP (`.webp`), PNG, GIF, and JPEG.

#### Scenario: Ingesting HEIC photo in Chrome or Edge
- **WHEN** a user picks, drops, or pastes a `.heic` or `.heif` image file in a browser without native HEIC decoding
- **THEN** the client converts the file into an upright JPEG so preview, viewfinder auto-crop, and glare evaluation work immediately without broken image errors.

#### Scenario: Client conversion failure fallback to server
- **WHEN** client-side WebAssembly HEIC conversion fails or exceeds device memory limits
- **THEN** the client calls `/api/vision/convert-image` to obtain an upright normalized JPEG before running auto-crop and viewfinder staging.

#### Scenario: Server-side intake of raw HEIC or archival scans
- **WHEN** a client or API client uploads a `.heic`, `.tiff`, or `.bmp` file to the catalog photo endpoint or vision identification endpoint
- **THEN** the backend decodes the image using `pillow_heif` or PIL, strips metadata, and normalizes it into optimized WebP for vault storage.

### Requirement: Atomic save/batch intake, IndexedDB offline draft queue, and modular decomposition
The system SHALL guard saves with `savingRef` and `Idempotency-Key` UUIDs, track per-photo upload status for retries, persist scan drafts and offline submissions in IndexedDB, and decompose `ScanAddPage` and `GuidedCameraModal`.

#### Scenario: Partial photo upload failure retries without duplicating item
- **WHEN** `api.createItem` succeeds in single or batch mode and a subsequent `api.uploadPhoto` fails
- **THEN** retrying uploads only remaining `pending`/`failed` photos against `createdItemId` without creating duplicate items

#### Scenario: Offline scan queued and draft preserved across tab eviction
- **WHEN** the user stages photos offline or reloads after iOS native camera return
- **THEN** `scan-drafts` and `scan-outbox` in IndexedDB preserve form data and `Blob` binaries for automatic/manual replay

### Requirement: Raster-only upload allowlist, universal EXIF stripping, single-pass HEIC, and Viewer isolation
The system SHALL reject `image/svg+xml` and empty-MIME/0-byte files, enforce 10MB and 4-Vision-file limits, strip EXIF GPS metadata on all uploads regardless of byte size, perform HEIC conversion once, and block Viewer paste/container listeners.

#### Scenario: Small JPEG under 350KB has EXIF GPS stripped and SVG rejected
- **WHEN** a user drops a 200KB JPEG with EXIF GPS tags or an `image/svg+xml` file
- **THEN** `image/svg+xml` is rejected with an inline error and the JPEG has all EXIF/APP1 metadata stripped before Vision AI or photo upload

#### Scenario: Read-only Viewer cannot trigger paste intake or HEIC retry loops
- **WHEN** a `VIEWER` presses Ctrl/Cmd+V on `/scan` or a >10MB HEIC fails conversion
- **THEN** no paste listener or container query is active for the Viewer, and failed HEIC conversions surface a single actionable error without 4x retries
