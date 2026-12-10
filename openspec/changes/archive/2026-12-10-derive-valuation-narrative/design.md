# Design

## Context

See proposal.md. `reconcile_item_valuation` already chooses the market number from guides, comps, and melt, then copies `collectibility_tier`, `valuation_drivers`, and `hold_outlook` from the AI dict when present. Title updates prefer `normalized_title` unless provenance is `USER`. `compute_grading_roi_usd` and the static fee table already exist. Key-date flags already land on the item from the local corpus.

## Goals / Non-Goals

**Goals:**

- Fill the four narrative fields from appraisal facts when AI did not run.
- Keep photo-specific AI wording when AI did run.

**Non-Goals:**

- The decision to skip AI (`defer-ai-until-detail-covered`).
- New tiers beyond `BULLION`, `SEMI_NUMISMATIC`, `KEY_DATE_COLLECTIBLE`, and `NUMISMATIC`.
- Guessing a graded price.

## Decisions

1. **Tier order.** Key date first (`KEY_DATE_COLLECTIBLE`). Then paper cards and notes with no fine weight are never `BULLION`. A `BAR` or `ROUND` whose market is within 15% of a positive melt is `BULLION`. A coin or note with no melt, or market above 2× melt, is `NUMISMATIC`. Otherwise `SEMI_NUMISMATIC`. A metal card with fine weight uses the bullion rule. Alternative: ask AI for the enum only. Rejected because the enum is a function of fields already on the item.
2. **Drivers.** At most six strings, matching the AI cap. Each names a source that returned a number: melt, cert, Greysheet, NumisMedia, comps, dealer benchmark, Goldback, fractional benchmark. Add key date and cert grade when set. Add grading ROI only when `compute_grading_roi_usd` received both a raw market value and a graded value from a guide tier or a stored estimate. If this appraisal's AI payload includes drivers, those stay and rule drivers fill remaining slots. Do not emit wear or luster unless that text is in the AI drivers or the stored grade rationale.
3. **Hold outlook.** Two sentences at most. Bullion: spot liquidity. Key date or numismatic: long-term hold, plus the ROI sentence when the dollar figure exists. When it does not, the sentence is that grading upside is unknown. Do not write a new `grading_upside_usd`.
4. **Title.** `"{year}-{mint} {series or denomination} {grade}"` with empty parts dropped. `_clean_item_title` still strips hype. Precedence: `USER`, then AI title from this run, then `RULE` if the current title is empty or provenance is `AUTO`. Set `specs_provenance["title"]` to `RULE` only when the rule title is applied.
5. **Where it runs.** After reconciliation has `final` market numbers and before save, so skipped-AI appraisals and AI appraisals share one function. AI fields overlay photo-specific bits after the rule defaults.

## Risks / Trade-offs

- [15% and 2× mis-label a semi-numismatic round] → The key-date flag wins, and a market above 2× melt is `NUMISMATIC` even for a round. The thresholds are fixed in the spec so they are testable.
- [Rule title is uglier than the AI title] → AI title from the same run still wins. Rule title only replaces empty or `AUTO` titles.
- [Drivers omit a source] → The audit payload already lists sources. Drivers are a projection of that list, capped at six.

## Migration Plan

Backend only. Existing items keep their current tier until the next appraisal. No backfill task. Rollback leaves the last written strings in place.

## Open Questions

None.
