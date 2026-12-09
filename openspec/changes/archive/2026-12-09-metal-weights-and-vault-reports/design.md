# Design

## Context

See proposal.md for why. Items already store `weight_value`, `weight_unit` (troy ounce, gram, kilogram, avoirdupois ounce), `purity`, and `fine_troy_oz` to six decimal places. Six places hold 0.0005 troy ounces (1/2000) and a kilogram converted to troy ounces. Melt is spot times fine ounces times quantity. Goldbacks already use denomination / 1000 troy ounces of gold. Silverbacks are only a paper taxonomy branch. The vault list does not show weight. A fine weight of zero becomes a melt of zero and is added like a real value. Tax Form 8949 and the insurance packet already exist.

## Goals / Non-Goals

**Goals:**

- Fill known weights at intake and keep fractional and kilogram weights exact.
- Treat a priced metal with no positive fine weight as incomplete melt, on the vault and in totals.
- One reports payload for the signed-in web app and the mobile app.

**Non-Goals:**

- A new weight column or a new unit.
- Blocking save when weight is still unknown.
- Changing Form 8949 or the insurance packet.
- Inventing a Silverback silver amount from the Goldback gold formula.

## Decisions

1. Keep the current weight fields. Intake and reference hydration write `weight_value`, `weight_unit`, and `purity`. `fine_troy_oz` stays the derived troy-ounce fine weight. Alternative: a separate milligram column. Rejected. Six decimal troy ounces already cover 1/2000 ounce through a kilogram.

2. Missing weight is derived, not a new flag. A gold, silver, platinum, palladium, or copper item, or a Goldback or Silverback, is missing weight when `fine_troy_oz` is zero. Vault totals, metal ounce totals, and the premium report skip those rows. The item page says melt is incomplete. Alternative: reject the save. Rejected. Existing rows and unrecognized notes must still be stored.

3. Silverback weights come from reference rows of published silver content per denomination. Until a denomination has a row, intake leaves the weight missing. Do not reuse denomination / 1000.

4. Reports are computed on read from the vault, spot, and the existing liquidation bid. No report table. One response holds the sell comparison, allocation, missing weight, premium, cost-basis gaps, and container groups. Web and mobile render that response. The sell comparison ranks only rows with a positive fine weight and a purchase price, by the gap of the liquidation bid and the retail market over purchase price and over the user's average cost per ounce for that metal. Copy on the page says it is a comparison, not a sell instruction.

5. Backfill runs the existing fine-weight calculation for rows that already have a positive entered weight or gross weight. Rows that are still zero stay missing. Do not guess a weight from the title.

## Risks / Trade-offs

- [A zero melt has been shown as a real value] → After this change those rows drop out of melt totals, so a vault total can fall. The missing-weight report lists what was excluded.
- [Silverback published weights may not all be in the repo yet] → Unknown denominations stay missing rather than receiving a guessed weight.
- [Reports on a large vault are computed on each open] → The payload is one query per open. Add paging only if a vault is too slow. Do not store a snapshot for this change.

## Migration Plan

1. Ship the read-side incomplete-melt rule and the reports page before any backfill, so zeros are already excluded.
2. Backfill fine ounces from weights already stored.
3. Roll back by hiding Reports and counting zero fine weight as melt zero again. Stored weights stay.

## Open Questions

- The exact published silver grams for each Silverback denomination are not in the repo. Apply should add only rows taken from the issuer's published table.
