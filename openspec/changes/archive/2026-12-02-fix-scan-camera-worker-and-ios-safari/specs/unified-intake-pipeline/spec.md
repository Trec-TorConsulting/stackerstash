## ADDED Requirements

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
