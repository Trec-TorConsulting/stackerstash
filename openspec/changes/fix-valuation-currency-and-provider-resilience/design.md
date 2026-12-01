# Design: Valuation Currency Conversion, Decimal Precision, and Provider Resilience

## Overview
This change hardens the valuation engine (`backend/apps/valuation/`) for financial correctness, database lock hygiene, and external provider fault tolerance without altering the reconciliation hierarchy (Cert API > Blended Comps > Realized Sold Comps > Price Guides > Multimodal AI > Active Ask).

## Architectural Decisions

### 1. Multi-Currency Comps & Explicit `convert_to_usd` Failure (`P4A-FIN-01`)
- **Problem:** `_filter_comp_listings` (`providers.py:371-376`) reads `entry[price_key]["value"]` and ignores `entry[price_key]["currency"]`. `convert_to_usd` (`services.py:109-143`) returns the unconverted amount when a currency is unknown.
- **Design:**
  - `convert_to_usd(amount, currency)` returns `Decimal | None` (or raises `UnsupportedCurrencyError` when strict): if `currency` is `"USD"` (case-insensitive), quantize and return; if `currency` has a rate in `StaticMarketBaseline` or the fallback FX table, convert `(amt / rate)` using `ROUND_HALF_UP`; otherwise return `None` and log a warning.
  - `_filter_comp_listings` reads `currency = (entry.get(price_key) or {}).get("currency") or "USD"`, calls `convert_to_usd(p, currency)`, and skips any listing where `convert_to_usd` returns `None`.

### 2. Strict `Decimal` Precision & Standardized Rounding (`P4A-FIN-02`, `P4A-FIN-03`)
- **Problem:** `median([float(p) for p in trimmed])` introduces binary float rounding artifacts; mixed `.quantize(Decimal("0.01"))` calls use `ROUND_HALF_EVEN` in some places and `ROUND_HALF_UP` in others.
- **Design:**
  - Introduce `quantize_usd(value: Decimal) -> Decimal` using `Decimal("0.01")` and `ROUND_HALF_UP`, and `decimal_median(values: list[Decimal]) -> Decimal` calling `statistics.median(values)` directly on `Decimal` instances.
  - In `fetch_spot_prices_from_gold_api` (`providers.py:40-44`), map explicit unit strings (`"lb"`, `"kg"`, `"g"`, `"oz"`, `"ozt"`, `"troy_oz"`) to troy-ounce conversion factors and skip/log unknown units rather than assuming `"lb"`.

### 3. Decoupling External HTTP from `@transaction.atomic` (`P4A-REL-02`, `P4A-DATA-01`)
- **Problem:** `refresh_spot_prices` (`services.py:83-106`) holds a PostgreSQL transaction open across up to 5 sequential `gold-api.com` HTTP calls and issues N individual `.save()` queries.
- **Design:**
  - Acquire the cooldown lock atomically via `cache.add(_SPOT_FETCH_COOLDOWN_KEY, True, timeout=_SPOT_FETCH_COOLDOWN_SECONDS)`.
  - Execute `fetch_spot_prices_from_gold_api()` **before** entering `transaction.atomic()`.
  - Inside `transaction.atomic()`, persist `SpotPriceSnapshot` rows and batch-update `CollectionItem` melt/market values using `CollectionItem.objects.bulk_update(changed_items, [...], batch_size=500)`.
  - In `appraise_item` (`services.py:959`), re-fetch or update only explicit `update_fields` inside `transaction.atomic()` with `select_for_update(of=("self",))` so concurrent user edits to `title`, `quantity`, `purchase_price`, or `notes` are preserved.

### 4. Shared Resilient HTTP Transport, Circuit Breakers & eBay Token Caching (`P4A-REL-04`, `P4A-PERF-01`)
- **Design:**
  - Create a shared helper `resilient_get(client, url, *, provider_name, ...)` in `providers.py` that checks a Redis-backed circuit breaker (`cb:{provider_name}:open`), retries idempotent `GET`s up to 2–3 times on `429`/`502`/`503`/`504` or `httpx.TransportError` with exponential backoff + jitter, and trips the circuit breaker for e.g. 60 seconds after N consecutive failures.
  - Extract `_get_ebay_token(client_id, client_secret, scope)` mirroring `_get_tcgplayer_token` (`providers.py:1169-1198`), caching the bearer token in Django cache keyed by SHA-256 of `(client_id, scope)` for `max(60, expires_in - 60)` seconds.
  - Wrap `as_completed(future_map, timeout=25)` in `appraise_item` (`services.py:789-798`), cancelling/skipping timed-out futures cleanly.

### 5. Retiring Zero-Key HTML Scraping & Hardening Provider Inputs (`P4A-REL-03`, `P4A-SEC-01..04`, `P4A-REL-01`)
- **Design:**
  - Remove `ebay.com/sch/i.html` HTML scraping from `lookup_zero_key_public_comps` (`providers.py:668-752`) in production; rely on official eBay APIs or Gemini Search Grounding while still returning `verification_links` for manual user verification.
  - Validate `cert_number` against `^[A-Za-z0-9.-]{3,32}$` and percent-encode with `urllib.parse.quote(cert, safe="")` before interpolating into PCGS/PSA URLs (`providers.py:89, 838`).
  - Redact query-string credentials (`t`, `api_key`, `token`, `key`) in all provider exception logs and set `logging.getLogger("httpx").setLevel(logging.WARNING)`.
  - Enforce `require_editor(request)` on `POST /spots/refresh` (`api.py:32-35`), remove or gate `?sync=true` behind `settings.DEBUG`, and dispatch `AppraisalJob` via Celery (`appraise_item_task.delay(str(job.id))`) with stale-job auto-expiration.
