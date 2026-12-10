# Proposal

## Why

`collectibility_tier`, `valuation_drivers`, `hold_outlook`, and `normalized_title` are filled from the AI JSON even when melt, a price guide, comps, and the local catalog already determine them. Collectors still need the Why It's Valued Here card and the hold thesis when AI is skipped. Photo-specific wear notes should remain when a model or a stored photo grade actually saw the coin.

## What Changes

- Derive `collectibility_tier` from the key-date flag, category, and market versus melt. Use only the existing four enum values. A corpus key date becomes `KEY_DATE_COLLECTIBLE`. A cataloged bar or round within 15% of melt becomes `BULLION`. A coin or note above 2× melt, or with no melt, becomes `NUMISMATIC`. The remaining melt-plus-premium coins become `SEMI_NUMISMATIC`. Metal cards with real fine weight can be `BULLION`; paper cards are never `BULLION`.
- Build up to six `valuation_drivers` from the quotes actually used: melt, each guide or comp with its name and amount, key date, cert grade, and grading ROI when `compute_grading_roi_usd` has both a raw value and a graded value from a guide or a stored estimate. Do not invent luster or wear sentences.
- Build a one- or two-sentence `hold_outlook` from the tier, the premium over melt, and grading ROI when that dollar figure exists. If graded value is unknown, say the grading upside is unknown instead of inventing a fee outcome.
- Build `normalized_title` from year, mint mark, series or denomination, and slab grade. No hype words. `USER` title provenance wins. An existing AI title is kept when AI ran this appraisal. Otherwise a deterministic title may replace an empty or `AUTO` title.
- When AI does run, keep its photo-condition drivers and grade rationale. Deterministic drivers fill any hole AI left, and they are the whole list when AI did not run.
- Provenance for these rule outputs is `RULE`, distinct from `AI` and `USER`.

Assumption: thresholds 15% and 2× are the launch rules. They are recorded so implementation does not pick a different split. Grading fees stay on the existing static fee table.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `valuation-explainability-and-collectibility`: Tier, drivers, hold outlook, and normalized title are produced from appraisal facts when AI is absent, and photo-specific AI wording is kept when AI ran.

## Impact

- `reconcile_item_valuation` and the title update in `backend/apps/valuation/services.py`.
- Item detail cards already render these fields. No new UI control.
- `specs_provenance.title` and the tier fields gain the `RULE` source.
