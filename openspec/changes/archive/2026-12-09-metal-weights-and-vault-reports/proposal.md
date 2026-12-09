# Proposal

## Why

Melt, spot, and vault totals are wrong when a gold, silver, copper, platinum, or palladium piece has no fine weight. Collectors also have tax and insurance exports, but no plain report that says which pieces look expensive to hold versus their own cost and the live market.

## What Changes

- Require a positive fine weight on every item whose metal is gold, silver, platinum, palladium, or copper, including bars, rounds, and coins from 1/2000 troy ounce through 1 kilogram and heavier.
- Keep ordinary paper notes and trading cards free of a metal weight. Goldbacks and Silverbacks stay paper notes and still carry a metal weight.
- Show that weight on the vault and use it for melt, market floor, and metal totals. A missing weight is called out. It is not treated as a real zero melt.
- Add a reports page for every signed-in user: a good-time-to-sell comparison, plus allocation, missing-weight, premium, cost-basis gap, and container count reports. These compare the vault to the user's own numbers and live spot. They are not sell instructions.
- Leave Form 8949 and the insurance packet as they are, and link to them from the reports page.

## Capabilities

### New Capabilities

- `vault-reports`: Signed-in reports that compare a vault's items with cost, weight, melt, and the live market.

### Modified Capabilities

- `catalog-inventory`: Metal items must store and show a fine weight. Ordinary paper and cards do not.
- `valuation-analytics`: Melt and portfolio metal totals use that fine weight, and a missing weight stays incomplete.
- `banknote-specs-and-catalog`: Silverbacks get a published silver weight the way Goldbacks already get a gold weight. Fiat notes stay without melt weight.
- `vision-identification`: Intake keeps a stamped fractional weight and fills Silverback silver weight instead of leaving it at zero.
- `user-documentation`: Customer help covers where weight comes from and how to read the new reports.

## Impact

- Catalog item save, reference hydration, and the vault list on web and mobile.
- Valuation melt math and the dashboard metal totals.
- A new reports surface in the signed-in app, using data already stored (cost, melt, market, spot, containers).
- No change to tax-lot export or insurer packets beyond a link.
