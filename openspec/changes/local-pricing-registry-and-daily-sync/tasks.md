# Tasks

## 1. Data Model & Migrations

- [x] 1.1 Add `LocalPriceEntry` and `LocalPriceHistory` models in `backend/apps/valuation/models.py`, plus `CollectionItem.ValuationSource.LOCAL_GUIDE = ("LOCAL_GUIDE", "Local Pricing Registry")` in `backend/apps/catalog/models.py`, and generate reversible Django migrations; verify `python manage.py makemigrations --check --dry-run` passes cleanly.
- [x] 1.2 Register `LocalPriceEntry` and `LocalPriceHistory` in `backend/apps/valuation/admin.py` with search and filters on `asset_class`, `source_name`, `pricing_basis`, `as_of_date`, and `is_active`; verify admin registration imports cleanly via `python manage.py check`.

## 2. Canonical Pricing Key & Lookup Engine

- [x] 2.1 Create `backend/apps/valuation/local_pricing.py` implementing canonical pricing key builders (`coin`, `bullion`, `goldback`, `paper`, `card`), grade-bucket normalization (`AG_G` through `MS70`, `PR_PF`, `GENUINE`, card `RAW_*` and `GRADE_*`), and `lookup_local_price(item, spot_map)` with precedence fallback, adjacent-grade interpolation, dynamic spot-indexed USD computation, and versioned Redis caching (`ref:price:v{ver}:*`).
- [x] 2.2 Add unit tests in `backend/apps/valuation/tests/test_local_pricing.py` verifying canonical key determinism, grade-bucket mapping, dynamic spot recalculation, precedence resolution, `0 <= melt <= low <= mid <= high` invariants, and Redis cache invalidation via `ref:price:version`; verify `pytest backend/apps/valuation/tests/test_local_pricing.py` passes.

## 3. Curated Offline Pricing Seed Packs

- [x] 3.1 Create versioned offline-safe pricing seed packs and `manifest.json` under `backend/apps/catalog/fixtures/reference/pricing/` covering US modern circulating face-value guardrails, US banknote type/face baselines, refinery fractional (`0.5g`, `1g`, `2.5g`, `5g`, `10g`, `1/10 ozt`) vs. micro-novelty (`1/1000`–`1/200 ozt`) vs. 1 oz copper (`$1.50–$3.50`) curves, and common-date US/world coin baselines (without copying commercial Red Book, Greysheet, or CDN grids).
- [x] 3.2 Implement the `curated_packs` loader in `backend/apps/valuation/pricing_sync.py` with schema validation and idempotent upsert; verify offline loading populates expected `LocalPriceEntry` rows via `pytest` unit tests.

## 4. Daily Internet Pricing Sync Adapters

- [x] 4.1 Implement the `PricingSyncAdapter` base, bounded `httpx` streaming client (timeouts, retries on `429`/`5xx`, `MAX_SYNC_BYTES` cap, `ETag`/`If-Modified-Since` caching), `LocalPriceHistory` daily snapshots, and `ReferenceSyncLog` audit logging in `backend/apps/valuation/pricing_sync.py`.
- [x] 4.2 Implement the `staktrakr` adapter syncing `goldback/latest.json`, `retail/latest.json`, tracked `retail/{slug}/latest.json`, and `spot/latest.json` from `https://api.staktrakr.com/data/v2/` into spot-indexed `LocalPriceEntry` rows; verify with mocked HTTP payloads and error-retention tests.
- [x] 4.3 Implement `tcgcsv` (`https://tcgcsv.com/tcgplayer/`) and `scryfall` (`https://api.scryfall.com/bulk-data`) streaming card pricing adapters filtered to synced `StaticCardSpec` sets and active vault cards across finishes (`Normal`, `Holofoil`, `Reverse Holofoil`, `1st Edition`, `Foil`, `Etched`); verify finish mapping, size-cap rejection, and OOM-safe streaming in tests.
- [x] 4.4 Implement the quota-budgeted `numista` adapter (`NUMISTA_SYNC_API_KEY`, configurable `LOCAL_PRICING_NUMISTA_DAILY_BUDGET`) and bounded daily `grounded_consensus` collector (`PLATFORM_GEMINI_API_KEY`, configurable `LOCAL_PRICING_GROUNDED_DAILY_CAP`), strictly keeping workspace BYOK Numista queries isolated; verify budget enforcement and tenant isolation in tests.

## 5. Celery Beat Schedule, CLI & Reference Pricing API

- [x] 5.1 Add `python manage.py sync_local_pricing` (`--source`, `--offline`, `--dry-run`) in `backend/apps/valuation/management/commands/sync_local_pricing.py` and `sync_daily_local_pricing_task` in `backend/apps/valuation/tasks.py`, scheduled daily in `backend/config/settings.py` (`CELERY_BEAT_SCHEDULE` at `04:15 UTC`) with Redis locking.
- [x] 5.2 Add rate-limited endpoints `GET /api/v1/reference/pricing/lookup` and `GET /api/v1/reference/pricing/status` in `backend/apps/catalog/reference_api.py` (never exposing API secrets); verify endpoint responses, rate limits, and auth in API tests.

## 6. Appraisal Engine, Spec Guardrails & Peer-Anchor Hardening

- [x] 6.1 Finalize physical-spec and tier guardrails across `backend/apps/catalog/weight_and_metal.py`, `fractional_metal.py`, `goldback.py`, `backend/apps/valuation/providers.py`, and `services.py`: fix double-applied purity (`0.7734 OZ_T` + `0.90` purity vs. `26.73g` gross), clear `.999 SILVER`/`GOLD` from post-1964 non-proof/non-S-mint US clad circulating coins and plated coins, enforce known-series overrides (`1957–67 Mexico 1 Peso = 16g × 0.10 Ag`, Goldback `1/4` & `1/2` `denom/1000` ozt overriding stale `0.001`, copper-in-title contradicting `GOLD`, S-mint silver proof quarters `6.25g × 0.90 Ag`, Liberia micro-gold sanity checks), gate fractional benchmarks strictly on `fine <= MICRO_FINE_OZT_MAX` with refinery/micro-novelty/copper splits, exclude non-Goldback `1/1000 oz` bars from `GOLDBACK_EXCHANGE`, enforce sovereign bullion dealer floors on Tier-1 slabs below MS70, and cap Tier-3 `OTHER` slabs to raw/circulating baselines; verify all guardrails in unit tests.
- [x] 6.2 Wire `lookup_local_price` into `appraise_item`, `reconcile_item_valuation`, and `ai_gate.coverage_gaps()` in `backend/apps/valuation/services.py` and `ai_gate.py` at priority `45` (above ungrounded `AI_ESTIMATE`, closing the `market` gap while keeping empty specs and uncovered raw grades open); verify `LOCAL_GUIDE` source attribution and `SKIPPED_COVERED` behavior in unit tests.
- [x] 6.3 Harden `refresh_spot_prices` (never zero `market_value_unit` when `fine_troy_oz <= 0`; recompute spot-indexed `LOCAL_PRICE_REGISTRY` valuations; maintain `melt <= low <= market <= high`) and `lookup_vault_like_item_anchor` (match `series + year + mint_mark + grade_bucket` for raw coins, support `metal_type == NONE` slabs, floor `low_usd >= max(0, melt)`, exclude `VAULT_LIKE_ITEM` from `HIGH` confidence, and never clamp `LOCAL_PRICE_REGISTRY`, price-guide, or sold-comp quotes); verify with unit tests.
- [x] 6.4 Unify `canonical_cache_key()` in `backend/apps/valuation/appraisal_cache.py` (`APPRAISAL_CACHE_VERSION = 4`) with `local_pricing.py` canonical identity, `COIN`/`FLIPPER` equivalence, `grade_bucket`, and post-guardrail `fine_troy_oz`; verify duplicate-item cache hit unit tests pass.
- [x] 6.5 Audit and wire Gemini Search Grounding (`google_search` tool, `groundingMetadata` → `grounded_comps` extraction, and `grounding_status` diagnostics) across both Platform Gemini and BYOK Gemini paths in `backend/apps/vision/services.py`; verify with mocked Gemini grounding unit tests.

## 7. Golden Calibration Suite & Vault Recalibration Command

- [x] 7.1 Add `backend/apps/valuation/management/commands/recalibrate_vault_valuations.py` supporting `--workspace`, `--dry-run`, and `--apply` to re-normalize specs and re-price items via `LOCAL_PRICE_REGISTRY` and deterministic sources while preserving `specs_provenance["market_value_unit"] == "USER"` locks.
- [x] 7.2 Add a golden calibration regression test suite in `backend/tests/test_tobey_vault_calibration.py` covering all divergent sample clusters and Gap A–D cases (Morgan Dollars including `1880-O MS62`, 1 oz Copper Rounds including `1 Oz .999 Copper Medical Marijuana`, 1 oz Libertads/RCM bars/`1995-S ASE PF67`, `0.5g Valcambi` vs. `2026 Liberia Gold Coin` / `1/1000 oz` bars vs. `2028 Utah 1/4 Goldback`, duplicate `St. Helena NGC MS68` cache/pricing parity, `2007-S Utah Proof Quarter`, `2000-P SC Quarter OTHER MS70`, Samoa 1g Silver, `1957 Mexico 1 Peso`, clad quarters/dimes/nickels, 1943 gold-plated steel cent, ordinary `$1` FRNs), and run `ruff check` + full `pytest` suite to confirm zero regressions.
