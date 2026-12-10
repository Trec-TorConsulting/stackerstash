## 1. Spec Correction

- [x] 1.1 Change the identification deadline in the "Bounded identification deadline and OCR fallback guard" scenario from `48.0s` to `35.0s` (MODIFIED "Slab barcode, QR, and cert number extraction"); verify `rg -n "48\.0s" openspec/specs/vision-identification/spec.md` returns no match.
- [x] 1.2 Narrow the "Skip Back option for single-sided photo upload intake" requirement to Coins and Paper Notes and add the "Other categories are not gated by a Back photo" scenario (MODIFIED); verify the synced main spec matches the delta.

## 2. Validation and Archive

- [x] 2.1 Run `openspec validate correct-identify-deadline-and-skip-back-scope` and confirm it passes.
- [x] 2.2 Run `openspec validate --specs` and confirm it passes.
- [x] 2.3 Archive as `2026-12-10-correct-identify-deadline-and-skip-back-scope` and verify the main specs contain the corrected text.
