# Proposal

## Why

On the Web Scan & Add Upload flow (`ScanAddPage`), uploading a single Front (Obverse) photo for a Coin or Paper Note currently hard-blocks both **Identify with AI** and **Save** with `"Upload requires both Front (Obverse) and Back (Reverse) photos for Coins and Paper Notes."` Unlike the guided camera flows (which already offer a **Skip Back** action), users uploading a single-sided photo of a coin, card, slab, bar, or banknote have no way to skip the reverse photo and proceed with identification and saving.

## What Changes

- Allow users on the Web Upload intake flow (`ScanAddPage`) to explicitly **Skip Back** (or proceed with a single uploaded Front/Obverse photo) for Coins, Paper Notes, Slabs, Cards, Bars, and Rounds instead of hard-blocking AI identification and saving.
- Replace the hard-blocking `missingRequiredSides` gate when the user chooses **Skip Back** (or allow single-sided upload with an optional Back photo prompt and an explicit **Skip Back** button that unlocks **Identify with AI** and **Save** immediately, and optionally triggers identification).
- Keep the helpful prompt encouraging a Back (Reverse) photo when only one side is staged, while making it non-blocking once **Skip Back** is clicked (and resetting the skip state if all photos are cleared or a Back photo is subsequently added).
- Update existing frontend intake tests (`intake.test.tsx`, `scanAddCoverage.test.tsx`) to verify the **Skip Back** flow on upload alongside two-sided upload behavior.

## Capabilities

### New Capabilities

<!-- No new standalone capabilities; extends existing photo upload intake behavior. -->

### Modified Capabilities

- `vision-identification`: Add a requirement allowing users to skip the Back (Reverse) photo during single-sided file upload intake so they can run AI identification and save items with only a Front (Obverse) photo.

## Impact

- **Frontend (`frontend/src/pages/ScanAddPage.tsx`)**: Add `skipBack` state (reset on clear/add-reverse), update `missingRequiredSides` and `canIdentifyFiles`, replace the hard-blocking warning banner with an actionable prompt offering **Upload Back** / **Skip Back**, and unblock **Identify with AI** and **Save** when back is skipped.
- **Tests (`frontend/src/__tests__/intake.test.tsx`, `frontend/src/__tests__/scanAddCoverage.test.tsx`)**: Update tests that asserted hard-blocking on single-sided upload to verify the prompt, **Skip Back** button, AI identification trigger, and save completion.
