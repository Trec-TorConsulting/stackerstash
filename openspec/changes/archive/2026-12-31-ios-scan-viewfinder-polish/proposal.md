# Proposal: iOS Scan Viewfinder Polish

## Why

On the iOS mobile app's Scan screen (`CaptureScreen`), the live corner brackets and subject overlay jump erratically across the screen and flip between yellow and green without giving the user a stable target zone or clear readiness feedback. Meanwhile, up to five stacked floating pills above the shutter flicker at 10 Hz and shift vertically, and aggressive auto-zoom lurches mid-framing—leaving users unsure whether their item is in the right spot to take the photo.

## What Changes

- **Anchored Target Reticle with Outer Scrim**: Keep the 4 corner brackets anchored in the center of the viewfinder as a clear spatial target zone, framed by a subtle dimmed outer scrim, so users always know where to place and size the item.
- **Smoothed, Hysteresis-Gated Subject Indicator & 3-State Readiness**: Wire `prevSubjectBox` / `smoothedBox` EMA smoothing into the live preview, add presence and shape-mode hysteresis to prevent frame-to-frame flicker, animate overlay transitions smoothly with `Animated`, and show a clear 3-state visual readiness progression (Searching → Aligning with lock progress bar → Locked green).
- **Consolidated, Debounced Bottom-Assist Bar**: Debounce `guidanceText` updates (~700 ms hold except immediate transitions to Locked or error) so instructions don't flicker at 10 Hz, keep a single fixed-height guidance pill, fold the camera tilt indicator into a compact inline badge inside the reticle area (only prominent when tilted), and keep the `1x / 2x / 3x` zoom bar stationary above the shutter.
- **Gentler Auto-Zoom**: Increase dwell before auto-zooming (600–800 ms) and suppress auto-zoom once lock progress exceeds `0.25` so framing never lurches out from under a near-lock.

## Capabilities

### Modified Capabilities
- `guided-camera-capture`: Refine native iOS viewfinder reticle anchoring, smoothed overlay hysteresis, 3-state readiness progress, debounced guidance UI, and gentler auto-zoom dwell.
- `native-mobile-client`: Update native iOS `CaptureScreen` viewfinder overlay and bottom-assist layout requirements to use anchored target brackets with smoothed subject feedback and consolidated floating controls.

## Impact

- `mobile/src/screens/scan/CaptureScreen.tsx`
- `mobile/src/scan/camera/GuidedFrameCamera.tsx`
- `mobile/src/scan/assist/liveFrameAnalysis.ts`
- `mobile/src/scan/assist/guidedLock.ts`
- `mobile/src/scan/assist/captureZoom.ts`
- `mobile/src/__tests__/scan.test.tsx` and `mobile/src/scan/__tests__/assist/*.test.ts`
