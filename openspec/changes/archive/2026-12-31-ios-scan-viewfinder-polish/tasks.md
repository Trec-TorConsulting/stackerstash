# Tasks: iOS Scan Viewfinder Polish

- [x] 1.1 Preserve `prevSubjectBox` across frames in `mobile/src/scan/assist/liveFrameAnalysis.ts` and `mobile/src/scan/camera/GuidedFrameCamera.tsx` so `smoothSubjectBox` operates across live frames.
- [x] 1.2 Add `smoothedPreviewBox` (`emaBox` over `sample.previewBox ?? sample.box`) to `GuidedLockState` in `mobile/src/scan/assist/guidedLock.ts`.
- [x] 2.1 Anchor `camera-guide-brackets` in the center of `viewfinderContainer` with a subtle outer scrim and 3-state color progression (Searching `#E2E8F0`, Aligning `#F59E0B`, Locked `#22C55E`) plus a live lock-progress bar in `mobile/src/screens/scan/CaptureScreen.tsx`.
- [x] 2.2 Add presence hysteresis, shape-mode hysteresis, and `Animated.View` smoothing to `subject-overlay` driven by `smoothedPreviewBox` in `mobile/src/screens/scan/CaptureScreen.tsx`.
- [x] 2.3 Debounce `guidanceText` (~700 ms hold for non-terminal cues), relocate `camera-level-pill` out of the bottom stack so bottom controls don't shift, and make `applyAutoZoom` gentler (6-frame zoom-in dwell, suppressed when `lock.progress > 0.25`) in `mobile/src/screens/scan/CaptureScreen.tsx`.
- [x] 3.1 Update and add unit/component tests in `mobile/src/scan/__tests__/assist/guidedLock.test.ts` and `mobile/src/__tests__/scan.test.tsx`, and run the mobile Jest test suite to verify all tests pass.
