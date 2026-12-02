# Change: Fix Valuation Currency Conversion, Decimal Precision, and Provider Resilience

## Why
Audit Pod 4A (`pod4a_backend_valuation.md`) identified critical financial accuracy, reliability, and security defects in `backend/apps/valuation/`:
1. **Multi-Currency Valuation Distortion (`P4A-FIN-01`):** `_filter_comp_listings` (`providers.py:371-376`) ingests `entry[price_key]["value"]` without reading `currency`, treating `JPY`, `GBP`, `EUR`, or `CAD` listings as `USD`. Meanwhile, `convert_to_usd` (`services.py:109-143`) silently returns unconverted foreign amounts as `USD` when a currency is missing from `StaticMarketBaseline` or the 6-currency fallback dict.
2. **Floating-Point & Rounding Drift (`P4A-FIN-02`, `P4A-FIN-03`):** Median calculations (`providers.py:480, 544, 601, 636, 724`) convert `Decimal` to `float` (`median([float(p) ...])`), and `providers.py`/`services.py` mix `ROUND_HALF_UP` with default `ROUND_HALF_EVEN`. Copper (`HG`) spot normalization (`providers.py:40-44`) assumes `lb` for any non-ounce unit.
3. **Transaction-Held HTTP & N+1 Saves (`P4A-REL-02`, `P4A-DATA-01`):** `refresh_spot_prices` (`services.py:83-106`) executes up to 5 sequential HTTP requests to `gold-api.com` inside `@transaction.atomic`, has a `cache.get`/`cache.set` TOCTOU stampede race, and updates bullion items via N individual `.save()` calls. `appraise_item` (`services.py:959`) calls `item.save()` without `update_fields`, clobbering concurrent user edits.
4. **Provider Resilience & Token Minting (`P4A-REL-04`, `P4A-PERF-01`, `P4A-REL-01`):** Outbound `httpx.Client` calls lack retries/backoff and circuit breakers; `as_completed(future_map)` (`services.py:789-798`) has no overall timeout; `_fetch_ebay_sold_raw` and `_fetch_ebay_active_raw` (`providers.py:400-447`) mint a fresh eBay OAuth2 token on every appraisal; and `AppraisalJob` runs in daemon threads (`services.py:1046-1052`) instead of Celery.
5. **Fragile Zero-Key Scraping & Input Hardening (`P4A-REL-03`, `P4A-SEC-01`, `P4A-SEC-02`):** `lookup_zero_key_public_comps` (`providers.py:668-752`) scrapes `ebay.com/sch/i.html` with a global `\$` fallback regex and no `_COMP_EXCLUDE_TERMS` filtering. `cert_number` is interpolated unvalidated into PCGS/PSA URLs (`providers.py:89, 838`), and `lookup_pricecharting_card` (`providers.py:1114-1118, 1164-1165`) logs raw `httpx.HTTPStatusError` containing `?t=<api_key>`.

## What Changes
- **MODIFIED (`multi-source-appraisal-engine`):**
  - Enforce strict `Decimal` arithmetic (`statistics.median` on `list[Decimal]`) and standardized `ROUND_HALF_UP` monetary quantization; handle explicit copper spot units (`lb`, `kg`, `g`, `oz`, `ozt`, `troy_oz`).
  - Decouple `fetch_spot_prices_from_gold_api()` from `@transaction.atomic`, use atomic `cache.add` cooldown locking, and batch melt-value updates with `CollectionItem.objects.bulk_update`.
  - Add bounded retries with exponential backoff/jitter, per-provider Redis circuit breakers, overall `ThreadPoolExecutor` timeout (`25s`), and `update_fields` / `select_for_update` protection on `appraise_item`.
  - Validate/encode `cert_number` inputs, redact query-string secrets in provider exception logs, enforce `require_editor` on `POST /spots/refresh`, and migrate `AppraisalJob` execution from daemon threads to Celery with stale-job recovery.
- **MODIFIED (`marketplace-comps-and-grounding`):**
  - Convert all non-USD comp prices to `USD` via `convert_to_usd` (and raise/skip on unsupported currencies instead of silent USD pass-through).
  - Cache eBay OAuth2 bearer tokens in Django's cache keyed by `(client_id, scope)` for `expires_in - 60` seconds.
  - Retire fragile zero-key eBay HTML scraping (`lookup_zero_key_public_comps`) from production paths in favor of official APIs and Gemini Search Grounding (retaining verified search-link generation).

## Impact
- Affected capabilities: `multi-source-appraisal-engine`, `marketplace-comps-and-grounding`
- Affected files: `backend/apps/valuation/providers.py`, `backend/apps/valuation/services.py`, `backend/apps/valuation/api.py`, `backend/apps/valuation/tasks.py`, `backend/apps/valuation/models.py`, `backend/apps/valuation/admin.py`, `backend/config/settings.py`
