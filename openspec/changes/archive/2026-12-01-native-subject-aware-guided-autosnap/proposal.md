# Proposal

## Why

The native Scan “Guided” control (upper-right sparkles toggle) currently runs a **fixed countdown timer** (`~2.5s` front / `~4s` back) and fires the shutter with **no understanding** of whether a collectible is present, centered, sharp, or matching the selected shape mode. Specs already promise live subject bounding boxes, sharpness/lighting guidance, and lock-based auto-snap, but the Expo iOS client does not implement them. Now that Stackers Stash runs as a **native iOS** app with full camera hardware control, Guided mode can become a true subject-aware capture assistant instead of a timer.

## What Changes

- Replace timer-only Guided auto-snap with a **subject-aware lock pipeline** on native mobile: detect the collectible in-frame, verify shape-mode fit, steadiness, sharpness, and basic exposure/glare, then advance lock progress only while gates pass.
- Render a live smoothed subject overlay (circle / card rect / note rect / slab) that tracks the item and turns green when lock-ready.
- Keep manual shutter as the always-available override; Guided remains opt-in via the existing upper-right control (or equivalent).
- Use native iOS camera affordances where valuable: continuous focus/exposure toward the subject, optional AF/AE lock while locked, torch suggestion when underexposed—not just JS timers over a preview texture.
- Align native behavior with `guided-camera-capture` / `native-mobile-client` requirements that today are only partially true on device.

## Capabilities

### New Capabilities

- (none)

### Modified Capabilities

- `guided-camera-capture`: Tighten Guided auto-snap so lock progress requires real subject detection and quality gates (not elapsed time alone), and require native clients to surface live subject overlays.
- `native-mobile-client`: Require native viewfinder subject tracking, quality-gated auto-shutter, and hardware-assisted focus/exposure behavior during Guided mode.

## Impact

- Mobile: `mobile/src/screens/scan/GuidedScanScreen.tsx`, navigation/tests; likely new scan vision helpers and/or Expo config plugin / Vision Camera (or Vision framework bridge) for on-device rectangle/circle analysis.
- Native rebuild: development client / `expo run:ios` required if new native modules are introduced (Expo Go may be insufficient).
- Backend cutout quality remains separate (`harden-trading-card-rect-cutouts`); better on-device framing reduces bad uploads but does not replace server cutout hardening.
- PWA guided capture can stay as-is in this change unless shared algorithms are extracted; primary target is the native iOS client Tobey is using now.
