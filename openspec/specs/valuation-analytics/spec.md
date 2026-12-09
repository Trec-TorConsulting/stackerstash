# valuation-analytics Specification

## Purpose
Computes live bullion melt values, numismatic/collector market values from external pricing providers or labeled AI estimates, cost-basis P&L, and portfolio summary dashboards.

## Requirements

### Requirement: Live spot metal pricing
The system SHALL fetch and cache live spot prices for Gold (XAU), Silver (XAG), Platinum (XPT), Palladium (XPD), and Copper (XCU) from `gold-api.com` and compute each bullion item's melt value from its normalized troy-ounce fine metal weight and quantity, scoping user-triggered spot refresh mutations (`POST /api/v1/valuation/spots/refresh`) strictly to the caller's active workspace while periodic background tasks update all workspaces.

#### Scenario: Calculate melt value for 1kg copper bar and silver tube
- **WHEN** spot prices are refreshed for Copper and Silver
- **THEN** the system updates the melt value of a 1kg Copper bar and a Tube of 20 1oz .999 Silver Eagles and records the spot snapshot timestamp

#### Scenario: User-triggered spot refresh updates only the active vault's items
- **WHEN** an authenticated member of Vault A calls `POST /api/v1/valuation/spots/refresh`
- **THEN** the system updates `SpotPriceSnapshot` (respecting a short upstream fetch cooldown) and recalculates `melt_value_unit` only for `CollectionItem` rows belonging to Vault A without locking or modifying items in Vault B

### Requirement: Numismatic and collector market valuation
The system SHALL look up market values from configured collector pricing providers (PCGS API for PCGS coins/certs, Greysheet CDN API when BYOK credentials are present, and NumisMedia FMV / cert verification references) and fall back to AI appraisal clearly labeled as an estimate when no verified sale or price guide match exists.

#### Scenario: PCGS or Greysheet price match
- **WHEN** an item has a valid PCGS cert or coin identifier and the workspace has PCGS or Greysheet credentials configured
- **THEN** the system records the retrieved market value, source attribution, and retrieval timestamp

#### Scenario: AI estimate clearly labeled
- **WHEN** no price-guide or verified sale source returns a price for an item (such as a raw paper banknote or specialty Geiger bar)
- **THEN** the system records any AI-derived range as an "Estimate" and never presents it as a verified sale price

### Requirement: Cost basis, premium, and P&L tracking
The system SHALL track each item's purchase price (cost basis), purchase date, vendor/source, melt value, collector/numismatic premium over melt, and unrealized gain/loss.

#### Scenario: Compute melt vs. premium and gain/loss
- **WHEN** an item has a purchase price of \$30.00, a current melt value of \$32.00, and a market value of \$45.00
- **THEN** the system displays a collector premium of \$13.00 above melt and an unrealized gain of +\$15.00 (+50.0%)

### Requirement: Portfolio dashboard and top-value rankings
The system SHALL provide a portfolio overview showing total collection market value, total melt value, total cost basis, unrealized and realized P&L, Gold/Silver Ratio (GSR), average cost per troy ounce (DCA) by metal, breakdown by category and metal type (including total oz/kg per metal), and a ranked list of most valuable items.

#### Scenario: View portfolio totals and most valuable items
- **WHEN** a user opens the Dashboard
- **THEN** the system displays aggregate portfolio totals, metal weight totals, live GSR, DCA cost per ounce per metal, spot price ticker, and the top-N most valuable items with thumbnails

### Requirement: Fine-weight fallback from gross weight and purity
When an item has a precious metal (`SILVER`, `GOLD`, `PLATINUM`, `PALLADIUM`, `COPPER`), a positive `gross_weight_g`, and `fine_weight_oz` is `0` or unset, the system SHALL derive `fine_weight_oz` from `(gross_weight_g / 31.1034768) * purity` (defaulting purity to `0.999` if unset) so melt value and fine weight are accurately reflected.

#### Scenario: Silver round saved with gross weight 31.10g and zero fine weight
- **WHEN** a `SILVER` item has `gross_weight_g = 31.10` and `fine_weight_oz = 0`
- **THEN** the computed fine weight is approximately `0.999` ozt and melt value reflects spot price × fine weight rather than `$0.00`.

### Requirement: Zero cost-basis Unrealized P&L display
On the Dashboard portfolio summary, when `total_cost_basis` is `0` (no cost basis recorded), the system SHALL display `—` for Unrealized P&L instead of `+$0.00`.

#### Scenario: Portfolio with no recorded cost basis
- **WHEN** a workspace has `total_cost_basis == 0`
- **THEN** the Dashboard Unrealized P&L card displays `—` (consistent with Avg Cost).

### Requirement: End-to-end Market Value lock, dirty-field PATCH, and accurate lot-total cost basis
The system SHALL persist market-value locks via `ItemPatch.lock_market_value`, send dirty-field diffs on item edit saves, and label `purchase_price` as total lot cost basis with per-unit helper text when `quantity > 1`.

#### Scenario: Locking market value persists and protects against re-appraisal
- **WHEN** an authorized user toggles "Lock Market Value" on `ItemDetailPage`
- **THEN** the client sends `{ lock_market_value: true }`, the backend sets `specs_provenance.market_value_unit = "USER"`, and scheduled re-appraisal skips overwriting it

#### Scenario: Unrelated metadata edits preserve valued_at and AI provenance
- **WHEN** a user edits only `notes` or `container_id` on an item and saves
- **THEN** `handleSaveEdit` sends only modified fields so `valued_at` and AI `title`/`estimated_grade` provenance remain intact

#### Scenario: Lot-total cost basis label and appraisal polling backoff
- **WHEN** a user edits cost basis on a multi-unit lot or polls an active appraisal job
- **THEN** the form displays `"Purchase Price / Total Cost Basis ($)"` with per-unit math, and appraisal polling uses exponential backoff, pauses in background/offline states, validates `job.item_id === id`, and invalidates `["items"]` on completion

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

### Requirement: Automated daily vault valuation snapshots
The system SHALL record an idempotent daily `VaultValuationSnapshot` per workspace via a scheduled background task, storing `total_market_value`, `total_melt_value`, `total_cost_basis`, `numismatic_premium_value`, `gsr`, and per-metal fine ounces and cost basis.

#### Scenario: Daily snapshot job records vault state without duplicates
- **WHEN** the daily snapshot Celery Beat task runs twice on the same UTC date for Vault A
- **THEN** the system upserts a single `VaultValuationSnapshot` row for `(Vault A, today)` with accurate rolled-up totals

### Requirement: Historical equity curve, DCA, and Melt-vs-Premium charts
The system SHALL expose `GET /api/v1/valuation/history?range=1M|3M|1Y|ALL` and render interactive Dashboard charts comparing Total Stack Value against Cumulative Cost Basis (DCA), Pure Melt vs. Collector Premium over time, and weighted average cost/ozt by metal.

#### Scenario: Viewing 1Y portfolio equity curve vs. DCA cost basis
- **WHEN** a Plus-tier user selects `1Y` on the Dashboard Portfolio History chart
- **THEN** the UI renders the time-series curve of Total Market Value, Cumulative Cost Basis, and Melt Value with interactive hover tooltips

### Requirement: Target metal allocation and GSR rebalancing calculator
The system SHALL allow users to configure target allocation percentages across metals and numismatics (`GOLD`, `SILVER`, `PLATINUM`, `PALLADIUM`, `COPPER`, `NUMISMATIC`), display current dollar and ounce drift, and simulate GSR metal swaps accounting for dealer buy/sell spreads.

#### Scenario: Simulating a silver-to-gold GSR swap with dealer spreads
- **WHEN** a user with 60% Silver / 25% Gold sets a target of 50% Gold / 40% Silver and simulates swapping 500 ozt Silver to Gold at a 3% spread
- **THEN** the system calculates exact drift, recommended ounces to rebalance, and net Gold ounces received after spread

### Requirement: Missing metal weight is not a zero melt
When a gold, silver, platinum, palladium, or copper item has no positive fine weight, the system SHALL mark its melt incomplete. It SHALL NOT present a melt of zero as the item's metal value in vault totals, market floor, or metal ounce totals.

#### Scenario: Silver round has no weight
- **WHEN** a silver round has a fine weight of zero and spot silver is available
- **THEN** vault melt totals skip that round and the item shows that its melt is incomplete

### Requirement: Melt uses fine weight across the full range
The system SHALL compute melt as live spot per troy ounce times fine troy ounces times quantity for weights from 0.0005 troy ounces through 1 kilogram and heavier.

#### Scenario: Fractional gold still has a melt
- **WHEN** spot gold is available and an item has 0.0005 fine troy ounces of gold
- **THEN** the item melt is spot times 0.0005 and is greater than zero
