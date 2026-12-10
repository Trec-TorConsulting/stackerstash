## Why

Two main-spec statements drifted from the behavior shipped by the archived `add-openai-and-claude-byok` and `allow-skip-back-on-upload` changes:

- The "Bounded identification deadline and OCR fallback guard" scenario says `identify_images` enforces a `48.0s` total deadline. The code initializes `deadline = time.monotonic() + 35.0` in `backend/apps/vision/services.py`, and the existing request-deadline requirement already states `<= 35s`.
- The "Skip Back option for single-sided photo upload intake" requirement says "any collectible category". The Web upload gate (`missingRequiredSides`, the single-sided banner, the Identify button, and the Save block in `frontend/src/pages/ScanAddPage.tsx`) applies only to Coins and Paper Notes.

## What Changes

- Correct the identification deadline in the bounded-deadline scenario from `48.0s` to `35.0s`. This is a spec-only change; the code already runs at 35s.
- Narrow the Skip Back requirement to Coins and Paper Notes, and add a scenario stating that other categories are not gated by a Back photo.

## Out of Scope

- Any change to the identification deadline value or the Skip Back gating in code.
- Auto-identify behavior for single-sided Slab uploads (`canIdentifyFiles` still includes `SLAB`). That behavior predates these changes and is not part of this correction.
