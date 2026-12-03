# Proposal

## Why

On the native mobile Guided Scan screen, the Coin / Note / Slab / Card shape-mode pill row sits above the dashed alignment reticle and overlaps / intercepts taps meant for other controls, while switching modes remounts capture/guidance work and feels laggy. Users need a clear, fast viewfinder without a manual mode strip.

## What Changes

- **BREAKING (mobile UX):** Fully remove the Guided Scan **Shape Mode Switcher** section (horizontal Coin / Note / Slab / Card pills, wrapper, styles, and accessibility labels) from the native mobile scan UI.
- Stop requiring users to pick a reticle shape; derive shape for guidance, reticle geometry, and `shape_hint` from on-device subject detection (with a stable default when no subject is present).
- Eliminate mode-switch-driven remount / effect churn that makes pill taps feel slow.
- Ensure the dashed reticle and remaining top controls (torch, step badge, Auto-Snap) no longer compete with an overlapping mode strip for hit targets.
- Update mobile scan tests that assert presence of shape-mode pills or manual mode switching.
- Leave PWA guided camera behavior unchanged unless it shares the same pill UI (native-only scope).

## Capabilities

### New Capabilities

_(none)_

### Modified Capabilities

- `guided-camera-capture`: Remove requirements/scenarios that mandate user-selectable reticle shape modes and “switch shape mode” mismatch guidance; require auto-derived shape for reticle / lock / `shape_hint` without a mode switcher strip on native mobile.

## Impact

- **Mobile UI:** `mobile/src/screens/scan/GuidedScanScreen.tsx` (shape selector JSX/styles/state wiring).
- **Guidance pipeline:** `mobile/src/scan/guidedLock.ts`, `guidedPreviewAnalysis.ts`, and related capture effects that currently take explicit `ScanShapeMode` from user state — keep shape typing for detection, stop sourcing it from UI pills.
- **Intake handoff:** `IntakeReviewScreen` / navigation params that currently seed category from `shapeMode` — seed from detected/auto shape instead.
- **Tests:** `mobile/src/__tests__/scan.test.tsx` and any guided fixture tests that assume manual mode selection UI.
- **APIs:** No backend contract change; `shape_hint` continues to be sent when known.
- **Out of scope:** PWA web guided camera redesign, backend cutout algorithms, removing the dashed reticle itself.
