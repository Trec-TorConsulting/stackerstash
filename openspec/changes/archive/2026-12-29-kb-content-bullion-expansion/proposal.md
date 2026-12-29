# Proposal: Refiners, bars, tax rules, scrap and hallmarks

## Why

Refiner accreditation is incomplete and partly wrong, bar dimensions were generated, tax thresholds are outdated, IRA eligibility is absent, and scrap grades, trade units, vintage bars and hallmarks are thinly covered.

## What Changes

- Track accreditation per refinery and metal over time.
- Store manufacturer-published bar dimensions.
- Add dated, sourced IRA, broker reporting and UK tax rules.
- Add scrap grades and trade weight units.
- Add vintage bars, serial rules, hallmarks and rhodium.

## Capabilities

### New Capabilities

- `bullion-trade-reference`: Refiners, bars, eligibility rules and trade measures

### Modified Capabilities

- `static-reference-completeness`: Make bar dimensions and accreditation data-dependent
- `dealer-buy-desk-and-crm`: Widen scrap grades

## Impact

- `data/corpus/bullion_refiners.csv`, `catalog/reference_data/refiners.py`, `constants.py`, `catalog/serial_rules.py`, `catalog/weight_and_metal.py`, metal and unit choices in models, dealer desk and clients.

## Dependencies

- Requires `kb-content-bullion-core`.
