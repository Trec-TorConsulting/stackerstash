# image-upload-resilience Specification

## Purpose
Ensures photo uploads from web and mobile complete reliably and quickly on slow or intermittent connections without duplicating or corrupting data.

## Requirements

### Requirement: Bandwidth-bounded client preparation
Clients SHALL downscale (longest edge at most 2048px), strip metadata, and re-encode photos before upload so the payload is at most 2MB in the typical case, and at most 5MB as a hard client cap, without altering pixel orientation.

#### Scenario: Large camera photo
- **WHEN** a 12MP camera photo is selected
- **THEN** the uploaded payload is within the client size cap and displays upright

### Requirement: Retry and idempotent uploads
Uploads SHALL be retried with exponential backoff and jitter on transient failure and SHALL be idempotent via a client-supplied key so retries never create duplicate photos.

#### Scenario: Connection drops mid-upload
- **WHEN** the network fails during upload and later recovers
- **THEN** the client retries automatically and exactly one photo exists afterward

#### Scenario: Duplicate submit
- **WHEN** the same idempotency key is received twice
- **THEN** the second request returns the first result without creating another photo

### Requirement: Resumable behavior on mobile
The mobile app SHALL queue failed or offline uploads durably and resume them when connectivity returns, showing per-photo progress and a retry control.

#### Scenario: Offline capture
- **WHEN** a user saves a photo while offline
- **THEN** the upload is queued and completes after reconnecting, surviving an app restart

### Requirement: Server validation and limits
The server SHALL validate content by decoding, reject oversize or malformed files with a clear error, enforce a pixel-count limit against decompression bombs, and respond with an actionable message.

#### Scenario: Decompression bomb
- **WHEN** a file exceeds the pixel limit
- **THEN** the server rejects it with 413/422 without exhausting memory
