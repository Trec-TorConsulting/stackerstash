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
For all photo-bearing items created via Web PWA, iOS Native, Android Native, or batch intake, clients SHALL execute the uniform three-step sequence: (1) `POST /api/v1/catalog/items` with `auto_appraise=false`, (2) sequential `POST /api/v1/catalog/items/{item_id}/photos` uploads (`OBVERSE` before `REVERSE`, with `clean_cutout=true`, `remove_background=true`, `auto_crop=true` unless manually cropped, `shape_hint`, and `Idempotency-Key`), and (3) `POST /api/v1/catalog/items/{item_id}/appraise` once photos are stored. `auto_appraise=true` SHALL be used only when creating photo-less manual or CSV items.

#### Scenario: Saving an item from Scan & Add
- **WHEN** a user completes Camera or Upload intake and saves the new item
- **THEN** the backend starts an `AppraisalJob` in the background after photos are uploaded and returns the `appraisal_job_id` so the UI immediately shows live appraisal progress

#### Scenario: Saving an item with photos from Web PWA or Mobile
- **WHEN** a user saves a newly scanned or uploaded item with Front and Back photos on Web PWA, iOS Native, or Android Native
- **THEN** the client creates the item with `auto_appraise=false`, uploads `OBVERSE` and then `REVERSE` sequentially with server cutout parameters and `Idempotency-Key` headers, and only then calls `POST /api/v1/catalog/items/{item_id}/appraise`

#### Scenario: Photo upload failure does not trigger premature appraisal
- **WHEN** item creation succeeds and a photo upload fails transiently
- **THEN** appraisal is deferred until the missing photo retry succeeds, ensuring valuation and vision checks always see the uploaded images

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

### Requirement: Universal in-place photo crop replacement
Web PWA `ItemDetailPage`, iOS Native `ItemDetailScreen`, and Android Native SHALL support manually re-cropping any existing vault photo via `POST /api/v1/catalog/items/{item_id}/photos` with `replace_photo_id`, `auto_crop=false`, and `clean_cutout=false`. Re-cropping SHALL preserve the photo's record identity and `is_primary` flag, regenerate thumbnails and responsive variants, delete superseded storage files, and never create duplicate photos for the same side.

#### Scenario: Re-cropping a reverse photo on Web Item Detail
- **WHEN** a user clicks Crop on a `REVERSE` photo in Web `ItemDetailPage` and confirms custom framing
- **THEN** the client uploads the cropped image with `replace_photo_id`, `auto_crop=false`, and `clean_cutout=false`, updating the existing `REVERSE` photo in-place with zero duplicate records

#### Scenario: Re-cropping preserves primary photo designation
- **WHEN** a user manually re-crops the item's primary `OBVERSE` photo on any client
- **THEN** the updated photo retains `is_primary=true` and its original `photo.id`

### Requirement: Cross-platform offline scan outbox parity
Web PWA `ScanAddPage` SHALL enqueue failed-offline or offline-initiated scan submissions (item payload plus photo binaries and `Idempotency-Key` values) into IndexedDB `scan-outbox` and automatically replay them on reconnect using the canonical `createItem(auto_appraise=false) → sequential uploadPhoto → appraiseItem` sequence, matching Mobile iOS and Android `offlineQueue` behavior.

#### Scenario: Saving a scan while offline on Web PWA
- **WHEN** a user saves a scan on Web PWA with no network connectivity
- **THEN** the item payload and photo blobs are saved in IndexedDB `scan-outbox`, the user receives confirmation that the scan is queued, and reconnect replay completes item creation, sequential photo uploads, and appraisal without duplicates

#### Scenario: Reconnect replay avoids duplicate items or photos
- **WHEN** the browser or mobile app regains connectivity and replays a queued outbox entry whose first photo upload already succeeded before disconnect
- **THEN** replay skips completed steps using stored item IDs and `Idempotency-Key` headers and triggers appraisal once all photos succeed
