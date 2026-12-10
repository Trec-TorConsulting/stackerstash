# Tasks

## 1. Coverage gate

- [x] 1.1 Add a coverage check that treats melt and the vault-peer median as insufficient for coins, notes, and cards, and that treats an empty enrichable spec, an uncovered raw grade, or an empty narrative field as a gap. Verify a unit test for a certified coin with a guide quote and filled specs returns no gaps, and a coin with only melt returns a market gap.
- [x] 1.2 Run deterministic appraisal providers to completion, then call the AI provider only when a gap remains. Record `SKIPPED_COVERED` or `CALLED` on the valuation audit. Verify an appraisal test that a fully covered slab makes no AI HTTP call and a numismatic coin with only melt does.

## 2. Grade-aware request

- [x] 2.1 When the raw grade is user-locked, certified, or already stored for the exact photo bytes, send a text-only AI request if another gap remains, and do not replace that grade. Verify a test that a user-locked `AU55` survives a text-only follow-up call.
- [x] 2.2 Keep the explainability fields on the item when AI is skipped. Verify an appraisal test that drivers, tier, and hold outlook are still present after `SKIPPED_COVERED`.

## Workflow follow-up

- Apply after or with `derive-valuation-narrative` and `cache-appraisal-and-photo-grades` for the full saving. This change is safe alone: empty narrative and a missing cache stay gaps, so AI still runs.
