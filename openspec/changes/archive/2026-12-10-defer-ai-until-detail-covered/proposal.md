# Proposal

## Why

Every appraisal calls multimodal AI in parallel with price guides, comps, and catalog specs, including when those sources already filled the market range, specifications, grade, and narrative the collector sees. That spends BYOK and platform-allowance units without adding a field. Repeat appraisals and fully cataloged bullion should keep every stored detail and skip the model call.

## What Changes

- Appraisal still runs melt, certs, guides, card prices, and comps concurrently. It does not stop at spot melt.
- Multimodal AI runs only after that pass, and only when a detail checklist is still open: a non-melt market quote, empty enrichable specs, a raw grade that has no user lock or exact photo-grade observation, or narrative fields the deterministic narrative cannot fill.
- A fresh appraisal-result cache entry may supply the prior AI payload. It does not skip the other providers.
- When the grade is already covered, any remaining AI call is text-only and must not replace that grade.
- A skipped call records `SKIPPED_COVERED` in the valuation audit and does not consume a platform vision allowance unit.
- Melt alone does not close the market gap for a numismatic coin. Unknown exonumia and first-time gaps still call AI.

Assumption: `derive-valuation-narrative` and `cache-appraisal-and-photo-grades` are separate changes. This gate treats their outputs as covering sources when present, and calls AI when they are absent and the field is empty.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `multi-source-appraisal-engine`: AI becomes a second phase gated on uncovered details, while deterministic providers still all run.
- `valuation-explainability-and-collectibility`: The same driver, tier, outlook, and range fields are required; the provider call is conditional.
- `raw-item-grade-estimation`: A covered raw grade is reused instead of sending the photos again.

## Impact

- `backend/apps/valuation/services.py` (`appraise_item`) and `backend/apps/vision/services.py` (`estimate_item_value_with_ai`).
- `ValuationHistory.raw_payload` gains an AI status. Item fields and client cards stay the same.
- Platform allowance accounting, once `add-managed-vision-allowance` exists, must not decrement on a skip.
