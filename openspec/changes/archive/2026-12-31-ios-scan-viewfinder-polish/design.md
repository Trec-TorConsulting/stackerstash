# Design: iOS Scan Viewfinder Polish

## Architecture & UX Changes

### 1. Anchored Target Reticle + Dimmed Outer Scrim (`CaptureScreen.tsx`)
- Keep `camera-guide-brackets` **permanently centered** in `viewfinderContainer` (`searchGuideSize = SCREEN_WIDTH * 0.72`), surrounded by a subtle dark scrim (`rgba(0,0,0,0.32)`) outside the target box so the user has an unmistakable spatial target ("put the item inside these corners").
- Color-code the anchored brackets by 3 clear states:
  - **Searching** (no stable subject or not in zone): `#E2E8F0` (soft white/slate)
  - **Aligning** (subject detected & in target zone, `progress > 0`): `#F59E0B` (amber) with a smooth **lock-progress bar** directly beneath/inside the bottom edge of the reticle (`progress` `0 → 1`)
  - **Locked** (`lockReady || completed`): `#22C55E` (green) + haptic pulse

### 2. Smoothed, Hysteresis-Gated Subject Overlay (`GuidedFrameCamera.tsx`, `guidedLock.ts`, `CaptureScreen.tsx`)
- **Fix `prevSubjectBox` in `GuidedFrameCamera.tsx`**: Store `prevSubjectBoxRef` in `GuidedFrameCamera` and pass it into `analyzeDownsampledLuma` → `evaluateFrameMetrics`, resetting it when `active` becomes false.
- **Smooth `previewBox` in `guidedLock.ts`**: Add `smoothedPreviewBox: SubjectBox | null` to `GuidedLockState` (using `emaBox` with `alpha = 0.28` on `sample.previewBox ?? sample.box`), so the on-screen overlay is smoothed in the exact coordinate space used by `mapFrameBoxToView`.
- **Presence & Shape Hysteresis in `CaptureScreen.tsx`**:
  - Require `PRESENCE_SHOW_STREAK = 2` consecutive non-clipped detections before showing `subject-overlay`, and `PRESENCE_HIDE_STREAK = 3` consecutive misses before hiding it (while immediately clearing on step change / reset).
  - Require `SHAPE_HOLD_FRAMES = 4` consecutive frames of a new shape before switching `detectedShape` on obverse, preventing `999` ↔ `10` border-radius flicker.
  - Render `subject-overlay` with `Animated.View` (`Animated.timing` 90 ms) so position/size changes glide smoothly instead of snapping at 10 Hz, and keep `subject-overlay` subtle (`borderWidth: 1.5`, `opacity: 0.55`) inside the anchored brackets so it confirms detection without stealing focus from the anchored corners.

### 3. Consolidated, Debounced Bottom-Assist (`CaptureScreen.tsx`)
- **Debounced Guidance Pill**: Track `lastGuidanceUpdateRef` (`{ text, at }`). Hold any non-terminal guidance string for at least `700 ms` before replacing it, while allowing immediate updates for:
  - Lock ready / capturing (`Locked • Capturing…`, `Hold steady • Capturing…`)
  - Step transitions (`obverse` ↔ `reverse`)
  - Explicit errors (`errorMessage`)
- **Layout Stability**:
  - Keep `camera-level-pill` compact and positioned inside the top of `viewfinderContainer` (only highlighted amber when `!cameraLevel.isLevel`, subtle green/muted when level) so it never pushes `capture-guidance-pill` or `zoomControlBar` up and down.
  - Keep `live-cert-pill` and `nfc-slab-scan-btn` cleanly above/compact without shifting `zoomControlBar`.
  - Keep `capture-guidance-pill` fixed-min-height (`minHeight: 36`) right above `zoomControlBar`.

### 4. Gentler Auto-Zoom (`CaptureScreen.tsx`)
- Increase `applyAutoZoom` consecutive-frame dwell from `2–3` frames to `6` frames (~600 ms) for zoom-in (`4` frames for zoom-out when clipped).
- Suppress `applyAutoZoom` whenever `lockRef.current.progress > 0.25` (on both obverse and reverse) so auto-zoom never interrupts a user who is already steadying for a lock.
