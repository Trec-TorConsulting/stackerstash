# unified-intake-pipeline Spec Delta

## MODIFIED Requirements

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

## ADDED Requirements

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
