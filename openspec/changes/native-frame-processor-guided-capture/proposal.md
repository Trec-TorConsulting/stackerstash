# Proposal

## Why

Native Scan Capture still takes photos with a manual shutter and static corner brackets. The PWA already tracks a subject, turns the guide green, and auto-snaps when the item is centered, large enough, steady, and sharp. Native has the lock state machine and the saliency analyzer, but Expo `CameraView` cannot feed them a frame stream, so the phone never uses them. That is the gap that makes native image gathering worse than the PWA and worse than CoinSnap-style apps.

## What Changes

- Add a native frame-processor camera pipeline on iOS and Android that runs the existing geometric subject analyzer (coin, note, slab, card) on downscaled frames and drives the existing Guided lock.
- Show a live subject overlay on top of the corner brackets, soft-assist green plus haptic when gates pass, and subject-gated auto-snap (on by default, can be turned off). Manual shutter, torch, zoom, Front→Back, and library import stay.
- Pass the detected shape into Scan Review and the upload `shape_hint` instead of always sending `coin`.
- Point autofocus and exposure at the detected subject when the camera API allows it.
- Keep the vault photo as the normalized uncropped still. Server OpenCV cutout, deskew, and background removal stay authoritative. No on-device circular mask.
- Do not add a learned object detector. None in this repo, and no stock mobile detector, covers every catalog category this app scans.

## Capabilities

### New Capabilities

- None. Live detection, auto-snap, and native capture already have specs. This change removes the native "until a frame processor exists" carve-outs and implements those requirements.

### Modified Capabilities

- `guided-camera-capture`: Native Capture uses a frame stream for subject overlay, soft-assist, and auto-snap; corner brackets stay; no shape-mode pills; no on-green identify during preview; detected shape is passed to review.
- `native-mobile-client`: Replace the Expo `CameraView` soft-assist prohibition with the frame-processor viewfinder. Auto-shutter is subject-gated. Capture may call the lock and analyzer through the frame-processor bridge and must not poll stills.

## Impact

- **Mobile:** `CaptureScreen` leaves `expo-camera` `CameraView` for a frame-processor camera (`react-native-vision-camera`). `scan/assist/cameraMetrics.ts` and `guidedLock.ts` become the live path. Scan Review already maps `note` / `card` / `slab`; Capture stops hardcoding `shapeMode: 'coin'`. A dev-client rebuild is required. No backend or Helm change.
- **Specs in conflict today:** `native-mobile-client` already requires live detection and auto-shutter. `guided-camera-capture` forbids that on Expo `CameraView` until a frame processor exists, and forbids a dashed ring and assist imports. This change keeps the brackets and the ban on still-polling and on the dashed ring, and deletes the "not yet" carve-out.
- **Out of scope:** PWA camera, server cutout (`image_processing.py`), on-green Vision identify during native preview, a user-facing Coin/Note/Slab/Card switcher, and any YOLO, CoreML, ML Kit, or MobileNet detector.
