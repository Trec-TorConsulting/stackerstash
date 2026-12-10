# Tasks

## 1. Web Upload Skip Back Flow (`ScanAddPage`)

- [x] 1.1 Add `skipBack` state in `frontend/src/pages/ScanAddPage.tsx`, update `missingRequiredSides` so it clears when `skipBack` is true, and reset `skipBack` when a `REVERSE` photo is added, all staged files are cleared, or the form is reset; verify TypeScript compiles cleanly with `npm run typecheck` (or `npx tsc --noEmit`).
- [x] 1.2 Update the single-sided upload banner in `frontend/src/pages/ScanAddPage.tsx` to include a **Skip Back** button that sets `skipBack(true)`, clears any missing-sides error, enables **Identify with AI** and **Save**, and triggers `runIdentify(files, intakeSource)`; verify the button renders and unlocks save/identify in the UI.

## 2. Frontend Tests & Verification

- [x] 2.1 Update `frontend/src/__tests__/intake.test.tsx` and `frontend/src/__tests__/scanAddCoverage.test.tsx` to cover the single-sided upload prompt, clicking **Skip Back** to trigger AI identification and save a Coin/Paper Note with only a Front photo, and resetting `skipBack` when a Back photo is added or files are cleared; verify `npx vitest run src/__tests__/intake.test.tsx src/__tests__/scanAddCoverage.test.tsx` passes.
