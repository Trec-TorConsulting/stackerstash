# Tasks

## 1. Variant generation (backend)
- [x] 1.1 Add `variants` JSON and `placeholder` fields to `ItemPhoto` with migration; verify `manage.py migrate` and model tests pass.
- [x] 1.2 Implement `generate_image_variants()` (320/720/1080 WebP, no upscaling, metadata stripped, 320px ≤40KB budget, ≤2KB placeholder); verify with unit tests on sizes, bytes and no-upscale.
- [x] 1.3 Wire into upload, importer and re-crop/re-orient paths with failure isolation and old-file cleanup after commit; verify with tests that a forced encoder error still saves the photo.
- [x] 1.4 Add idempotent `backfill_item_variants` command with `--dry-run`, batching and resume; verify second run processes 0.

## 2. Stable caching and delivery
- [x] 2.1 Add version token to variant object paths and compute stable cache identity; verify re-signed URLs map to the same identity in a unit test.
- [x] 2.2 Update `serve_media` / S3 put metadata: immutable long `Cache-Control`, ETag, 304 handling, CDN base URL setting; verify with response-header tests.
- [x] 2.3 Preserve signature checks and workspace isolation; verify the existing media-signing and security tests still pass plus a cross-workspace 403 test.

## 3. API
- [x] 3.1 Expose `variants` and `placeholder` additively in photo/item schemas (api.py, api.ts types); verify old fields unchanged via contract tests.

## 4. Web client
- [x] 4.1 Add variant picker with `srcset`/`sizes`, intrinsic width/height, blur-up, lazy loading in `CollectionItemCard`, `SignedImage`, detail/lightbox and `GuidedCameraModal` previews; verify with Vitest and no layout shift in a Lighthouse CLS check.
- [x] 4.2 Add service-worker runtime image cache keyed by stable identity; verify offline re-render of a previously viewed thumbnail.
- [x] 4.3 Tune `imageUtils` compression and add retry with backoff plus idempotency key on upload; verify with tests simulating a dropped connection.

## 5. Mobile client
- [x] 5.1 Extend `CachedMediaImage` with variant selection, blur placeholder, stable `cacheKey`; verify Jest tests and that a re-signed URL hits cache.
- [x] 5.2 Use variants in VaultHome (list) and ItemDetail (progressive 720→1080); add vault thumbnail prefetch and a data-saver setting.
- [x] 5.3 Add durable offline upload queue with progress/retry UI and idempotency key; verify with tests simulating offline, restart and resume.
- [x] 5.4 Lower upload JPEG quality/size cap to the 2MB target without changing orientation; verify with a size test.

## 6. Server validation, metrics, verification
- [x] 6.1 Enforce pixel-count limit and clear errors; verify decompression-bomb test returns 413/422.
- [x] 6.2 Add `Idempotency-Key` handling with unique constraint; verify duplicate request returns the same photo.
- [x] 6.3 Add metrics for variant bytes, cache hit ratio and generation failures; verify they appear in `/metrics`.
- [x] 6.4 Run full backend/frontend/mobile test suites and a throttled (1 Mbps) browser check of the vault grid; verify the grid's first view transfers under the agreed budget.
