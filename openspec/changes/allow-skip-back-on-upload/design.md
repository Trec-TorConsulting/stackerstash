# Design

## Context

See `proposal.md` for motivation. In `frontend/src/pages/ScanAddPage.tsx`:
- `needsFrontBack` is currently `intakeSource === "UPLOAD" && (form.category === "COIN" || form.category === "PAPER")`.
- `missingRequiredSides` is `needsFrontBack && (!hasObverse || !hasReverse)`, which disables **Identify with AI** (`disabled={identifying || missingRequiredSides}`) and blocks `handleSave()` with an error banner.
- `canIdentifyFiles()` also checks `form.category === "COIN" || form.category === "SLAB" || form.category === "PAPER"` before auto-running AI identification after upload.
- Meanwhile, the backend `POST /api/v1/vision/identify` and `POST /api/v1/items/{id}/photos` endpoints already accept a single image with no two-sided requirement, and the guided camera flows (`GuidedCameraModal` on Web and `CaptureScreen` on Mobile) already provide a **Skip Back** button.

## Goals / Non-Goals

**Goals:**
- Provide parity with the guided camera's **Skip Back** affordance on the Web file upload flow.
- Keep the helpful two-sided nudge when a user uploads only one photo (since two sides improve identification accuracy), while allowing a single click on **Skip Back** to proceed immediately with AI identification and saving.
- Work consistently across all categories (`COIN`, `PAPER`, `SLAB`, `CARD`, `BAR`, `ROUND`, `FLIPPER`, `OTHER`).

**Non-Goals:**
- Changing backend `/vision/identify` or `/items` photo validation (the backend already supports 1-photo identification and item creation).
- Altering Native Mobile `CaptureScreen.tsx`, which already exposes **Skip Back** (`handleSkipReverse`) after picking a single photo from the library.

## Decisions

### 1. Explicit `skipBack` state in `ScanAddPage`
- Add `const [skipBack, setSkipBack] = useState(false);` in `ScanAddPage.tsx`.
- Compute `const missingRequiredSides = needsFrontBack && hasObverse && !hasReverse && !skipBack;` (and if a user only has `REVERSE` without `OBVERSE`, allow them to either relabel or skip as well: `needsFrontBack && (!hasObverse || !hasReverse) && !skipBack`).
- **Rationale**: Preserves the two-sided nudge for users who intend to upload both sides one at a time, while giving a clear, one-click escape hatch (**Skip Back**) that immediately unlocks **Identify with AI** and **Save** and triggers `runIdentify(files, intakeSource)`.

### 2. Reset `skipBack` on state transitions
- Reset `skipBack` to `false` when:
  - A `REVERSE` photo is added to `files`.
  - All staged `files` are cleared / removed (`files.length === 0`).
  - The form is reset after saving an item.

### 3. Actionable banner UI
- Replace the static warning banner when `missingRequiredSides` is true with a compact banner containing:
  - Message: `"Front photo staged. Add a Back (Reverse) photo for better accuracy, or skip back to continue."`
  - **Skip Back** button (`type="button"`) that sets `skipBack(true)`, clears any missing-sides error, and calls `void runIdentify(files, intakeSource)` if `!identifying && files.length > 0`.

## Risks / Trade-offs

- [Single-sided identification may have slightly lower accuracy for coins where the mint mark or denomination is on the reverse] → Keep the default prompt encouraging a Back photo before **Skip Back** is clicked, so users only skip when they don't have or don't need the back photo.
