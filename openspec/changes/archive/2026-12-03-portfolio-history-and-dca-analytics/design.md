# Design: Portfolio History Snapshots, DCA & Rebalancing Analytics

## Context

`valuation-analytics` computes live portfolio totals on-demand from `CollectionItem` and `SpotPriceSnapshot`. To render fast `1M`/`3M`/`1Y`/`ALL` equity curves without expensive historical replays on every page load, we need materialized daily snapshots per vault.

## Goals / Non-Goals

- **Goals:**
  - Record an idempotent daily `VaultValuationSnapshot` per active vault via Celery Beat (unique on `vault_id + snapshot_date`).
  - Support immediate backfill/seed of today's snapshot on first Dashboard visit so new vaults see a valid starting point.
  - Compute weighted average cost per troy ounce (`sum(purchase_price) / sum(fine_weight_oz)`) per metal cleanly, excluding items with zero cost basis from the divisor or flagging partial coverage.
  - Provide deterministic rebalancing drift and GSR swap math (including configurable dealer spread %).
- **Non-Goals:**
  - External S&P 500 / CPI stock-index API feeds in this change (can be overlaid later without schema changes).
  - Automated trade execution.

## Decisions

- **Snapshot Schema:** `VaultValuationSnapshot(vault, snapshot_date, total_market_value, total_melt_value, total_cost_basis, numismatic_premium_value, gsr, metal_oz_json, metal_cost_json)` with `UniqueConstraint(vault, snapshot_date)`. Storing `metal_oz_json` and `metal_cost_json` allows per-metal historical drill-down without extra join tables.
- **Timeframe Downsampling:** `1M` (daily), `3M` (daily), `1Y` (every 3 days or weekly if >120 points), `ALL` (weekly/monthly rollup beyond 1 year) to keep JSON payloads small and mobile charts snappy.
- **GSR Swap Simulator:** Given `from_metal` (`SILVER`), `to_metal` (`GOLD`), `oz_to_swap`, `dealer_sell_spread_pct`, `dealer_buy_spread_pct`, and live `GSR`, compute net target ounces acquired and implied breakeven GSR.

## Risks / Trade-offs

- **New Vaults Have No Past History:** Newly created vaults start with 1 day of snapshots. Mitigated by generating an initial synthetic baseline point from item `purchase_date` + `purchase_price` if historical cost-basis dates exist, clearly labeled as cost-basis history prior to vault tracking start.
