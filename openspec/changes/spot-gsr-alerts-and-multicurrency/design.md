# Design: Spot/GSR Alerts, Multi-Currency FX, Liquidation Bid & Junk Silver

## Context

`valuation-analytics` already polls 5-metal spots (`XAU`, `XAG`, `XPT`, `XPD`, `XCU`) into `SpotPriceSnapshot` via Celery and normalizes weights to troy ounces (`fine_weight_oz`). `Vault` already has a `currency` field, though spot feeds and portfolio totals are currently USD-only.

## Goals / Non-Goals

- **Goals:**
  - Evaluate alert rules asynchronously whenever `SpotPriceSnapshot` refreshes without blocking user requests.
  - Support 15+ FX currencies with hourly cached FX rates and deterministic fallback to last-known rate.
  - Provide transparent, user-configurable buyback spreads for Wholesale Liquidation Bid mode so stackers never see inflated dealer-ask illusions.
  - Make 90%/40%/35%/80% constitutional silver math instantaneous during intake and valuation.
- **Non-Goals:**
  - SMS carrier gateway integration (deferred; Web Push, Email, and Webhooks cover P0).
  - Live two-way dealer order-book execution (covered in P3 `bullion-deal-finder-and-liquidity-network`).

## Decisions

- **FX Rate Source & Caching:** Fetch daily/hourly FX rates from ECB/Frankfurter or OpenExchangeRates into `FxRateSnapshot(base='USD', quote, rate, fetched_at)` with Redis caching (TTL 60m). All canonical DB prices remain stored in USD; conversion is applied at read/aggregation time using the vault's selected display currency.
- **Wholesale Liquidation Spread Model:** Store default metal/category buyback spread presets (e.g., generic silver `-3.0%`, ASE `+1.0%`, gold bullion `-1.5%`, numismatic slab `-15%` from FMV) on workspace settings, overridable per item. `liquidation_value = max(melt_value * (1 + spread_pct), 0)` for bullion, or `market_value * (1 + spread_pct)` for non-bullion.
- **Alert Rule Evaluation & Cooldown:** `AlertRule` stores `vault`, `metric` (`SPOT_XAU`, `SPOT_XAG`, `SPOT_XPT`, `SPOT_XPD`, `SPOT_XCU`, `GSR`, `PORTFOLIO_VALUE`), `operator` (`GT`, `LT`, `CROSSES_ABOVE`, `CROSSES_BELOW`), `threshold`, `currency`, `channels` (`PUSH`, `EMAIL`, `WEBHOOK`), `cooldown_minutes` (default 360), and `last_triggered_at`. Webhook URLs MUST pass SSRF validation (reject private/link-local IPs, require HTTPS in production).
- **Constitutional Silver Constants:** Encode standard industry factors (`US_90_CIRC = 0.715`, `US_90_UNC = 0.7234`, `US_40_KENNEDY = 0.295`, `US_35_WAR_NICKEL = 0.05626`, `CA_80_SILVER = 0.60`) in a shared valuation helper so frontend preview and backend persistence match identically.

## Risks / Trade-offs

- **Alert Fatigue:** Without cooldowns, volatile spot ticks near a threshold would spam users. Mitigated by mandatory `cooldown_minutes` + `CROSSES_*` edge detection against the prior `SpotPriceSnapshot`.
- **Webhook SSRF:** User-supplied webhook URLs could target internal K8s/cloud metadata endpoints. Mitigated by reusing the existing SSRF URL validator with DNS resolution checks before dispatch.
