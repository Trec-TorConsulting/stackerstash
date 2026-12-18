# Proposal

## Why

Images are a primary part of the Stacker Stash experience on web, iOS and Android, and must be fast on slow links (target: usable at ~1 Mbps). A source audit found gaps: signed media URLs rotate hourly so client caches re-download identical bytes, there is a single 720px thumbnail with no responsive sizes or blur placeholder, the detail/zoom views pull the full 2048px original, uploads are not resumable, and media delivery has no immutable caching, validators or CDN readiness. Production uses S3-compatible storage.

## What Changes

- Pre-generate three WebP variants (320 / 720 / 1080px, thumbnails budgeted under ~40KB at the 320 and 720 tiers where visually acceptable) plus a tiny blur-up placeholder at upload; add a backfill command and re-generate variants when a photo is re-cropped or re-oriented.
- Expose variant URLs and placeholder data in the item/photo API (additive; existing `thumbnail_url` and `primary_thumbnail_url` stay).
- Make media cacheable across URL re-signing: stable cache identity per asset version, `immutable` long-lived caching, ETag/Last-Modified validation, and CDN-friendly delivery for S3.
- Web: `srcset`/`sizes`, intrinsic `width`/`height`, blur-up, lazy loading everywhere off-screen, SW image caching.
- Mobile: use variant by display size, blur-up, thumbnail prefetch for the vault list, and a data-saver mode; keep expo-image caching keyed on stable asset identity.
- Resilient uploads: size-bounded client compression tuned for cellular, retry with backoff, and resumable/idempotent upload.
- Image delivery metrics (bytes served per variant, cache hit rate, upload failure rate).

## Capabilities

### New Capabilities
- `image-delivery`: Responsive WebP variants, blur placeholders, stable and long-lived caching, and CDN-ready serving of photos to web and mobile.
- `image-upload-resilience`: Bandwidth-aware, retryable, idempotent photo uploads with bounded payload size.

### Modified Capabilities

## Impact

- Backend: `apps/catalog` (image_processing, models for variants, api schemas, importer, backfill command), `config/urls.py` media serving, `config/media_signing.py`, S3 settings.
- Frontend: `CollectionItemCard`, `SignedImage`, lightbox/detail views, `GuidedCameraModal`, `lib/imageUtils.ts`, service worker config, nginx media caching.
- Mobile: `CachedMediaImage`, VaultHome / ItemDetail screens, upload paths.
- Data: new variant fields/migration on `ItemPhoto`; storage cost increase (~3 extra small files per photo).
- Infra: CDN in front of S3 (optional, enabled by config).
