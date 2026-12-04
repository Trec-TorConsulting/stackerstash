# Design

## Context

Basics camera already removed still-sample soft-assist from `GuidedScanScreen`. Remaining UX debt: dashed circular reticle + Guided branding + `scan/` helpers still adjacent to capture.

## Decisions

1. **Framing chrome = Option B** — four L-shaped corner brackets inside a transparent square guide region; no `borderStyle: 'dashed'`, no pulse animation on a ring.
2. **Screens** — `CaptureScreen` (route `Capture`) and `ScanReviewScreen` (route `ScanReview`).
3. **Package layout**
   - `mobile/src/scan/normalizeImage.ts` — capture normalize (used by Capture)
   - `mobile/src/scan/identifyMerge.ts` — review identify merge (used by ScanReview)
   - `mobile/src/scan/assist/*` — analyzer/lock/soft-assist/metrics (tests may import; Capture MUST NOT)
4. **Navigation** — Scan tab reset and Scan Next target `Capture` with `resetToken`.
5. **Category** — still pass `shapeMode: 'coin'`; editable on ScanReview.

## Risks

- Large test rename churn — update assertions in one pass.
- `mobile/ios` may be locally generated; ATS edits need `app.json`/docs note if Info.plist is untracked.
