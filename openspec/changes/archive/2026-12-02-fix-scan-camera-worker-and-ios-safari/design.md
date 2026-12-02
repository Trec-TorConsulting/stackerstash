## Context
Pod 7B audited `ScanAddPage.tsx`, `GuidedCameraModal.tsx`, `PhotoCropRotateView.tsx`, `autoCrop.ts`, `cameraMetrics.ts`, and `imageUtils.ts` (5,319 LOC), identifying critical iOS Safari OOM crashes, main-thread CV jank, non-atomic save/batch pipelines, EXIF GPS bypasses, and portrait aspect distortion.

## Goals / Non-Goals
- **Goals:**
  - Make single and batch save/upload idempotent and resumable, backed by IndexedDB `scan-drafts` and `scan-outbox`.
  - Guarantee iOS Safari stability (`<= 16MP` canvas cap, single-pass crop/rotate, `finally` GPU cleanup, concurrency `<= 2`).
  - Move pixel-level CV (`evaluateFrameMetrics`, `detectSubjectInRgba`) into a Web Worker.
  - Fix mobile portrait aspect-ratio distortion and `slab` (`3:4`) / `note` (`16:9` or `2:1`) crop alignment.
  - Enforce raster-only magic-byte validation, universal EXIF stripping, `<= 10MB` / `<= 4` file caps, single-pass HEIC conversion, and `canEdit` gating.
- **Non-Goals:**
  - Changing backend Vision LLM prompts or OCR model weights beyond enforcing `barcodeHint` length/character sanitization.

## Decisions
1. **Atomic Save & IndexedDB Outbox (`P7B-REL-01`, `P7B-REL-02`):**
   - Extend `offlineCache.ts` with `scan-drafts` and `scan-outbox` stores scoped by `workspaceId`.
   - Assign `StagedPhoto` a `crypto.randomUUID()` `id` and track `uploadStatus: "pending" | "uploaded" | "failed"` + `createdItemId` + `idempotencyKey`.
2. **iOS Safari 16.7MP Cap & Memory Hygiene (`P7B-PERF-01`):**
   - In `renderCroppedRotatedImage`, compute the inverse transform directly onto `outCanvas` (`<= maxDimension`), eliminating the full-res `rotCanvas`.
   - Enforce `MAX_CANVAS_AREA = 16_000_000` in `rotateImageFile90` and all canvas helpers; use `createImageBitmap(blob, { resizeWidth, resizeHeight, imageOrientation: "from-image" })`; zero canvases and close bitmaps in `finally`.
   - Cap `ScanAddPage` batch ingest concurrency at `2` and run `harmonizeCropPair` renders sequentially.
3. **Web Worker CV (`P7B-PERF-02`):**
   - Create `frontend/src/lib/vision.worker.ts` hosting shared morphology (`frontend/src/lib/vision/morphology.ts`), `O(N)` 256-bin histogram medians, and inlined 4-neighbor checks. Terminate/respawn worker on `withTimeout`.
   - In `GuidedCameraModal`, keep `activeShape`/`zoom`/`step` in refs so `captureCurrentFrame` is referentially stable and `setInterval`/`keydown` do not tear down on shape flicker.
4. **Portrait Aspect & Reticle Alignment (`P7B-PROD-01`):**
   - Size the sample canvas proportionally to `containerAspect` (e.g., `120×160` portrait, `160×120` landscape) and pass `containerAspect` to `evaluateFrameMetrics`.
   - Align `slab` target crop aspect to `3 / 4` and `note` to `16 / 9` (or `2 / 1`) in `GuidedCameraModal` and `PhotoCropRotateView`.
5. **Upload Security & Decomposition (`P7B-SEC-01..03`, `P7B-QUAL-01`):**
   - Remove the `<= 350_000` EXIF bypass in `normalizeImageFileForUpload`; strip EXIF/APP1 segments on all images.
   - Replace `image/*` with explicit raster MIME + magic-byte allowlist (rejecting `image/svg+xml`), enforce `10MB` and `4` Vision file limits, and sanitize `barcodeHint` (`maxLength={64}`).
   - Extract `useCameraStream`, `useScanDraftStore`, `usePhotoIntakePipeline`, `useVisionIdentify`, `PhotoStagingStrip`, `BatchCatalogBar`, and `ItemDetailsForm` from `ScanAddPage` & `GuidedCameraModal`.

## Risks / Trade-offs
- Web Worker bundling in Vite requires `?worker` or `new Worker(new URL('./vision.worker.ts', import.meta.url), { type: 'module' })` and a lightweight fallback or mock in Vitest jsdom environments.
