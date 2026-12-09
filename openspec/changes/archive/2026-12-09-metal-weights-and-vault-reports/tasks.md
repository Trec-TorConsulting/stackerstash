# Tasks

## 1. Incomplete melt

- [x] 1.1 Exclude gold, silver, platinum, palladium, copper, Goldback, and Silverback rows with `fine_troy_oz` of zero from vault melt totals and metal ounce totals, and mark those items incomplete. Verify a test where a silver round with zero fine weight does not add `$0.00` into the vault melt.
- [x] 1.2 Compute melt for 0.0005 troy ounces and for 1 kilogram so both are greater than zero when spot is set. Verify a catalog test for each end of that range.

## 2. Intake weights

- [x] 2.1 Keep a stamped weight from 1/2000 troy ounce through 1 kilogram on the saved item, and do not replace it with 1 ounce or zero. Verify the fractional-metal test for `1/2000 ozt` still stores `0.0005`.
- [x] 2.2 Add Silverback reference rows only from the issuer's published silver weight per denomination. Apply that weight on intake. Leave an unknown denomination missing, and do not use the Goldback `denomination / 1000` gold rule. Verify a test for one published denomination and one unknown denomination.
- [x] 2.3 Backfill `fine_troy_oz` from rows that already have a positive entered weight or gross weight. Leave still-zero rows missing. Verify the backfill test does not invent a weight from a title.

## 3. Vault display

- [x] 3.1 Show fine weight and the entered unit on the web vault list and item page. Verify a frontend test finds the weight on a silver item and does not require a weight on a fiat note.
- [x] 3.2 Show the same weight on the mobile vault list and item screen. Verify a mobile test finds the weight on a metal item.

## 4. Reports

- [x] 4.1 Add one read-only reports response for the active vault with the sell comparison, metal allocation, missing weight, premium and under-melt, cost-basis gaps, and container groups. Verify an API test: a weighted item with a purchase price is ranked, an item with no purchase price is incomplete, and a zero-weight silver round is on the missing-weight list and not in melt allocation.
- [x] 4.2 Add a Reports page in the signed-in web shell, linked for viewers, with the comparison labeled as not a sell instruction, plus links to the existing tax export and insurance packet. Verify a page test for a viewer role and for that label.
- [x] 4.3 Add the same reports on mobile from that response. Verify a mobile test renders the sell comparison label.

## 5. Help

- [x] 5.1 Add help articles for metal weight (including Goldbacks and Silverbacks versus ordinary paper) and for the reports, searchable for "weight" and "sell". Verify the help catalog test finds both.

## 6. Integration check

- [x] 6.1 Run the backend tests for catalog weight and reports, the frontend help and reports tests, and the mobile vault and reports tests. Verify each command exits 0.

## Workflow follow-up

- Branch, commit, push, open a pull request, and merge. Do not push directly to `main`.
- Archive this change after review.
