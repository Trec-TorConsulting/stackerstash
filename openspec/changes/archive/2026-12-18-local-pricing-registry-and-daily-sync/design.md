# Design

## Context

See `proposal.md` for the production audit of Tobey's Vault (212 items) and motivation, and `specs/` for the behavioral contracts.

Current system state and constraints:
- Static factual reference data lives in `StaticNumismaticSpec`, `StaticBanknoteSpec`, `StaticCardSpec`, `StaticGradingReference`, `StaticMarketBaseline`, and `ReferenceSyncLog` (`backend/apps/catalog/reference_models.py`), synced via `backend/apps/catalog/reference_sync.py` and scheduled via `CELERY_BEAT_SCHEDULE` in `backend/config/settings.py`.
- By contract (`openspec/specs/static-reference-completeness/spec.md`), static reference tables remain facts-only and must never duplicate copyrighted commercial price guides (Red Book, Greysheet, CDN).
- Appraisal (`backend/apps/valuation/services.py`) runs deterministic sources (`cert`, `greysheet`, `numismedia`, `card_guide`, `pricecharting`, `comps`) before checking `ai_gate.coverage_gaps()` and calling multimodal AI. Most vaults lack paid BYOK price-guide/eBay keys, leaving `AI_ESTIMATE` + `VAULT_LIKE_ITEM` + un-split `FRACTIONAL_METAL_BENCHMARK` to drive inconsistent prices.
- Uncommitted local hardening already exists in `weight_and_metal.py`, `fractional_metal.py`, `goldback.py`, `providers.py`, `canonical_identity.py`, `reference_catalog.py`, `ocr.py`, and `us_privy_errors_2026.json`; this design builds directly on top of them.

## Goals / Non-Goals

**Goals:**
- Provide a single deployment-wide **Local Pricing Registry** (`LocalPriceEntry` + `LocalPriceHistory`) backed by daily automated internet syncs from open/official feeds and licensed-safe algorithmic/curated curves.
- Guarantee deterministic, identical valuations for identical canonical items (same series/year/mint/grade/tier/finish) across scans, re-appraisals, and spot updates.
- Keep bullion, Goldbacks, and spot-pegged items smoothly responsive to 5-minute/hourly spot moves without invoking LLMs.
- Fix physical-spec leaks (double purity, clad/plated mis-typing, fractional vs. 1 oz bullion vs. copper vs. refinery bar overlap) and tighten `VAULT_LIKE_ITEM` before recalibrating existing vaults.

**Non-Goals:**
- Scraping anti-bot or ToS-restricted retail/auction HTML pages (`ebay.com`, `apmex.com`, `pcgs.com` HTML).
- Copying or redistributing copyrighted Red Book, Greysheet, or CDN price-guide grids.
- Sharing workspace BYOK credentials or workspace-scoped paid guide quotes across tenants.
- Replacing existing BYOK cert/guide/comp providers (which retain higher priority when configured).

## Decisions

### 1. Data Model (`LocalPriceEntry` & `LocalPriceHistory`)
Add two models in `backend/apps/valuation/models.py` (re-exported cleanly to admin and reference API):
- **`LocalPriceEntry`**:
  - Identity & stratification: `asset_class` (`COIN`, `BULLION`, `GOLDBACK`, `PAPER`, `CARD`, `OTHER`), `canonical_key` (`CharField(max_length=180, db_index=True)`), `grading_tier` (`RAW`, `TIER_1`, `TIER_2`, `TIER_3`), `grade_bucket` (`CharField(max_length=24)`), `finish_or_designation` (`CharField(max_length=48)`), `source_name` (`CharField(max_length=48)`), `source_priority` (`PositiveSmallIntegerField`, lower = higher priority).
  - Pricing payload: `pricing_basis` (`FIXED_USD`, `SPOT_MULTIPLIER`, `SPOT_PLUS_PREMIUM`, `FACE_VALUE`), `metal_type` (`CharField(max_length=16)`), `fine_troy_oz` (`DecimalField(14, 6)`), `low_usd` (`DecimalField(12, 2)`), `mid_usd` (`DecimalField(12, 2)`), `high_usd` (`DecimalField(12, 2)`), `spot_multiplier` (`DecimalField(10, 4)`, nullable), `premium_pct` (`DecimalField(8, 4)`, nullable), `premium_usd` (`DecimalField(12, 2)`, nullable), `face_value_usd` (`DecimalField(12, 2)`, nullable).
  - Provenance & freshness: `sample_count` (`PositiveIntegerField`), `as_of_date` (`DateField`), `expires_at` (`DateTimeField`, nullable), `is_active` (`BooleanField(default=True)`), `raw_meta` (`JSONField`), `created_at`, `updated_at`.
  - Unique constraint: `UniqueConstraint(fields=["canonical_key", "grading_tier", "grade_bucket", "finish_or_designation", "source_name"], name="uniq_local_price_entry_key")`.
  - Indexes on `(asset_class, canonical_key, is_active)` and `(source_name, as_of_date)`.
- **`LocalPriceHistory`**:
  - Stores `(canonical_key, grading_tier, grade_bucket, finish_or_designation, source_name, as_of_date, low_usd, mid_usd, high_usd, pricing_basis)` with `UniqueConstraint` per `(canonical_key, grading_tier, grade_bucket, finish_or_designation, source_name, as_of_date)` for idempotent daily snapshots and historical drift checks.

*Alternative considered*: Extending `StaticMarketBaseline` with JSON blobs. Rejected because `StaticMarketBaseline` is keyed by `(metric_kind, symbol)` for macro GSR/FX curves and lacks indexed `(canonical_key, grading_tier, grade_bucket, finish_or_designation)` lookup and multi-source priority resolution.

### 2. Canonical Pricing Key Grammar & Grade-Bucket Normalization
Define a pure helper module `backend/apps/valuation/local_pricing.py`:
- **Canonical key grammar**:
  - Coins: `coin:{country_iso}:{series_slug}:{year_or_nd}:{mint_mark_or_none}` (plus series-level fallback `coin:{country_iso}:{series_slug}:common:{grade_bucket}`).
  - Bullion: `bullion:{metal_lower}:{product_slug}:{weight_token}` (e.g. `bullion:ag:ase:1ozt`, `bullion:ag:libertad:1ozt`, `bullion:au:valcambi_bar:0.5g`, `bullion:cu:generic_round:1oz_avdp`, `bullion:au:micro_novelty:1_1000ozt`).
  - Goldbacks: `goldback:{denom_token}` (e.g. `goldback:0.25`, `goldback:0.5`, `goldback:1`, `goldback:5`).
  - Paper currency: `paper:{country_iso}:{note_type_slug}:{denom_token}` (e.g. `paper:us:frn:1`, `paper:us:silver_cert:1:1957`).
  - Trading cards: `card:{game_slug}:{set_slug}:{card_number_norm}` (matching `StaticCardSpec` normalized identifiers).
- **Grade-bucket normalization**:
  - Coins/Notes: `AG_G` (1–3), `VG_F` (4–15), `VF` (20–35), `XF` (40–45), `AU` (50–58), `MS60_62` (60–62), `MS63_64` (63–64), `MS65_66` (65–66), `MS67_68` (67–68), `MS69` (69), `MS70` (70), `PR_PF` (proofs < 69), `GENUINE` (details/genuine/damaged), `ANY` (bullion/generic).
  - Cards: `RAW_DMG`, `RAW_HP`, `RAW_MP`, `RAW_LP`, `RAW_NM`, plus graded buckets `GRADE_7`, `GRADE_8`, `GRADE_9`, `GRADE_9_5`, `GRADE_10`.
- **Resolution precedence in `lookup_local_price(item, spot_map)`**:
  1. Exact `canonical_key` + `grading_tier` + `grade_bucket` + `finish_or_designation`, ordered by `(source_priority ASC, as_of_date DESC)`.
  2. Exact `canonical_key` + `grading_tier` + adjacent `grade_bucket` interpolation (bounded linear/geometric interpolation between nearest lower/higher buckets) or `ANY` finish fallback.
  3. Series-level common-date baseline (`coin:{country}:{series}:common`) when no key-date/variety flag is set.
  4. Live-synced bullion dealer curve (`bullion:{metal}:{family}:{weight_token}`) or Goldback curve (`goldback:{denom}`).
  5. Curated product-family / refinery / micro-novelty / copper / face-value baseline.
- Versioned Redis lookup cache keyed by `ref:price:v{ver}:{hash}` (invalidated via non-blocking `cache.incr("ref:price:version")` after sync).

### 3. Daily Internet Sync Connector Architecture
Create `backend/apps/valuation/pricing_sync.py` with isolated per-source adapters (`PricingSyncAdapter`) orchestrated by `run_daily_local_pricing_sync(sources=None, offline=False, dry_run=False)`:
- **Shared HTTP hardening**: `httpx.Client` with connect/read timeouts, bounded exponential backoff on `429`/`5xx`, `MAX_SYNC_BYTES` streaming guard, ETag / `If-Modified-Since` caching in Redis, and `ReferenceSyncLog` per-source audit rows.
- **Connectors (priority order)**:
  1. `curated_packs` (priority `80`, offline-safe): loads `backend/apps/catalog/fixtures/reference/pricing/manifest.json` packs for modern circulating face-value guardrails, US banknote type/face rules, refinery fractional (`0.5g`, `1g`, `2.5g`, `5g`, `10g`, `1/10 ozt`) vs. micro-novelty (`1/1000`–`1/200 ozt`) vs. 1 oz copper (`$1.50–$3.50`) curves, and algorithmic common-date US/world baselines.
  2. `staktrakr` (priority `20`, keyless HTTPS): fetches `https://api.staktrakr.com/data/v2/goldback/latest.json`, `retail/latest.json`, tracked `retail/{slug}/latest.json`, and `spot/latest.json`. Converts live dealer retail quotes + live spot into `SPOT_PLUS_PREMIUM` / `SPOT_MULTIPLIER` entries so intraday spot movements immediately re-price items without waiting for the next day's sync.
  3. `tcgcsv` (priority `25`, keyless HTTPS): fetches `https://tcgcsv.com/tcgplayer/` category/group/price manifests for Pokémon, MTG, Yu-Gi-Oh!, Lorcana, One Piece, and Star Wars: Unlimited, filtered strictly to sets present in `StaticCardSpec` plus active `CollectionItem` cards in vaults so DB size stays bounded and fast.
  4. `scryfall` (priority `25`, keyless HTTPS): fetches `https://api.scryfall.com/bulk-data` (`default_cards` or `oracle_cards` metadata URI), streams JSON incrementally with size cap, and updates MTG finishes (`Normal` -> `usd`, `Foil` -> `usd_foil`, `Etched` -> `usd_etched`) for active vault & `StaticCardSpec` cards.
  5. `numista` (priority `30`, operator `NUMISTA_SYNC_API_KEY`): within a configurable daily request budget (`LOCAL_PRICING_NUMISTA_DAILY_BUDGET`, default `50`), fetches `/v3/types/{id}/issues/{id}/prices` and `/sales_records` prioritizing active vault coins/notes missing recent local pricing, then unpriced CORE catalog rows. Workspace BYOK `NUMISTA_KEY` remains strictly workspace-scoped.
  6. `grounded_consensus` (priority `45`, optional operator `PLATFORM_GEMINI_API_KEY`): bounded daily batch (`LOCAL_PRICING_GROUNDED_DAILY_CAP`, default `20`) using Gemini Search Grounding for canonical item identities present in vaults that still lack any `LocalPriceEntry` (e.g., niche foreign slabs/medals), requiring >=2 agreeing citations or bounding spread before persisting so repeated scans stabilize on one shared figure.

### 4. Appraisal Engine, Spec Guardrails & Peer-Anchor Hardening
Update `backend/apps/catalog/` and `backend/apps/valuation/`:
- **Spec guardrails** (executed before melt and `lookup_local_price` in `appraise_item` and `recalibrate_vault_valuations`):
  - **Double-purity guard**: When `gross_weight_grams > 0` and `weight_unit == OZ_T` and `0 < purity < 1`, detect if `weight_value` already equals `(gross_weight_grams / 31.1034768) * purity` within 2% (e.g., `0.7734 ozt` on a `26.73g` 90% Morgan dollar) and normalize `weight_value = gross_weight_grams, weight_unit = G` so `fine_troy_oz` computes `0.773451` instead of `0.696060`.
  - **Clad & plated metal guard**: Extend `weight_and_metal.py` so post-1964 US dimes/quarters/half dollars without explicit `PROOF`, `SILVER`, or `S` mint proof context, plus all `GOLD PLATED` / `RUTHENIUM PLATED` items, normalize `metal_type = NONE` (or base non-precious clad) and `fine_troy_oz = 0`.
  - **Known-series physical overrides**: Enforce exact catalog physical specs for `1957–67 Mexico 1 Peso` (`16g × 0.10 Ag = 0.051441 ozt`), Goldback fractional denominations (`1/4` and `1/2` Goldbacks = `denom / 1000` ozt overriding stale `0.001`), copper-in-title contradicting `GOLD` metal (`1 Oz .999 Copper ...` → `COPPER`, `0.910547 ozt`), S-mint US silver proof quarters (`6.25g × 0.90 Ag`), and Liberia micro-gold weight sanity checks preventing `1.0 ozt` defaults on micro issues.
  - **Fractional vs. Goldback vs. Copper split**: Finalize `fine <= MICRO_FINE_OZT_MAX` gating in `providers.py`; route `1 oz` copper rounds/bars to a fixed `$1.50–$3.50` retail band; split `0.5g–10g` refinery bullion bars (Valcambi, PAMP, Perth) to `1.15x–1.45x` melt vs. micro-novelty capsules (`1/1000`–`1/200` ozt) to `2.5x–4.5x` melt; exclude non-Goldback `1/1000 oz` Liberia bars from `GOLDBACK_EXCHANGE`.
- **Reconciliation, Sovereign Bullion Floor & Tier-3 Cap**:
  - `appraise_item` queries `lookup_local_price(item, spots)` alongside deterministic providers.
  - `reconcile_item_valuation` ranks `LOCAL_PRICE_REGISTRY` at priority `45` (below verified cert/sold comps/paid guides `10–40`, above `AI_ESTIMATE` `50` and active-only asks `60`), persisting `CollectionItem.ValuationSource.LOCAL_GUIDE = "LOCAL_GUIDE"` (added as a non-breaking `TextChoices` value).
  - **Sovereign bullion slab floor & Tier-3 slab cap**: Tier-1 sovereign bullion slabs/proofs below MS70 (e.g., `1995-S ASE Proof NGC PF67`) enforce at least the sovereign bullion dealer low floor rather than falling to raw `SPOT_MELT`; Tier-3 `OTHER` slabs (e.g., `2000-P South Carolina Quarter OTHER MS70`) are capped to raw/circulating baselines rather than Tier-1 PCGS/NGC MS70 multiples.
  - `ai_gate.coverage_gaps()` treats a non-stale `LOCAL_PRICE_REGISTRY` hit as closing the `"market"` gap (while leaving `"specs"` / `"grade"` open if missing).
- **Spot Refresh & Peer Anchor**:
  - `refresh_spot_prices`: skips `market_value_unit = melt` if `item.fine_troy_oz <= 0`; for items backed by spot-indexed `LOCAL_PRICE_REGISTRY` entries, recomputes `low`, `market`, `high` smoothly from the registry entry; enforces `melt <= low <= market <= high`.
  - `lookup_vault_like_item_anchor`: requires `series + year + mint_mark + grade_bucket` for raw numismatic coins; enables exact-identity matching for `metal_type == NONE` slabs; floors `low_usd` at `max(0, melt)`; removes `VAULT_LIKE_ITEM` from `eval_sources` when scoring `HIGH` confidence; and runs ONLY as a soft-check on ungrounded `AI_ESTIMATE` when neither `LOCAL_PRICE_REGISTRY`, a paid price guide, nor realized sold comps matched.

### 5. Canonical Appraisal Cache Unification & Gemini Search Grounding
- **Canonical Cache Key (`backend/apps/valuation/appraisal_cache.py`)**: Bump `APPRAISAL_CACHE_VERSION = 4` and align `canonical_cache_key()` with `local_pricing.py` canonical identity, `grade_bucket`, `COIN`/`FLIPPER` equivalence, and post-guardrail `fine_troy_oz` so duplicate items with minor phrasing or holder differences hit the same workspace AI cache entry.
- **Gemini Search Grounding (`backend/apps/vision/services.py`)**: Wire `google_search` tool grounding, `_extract_gemini_grounded_sources`, and `grounded_comps` parsing consistently across both Platform Gemini and BYOK Gemini appraisal paths, persisting `grounding_status` (`OK | NO_CITATIONS | FALLBACK | DISABLED`) in `ValuationHistory.raw_payload` for auditability.

### 6. Vault Recalibration & Rollout
- Add `recalibrate_vault_valuations --workspace <slug> [--dry-run | --apply]` which runs spec normalization, local pricing lookup, and deterministic reconciliation (skipping `USER`-locked market values), outputting a clear per-item diff table so operators can inspect all 212 Tobey's Vault changes before applying.

## Risks / Trade-offs

- **Third-party feed schema or availability drift (StakTrakr, TCGCSV, Scryfall)** → Adapters validate schema strictly, stream with byte caps (`MAX_SYNC_BYTES`), log failures per source to `ReferenceSyncLog`, and retain last-known-good `LocalPriceEntry` rows plus offline curated seed packs.
- **Numista free-tier rate limits (~2,000 req/month)** → Enforce a hard daily cap (`LOCAL_PRICING_NUMISTA_DAILY_BUDGET`, default 50/day ≈ 1,500/month), prioritize active vault items and unpriced CORE series, and cache issue prices across all vaults when synced with the operator key.
- **Bulk card payload memory spikes (TCGCSV / Scryfall JSON)** → Stream JSON/CSV incrementally (`ijson` / line-streaming / category-chunked fetch), filter immediately to `StaticCardSpec` sets + active vault cards, and enforce a per-feed byte cap.
- **Recalibration changing existing vault totals abruptly** → Provide `--dry-run` diff inspection first, preserve all `specs_provenance["market_value_unit"] == "USER"` overrides, and verify against a golden test suite covering all divergent Tobey's Vault clusters.

## Migration Plan

1. Add `LocalPriceEntry` and `LocalPriceHistory` models + `ValuationSource.LOCAL_GUIDE` (if added) via reversible Django schema migration.
2. Seed curated offline pricing packs (`sync_local_pricing --offline`) and verify zero-error load in SQLite (local) and Postgres (prod).
3. Run first live `sync_local_pricing --dry-run` then live sync against StakTrakr, TCGCSV, Scryfall, and optional Numista.
4. Enable daily Celery Beat task `sync-daily-local-pricing` at `04:15 UTC` (after `04:00 UTC` daily reference baselines sync).
5. Run `recalibrate_vault_valuations --workspace tobey-c024f7 --dry-run`, verify before/after parity across all divergent clusters, then run `--apply`.
