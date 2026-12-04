# Proposal

## Why

Native Guided Scan became unusable: soft-assist and Guided autosnap sampled the camera via competing `takePictureAsync` loops (Expo has no cheap frame stream), so shutter felt like a long-press; live auto-shape morphing made the dashed reticle jump; tapping Scan often left the user on Intake Review or a mid-flow reverse step instead of a fresh camera.

## What Changes

- **BREAKING (mobile UX):** Remove live soft-assist still sampling, Guided autosnap still sampling, on-green identify-during-preview, and live reticle shape morphing from native Guided Scan.
- Always open a **fresh** Guided Scan camera when the Scan tab is pressed (reset nested stack) and when “Scan Next” completes after save.
- Keep a **fixed circular coin reticle**, torch, zoom, Front→Back manual shutter, library import, and Intake Review handoff (`shapeMode: coin`; category editable on review).
- Preserve single-pass image normalize on the shutter path (Front advances immediately; Back normalizes before Intake).

## Capabilities

### New Capabilities

_(none)_

### Modified Capabilities

- `guided-camera-capture`: Native mobile basics capture loop — preview + fixed reticle + manual shutter; no competing still analysis on the capture camera.

## Impact

- **Mobile:** `GuidedScanScreen.tsx`, `RootNavigator.tsx` Scan tab listeners, Intake “Scan Next” reset, scan tests.
- **Out of scope:** PWA guided camera redesign; future Vision Camera / frame-processor Guided lock.
