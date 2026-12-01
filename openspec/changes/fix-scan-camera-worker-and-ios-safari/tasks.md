## 1. Atomic Intake, Idempotency & Offline Draft Queue
- [ ] 1.1 Extend `frontend/src/lib/offlineCache.ts` with workspace-scoped `scan-drafts` and `scan-outbox` IndexedDB stores, debounced draft persistence, and `beforeunload` / `useBlocker` unsaved-work guards.
- [ ] 1.2 Add synchronous `savingRef`, `Idempotency-Key` UUIDs, `createdItemId` + per-photo `uploadStatus` tracking to `handleSave` and `handleBatchCatalogAll` so retries never duplicate items or re-upload completed photos.
- [ ] 1.3 Assign `StagedPhoto` a stable `id`, fix `commitIngestWithSymmetry` and `runIdentify` async races (`AbortController`, `identifySeqRef`, `dirtyFieldsRef`, `mountedRef`), and prevent WYSIWYG crop mismatch (`P7B-PROD-02`).

## 2. iOS Safari 16.7MP Cap, Web Worker CV & Portrait Aspect Fix
- [ ] 2.1 Eliminate full-res `rotCanvas` in `renderCroppedRotatedImage`, enforce `MAX_CANVAS_AREA = 16_000_000` in `rotateImageFile90`, use `createImageBitmap` resize options, bound batch ingest concurrency to `<= 2`, and release all canvases/`ImageBitmap`s in `finally`.
- [ ] 2.2 Extract shared morphology (`frontend/src/lib/vision/morphology.ts`) with `O(N)` 256-bin histogram medians and inlined neighbor checks, and move `detectSubjectInRgba` + `evaluateFrameMetrics` into `frontend/src/lib/vision.worker.ts`.
- [ ] 2.3 Pass `containerAspect` with 1:1 PAR sample canvases into `evaluateFrameMetrics`, align `slab` (`3:4`) and `note` (`16:9`/`2:1`) crop aspects with reticles, and replace 5Hz React state updates in `GuidedCameraModal` with ref-stabilized callbacks.
- [ ] 2.4 Extract `useCameraStream` hook (retiring duplicate inline camera), handle `track.onended`/`visibilitychange` recovery, detach `video.srcObject = null`, add 2.5s `takePhoto()` timeout + `sessionIdRef` lock, and track `reviewRotationDeg` without multi-gen re-compression.

## 3. Upload Security, HEIC Single-Pass & Component Decomposition
- [ ] 3.1 Replace `image/*` in `imageUtils.ts` with explicit raster MIME + magic-byte allowlist (rejecting `image/svg+xml` and 0-byte files), enforce 10MB and 4-Vision-file limits, and sanitize `barcodeHint` (`maxLength={64}`).
- [ ] 3.2 Remove the `<= 350_000` byte bypass in `normalizeImageFileForUpload` so EXIF GPS/metadata is stripped on every upload.
- [ ] 3.3 Return structured errors from `convertHeicToJpeg` (single-pass at intake, pre-checking `<= 10MB`) and gate `ScanAddPage` global `paste` listener and `containers` query behind `canEdit`.
- [ ] 3.4 Decompose `ScanAddPage.tsx` and `GuidedCameraModal.tsx` into modular hooks/components and add Vitest unit tests for worker CV, 16MP canvas cap, EXIF stripping, SVG rejection, portrait aspect, and atomic retry.
