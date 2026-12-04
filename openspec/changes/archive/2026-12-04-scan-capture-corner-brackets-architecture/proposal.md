# Proposal

## Why

After stripping competing still loops, Scan still presented a pulsing dashed circular reticle — CV cosplay without detection — and kept Guided* naming / a flat `scan/` package that mixes capture with unused assist helpers. Product direction is Capture → Review → Save with quiet corner-bracket framing only.

## What Changes

- Replace the dashed/pulsing coin ring with **soft corner brackets** only (no dashed border, no pulse morph).
- Rename Guided Scan → **Capture** and Intake Review → **Scan Review** (routes, screens, UI copy).
- Split packages: Capture must not import assist/CV helpers; move soft-assist/autosnap/metrics into `scan/assist/` for a future Vision Camera path; keep review helpers (`identifyMerge`) and capture normalize util on the hot path only.
- Preserve Front→Back shutter, torch, zoom, library import, Scan-tab / Scan Next fresh reset, and `shapeMode: coin` into review.

## Capabilities

### Modified Capabilities

- `guided-camera-capture`: Native capture chrome is corner brackets; Capture/Review architecture; no live assist on Expo CameraView.
- `native-mobile-client`: Align native Scan naming and viewfinder contracts with Capture basics (no soft-assist still loops / dashed lock ring).

## Impact

- **Mobile:** `screens/scan/*`, `navigation/RootNavigator`, `src/scan/*` layout, scan tests, README.
- **Out of scope:** Vision Camera frame processor; PWA guided camera; Native IAP (separate change).
