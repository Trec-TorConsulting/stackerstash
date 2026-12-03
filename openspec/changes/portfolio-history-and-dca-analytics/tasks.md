# Tasks

## 1. Daily snapshot model & background job

- [x] 1.1 Add `VaultValuationSnapshot` and `VaultAllocationTarget` models with migrations (`UniqueConstraint` on `vault + snapshot_date`)
- [x] 1.2 Implement idempotent snapshot computation service and Celery Beat daily task; verify pytest covers upsert and multi-vault isolation

## 2. History & Rebalancing API

- [x] 2.1 Implement `GET /api/v1/valuation/history` supporting `1M`, `3M`, `1Y`, `ALL` ranges, downsampling, and `PLUS`+ tier check for `1Y`/`ALL`
- [x] 2.2 Implement `GET/PUT /api/v1/valuation/allocation-targets` and `POST /api/v1/valuation/gsr-swap-simulate` endpoints; verify drift & swap math unit tests

## 3. Frontend Dashboard charts & Rebalance UI

- [x] 3.1 Build interactive Portfolio History chart (`Total Value vs. DCA Cost Basis` and `Melt vs. Premium` toggle) with `1M`/`3M`/`1Y`/`ALL` pills
- [x] 3.2 Build Weighted Avg Cost/ozt breakdown card and Target Allocation / GSR Swap Simulator drawer
- [x] 3.3 Run backend pytest and frontend vitest/build checks
