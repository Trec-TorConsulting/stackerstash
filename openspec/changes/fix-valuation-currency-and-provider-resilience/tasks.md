# Tasks: Fix Valuation Currency Conversion, Decimal Precision, and Provider Resilience

## 1. Multi-Currency & Decimal Precision
- [ ] 1.1 Update `convert_to_usd` in `backend/apps/valuation/services.py` to return `None` (or raise) for unsupported currencies instead of returning unconverted amounts as USD.
- [ ] 1.2 Update `_filter_comp_listings` in `backend/apps/valuation/providers.py` to read `entry[price_key]["currency"]`, convert non-USD amounts via `convert_to_usd`, and skip listings with unsupported currencies.
- [ ] 1.3 Replace `median([float(p) for p in ...])` in `backend/apps/valuation/providers.py` (`lines 480, 544, 601, 636, 724`) with native `Decimal` `statistics.median` and standardize `ROUND_HALF_UP` via a shared `quantize_usd` helper across `providers.py` and `services.py`.
- [ ] 1.4 Update `fetch_spot_prices_from_gold_api` in `backend/apps/valuation/providers.py` (`lines 40-44`) to normalize explicit copper units (`lb`, `kg`, `g`, `oz`, `ozt`, `troy_oz`) and skip/log unknown units.

## 2. Transaction & Concurrency Hygiene
- [ ] 2.1 Refactor `refresh_spot_prices` in `backend/apps/valuation/services.py` (`lines 83-106`) to use atomic `cache.add` cooldown locking, execute `fetch_spot_prices_from_gold_api()` outside `@transaction.atomic`, and update bullion items via `CollectionItem.objects.bulk_update(..., batch_size=500)`.
- [ ] 2.2 Update `appraise_item` in `backend/apps/valuation/services.py` (`line 959`) to save only explicit `update_fields` inside `transaction.atomic()` with `select_for_update()` so concurrent user edits are not clobbered.
- [ ] 2.3 Enforce `require_editor(request)` on `POST /spots/refresh` (`backend/apps/valuation/api.py:32-35`), restrict `?sync=true` to `DEBUG`/test mode, and dispatch `AppraisalJob` via a Celery task (`appraise_item_task`) with stale-job expiration instead of daemon threads.

## 3. Provider Resilience, Token Caching & Scraping Removal
- [ ] 3.1 Add a shared `httpx` retry/backoff wrapper and Redis-backed per-provider circuit breaker in `backend/apps/valuation/providers.py`, and add `timeout=25` to `as_completed(future_map)` in `backend/apps/valuation/services.py:789-798`.
- [ ] 3.2 Extract `_get_ebay_token` in `backend/apps/valuation/providers.py` to cache eBay OAuth2 bearer tokens in Django cache keyed by `(client_id, scope)` for `expires_in - 60` seconds.
- [ ] 3.3 Remove `ebay.com/sch/i.html` HTML scraping from `lookup_zero_key_public_comps` (`backend/apps/valuation/providers.py:668-752`), relying on official eBay APIs or Gemini Search Grounding while preserving verification links.
- [ ] 3.4 Validate/percent-encode `cert_number` in `lookup_pcgs_cert` and `lookup_psa_cert`, redact query-string API keys in `providers.py` exception logs, and increase `ValuationHistory.source` `max_length` to `32` (`models.py:38`).

## 4. Verification
- [ ] 4.1 Add unit tests for non-USD eBay comp conversion (`JPY`, `EUR`, `GBP`, unsupported currency), `Decimal` median precision, copper unit handling, eBay token caching, circuit breaker tripping/recovery, and `refresh_spot_prices` atomic separation.
- [ ] 4.2 Run `pytest` and `scripts/security_and_coverage.sh` backend checks to verify 100% pass and coverage gates.
