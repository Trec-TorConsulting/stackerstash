# Design

## Context

See proposal.md — Why. Observed native behavior in `GuidedScanScreen`: the Sparkles “Guided” toggle starts a `setInterval` that increments `stabilityProgress` for 25 or 40 ticks (100ms each) and then calls `handleCapture()` with **zero frame analysis**. Specs already describe live overlays and lock-based auto-snap (historically implemented more fully in the PWA). The app is Expo SDK 58 + `expo-camera` `CameraView` on a real iOS device, so we can use native Vision / camera controls instead of browser `getUserMedia` limits.

## Goals / Non-Goals

**Goals:**
- Make Guided mean “snap when the **item** is ready,” not “snap after N seconds.”
- Show live subject feedback that builds user trust.
- Prefer on-device analysis at interactive rates (≥ ~8–12 Hz evaluation) without blocking the UI thread.
- Keep manual shutter and opt-in Guided UX.

**Non-Goals:**
- Server cutout hardening (separate change).
- Full Card-vs-Coin auto-classification v1 (mode remains user-selected; mismatch only guides).
- Cloud vision during preview (latency + cost; still capture may continue to call `/vision/identify` after intake as today).
- Android parity in the first ship if iOS lands first — design for shared JS API, implement iOS first if native modules differ.

## Decisions

### 1. Architecture: preview analysis pipeline → lock state machine → still capture

```mermaid
flowchart LR
  preview[CameraPreviewFrames] --> analyze[OnDeviceAnalyzer]
  analyze --> gates[QualityGates]
  gates --> lock[LockProgressState]
  lock -->|complete| still[takePictureAsync]
  lock -->|fail/reset| guidance[GuidancePill_Overlay]
  user[ManualShutter] --> still
```

**Lock gates (all required to advance):**
1. **Presence** — a subject contour/rect/circle exists.
2. **Shape fit** — geometry matches active mode (`coin`≈circular; `card`≈0.64–0.78 aspect; `note`≈wide; `slab`≈tall rect).
3. **Framing** — subject center inside reticle; coverage within min/max fill (not tiny, not clipped).
4. **Sharpness** — Laplacian/variance or native focus score above threshold.
5. **Steadiness** — IoU / center delta vs previous smoothed box within tolerance for consecutive ticks.
6. **Exposure/glare** — mean luma in band; reject severe clipped specular over majority of subject.

Progress advances only while gates pass; decays on soft fails; hard-resets on loss of subject or large motion. Completion window ≈ **300–500ms of continuous lock-ready samples** (matches existing native-mobile “300ms” language), **not** 2.5–4s blind timers.

### 2. On-device analyzer: Vision-first on iOS, JS fallback only for scaffolding

- **Decision**: Prefer Apple **Vision** rectangle / contour detection (and simple circle fitting for coin mode) via a thin native module or `react-native-vision-camera` frame processor plugin, fed from the camera stream. Expose a small TS API: `analyzeFrame() → { shape, box, confidence, sharpness, luma }`.
- **Why not keep timer + hope**: User already observed the failure; specs require subject understanding.
- **Why not sample `takePictureAsync` every 200ms**: Burns shutter pipeline, heats device, feels laggy.
- **Why not port PWA canvas saliency 1:1**: Works as interim JS prototype on downscaled frames if we can obtain pixels, but iOS Vision rectangle detection is more accurate for cards and aligns with “more control over the camera.”
- **Expo constraint**: New native code ⇒ custom dev client (`expo run:ios`), document in `mobile/README.md`. Evaluate Expo Camera frame callbacks / config plugins against Vision Camera; pick the path that preserves existing auth/navigation stack with least churn.

### 3. Overlay + guidance UX

- Draw smoothed overlay (EMA / One Euro filter on box corners) in SVG or absolute `View` matching preview letterboxing.
- Amber while acquiring; green when lock-ready; hide when no subject.
- Guidance copy examples: “Place card in frame”, “Hold steady”, “Too dark — enable torch”, “Switch to Coin mode?” — never “Auto-snap in 3s” unless lock is already green and counting the short ready window.
- Keep Sparkles as Guided toggle; active state = analyzer running.

### 4. Hardware assist

- When a box exists, set focus/exposure point of interest to box center (`CameraView` focus APIs or native AVFoundation).
- Optional brief AF/AE lock when progress > ~80% to freeze exposure before still.
- Suggest torch when subject luma too low; do not force torch on automatically (glare risk on foil TCG).

### 5. Card-specific care (complements server cutout fix)

- Analyzer must prefer **outer** card rectangle (largest high-confidence rect near reticle), same failure mode as server inner-panel lock.
- Framing gate requires nearly full card in reticle so server receives complete faces.

### 6. Testing strategy

- Unit-test lock state machine with synthetic gate sequences (pure TS).
- Mock analyzer in Jest for GuidedScanScreen (no timer fire on empty frames; fire after N lock-ready ticks).
- Manual iOS checklist: coin, Pokémon card, football card, empty desk, motion shake, dark room.

## Risks / Trade-offs

- [Native module / Vision Camera migration cost] → Mitigation: phase 1 lock state machine + stub analyzer (still better UX if stub refuses empty frames); phase 2 wire Vision.
- [CPU/thermal on older iPhones] → Mitigation: throttle to 10Hz; downscale to ~320–480px analysis size; pause analyzer when tab unfocused (already have `useIsFocused`).
- [Foil glare false negatives] → Mitigation: glare gate soft-fails progress instead of hard permanent block; manual shutter always works.
- [Divergence from PWA] → Acceptable short-term; extract shared gate constants later if desired.

## Migration Plan

1. Land OpenSpec → implement on feature branch → PR → merge.
2. Ship via TestFlight / local `expo run:ios` rebuild (required if native deps change).
3. No backend deploy required for Guided alone.

## Open Questions

- Exact native stack (Expo Camera frame processor vs Vision Camera) can be finalized at apply time after reading current Expo 58 camera frame APIs — choice must still satisfy the subject-aware gates above.
