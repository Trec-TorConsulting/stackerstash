# Design

## Context

See proposal.md — Why. Native Scan Capture now has to leave Expo `CameraView`, which cannot supply a frame stream. The geometric analyzer (`cameraMetrics.ts`) and Guided lock (`guidedLock.ts`) already classify coin, note, slab, and card and already gate auto-snap. Server cutout stays authoritative.

## Goals / Non-Goals

**Goals:**

- Feed those pure analyzers from a real camera frame stream on iOS and Android.
- Show a subject overlay, green soft-assist, and optional auto-snap without polling stills.
- Point autofocus and auto-exposure at the subject.
- Pass the detected shape into Scan Review so upload `shape_hint` follows it.

**Non-Goals:**

- A learned detector, on-device cutout, on-green identify during preview, PWA camera changes, or server OpenCV changes.

## Decisions

### 1. Vision Camera frame output, luma only

Use `react-native-vision-camera` v5 `useFrameOutput` at a small YUV resolution with `dropFramesWhileBusy`. The worklet downsamples the luma plane to 96×72, then counter-rotates that grid to the preview orientation and mirrors it when the preview is mirrored, before the hop to JS at about 10 Hz. A portrait phone therefore analyzes a 3:4 grid. `analyzeDownsampledLuma` passes that grid’s aspect into the geometric classifier and runs `advanceGuidedLock`. The lock box is rescaled into physical pixels so a circle, card, slab, and note match the Guided lock gates. When that box covers most of the frame, the classifier keeps the brighter compact core so a card on a lit mat is not labeled a coin. The on-screen overlay stays in upright frame coordinates and is drawn with the preview’s aspect-fill crop using that same aspect. Autofocus uses that same mapped point. The session uses the back camera, and the front camera only when the back camera is absent, so a missing lens does not throw. Output orientation follows the locked portrait interface. Physical-device orientation is not used, because that listener throws when the accelerometer is unavailable and this app does not rotate. Still capture is one `capturePhotoToFile` call, not a second still loop.

Alternatives considered: staying on Expo `CameraView` (no frame API), polling `takePictureAsync` (forbidden by the current spec and too hot), and a YOLO/ML Kit detector (no model covers every stash category).

### 2. Shape is detected, not selected

There is no Coin/Note/Slab/Card switcher. The detected geometric class is the lock mode and the `shapeMode` sent to Scan Review. Review already maps `note` → `PAPER`, `card` → `CARD`, `slab` → `SLAB`, and `computeShapeHint` turns that category into the upload hint. Coins and rounds share the coin class. Bars, flippers, and Other stay user-editable on review.

### 3. Auto-snap is on by default and can be turned off

Soft-assist (green brackets and one haptic when the lock is ready) runs either way. Auto-snap fires only when the lock completes and the toggle is on. After the front photo, auto-snap waits about four seconds, ignores the turning item and any hand in the frame, and requires the back subject to match the front shape. The manual shutter always works. Downsampled luma sharpness under-scores smooth paper and glossy cards versus coin rims, and soft-only optical zoom is coin-shaped only, so Guided lock uses shape-aware sharpness floors (note 0.28, card 0.32, coin 0.40) so notes and cards can go green at 1x.

### 4. Focus and exposure

When a subject box exists, `focusTo` is called with metering modes `AE` and `AF` at the box center, throttled so it does not fight the user. Failure to meter does not block the shutter.

### 5. Auto zoom

The capture camera starts at 1x. When a centered subject stays too small to fill the frame, the camera eases to 2x. Softness alone only drives zoom for near-square coin-like boxes; wide notes and tall cards stay at the current zoom so 2x does not clip the long edge and fight zoom-out. It uses 3x only when the subject is still tiny at 2x. It eases back out only when the subject is cut off. When a coin already fills the brackets and is still soft, zoom stays put and the guide tells the user to move back, because zooming out does not sharpen a coin that is inside the close-focus limit. A tap on 1x, 2x, or 3x pins that preset for the rest of the scan so the automatic zoom does not fight the user. A new scan clears the pin.

## Risks / Trade-offs

- [Vision Camera 5 is tested upstream on React Native 0.85; this app is on 0.88] → Mitigation: pin the installed 5.2.5 release, typecheck the camera module, and verify on a dev-client rebuild before store submission.
- [Luma-only frames miss color cues the PWA uses] → Mitigation: the existing saliency path already runs on luma; color remains available to the server still.
- [Thermal cost of a frame callback] → Mitigation: 320×240 analysis stream, 96×72 JS grid, 10 Hz cap, drop frames while busy.

## Migration Plan

1. Ship the JS and native dependency on a branch, then PR.
2. Rebuild the dev client (`expo run:ios` / `expo run:android`). Expo Go will not load this native module.
3. No backend or Helm deploy.

## Open Questions

None that change the approach. Android shares the same `GuidedFrameCamera` / Vision Camera `useFrameOutput` TypeScript path as iOS (`app.json` declares the `CAMERA` permission; `expo run:android` builds the native client). Physical Android device confirmation of AE/AF and green lock is deferred until an Android handset is available — that is a verification step, not an open design choice.
