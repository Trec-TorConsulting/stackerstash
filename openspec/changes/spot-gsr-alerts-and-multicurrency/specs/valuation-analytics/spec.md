# Spec Delta

## ADDED Requirements

### Requirement: Multi-currency spot and vault valuation
The system SHALL fetch and cache FX rates for at least 15 currencies (`USD`, `CAD`, `EUR`, `GBP`, `AUD`, `CHF`, `JPY`, `SGD`, `MXN`, `NZD`, `HKD`, `NOK`, `SEK`, `INR`, `ZAR`) and convert live spot prices, melt values, market values, and portfolio totals into the user's selected display currency.

#### Scenario: Switching dashboard display currency to CAD or EUR
- **WHEN** a user selects `EUR` in the Dashboard currency selector
- **THEN** the system converts all 5-metal spot prices, item valuations, and portfolio totals using the latest cached `USD/EUR` rate and displays the `EUR` symbol

### Requirement: Retail replacement vs. wholesale liquidation bid toggle
The system SHALL provide a portfolio and item valuation mode toggle between `RETAIL` (replacement/fair market value) and `LIQUIDATION` (immediate wholesale buyback bid computed from live melt or FMV adjusted by configurable category/metal buyback spreads).

#### Scenario: Toggling Dashboard to Wholesale Liquidation Bid mode
- **WHEN** a user switches the valuation toggle from `RETAIL` to `LIQUIDATION`
- **THEN** the system recalculates displayed item and portfolio values using configured buyback spreads (e.g., `-2%` of spot for generic silver) and labels totals as Liquidation Bid

### Requirement: Constitutional and junk silver face-value calculator
The system SHALL provide a Constitutional Silver calculator and intake preset that converts face value (`$FV`) for 90% US circulated (`0.715 ozt/$1`), 90% uncirculated (`0.7234 ozt/$1`), 40% Kennedy (`0.295 ozt/$1`), 35% War Nickel (`0.05626 ozt/$1`), and 80% Canadian (`0.60 ozt/$1`) into fine troy ounces and live `X × Face` melt multiples.

#### Scenario: Calculating $50 face value of circulated 90% US quarters
- **WHEN** a user enters `50.00` face value with preset `US 90% Circulated`
- **THEN** the calculator computes `35.75` fine troy ounces of silver, displays the live `X × Face` multiplier, and pre-fills the item intake form on save
