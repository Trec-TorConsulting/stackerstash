# Tasks

## 1. Tier, drivers, and outlook

- [x] 1.1 Derive `collectibility_tier` with key date first, then bullion within 15% of melt for bars and rounds, numismatic above 2× melt or with no melt, and semi-numismatic otherwise. Paper cards are never bullion. Verify unit tests for a key-date coin, a round within 15% of melt, a coin above 2× melt, and a paper card.
- [x] 1.2 Build at most six drivers from the quotes that returned numbers, and a one- or two-sentence hold outlook. Do not invent wear text or a graded price. When AI ran, keep its photo drivers and fill empty slots from the rules. Verify a skipped-AI appraisal test lists melt and Greysheet amounts, and a test with no graded value leaves `grading_upside_usd` unset.

## 2. Title

- [x] 2.1 Apply the rule title only when provenance is empty or `AUTO`. Keep `USER` titles and an AI title from the same run. Set provenance to `RULE` when the rule title is written. Verify tests for all three precedence cases.

## Workflow follow-up

- The appraisal gate in `defer-ai-until-detail-covered` treats these fields as covered once this change fills them.
