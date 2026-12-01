## 1. Lock state machine (JS-first)

- [x] 1.1 Extract a pure TypeScript Guided lock helper (gates → progress advance/decay/reset/complete) under `mobile/src/` with Jest tests for empty-frame non-fire, motion reset, flicker tolerance, and lock-ready completion — verify `npx jest` on the new helper tests
- [x] 1.2 Replace the timer-only `setInterval` in `GuidedScanScreen.tsx` with the lock helper driven by analyzer samples; update guidance copy so countdown language only appears while lock-ready — verify scan UI tests and that empty mocked analyzer never auto-captures

## 2. On-device analysis & overlay

- [x] 2.1 Choose and wire an Expo SDK 58–compatible frame analysis path (Vision / Vision Camera / approved CameraView frame API) returning subject box, shape confidence, sharpness, and luma at ≥ ~8 Hz while Guided is on and focused — verify analyzer emits samples on device logs or a debug HUD
- [x] 2.2 Implement live smoothed subject overlay (circle/card/slab/note) aligned to the preview, amber→green with lock state, hidden when no subject — verify visually on iPhone in each shape mode
- [x] 2.3 Prefer outer card rectangles in Card mode (reject obvious inner panels) so framing matches full-face capture — verify with a Pokémon card that the overlay hugs the outer border

## 3. Hardware assist

- [x] 3.1 Bias focus/exposure toward the detected subject region when APIs allow; optional AF/AE lock near completion — verify stills are sharper on-subject than desk-focused controls
- [x] 3.2 Surface torch suggestion when subject luma is too low without auto-forcing torch on foil cards — verify guidance pill appears in a dark scene

## 4. Tests & docs

- [x] 4.1 Extend `mobile/src/__tests__/scan.test.tsx` for Guided non-fire on empty analyzer output and fire after sustained lock-ready samples — verify `npx jest src/__tests__/scan.test.tsx`
- [x] 4.2 Document rebuild requirements (`expo run:ios` / dev client) in `mobile/README.md` if new native modules are added — verify README section exists
- [ ] 4.3 Manual iOS pass (coin, Pokémon card, sports card, empty desk, shake, dark scene) then open PR via OpenSpec GitHub flow — verify checklist results noted in PR

## 5. OpenSpec hygiene

- [x] 5.1 Run `openspec validate --change native-subject-aware-guided-autosnap --strict` with zero errors before calling apply complete
