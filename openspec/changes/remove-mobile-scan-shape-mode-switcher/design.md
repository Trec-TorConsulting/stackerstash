# Design

## Context

See proposal.md — Why. Native Guided Scan (`GuidedScanScreen.tsx`) renders a horizontal Shape Mode Switcher (`shapeSelectorWrapper` / Coin·Note·Slab·Card pills) above a dashed `reticle`. Manual `shapeMode` state drives reticle geometry, guided lock gates (`advanceGuidedLock(..., shapeMode)`), soft-assist analysis, navigation params into `IntakeReviewScreen`, and appears in capture `useEffect` dependency arrays — so tapping a pill both overlaps nearby controls and can feel slow.

## Goals / Non-Goals

**Goals:**
- Delete the entire shape-mode switcher UI surface and its styles.
- Source shape for reticle / lock / `shape_hint` from existing on-device detection (`detectedShape` / subject box), with a stable coin default when unknown.
- Keep camera session, torch, step badge, Auto-Snap, dashed reticle, and Front→Back flow intact and immediately responsive.
- Update specs/tests so “switch shape mode” is no longer a user action.

**Non-Goals:**
- Redesigning PWA guided camera chrome.
- Removing guided lock, soft-assist, or the dashed reticle itself.
- Changing backend cutout or identify APIs beyond continuing to send `shape_hint` when known.

## Decisions

1. **Auto-derived shape instead of user pills**  
   Keep internal `ScanShapeMode` as a detection result (or map from `cameraMetrics.detectedShape`), not as React UI state toggled by pills. Prefer updating a ref when detection changes so camera/`useEffect` capture pipelines do not remount on every shape flip.  
   _Alternatives considered:_ Keep pills but fix z-index only (rejected — user asked for full deep remove); hard-code coin-only reticle forever (rejected — cards/notes still need adaptive geometry).

2. **Default geometry = coin circle**  
   When no subject is detected, keep today’s default circular reticle so empty-frame UX stays familiar.

3. **Intake category seeding**  
   Pass auto-derived `shapeMode` (or equivalent `shape_hint`) into review/navigation the same way today’s param does, so `IntakeReviewScreen` category/isGraded defaults keep working without UI selection.

4. **Native-only UI deletion**  
   Scope file edits to `mobile/`; leave web guided camera alone unless it shares this pill strip (it does not in the current RN screen).

## Risks / Trade-offs

- **[Wrong auto shape briefly]** → Mitigation: retain shape-confidence gates in guided lock; allow manual shutter; show reframe hint instead of mode-switch hint.
- **[Tests assert pills]** → Mitigation: rewrite `scan.test.tsx` assertions to prove pills are absent and auto-shape still drives `shape_hint`.
- **[Regressed card/slab framing]** → Mitigation: keep aspect-based reticle mapping from existing `shapeAspectOk` / `detectedShape` logic; cover with device fixture tests.

## Migration Plan

1. Ship mobile app build with pills removed and auto-shape wired.
2. No server migration; clients that omit pills remain API-compatible.
3. Rollback = revert the mobile commit / re-release prior app binary.

## Open Questions

_(none — scope and approach are fixed by the user request to fully remove the mode section.)_
