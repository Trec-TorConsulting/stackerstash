# Design

## Context

See `proposal.md` for motivation and scope. Currently:
- **Native mobile** (`GuidedFrameCamera.tsx` → `liveFrameAnalysis.ts` → `cameraMetrics.ts` → `guidedLock.ts` → `CaptureScreen.tsx`) processes a ~10 Hz `96×72` YUV **Y-plane only** grid in a `react-native-vision-camera` worklet, uses `glareMax: 0.70` and `lumaMin: 0.10`, hardcodes `flashMode: 'off'`, never wires `state.suggestTorch` to UI, and performs no post-capture glare evaluation on `ScanReviewScreen.tsx`.
- **Web / PWA** (`GuidedCameraModal.tsx` → `vision.worker.ts` → `cameraMetrics.ts` → `softAssistReadiness.ts`) runs RGBA + luma analysis in a Web Worker, evaluates post-capture glare on `ScanAddPage.tsx`, but lets localized glare pass green lock (`softAssistReadiness.ts`), lacks same-side Front/Back duplicate detection, and differs from the legacy `1600px` spec text (code already uses `2048px`).

## Goals / Non-Goals

**Goals:**
- Block Auto-Snap on localized specular hotspots that obscure coin dates, mintmarks, or slab labels while preserving tolerance for distributed silver/gold luster.
- Make low-light capture effortless via calibrated dim-room prompting, glare-safe Auto-Torch assist, and optional native still flash (`Off` default).
- Close Web vs. Mobile capture parity gaps (same-side duplicate check on Web, post-capture glare warnings on Mobile, unified `2048px` max edge and shared quality thresholds).
- Introduce a clean, pluggable on-device `SubjectSegmenter` abstraction that supports ML/edge foreground segmentation on native and web with deterministic chroma-aware geometric fallback.

**Non-Goals:**
- Server-side vision/LLM identification changes or backend cutout algorithm rewrites (server `image_processing.py` remains authoritative for final vault cropping).
- Mandatory multi-megabyte ML model downloads that block initial app launch, offline mode, or iOS Simulator testing.
- Adding a user-facing shape-mode switcher on native mobile (preserves the corner-bracket auto-detect UX).

## Decisions

### 1. Specular Hotspot Glare Metric (Mobile + Web)
- **Decision:** Compute two glare signals inside the detected subject ROI (inset 10% from outer rim to ignore table reflections):
  1. `glareFraction`: fraction of subject pixels with `luma >= 244` (and low chroma saturation when chroma/RGBA is available, distinguishing white specular blowout from bright yellow gold).
  2. `hotspotFraction`: area of the **largest 4-connected component** of clipped highlight pixels divided by subject area.
- **Gate thresholds:**
  - Block Auto-Snap (`exposure` gate fails) if `hotspotFraction >= 0.08` (an 8%+ contiguous whiteout blob on the face) OR `glareFraction >= 0.22` (down from `0.70` on mobile).
  - Emit directional guidance: `"Tilt slightly to reduce glare"` when glare fails exposure.
  - Keep manual shutter unblocked; run post-capture glare check on `ScanReviewScreen` (mobile) and `ScanAddPage` (web) to surface a non-blocking retake banner if the user manually snapped a glared photo.
- **Alternative considered:** Lowering `glareMax` on raw pixel ratio alone. Rejected because proof/bullion silver coins have distributed bright specular rims (~15%) that are still readable, whereas a 10% contiguous hotspot directly over a date or slab barcode ruins OCR and grading.

### 2. Calibrated Low-Light Detection, Auto-Torch Backoff & Selectable Flash
- **Decision:**
  - Raise `lumaMin` from `0.10` (~25/255) to `0.22` (~56/255) on subject ROI (with hysteresis: enter dim state at `< 0.22` for 4 consecutive frames, exit at `>= 0.28`) so typical dim rooms trigger `suggestTorch`.
  - Wire `suggestTorch` in `CaptureScreen.tsx` and `GuidedCameraModal.tsx` to pulse/highlight the torch button and show `"Low light — turn on torch"`.
  - Add an optional **Auto-Torch** toggle (off by default or persisted user preference; when enabled, turns torch on after sustained dim frames). **Anti-oscillation glare guard:** if enabling Auto-Torch causes `hotspotFraction >= 0.08` within 1.5s, turn torch back off and lock Auto-Torch out for the remainder of that capture side with guidance `"Torch caused glare — use angled room light"`.
  - Add a 3-state still `flashMode` pill (`Off` | `Auto` | `On`, default `Off`) on native `GuidedFrameCamera` passed to `photoOutput.prepareSettings` / `capturePhotoToFile` for matte banknotes and cards.
- **Alternative considered:** Defaulting still flash to `Auto`. Rejected because strobe flash perpendicular to coins in flips/slabs causes severe whiteout glare; continuous torch lets the live glare gate and user see reflections before shutter.

### 3. Web vs. Mobile Parity Alignment
- **Decision:**
  - Port `mobile/src/scan/sideDifference.ts` (`capturesAreSameSide` downsampled 32×32 luma normalized cross-correlation / SAD check) to `frontend/src/lib/sideDifference.ts` and invoke it in `GuidedCameraModal.tsx` on Back capture with a `1500ms` fail-open timeout.
  - Standardize `MAX_CAPTURE_DIM = 2048` across `mobile/src/scan/normalizeImage.ts`, `frontend/src/components/GuidedCameraModal.tsx`, and `frontend/src/lib/imageUtils.ts` (never upscaling `< 2048px`) and update specs to match.
  - Reuse the same glare (`hotspotFraction`, `glareFraction`), low-light (`lumaMin = 0.22`), and post-capture warning thresholds in both codebases.

### 4. On-Device Edge Segmentation with Chroma-Aware Geometric Fallback
- **Decision:** Introduce a two-tier `SubjectSegmenter` pipeline on both platforms:
  - **Tier 1 (Immediate universal baseline — Chroma-aware geometric detector):**
    - On native mobile (`GuidedFrameCamera.tsx`), downsample the YUV `U`/`V` chroma plane(s) alongside `Y` (e.g., `96×72` Y + `48×36` U/V) inside the existing `useFrameOutput` worklet and pass them to `analyzeDownsampledFrame`. This immediately gives mobile the color-contrast separation that Web already enjoys via RGBA without adding native binary weight.
  - **Tier 2 (On-device ML / Edge Segmentation provider):**
    - Define a minimal `SubjectSegmenter` interface returning `{ mask: Uint8Array; width: number; height: number; confidence: number; latencyMs: number } | null`.
    - **Native Mobile:** Implement an optional native frame-processor provider using platform-native zero-bundle APIs first — **iOS Vision (`VNGenerateForegroundInstanceMaskRequest` on iOS 17+)** and **Android ML Kit Subject Segmentation** (or quantized TFLite saliency model when configured via Expo config plugin) — throttled to ~5–10 Hz with a `50ms` per-frame latency budget.
    - **Web / PWA:** Implement an optional lazy-loaded Web Worker segmenter (e.g., quantized ONNX/WASM or MediaPipe Image Segmenter) gated behind capability/memory checks (disabled on low-memory iOS Safari tabs to preserve the 16.7MP canvas budget).
    - **Automatic Fallback:** If Tier 2 is unavailable, still initializing, returns low confidence, or exceeds `50ms` for 3 consecutive frames, transparently fall back to Tier 1 (chroma-aware geometric detector) and keep the exact same downstream `SubjectBox` / `guidedLock` contract.
- **Alternative considered:** Shipping a large custom YOLOv8-seg model bundled into both mobile and web apps. Rejected for v1 because it inflates app binary/PWA payload by 10–30 MB and adds training/dataset maintenance before leveraging zero-bundle OS segmentation (iOS Vision / Android ML Kit) and YUV chroma planes.

## Risks / Trade-offs

- **[Risk] Tighter glare gate frustrates users in unavoidable overhead lighting** → Mitigation: Manual shutter is never blocked, directional hint explains *how* to clear glare (`"Tilt slightly to reduce glare"`), and hotspot threshold (`0.08`) specifically avoids false positives on normal metallic luster.
- **[Risk] Native iOS Vision / Android ML Kit config plugin requires a native dev build (not Expo Go)** → Mitigation: Guard native module lookup with dynamic optional import + runtime availability check so Expo Go, Jest tests, and simulators cleanly run Tier 1 (YUV chroma + geometric) with zero crashes.
- **[Risk] YUV planar vs. semi-planar (NV12/NV21) chroma layout differences between iOS and Android in `react-native-vision-camera`** → Mitigation: Inspect `frame.getPlanes()` length (2 planes = bi-planar NV12/NV21 with interleaved UV; 3 planes = tri-planar YUV420p) and fall back to luma-only if chroma plane metadata is unexpected.
- **[Risk] Higher `2048px` cap increases upload payload slightly vs `1600px`** → Mitigation: Retain `0.83–0.92` JPEG/WebP compression (typically 250–600 KB), well within mobile upload budgets while preserving readable dates/serials after server cutout.
