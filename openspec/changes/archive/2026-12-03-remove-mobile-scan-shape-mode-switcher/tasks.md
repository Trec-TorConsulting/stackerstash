# Tasks

## 1. Remove shape-mode switcher UI

- [x] 1.1 Delete the Guided Scan Shape Mode Switcher block (`shapeSelectorWrapper` / Coin·Note·Slab·Card pills) and related styles/icons-only-used-by-pills from `mobile/src/screens/scan/GuidedScanScreen.tsx`; verify the screen renders without that strip and torch / step badge / Auto-Snap remain reachable above the dashed reticle
- [x] 1.2 Remove user-controlled `useState` shape-mode toggling from the screen; wire reticle geometry + guided lock + soft-assist from auto-derived shape (ref-friendly) with coin default when undetected; verify changing detected shape does not remount `CameraView` and capture effects no longer depend on pill state

## 2. Intake handoff and copy

- [x] 2.1 Update navigation / review seeding so `IntakeReviewScreen` category and graded defaults still come from auto-derived `shapeMode` / `shape_hint` (not pill selection); verify a card-like detection still seeds CARD and a coin default still seeds COIN
- [x] 2.2 Replace any “switch shape mode” advisory copy with reframe-oriented guidance; verify no user-visible string asks to switch Coin/Note/Slab/Card modes

## 3. Tests and verification

- [x] 3.1 Update `mobile/src/__tests__/scan.test.tsx` (and related guided tests) so they assert the shape-mode pills are absent, auto-shape / `shape_hint` behavior still works, and Guided lock scenarios do not require manual mode taps; verify with the mobile Jest suite for scan/guided tests
- [x] 3.2 Run targeted mobile scan/guided tests and a quick device or simulator smoke of Guided Scan (open camera, confirm no mode strip, torch/Auto-Snap tappable, capture Front→Back still works); verify tests pass and smoke checklist is recorded in the PR

## Workflow follow-up

- Open a feature branch PR (`branch -> commit -> push -> PR -> merge`) after implementation.
- Archive this change and sync the `guided-camera-capture` delta after the mobile fix is merged.

## Smoke checklist (device / simulator — record in PR)

- Open Guided Scan — no Coin/Note/Slab/Card pill strip above reticle
- Torch and Auto-Snap remain tappable in the top bar
- Empty frame shows circular coin reticle by default
- Card/portrait subject adapts reticle without manual mode taps
- Manual shutter Front → Back still completes into Intake Review
