# Spec Delta

## ADDED Requirements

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
