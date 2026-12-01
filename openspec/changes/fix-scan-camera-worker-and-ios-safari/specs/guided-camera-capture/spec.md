## ADDED Requirements

### Requirement: Web Worker CV pipeline and iOS Safari 16.7MP canvas safety
The system SHALL execute `evaluateFrameMetrics` and `detectSubjectInRgba` inside a dedicated Web Worker with `Transferable` buffers, cap all canvases below 16,000,000 pixels, and release `ImageBitmap` and canvas backing stores in `finally` blocks.

#### Scenario: Live viewfinder and auto-crop run off the main thread
- **WHEN** `GuidedCameraModal` analyzes live frames or `ScanAddPage` runs `autoCropImageFile`
- **THEN** pixel processing runs in `vision.worker.ts` using `O(N)` histogram medians and inlined neighbor checks without blocking UI interactions

#### Scenario: High-resolution iPhone photo cropped or rotated without iOS Safari OOM
- **WHEN** a user crops or rotates a 24MP–48MP photo via `renderCroppedRotatedImage` or `rotateImageFile90`
- **THEN** single-pass inverse transforms keep canvas pixels under 16,000,000 and `finally` blocks zero canvases and close `ImageBitmap`s

### Requirement: Portrait aspect-ratio fidelity, camera lifecycle recovery, and capture locking
The system SHALL preserve 1:1 pixel aspect ratios in portrait mobile viewfinders, match `slab` (`3:4`) and `note` (`16:9`/`2:1`) crop outputs to their reticles, recover from `track.onended`/`visibilitychange`, and guard captures with synchronous refs and timeouts.

#### Scenario: Mobile portrait viewfinder classifies coins and crops slabs accurately
- **WHEN** a mobile user scans a round coin or vertical slab in portrait orientation
- **THEN** `evaluateFrameMetrics` receives `containerAspect` with square sample pixels so coins are not misclassified as notes, and `slab` crops output portrait `3:4` framing

#### Scenario: Camera backgrounding, stream collision, and takePhoto hang recovery
- **WHEN** the PWA returns from background, `takePhoto()` stalls >2.5s, or inline and guided cameras are toggled
- **THEN** only one camera stream is active, `visibilitychange`/`track.onended` cleanly re-acquires or offers retry, and `takePhoto` falls back to burst capture without post-close `onComplete` firing
