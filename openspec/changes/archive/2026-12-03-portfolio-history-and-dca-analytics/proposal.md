# Proposal

## Why

The Stackers Stash Dashboard currently displays point-in-time portfolio totals, GSR, and average cost per ounce, but lacks historical time-series tracking, visual Melt-vs-Premium trend analysis, and portfolio rebalancing guidance. Competitors like Collectr and Precious Metals Manager drive strong subscription retention with stock-portfolio-style equity curves and DCA tracking, while no coin/bullion tracker offers Wealthfront-style metal allocation targets and GSR swap planning.

## What Changes

- Add **Automated Daily Vault Valuation Snapshots** (`VaultValuationSnapshot`) capturing daily total market value, total melt value, cumulative cost basis, fine ounces per metal (`XAU`, `XAG`, `XPT`, `XPD`, `XCU`), and GSR per workspace.
- Add **Interactive Portfolio Time-Series Charts** on the Dashboard with `1M`, `3M`, `1Y`, and `ALL` timeframes showing:
  - Total Stack Value vs. Cumulative Cost Basis (DCA line).
  - Pure Melt Value vs. Paid Collector Premium over time.
  - Weighted Average Cost per Troy Ounce by metal.
- Add **Target Allocation & GSR Rebalancing Planner** allowing users to set target portfolio percentages (e.g., 60% Gold / 30% Silver / 5% Platinum / 5% Numismatics), inspect dollar/ounce drift, and simulate GSR swaps with spread/tax breakeven estimates.
- Gate full `1Y` / `ALL` historical charts and rebalancing planner on `Plus`+ tiers (keeping `1M` summary visible on Free).

## Capabilities

### Modified Capabilities
- `valuation-analytics`: Daily automated vault valuation snapshots, historical time-series API (`1M`/`3M`/`1Y`/`ALL`), DCA & Melt-vs-Premium charts, weighted avg cost/ozt breakdown, and target metal/category allocation & GSR swap rebalancing calculator.

## Impact

- **Backend**: `VaultValuationSnapshot` model + daily Celery Beat task; `/api/v1/valuation/history` and `/api/v1/valuation/rebalance` endpoints; `VaultAllocationTarget` model/settings.
- **Frontend (PWA)**: Interactive SVG/Canvas chart component (zero heavy bloat, responsive dark/light theme) on Dashboard + Rebalance & GSR Swap Simulator drawer.
- **Billing**: `1Y`/`ALL` history and allocation planner gated to `PLUS`+ (or `BILLING_ENFORCE_TIERS=false`).
