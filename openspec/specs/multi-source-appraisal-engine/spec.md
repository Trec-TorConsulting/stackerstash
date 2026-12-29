# multi-source-appraisal-engine Specification

## Purpose
Replaces the early-exit valuation waterfall with a concurrent multi-source appraisal engine that aggregates live melt floor, numismatic price guides, cert lookups, realized sold comps, and multimodal AI into a reconciled market range and audit trail.

## Requirements

### Requirement: Non-short-circuiting multi-source appraisal
The system SHALL dispatch `AppraisalJob` and CSV batch appraisal execution exclusively to hardened Celery tasks (never spawning in-process `threading.Thread(..., daemon=True)` workers), remove `?sync=true` from the public `POST /items/{item_id}/appraise` endpoint, enforce per-workspace rate limits and active-job concurrency caps, validate/URL-encode `cert_number` in PCGS/PSA calls, redact query-string API keys from `httpx` exception logs, and enforce `require_editor(request)` on `POST /spots/refresh`. Deterministic sources (melt, certs, guides, card prices, and comps) SHALL all run. The multimodal AI provider call SHALL wait until those sources finish and SHALL run only when the detail-coverage checklist is still open.

#### Scenario: Appraisal requests dispatch to Celery without sync DoS or daemon threads
- **WHEN** an editor triggers `POST /items/{item_id}/appraise` or imports a CSV batch
- **THEN** the endpoint creates an `AppraisalJob` atomically and enqueues a Celery task without spawning a daemon thread or honoring `?sync=true` in production

#### Scenario: Viewer cannot trigger spot price refresh
- **WHEN** a workspace `VIEWER` calls `POST /spots/refresh`
- **THEN** `require_editor(request)` rejects the request with HTTP 403

#### Scenario: Bullion-weighted numismatic coin without BYOK price guides
- **WHEN** an appraisal runs for a silver coin with non-zero melt value and no PCGS or Greysheet credentials configured
- **THEN** the system computes the live melt floor, runs realized comp lookup, and calls multimodal AI if those results leave a detail gap, rather than terminating at `SPOT_MELT`

#### Scenario: Certified PCGS coin with melt value
- **WHEN** an appraisal runs for a PCGS-certified coin with a valid cert number and PCGS token
- **THEN** the system records both the live melt value and the PCGS price guide value, and preserves any additional comp or AI context in the appraisal payload

### Requirement: Additional market and cert data providers
The system SHALL support workspace BYOK or public lookups for NGC/PMG/CACG/ANACS cert metadata, NumisMedia FMV, and realized sold marketplace comps alongside PCGS and Greysheet.

#### Scenario: NumisMedia FMV lookup for raw US coin
- **WHEN** an appraisal runs for an uncertified US coin with year, denomination, and estimated or cataloged grade
- **THEN** the system queries NumisMedia FMV (when enabled) and includes the matched grade FMV in the candidate valuation sources

#### Scenario: Realized sold comps aggregation
- **WHEN** an appraisal runs with marketplace comps enabled for an item
- **THEN** the system retrieves recent sold listings matching the item title, year, mint mark, and grade, filters statistical outliers, and records Low, Median, and High realized prices

### Requirement: Reconciled market valuation and confidence scoring
The system SHALL reconcile collected source quotes into `market_value_unit`, `market_value_low`, `market_value_high`, `valuation_source`, and `valuation_confidence` using strict `Decimal` arithmetic, `statistics.median` on `Decimal` values, and `ROUND_HALF_UP` penny quantization.

#### Scenario: Verified cert and sold comps agree
- **WHEN** a third-party price guide (PCGS or Greysheet) and realized sold comps both return values within normal market spread
- **THEN** the system sets `valuation_confidence` to `HIGH`, marks `is_estimate` as `false`, and sets `market_value_low` and `market_value_high` from the observed spread

#### Scenario: AI-only valuation fallback
- **WHEN** no verified price guide or sold comps return a match and only multimodal AI produces an appraisal
- **THEN** the system sets `valuation_source` to `AI_ESTIMATE`, marks `is_estimate` as `true`, and sets `valuation_confidence` to `LOW` or `MEDIUM` based on photo availability

#### Scenario: Odd-cent and fractional Decimal median calculation
- **WHEN** trimmed comp quotes contain `Decimal` values whose median is an average of two middle values
- **THEN** the system computes the median directly on `Decimal` without converting to `float` and quantizes to `0.01` with `ROUND_HALF_UP`

#### Scenario: Copper spot price unit normalization
- **WHEN** `gold-api.com` returns a copper (`HG`) quote with unit `lb`, `kg`, `g`, `oz`, or `ozt`
- **THEN** the system converts using the exact factor for that explicit unit and skips/logs any unrecognized unit

### Requirement: Full multi-source valuation audit trail
The system SHALL persist every source quote, reconciled range, confidence score, and itemized rationale in `ValuationHistory.raw_payload` for each completed appraisal.

#### Scenario: Viewing historical appraisal details
- **WHEN** an appraisal completes
- **THEN** a new `ValuationHistory` record is created containing the normalized per-source quotes, timestamps, errors/skips, and final reconciliation metadata

### Requirement: Graceful per-provider fault isolation
The system SHALL isolate external provider failures using bounded retries with exponential backoff on transient `429`/`5xx`/transport errors, per-provider Redis circuit breakers, an overall thread-pool timeout, and sanitized exception logging.

#### Scenario: External price guide times out
- **WHEN** Greysheet or NumisMedia times out or returns a 5xx error during an appraisal
- **THEN** the system logs the provider failure in the appraisal metadata and continues reconciling the remaining sources (e.g., melt floor, comps, AI)

#### Scenario: Circuit breaker opens after repeated provider failures
- **WHEN** an external valuation provider fails consecutively beyond the configured threshold
- **THEN** the circuit breaker opens for the cooldown window, subsequent appraisals skip that provider immediately without blocking worker threads, and other sources still complete

#### Scenario: Query-string API key redaction on HTTP error
- **WHEN** a provider such as PriceCharting returns an HTTP `4xx`/`5xx` error on a request containing a query-string credential
- **THEN** the system redacts secret query parameters before logging or persisting any error message

### Requirement: Goldback Exchange Rate valuation benchmark
The system SHALL compute a Goldback Exchange Rate benchmark (`~1.95x–2.10x` live 24K gold melt value, reflecting Aurum manufacturing and official Goldback currency exchange parity) for recognized Goldback items, expose it in appraisal source breakdowns and drivers, and ground unverified AI estimates against the Goldback benchmark band when realized comps are absent.

#### Scenario: Appraise a 1/4 Goldback with live gold spot price
- **WHEN** `appraise_item` evaluates a `1/4 Goldback` (`0.000250 ozt` 24K gold) with a live gold melt value of `$0.96`
- **THEN** the appraisal records a `GOLDBACK_EXCHANGE` benchmark around `$1.87–$2.02` (`~2.0x` melt) and prevents unverified AI estimates from inflating the market value to unrealistic multiples (such as `$45.00`)

### Requirement: Trading card market pricing and cert providers
The system SHALL integrate trading card pricing and cert lookup providers—including TCGdex / TCGplayer market prices, Scryfall prices (for MTG), PriceCharting (when BYOK key is configured), and PSA/CGC/BGS cert verification—into the concurrent appraisal engine for `CARD` and card-slabbed `SLAB` items.

#### Scenario: Appraising a raw Pokémon card using Pokémon TCG API / TCGplayer market data
- **WHEN** an appraisal runs for a `CARD` item with `card_game="Pokémon"` and valid card name/number/set
- **THEN** the engine queries the TCGdex / TCGplayer pricing source, records finish-matched (e.g., Normal vs. Holo vs. 1st Edition) low/market/high quotes, and skips numismatic-only providers (PCGS, Greysheet, NumisMedia, Numista, spot melt)

#### Scenario: Appraising a PSA-slabbed trading card with cert lookup
- **WHEN** an appraisal runs for a `SLAB` or `CARD` item with `grading_service="PSA"` and a `cert_number`
- **THEN** the engine queries PSA cert metadata (when configured) alongside eBay sold comps and PriceCharting/AI estimates, recording all candidate quotes in `ValuationHistory.raw_payload`

#### Scenario: Skipping bullion melt floor for trading cards
- **WHEN** an appraisal runs for any `CARD` item (`metal_type="NONE"`)
- **THEN** the engine omits `SPOT_MELT` from candidate valuation sources and anchors the appraisal on card price guides, realized comps, and AI estimates

### Requirement: PSA population and spec metadata extraction
The system SHALL extract `SpecID`, `TotalPopulation`, `PopulationHigher`, and label/qualifier attributes from PSA Public API cert lookup responses when `PSA_API_TOKEN` is configured, and cache them alongside the cert record.

#### Scenario: PSA cert lookup returns population data
- **WHEN** a user appraises or looks up a PSA-graded card with a valid `PSA_API_TOKEN`
- **THEN** the system stores and returns `psa_spec_id`, `total_population`, and `population_higher` in the valuation and cert metadata

### Requirement: PriceCharting multi-grade and all-card-type pricing
The system SHALL map PriceCharting API price fields across ungraded and graded tiers (including `PSA 7`, `PSA 8`, `PSA 9`, `PSA 10`, `BGS 9.5`, `BGS 10`, `CGC 10`, `SGC 10`, and `TAG 10`) for all trading card categories (TCG and Sports) when `PRICECHARTING_API_KEY` is configured.

#### Scenario: Graded card matches PriceCharting tier
- **WHEN** a card is graded `BGS 9.5` and PriceCharting returns a `bgs-9-5-price` (or equivalent graded field)
- **THEN** the system uses that tier's price as the primary PriceCharting valuation rather than falling back to ungraded

#### Scenario: Ungraded card uses loose price
- **WHEN** a card has no grading service or grade
- **THEN** the system uses PriceCharting's `loose-price` normalized to USD

### Requirement: Optional BYOK TCGplayer pricing provider
The system SHALL support optional BYOK `TCGPLAYER_CLIENT_ID` and `TCGPLAYER_CLIENT_SECRET` credentials using OAuth2 client-credentials flow (`/token`) to fetch Market, Low, Mid, High, and Buylist pricing from `api.tcgplayer.com`, and SHALL skip the API call without error when credentials are not configured.

#### Scenario: TCGplayer credentials configured
- **WHEN** both `TCGPLAYER_CLIENT_ID` and `TCGPLAYER_CLIENT_SECRET` are configured for the tenant
- **THEN** the appraisal engine exchanges them for a bearer token, queries TCGplayer pricing, and includes Market/Low/Mid/High comps in the appraisal result

#### Scenario: TCGplayer credentials not configured
- **WHEN** TCGplayer credentials are absent
- **THEN** the appraisal engine skips the TCGplayer API provider and relies on configured alternatives and deep-link comps

### Requirement: Optional BYOK Collectr pricing provider
The system SHALL support an optional BYOK `COLLECTR_API_KEY` credential for approved Collectr API partners to fetch card market valuations, and SHALL skip the provider gracefully when not configured.

#### Scenario: Collectr API key not configured
- **WHEN** `COLLECTR_API_KEY` is not set
- **THEN** the appraisal engine skips Collectr API calls without raising an error

### Requirement: Grade- and Condition-Aware Source Weighting
The appraisal engine SHALL weight and prioritize pricing sources based on provenance, recency, and grade/condition match: cert-verified grading APIs (PCGS, NGC, PMG, PSA) > blended real-world market comps (averaging verified sold sales and active asking listings) > exact-grade sold marketplace comps > condition-adjusted price guides (Greysheet, NumisMedia, PriceCharting, TCGplayer, Scryfall) > active asking comps > deployment-wide `LOCAL_PRICE_REGISTRY` (live-synced internet feeds before curated curves) > multimodal AI appraisal > bullion dealer or Goldback exchange benchmarks > spot melt value.

#### Scenario: Precious-metal item never valued below melt
- **WHEN** a bullion, coin, or round item with `fine_troy_oz > 0` is appraised and external comps or guides return a value below `melt_value_unit`
- **THEN** the engine SHALL clamp `market_value_unit` to at least `melt_value_unit` and record `melt_floor_applied` in valuation drivers.

#### Scenario: Graded slab prioritizes cert-verified or exact-grade comps
- **WHEN** an item has `grading_service != NONE` and a `cert_number` or `grade`
- **THEN** the engine SHALL prefer cert-verified pricing or comps matching the exact grade over ungraded/raw comps.

#### Scenario: Blended real-world comps supersede unverified AI estimates
- **WHEN** an appraisal retrieves verified eBay comps with both sold and active listings and also runs an ungrounded AI appraisal
- **THEN** the engine SHALL prioritize the blended real-world comps value over the AI estimate as the primary market valuation

#### Scenario: Local pricing registry supersedes ungrounded AI estimates
- **WHEN** an item has no paid price guide or realized sold comps, and `LOCAL_PRICE_REGISTRY` returns a valid quote
- **THEN** the engine SHALL prioritize `LOCAL_PRICE_REGISTRY` over ungrounded `AI_ESTIMATE` so identical items receive consistent valuations

### Requirement: Scheduled Background Re-Appraisal
The system SHALL execute `AppraisalJob` and `reappraise_stale_items_task` via Celery workers with explicit timeouts, stale-job expiration, and `update_fields` persistence, keeping external spot-price HTTP calls outside `@transaction.atomic`.

#### Scenario: Transient provider outage retries safely without duplicate work
- **WHEN** a Celery valuation task encounters a transient `httpx.TransportError` or worker SIGTERM
- **THEN** `acks_late=True` and `autoretry_for` re-queue the task with exponential backoff up to `max_retries=3` using JSON serialization

#### Scenario: Manual user value override is preserved
- **WHEN** an item has a user-locked or `USER`-provenance `market_value_unit`
- **THEN** the scheduled re-appraisal task SHALL skip overwriting `market_value_unit` while still updating `melt_value_unit` and reference metadata.

#### Scenario: Spot refresh decouples HTTP from database transaction
- **WHEN** `refresh_spot_prices` fetches live spot quotes from `gold-api.com`
- **THEN** it acquires the cooldown lock atomically via `cache.add`, completes HTTP fetches before opening `@transaction.atomic`, and updates bullion items via `bulk_update`

#### Scenario: Concurrent user edit during background appraisal
- **WHEN** a user edits `title`, `quantity`, or `notes` while an `AppraisalJob` is running
- **THEN** `appraise_item` persists only explicit valuation/spec `update_fields` and does not overwrite the user's concurrent edits

### Requirement: Multi-source consensus pricing across 2 to 3 independent sources
The appraisal engine SHALL aggregate and synthesize market pricing from at least 2 to 3 independent sources when available (combining realized sold comps, active asking supply, spot melt floor, official cert/guide pricing, and search-grounded estimates) to produce an accurate, balanced real-world market value.

#### Scenario: Synthesis of 3 independent sources
- **WHEN** an item appraisal collects quotes from live spot melt, marketplace sold/active comps, and an official price guide or grounded citation
- **THEN** the system reconciles the sources into a multi-source blended market value, calculates confidence as `HIGH`, and records all contributing sources in the appraisal history

#### Scenario: Fallback when only 1 or 2 sources exist
- **WHEN** an item lacks price guide coverage and only has live spot melt plus marketplace comps
- **THEN** the engine blends the available sources, enforces the melt floor invariant ($P_{\text{market}} \ge P_{\text{melt}}$), and assigns confidence as `MEDIUM`

### Requirement: Orphaned AppraisalJob recovery and concurrency lock
The system SHALL enforce a partial unique constraint on `AppraisalJob(item)` for `status IN ('PENDING', 'RUNNING')` using `transaction.atomic()` and `select_for_update()`, automatically expire stale `PENDING`/`RUNNING` jobs older than 5 minutes as `FAILED` both on new appraisal requests and via a periodic Celery Beat sweep, and apply `update_fields` on `CollectionItem.save()` to avoid clobbering concurrent user edits.

#### Scenario: Stale orphaned job is recovered so item can be re-appraised
- **WHEN** an `AppraisalJob` remains `PENDING` or `RUNNING` beyond the 5-minute staleness threshold
- **THEN** the recovery check marks it `FAILED` with a timeout reason and allows a new `AppraisalJob` to be created and enqueued

### Requirement: Hardened spot refresh and cert URL construction
The system SHALL require `EDITOR` or higher workspace role on `POST /spots/refresh` and validate/percent-encode `cert_number` before interpolating into PCGS or PSA API URLs.

#### Scenario: Viewer blocked from refreshing spot prices
- **WHEN** a workspace member with `VIEWER` role sends `POST /api/v1/valuation/spots/refresh`
- **THEN** the system rejects the request with HTTP `403`

#### Scenario: Path traversal characters rejected in cert lookup
- **WHEN** a `cert_number` contains `/`, `..`, `?`, or `#`
- **THEN** `lookup_pcgs_cert` and `lookup_psa_cert` reject it before issuing any outbound HTTP request

### Requirement: Appraisal merges local static reference specs before guessing
The system SHALL include a confident local static reference match (and local paper/serial analyzers when applicable) as an explicit specification source during appraisal merge, applying it to empty non-USER fields before or alongside external catalog providers, and before AI inferred specs fill remaining gaps.

#### Scenario: Static mintage preferred over AI guess when both available
- **WHEN** appraisal has a static match mintage and an AI `inferred_specs.mintage` for an empty item field
- **THEN** the item stores the static mintage with static provenance rather than the AI value

#### Scenario: AI still fills gaps static data lacks
- **WHEN** static match lacks designer but AI inferred specs include designer and the field is empty
- **THEN** designer is stored with AI provenance after static merge leaves it empty

### Requirement: Appraisal records key-date and collectibility-aligned facts when known
The system SHALL persist key-date status from local reference onto the item when matched (dedicated field or equivalent attribute) during appraisal/hydration, and SHALL NOT rely solely on AI `collectibility_tier` as the only stored key-date signal when the corpus provides an explicit flag.

#### Scenario: Key-date flag stored from corpus during appraisal
- **WHEN** appraisal matches a corpus row with `is_key_date=true` and the item lacks key-date metadata
- **THEN** the item stores key-date true for client display after appraisal

### Requirement: AI appraisal runs only for uncovered details
The system SHALL call the multimodal AI provider only when a detail gap remains after deterministic sources. A gap is an empty enrichable spec field, a raw grade that is neither user-locked nor covered by an exact photo observation, a missing narrative field, or the lack of a non-melt market quote. Melt alone SHALL NOT close the market gap for a coin, note, or card. A valid `LOCAL_PRICE_REGISTRY` match SHALL close the market gap while leaving empty specs or uncovered raw grades open for enrichment.

#### Scenario: Fully covered slab is not sent to AI
- **WHEN** appraisal of a certified coin already has a price-guide or `LOCAL_PRICE_REGISTRY` quote, filled specs, a certified grade, and narrative fields
- **THEN** the system makes no AI provider request, leaves those fields unchanged, and records `SKIPPED_COVERED` in the valuation audit

#### Scenario: Numismatic coin with only melt still calls AI
- **WHEN** appraisal of a coin has a melt value, no guide, `LOCAL_PRICE_REGISTRY`, or comp quote, and empty specs
- **THEN** the system calls the AI provider and does not finish on melt alone

#### Scenario: Vault peer median does not close the market gap
- **WHEN** the only non-melt figure is a median of other items in the same vault
- **THEN** the market gap stays open and AI is still eligible

#### Scenario: Covered grade forces a text-only AI call
- **WHEN** a raw grade is user-locked or already stored for the current exact photo bytes, and a market or spec gap remains
- **THEN** the AI request omits the photos and does not replace the stored grade

#### Scenario: Bullion with a dealer quote and full specs skips AI
- **WHEN** a cataloged round has fine weight, a dealer, `LOCAL_PRICE_REGISTRY`, or exchange benchmark, no empty enrichable spec, no raw-grade gap, and narrative fields
- **THEN** the system records `SKIPPED_COVERED` and does not call the AI provider

#### Scenario: Skipped AI performs no provider call
- **WHEN** the checklist is covered
- **THEN** the appraisal completes with no outbound AI HTTP request and does not count a platform vision unit

### Requirement: Cached AI payload still runs live market sources
The system SHALL treat a cached AI appraisal payload as the AI source only. Guides, certs, comps, and melt SHALL still run and SHALL still be preferred over the cached AI quote under the existing source order.

#### Scenario: Greysheet still runs on an AI cache hit
- **WHEN** an appraisal has a fresh cached AI payload and Greysheet credentials are configured
- **THEN** the system queries Greysheet and records that quote in the valuation audit beside the cached AI source

#### Scenario: Audit labels the AI source as a cache hit
- **WHEN** the AI payload is served from cache
- **THEN** the valuation audit records `CACHE_HIT` and does not claim a new provider call

### Requirement: Physical specification and melt-floor guardrails
The system SHALL normalize physical specs before valuation to prevent double-applied purity on 90% US silver coins, clear precious metal tags from post-1964 clad and plated coins, resolve copper-vs-gold title conflicts, and enforce exact known-series specifications for 1957–1967 Mexico 1 Peso coins, fractional Goldbacks, S-mint silver proofs, and micro-gold issues.

#### Scenario: Double-applied purity on 90% silver dollar is corrected
- **WHEN** an 1880-O Morgan Silver Dollar has `weight_value = 0.7734`, `weight_unit = OZ_T`, `gross_weight_grams = 26.73`, and `purity = 0.90`
- **THEN** physical normalization derives `fine_troy_oz` from `26.73g * 0.90` (`0.773451` ozt) rather than `0.696060` ozt

#### Scenario: Modern clad and gold-plated coins keep non-precious melt
- **WHEN** a `2014 Arches National Park Quarter` (P/D/unknown mint) or `1943 Steel Wheat Cent 24kt Gold Plated` is appraised
- **THEN** the system clears erroneous `.999 SILVER` or `GOLD` bullion weight so melt remains `$0.00`

#### Scenario: Known-series overrides enforce Mexico Peso, Goldback, and copper specs
- **WHEN** a `1957 Mexico 1 Peso`, a `1/4 Goldback` carrying stale `0.001` ozt, an S-mint silver proof quarter, or a `1 Oz .999 Copper` round tagged `GOLD` is normalized
- **THEN** the system applies `16g * 0.10` Ag for the Peso, `0.000250` ozt Au for the 1/4 Goldback, `6.25g * 0.90` Ag for the S-mint proof quarter, and `COPPER` (`0.910547` ozt) for the copper round

### Requirement: Bullion benchmark, fractional split, and third-tier slab guardrails
The system SHALL require `fine_troy_oz <= MICRO_FINE_OZT_MAX` for fractional benchmarks, separate refinery bullion bars from micro-novelty rounds and fixed-band 1 oz copper rounds, exclude non-Goldback `1/1000 oz` bars from `GOLDBACK_EXCHANGE`, enforce bullion dealer floors on Tier-1 sovereign bullion slabs below MS70, and cap Tier-3 `OTHER` slabs to raw/circulating baselines.

#### Scenario: Full 1 oz silver and copper bullion bypasses micro-fractional multiplier
- **WHEN** a `1 Oz Royal Canadian Mint Silver Bar` or `1 Oz Copper Round` is evaluated
- **THEN** `lookup_fractional_metal_benchmark` returns `None` and the item uses bullion or fixed `$1.50–$3.50` copper retail curves instead of micro-fractional multipliers

#### Scenario: Refinery fractional bars and non-Goldback 1/1000 oz bars use distinct bands
- **WHEN** a `Valcambi 0.5g Gold Bar` and a `2026 Liberia 1/1000 Oz Gold Bar` are appraised
- **THEN** the Valcambi bar uses the tight refinery fractional band (`~1.15x–1.45x` melt) while the Liberia bar uses the micro-novelty band (`~2.5x–4.5x` melt) and is excluded from `GOLDBACK_EXCHANGE`

#### Scenario: Tier-1 sovereign bullion proof below MS70 keeps dealer floor
- **WHEN** a `1995-S American Silver Eagle Proof (NGC PF67)` has an AI quote slightly below melt
- **THEN** the engine applies at least the sovereign bullion dealer low floor rather than falling to raw `SPOT_MELT`

#### Scenario: Tier-3 OTHER MS70 slab is capped to raw baseline
- **WHEN** a circulating coin in an `OTHER` `MS70` holder (such as `2000-P South Carolina Washington Quarter`) is appraised without verified Tier-1 comps
- **THEN** its market valuation is capped to the raw/circulating baseline rather than Tier-1 PCGS/NGC `MS70` multiples

### Requirement: Spot-refresh range and non-zero invariants
During `refresh_spot_prices`, the system SHALL NOT overwrite `market_value_unit` to `0.00` when `fine_troy_oz <= 0`, SHALL recompute spot-indexed `LOCAL_PRICE_REGISTRY` valuations dynamically when spot changes, and SHALL maintain `melt_value_unit <= market_value_low <= market_value_unit <= market_value_high`.

#### Scenario: Zero fine-weight item is not zeroed on spot refresh
- **WHEN** `refresh_spot_prices` encounters an item with `valuation_source = SPOT_MELT` and `fine_troy_oz == 0`
- **THEN** the item's existing positive `market_value_unit` is preserved rather than overwritten to `0.00`

#### Scenario: Spot move keeps low/market/high range consistent
- **WHEN** live spot updates a spot-indexed or `SPOT_MELT` item
- **THEN** `market_value_low` and `market_value_high` are updated so `melt_value_unit <= market_value_low <= market_value_unit <= market_value_high` holds

### Requirement: Grade- and identity-safe vault peer consistency check
The system SHALL restrict `lookup_vault_like_item_anchor` on raw numismatic coins to matching `series`, `year`, `mint_mark`, and `grade_bucket`, support exact-identity matching for `metal_type == NONE` slabs, floor `low_usd` at `max(0, melt_value_unit)`, exclude `VAULT_LIKE_ITEM` from inflating `HIGH` confidence, and never clamp `LOCAL_PRICE_REGISTRY`, price-guide, or sold-comp valuations.

#### Scenario: Uncirculated Morgan dollar is not clamped to circulated peers
- **WHEN** an `1880-O Morgan Silver Dollar (MS62)` is appraised alongside `VF30` common-date Morgans
- **THEN** `lookup_vault_like_item_anchor` does not match the `VF30` peers and does not clamp the `MS62` valuation downward

#### Scenario: Vault peer anchor does not override local pricing registry
- **WHEN** an appraisal already has a valid `LOCAL_PRICE_REGISTRY`, price-guide, or realized-comp quote
- **THEN** `VAULT_LIKE_ITEM` does not clamp or replace that quote

### Requirement: Non-Bullion SPOT_MELT Guard
The valuation engine SHALL NOT assign or retain `SPOT_MELT` as `valuation_source` for any item where `metal_type` is `NONE` or `melt_value_unit <= 0`.

#### Scenario: No-metal NGC slab is never valued as SPOT_MELT
- **WHEN** an item with `metal_type = "NONE"` (e.g., a `1948-S Jefferson Nickel` in `NGC MS 65`) is reconciled or refreshed
- **THEN** `SPOT_MELT` is excluded as a candidate valuation source and never persisted as `valuation_source`

### Requirement: Accurate Fractional and Gram Weight Normalization
Fractional and gram weight normalization SHALL preserve explicit gram weights (including decimal grams such as `1.6g` and `1g` character/Finecard silver bars) and `1 oz` copper rounds without defaulting to `1/500 ozt` (`0.002 ozt` / `0.001998 ozt` fine) or `1 ozt`.

#### Scenario: Decimal gram silver round preserves gram weight
- **WHEN** an item title specifies `1.6g` (e.g., `Dbd Cannabis Leaf 1.6g Silver Round`)
- **THEN** normalization does not force `1/500_OZ_T` (`0.002 ozt`) and preserves `1.6 G` (`~0.0514 ozt` fine silver)

#### Scenario: 1 oz copper round is not misread as 1/500 ozt
- **WHEN** an item title specifies `1 Oz .999 Copper` without a `1/500` stamp
- **THEN** fractional metal normalization does not overwrite its weight with `0.002 ozt`

### Requirement: Impossible Grade and Series-Year Sanity Checks
The valuation and identity pipeline SHALL flag or sanitize impossible grade/holder combinations (such as `MS70` on `OTHER`/third-tier holders for business-strike coins) and impossible series years (such as Barber Half Dollars outside `1892-1915`) before valuation and AI estimation.

#### Scenario: Impossible MS70 on third-tier business-strike quarter is capped
- **WHEN** a `2000-P` business-strike State Quarter has `grading_service = "OTHER"` and `grade = "MS70"`
- **THEN** valuation treats the grade as unverified/impossible for a business strike and caps it to raw/circulating baseline rather than MS70 Tier-1 pricing

#### Scenario: Out-of-range series year is flagged before valuation
- **WHEN** a `Barber Half Dollar` carries an impossible year such as `1991` (outside `1892-1915`)
- **THEN** the sanity check records a warning/driver and avoids treating the impossible year as a valid date

### Requirement: Key-Date and Variety Protection in Local Pricing
`LOCAL_GUIDE` lookup SHALL NOT short-circuit post-1964 US coins to generic circulating clad baselines when `is_key_date` is True or a recognized key-date/semi-key variety (such as `1970-S Small Date`) is present.

#### Scenario: 1970-S Small Date Lincoln Cent bypasses generic clad cent pricing
- **WHEN** `lookup_local_price` evaluates a `1970-S Small Date Lincoln Memorial Cent` (or any item with `is_key_date = True`)
- **THEN** it does not return the generic `coin:us:circulating_clad:cent` baseline, allowing numismatic guide/AI/comps valuation to prevail

### Requirement: Pokémon quotes match the variant
A Pokémon price quote SHALL come from the variant matching the item's finish and edition. If the variant is ambiguous or has no price, the provider SHALL return no quote.

#### Scenario: Ambiguous variant
- **WHEN** a Base Set card has several priced variants and the item states no edition
- **THEN** no quote is returned from this provider

#### Scenario: Exact variant
- **WHEN** the item states holo 1st Edition
- **THEN** the quote comes from that variant
