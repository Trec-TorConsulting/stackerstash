# Tasks

## 1. Specular Hotspot Glare Detection & Gating (Mobile + Web)

- [x] 1.1 Implement contiguous specular hotspot computation (`hotspotFraction` via 4-connected clipped highlight component inside the inset subject ROI, alongside `glareFraction`) in `mobile/src/scan/assist/cameraMetrics.ts` and `frontend/src/lib/cameraMetrics.ts`, and verify unit tests confirm distributed metallic luster passes while localized hotspots >= 0.08 flag glare (`npm test` in `mobile/` and `frontend/`).
- [x] 1.2 Tighten `guidedLock.ts` (`glareMax: 0.22`, `hotspotMax: 0.08`, directional `"Tilt slightly to reduce glare"` guidance) and `frontend/src/lib/softAssistReadiness.ts` so localized specular hotspots withhold Auto-Snap without disabling the manual shutter; verify with updated `guidedLock.test.ts` and `softAssistReadiness.test.ts`.
- [x] 1.3 Wire hotspot glare propagation through `mobile/src/scan/assist/liveFrameAnalysis.ts` and `frontend/src/lib/vision.worker.ts` and verify live-frame unit tests pass.

## 2. Smart Low-Light Prompting, Auto-Torch Assist & Flash Mode (Mobile + Web)

- [x] 2.1 Raise dim-light threshold to `lumaMin: 0.22` with multi-frame hysteresis (`< 0.22` enter / `>= 0.28` exit) in `mobile/src/scan/assist/guidedLock.ts` and `frontend/src/lib/softAssistReadiness.ts`, verifying dark-scene torch suggestions and hysteresis transitions in unit tests.
- [x] 2.2 Wire `suggestTorch` UI emphasis, actionable `"Low light — turn on torch"` prompt, and Auto-Torch assist with anti-oscillation glare backoff (turns torch back off for that capture side if torch triggers `hotspotFraction >= 0.08` within 1.5s) in `mobile/src/screens/scan/CaptureScreen.tsx` and `frontend/src/components/GuidedCameraModal.tsx`; verify with `mobile/src/__tests__/scan.test.tsx` and `frontend/src/__tests__/guidedCameraGaps.test.tsx`.
- [x] 2.3 Add selectable still `flashMode` (`'off' | 'auto' | 'on'`, default `'off'`) to `mobile/src/scan/camera/GuidedFrameCamera.tsx` (`prepareSettings` and `capturePhotoToFile`) and `CaptureScreen.tsx` controls, and verify via `scan.test.tsx` that flash defaults to `'off'` and forwards selected mode on capture.

## 3. Web vs. Mobile Capture Parity

- [x] 3.1 Port `capturesAreSameSide` to `frontend/src/lib/sideDifference.ts` and integrate it into `frontend/src/components/GuidedCameraModal.tsx` on Back capture with a `1500ms` fail-open timeout; verify unit tests cover identical-side rejection, distinct-side pass, and timeout fail-open.
- [x] 3.2 Add post-capture localized glare evaluation and non-blocking retake warning banner on `mobile/src/screens/scan/ScanReviewScreen.tsx` (matching Web `ScanAddPage.tsx`), and verify with `mobile/src/__tests__/scan.test.tsx` that glared photos show the warning while still allowing Identify/Save.
- [x] 3.3 Reconcile client normalization caps to `2048px` (no upscaling `< 2048px`) across `mobile/src/scan/normalizeImage.ts`, `frontend/src/lib/imageUtils.ts`, and `frontend/src/components/GuidedCameraModal.tsx`, updating `imageUtils.test.ts` and mobile normalization tests to verify `2048px` bounds.

## 4. On-Device Edge Segmentation & YUV Chroma Upgrade

- [x] 4.1 Update `mobile/src/scan/camera/GuidedFrameCamera.tsx` worklet to downsample YUV chroma planes (`U`/`V`, handling both bi-planar NV12/NV21 and tri-planar YUV420p with safe luma-only fallback) alongside `Y` and feed chroma contrast into `mobile/src/scan/assist/liveFrameAnalysis.ts` and `cameraMetrics.ts`; verify with `orientAnalysisGrid.test.ts` and `liveFrameAnalysis.test.ts`.
- [x] 4.2 Define a shared `SubjectSegmenter` adapter interface and latency-bounded fallback orchestrator (`< 50ms` budget, auto-fallback after 3 slow/unavailable frames) in `mobile/src/scan/assist/segmenter.ts` and `frontend/src/lib/segmenter.ts`, with unit tests verifying mask-to-`SubjectBox` conversion and automatic fallback to Tier 1 geometric detection.
- [x] 4.3 Wire optional platform-native edge segmentation provider on native mobile (guarded runtime check for iOS Vision / Android ML Kit frame processor plugin with zero-crash fallback in Expo Go/Jest/Simulator) and optional lazy-loaded Web Worker edge segmenter in `frontend/src/lib/vision.worker.ts` (disabled on memory-constrained iOS Safari); verify both suites pass with mocked available and unavailable providers.

## 5. Cross-Platform Verification

- [x] 5.1 Run `npx tsc --noEmit && npm test` in `mobile/` and `npm run test:run && npm run build` in `frontend/` and verify all type checks, unit tests, and coverage thresholds pass with zero regressions.
