# Proposal

## Why

Stacker Stash's guided camera capture pipeline is already strong (~8/10), but four concrete gaps hold it back from a 9+ experience for numismatic, slab, bullion, and trading-card collectors:
1. **Glare passes through auto-snap and review:** Mobile `guidedLock.ts` allows up to `70%` specular blowout (`glareMax: 0.70`), web soft-assist does not block green lock on localized specular hotspots, and mobile `ScanReviewScreen` lacks post-capture glare warnings.
2. **Low-light & flash/torch UX is passive:** Mobile hardcodes `flashMode: 'off'`, only sets `suggestTorch` below `lumaMin: 0.10` (~25/255, nearly pitch black), and `CaptureScreen` does not surface `suggestTorch` as an actionable prompt or auto-torch assist.
3. **Web vs. Mobile capture parity gaps:** Web lacks same-side Front/Back duplicate detection and unified framing/normalization parity with mobile (`2048px` vs legacy `1600px` spec), while mobile lacks web's post-capture glare evaluation and RGBA/chroma signal during live detection.
4. **Luma-only geometric segmentation struggles on busy or reflective surfaces:** Mobile live detection discards YUV chroma planes and relies solely on `96×72` grayscale heuristics, leaving room for chroma-aware segmentation and an on-device ML/edge segmentation layer with deterministic geometric fallback.

## What Changes

- **No-Glare Gate & Specular Hotspot Localization (Mobile + Web):**
  - Replace coarse whole-subject luma blowout checks with **localized specular hotspot detection** (contiguous clipped highlight cluster ratio + subject-scoped highlight fraction) so shiny silver luster is tolerated while date/label-obscuring hotspots block Auto-Snap and trigger directional guidance (`"Tilt slightly to reduce glare"`).
  - Tighten mobile `guidedLock.ts` glare threshold (from `0.70` down to a calibrated hotspot + total glare gate) and align web `softAssistReadiness.ts` so severe localized glare holds Auto-Snap without disabling the manual shutter.
  - Add post-capture glare and clipped-edge evaluation on mobile `ScanReviewScreen` (matching web `ScanAddPage`) with a non-blocking retake prompt.
- **Smart Low-Light, Torch & Flash Controls (Mobile + Web):**
  - Raise low-light detection threshold from near-black (`0.10`) to a realistic dim-room floor (~`0.22` subject luma) with hysteresis.
  - Wire `suggestTorch` in mobile `CaptureScreen` and web `GuidedCameraModal` to highlight the torch control, display an actionable low-light prompt (`"Low light — turn on torch"`), and support an optional **Auto-Torch** assist mode (preferring continuous torch over harsh strobe flash on reflective collectibles, with user override and automatic off-guard if torch induces glare).
  - Support selectable still flash mode (`Off` default / `Auto` / `On`) on native `GuidedFrameCamera` for non-reflective paper notes and matte cards, while keeping `Off` as the default to prevent specular hotspots on coins and slabs.
- **Web vs. Mobile Capture Parity:**
  - Port `capturesAreSameSide` duplicate-side detection to Web `GuidedCameraModal` so flipping a coin/card on PWA catches accidental double-front captures just like mobile.
  - Standardize capture normalization bounds at `2048px` longest edge across Mobile (`normalizeImage.ts`) and Web (`GuidedCameraModal.tsx` / `imageUtils.ts`) so fine mintmarks, serial numbers, and cert barcodes survive cutout and OCR, reconciling the older `1600px` spec.
  - Align shared capture quality thresholds (glare, low-light, sharpness, steady lock) across `mobile/src/scan/assist/*` and `frontend/src/lib/*`.
- **On-Device ML / Edge Segmentation with Chroma-Aware Geometric Fallback:**
  - Introduce a pluggable on-device `SubjectSegmenter` abstraction on both native mobile and web:
    - **Native Mobile:** Upgrade the Vision Camera frame pipeline to extract downsampled **YUV chroma (`U`/`V`) alongside luma (`Y`)** for immediate color-contrast separation on textured desks, and add an on-device edge segmentation provider (iOS Apple Vision foreground instance mask / CoreML or TFLite quantized segmentation; Android ML Kit Subject Segmentation / TFLite) running off the JS thread with bounded latency (<50ms) and automatic fallback to the chroma-enhanced geometric detector when unavailable (e.g., older OS, simulator, or thermal throttle).
    - **Web / PWA:** Add an optional lazy-loaded Web Worker edge segmentation backend (quantized ONNX/WASM or MediaPipe Image Segmenter) behind the same `SubjectSegmenter` interface, transparently falling back to the existing RGBA Web Worker morphological detector on constrained devices or iOS Safari memory limits.

## Capabilities

### New Capabilities
<!-- None — all behaviors extend existing capture and mobile client specifications. -->

### Modified Capabilities
- `guided-camera-capture`: Tighten live and post-capture glare gating with specular hotspot localization, add smart low-light torch prompting / auto-torch / selectable flash mode, add Web same-side duplicate detection and `2048px` normalization parity, and define on-device ML/edge subject segmentation with chroma-aware geometric fallback.
- `native-mobile-client`: Update native viewfinder requirements to support YUV chroma + optional on-device ML subject segmentation (preserving geometric fallback), smart torch/flash controls, post-capture glare warnings on `ScanReviewScreen`, and `2048px` normalization bounds.

## Impact

- **Mobile (`mobile/src/scan/`, `mobile/src/screens/scan/`):**
  - `mobile/src/scan/camera/GuidedFrameCamera.tsx` (YUV chroma extraction, selectable `flashMode`, optional native frame-processor segmentation hook)
  - `mobile/src/scan/assist/cameraMetrics.ts`, `liveFrameAnalysis.ts`, `guidedLock.ts`, `segmenter.ts` (hotspot glare detection, calibrated low-light hysteresis, chroma-aware & edge-model segmentation adapter)
  - `mobile/src/screens/scan/CaptureScreen.tsx` (torch suggestion banner/pulse, auto-torch assist, flash mode toggle, glare guidance)
  - `mobile/src/screens/scan/ScanReviewScreen.tsx` (post-capture glare/clipped-edge warning banner + retake CTA)
  - Native config/plugins if adopting iOS Vision / Android ML Kit or TFLite frame processor plugin (guarded for Expo CNG / dev-build compatibility).
- **Frontend (`frontend/src/lib/`, `frontend/src/components/`):**
  - `frontend/src/lib/cameraMetrics.ts`, `softAssistReadiness.ts`, `sideDifference.ts`, `vision.worker.ts`, `imageUtils.ts`
  - `frontend/src/components/GuidedCameraModal.tsx` (hotspot glare gate, low-light torch prompt, same-side duplicate check, `2048px` cap, optional worker edge segmenter)
- **Tests:**
  - `mobile/src/scan/__tests__/**`, `mobile/src/__tests__/scan.test.tsx`
  - `frontend/src/__tests__/cameraMetrics.test.ts`, `softAssistReadiness.test.ts`, `guidedCameraGaps.test.tsx`, `scanCameraHardening.test.tsx`
