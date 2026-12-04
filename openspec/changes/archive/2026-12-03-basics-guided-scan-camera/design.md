# Design

## Context

Expo `CameraView` exposes still capture via `takePictureAsync` only — there is no cheap continuous frame stream. Soft-assist (~2.5 Hz) and Guided autosnap (~2 Hz) still loops competed with the manual shutter on the same session, causing long shutter latency. Live `syncAutoShape` morphing made the dashed reticle jump. Soft Scan-tab navigation left Intake Review or a mid-flow reverse step on the stack.

## Goals / Non-Goals

**Goals**

- Manual shutter feels immediate (no competing still analysis on the capture camera).
- Fixed circular coin reticle — no live morphing.
- Scan tab and post-save “Scan Next” always open a fresh Front (obverse) camera.
- Intake still receives `shapeMode: coin` (category editable on review).
- Preserve single-pass `normalizeImage` (Front advances immediately; Back normalizes before Intake).

**Non-Goals**

- PWA guided camera redesign (PWA soft-assist / worker CV remain as documented for web).
- Reintroducing Vision Camera / frame-processor Guided lock in this change.
- Server cutout / identify pipeline changes.

## Decisions

1. **Strip native still loops** — Delete soft-assist sampling, Guided autosnap sampling, on-green identify-during-preview, and live subject overlay from `GuidedScanScreen`. Keep torch, zoom, Front→Back shutter, library import.
2. **Fixed coin reticle** — Always render circular coin geometry; pass `shapeMode: 'coin'` into Intake.
3. **Fresh Scan entry** — Scan tab `tabPress` dispatches `CommonActions.reset` to `GuidedScan` with a new `resetToken`. Intake “Scan Next” uses `navigation.reset` the same way.
4. **Shutter path** — Obverse: capture → stage URI → advance to reverse without blocking normalize. Reverse: capture → `normalizeImage` both sides → navigate IntakeReview.

## Risks / Trade-offs

- **No live green/haptic assist on native** until a true frame pipeline exists — accepted for shutter reliability.
- **No auto shape morph** — users change category on Intake Review when scanning cards/notes/slabs.
- Soft-assist / autosnap helper modules may remain in the repo for PWA or future frame-processor work; they MUST NOT be wired into the native capture camera.

## Migration

No data migration. Native UX change only; ship with mobile app release.
