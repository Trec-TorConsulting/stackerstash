# Proposal

## Why

An audit of all 212 live items in **Tobey's Vault** in production revealed severe valuation inconsistency across identical or same-type items:
- Workspaces without paid eBay, Greysheet, or NumisMedia credentials fall back to per-item ungrounded LLM calls (`AI_ESTIMATE`), producing 2×–9× spreads on identical items (e.g., two `2020 St. Helena 10p Spade Guinea NGC MS68` slabs valued at `$45.00` vs `$20.00`; two `2007-S Utah Silver Proof Quarter NGC PF67` slabs at `$20.00` vs `$180.00`).
- Coarse vault peer anchoring (`VAULT_LIKE_ITEM`) matches raw coins by metal, weight, and a single title word while ignoring year, mint mark, and grade—crushing an `1880-O Morgan Dollar (MS62)` from `$180.00` down to `$31.82` based on VF/AU common-date peers, and skipping `metal=NONE` slabs completely.
- Physical-spec and benchmark leaks distort melt and retail floors: 90% US silver dollars suffer double-applied purity (`0.6961 ozt` vs `0.7735 ozt`), modern clad quarters/dimes/nickels are tagged `.999 SILVER` (`$3.10–$7.75` melt), gold-plated cents receive 24K gold melt (`$576.47`), `FRACTIONAL_METAL_BENCHMARK` leaks onto 1 oz silver/copper items (`1 oz RCM Silver Bar` overwritten to `$78.48`, `1 oz Copper Rounds` spread `$0.25–$23.00`), `0.5g` refinery bars get micro-novelty multipliers (`$207.66` on `$58.58` melt), and spot refreshes drift `market_value_unit` below `market_value_low` or overwrite `fine_troy_oz == 0` items to `$0.00`.

Building a **Local Pricing Registry** populated by **daily automated internet syncs** across open/official public feeds and licensed-safe algorithmic curves eliminates per-scan LLM randomness and guarantees consistent, spot-responsive valuations across all item types we scan and store.

## What Changes

- **Local Pricing Registry**: Introduce `LocalPriceEntry` and `LocalPriceHistory` models storing normalized, canonical valuations (`low_usd`, `mid_usd`, `high_usd`, `pricing_basis`, spot multipliers/premiums, grade bucket, grading tier, finish/designation, source provenance, and freshness timestamps) keyed deterministically by canonical item identity.
- **Daily Automated Internet Pricing Syncs**: Add a pluggable daily sync pipeline (`sync_local_pricing` CLI + daily Celery Beat task `sync-daily-local-pricing`) pulling open, terms-compliant, and operator-configured internet pricing feeds without copying copyrighted Red Book/Greysheet/CDN tables:
  1. **StakTrakr v2 (`api.staktrakr.com/data/v2/`)**: Keyless daily JSON for Goldback official exchange rates (`goldback/latest.json`), multi-dealer bullion retail low/median/high prices and spot premiums (`retail/latest.json`, `retail/{slug}/latest.json`), and spot cross-check feeds (`spot/latest.json`).
  2. **TCGCSV (`tcgcsv.com/tcgplayer/`)**: Keyless daily TCGplayer market/low/mid/high pricing mirror across Pokémon, Magic: The Gathering, Yu-Gi-Oh!, Disney Lorcana, One Piece, and Star Wars: Unlimited by card finish, filtered to synced catalog sets and active vault cards.
  3. **Scryfall Bulk Data (`api.scryfall.com/bulk-data`)**: Official daily MTG bulk pricing (`usd`, `usd_foil`, `usd_etched`).
  4. **Numista API v3 (`api.numista.com/v3/`)**: Quota-budgeted daily sync (via operator `NUMISTA_SYNC_API_KEY`) for grade-stratified US & world coin and banknote market values and sales records, while keeping workspace BYOK Numista queries strictly tenant-scoped.
  5. **Optional Configured & Grounded Consensus Feeds**: Support optional operator feeds (e.g., PriceCharting, PCGS) and a bounded daily Gemini Search Grounding consensus collector for unpriced active vault identities.
  6. **Algorithmic & Curated Baseline Curves**: Versioned offline-safe packs (`backend/apps/catalog/fixtures/reference/pricing/`) for modern circulating face-value guardrails, US banknote face/type baselines, refinery fractional vs. micro-novelty vs. 1 oz copper curves, and algorithmic mintage/grade valuation baselines where open feeds lack coverage.
- **Appraisal Engine, Spec Guardrails & Peer-Anchor Hardening**:
  - Wire `LOCAL_PRICE_REGISTRY` into `appraise_item`, `reconcile_item_valuation`, `coverage_gaps`, and `refresh_spot_prices` directly above ungrounded `AI_ESTIMATE` and below verified cert APIs / realized sold comps / paid BYOK price guides.
  - Enforce deterministic spec guardrails: fix double-applied purity on fractional/90% coins, block `.999 SILVER`/`GOLD` assignment on post-1964 clad circulating coins and plated coins, enforce known-series physical overrides (`1957–67 Mexico 1 Peso = 16g × 0.10 Ag`, Goldback `denom/1000` ozt overriding stale `0.001`, copper-in-title contradicting `GOLD`, S-mint silver proof quarters `6.25g × 0.90 Ag`, micro-gold weight sanity checks), strictly gate fractional benchmarks to `fine_troy_oz <= MICRO_FINE_OZT_MAX` while splitting refinery bars from micro-novelty capsules and 1 oz copper rounds, and exclude non-Goldback `1/1000 oz` bars from `GOLDBACK_EXCHANGE`.
  - Enforce sovereign bullion dealer floors on Tier-1 sovereign bullion proofs/slabs below MS70 (preventing raw `SPOT_MELT` drops such as `1995-S ASE Proof NGC PF67`), and cap Tier-3 `OTHER` slabs (such as `2000-P SC Quarter OTHER MS70`) to raw/circulating baselines rather than Tier-1 MS70 multiples.
  - Enforce `0 <= melt_value_unit <= market_value_low <= market_value_unit <= market_value_high` across appraisals and spot refreshes, never zeroing `market_value_unit` when `fine_troy_oz == 0`.
  - Tighten `VAULT_LIKE_ITEM` to match `series + year + mint_mark + grade_bucket` (supporting `metal=NONE` slabs too), prevent it from overriding `LOCAL_PRICE_REGISTRY`, and exclude it from inflating `HIGH` confidence.
  - Unify `canonical_cache_key()` in `appraisal_cache.py` with `local_pricing` canonical identity (`COIN`/`FLIPPER` equivalence, canonical `series`, `grade_bucket`, and post-guardrail `fine_troy_oz`), and wire Gemini Search Grounding (`google_search` tool + `groundingMetadata` → `grounded_comps` + `grounding_status` diagnostics) across both Platform Gemini and BYOK Gemini appraisal paths.
- **Vault Recalibration & Golden Regression Suite**: Add a golden regression test suite modeled on Tobey's Vault's divergent clusters plus a `recalibrate_vault_valuations` dry-run/apply management command preserving `USER`-locked prices.

## Capabilities

### New Capabilities
- `local-pricing-registry`: Canonical local pricing data model, daily multi-source internet pricing sync connectors (StakTrakr v2, TCGCSV, Scryfall, Numista v3, algorithmic/curated curves), deterministic lookup engine, Celery Beat schedule, CLI, and read-only reference pricing API.

### Modified Capabilities
- `multi-source-appraisal-engine`: Integrate `LOCAL_PRICE_REGISTRY` into the quote hierarchy and AI coverage gate, enforce physical-spec and fractional/copper/clad/known-series/slab-tier guardrails, enforce sovereign bullion Tier-1 slab floors and spot-refresh range/non-zero invariants, and tighten `VAULT_LIKE_ITEM` peer matching and confidence scoring.
- `server-reference-cache`: Extend tiered periodic synchronization and `ReferenceSyncLog` / versioned Redis cache invalidation to cover daily local pricing syncs while preserving BYOK tenant isolation.
- `appraisal-result-cache`: Align `canonical_cache_key()` with canonical local-pricing identity, `COIN`/`FLIPPER` equivalence, `grade_bucket`, and post-guardrail fine weight so identical scans hit cache reliably.
- `marketplace-comps-and-grounding`: Enable and verify Gemini Search Grounding (`google_search` tool and `grounded_comps` parsing + fallback diagnostics) on both Platform Gemini and BYOK Gemini appraisal paths.

## Impact

- **Backend Models & Migrations**: `LocalPriceEntry` and `LocalPriceHistory` (plus `ReferenceSyncLog.SyncTier.PRICING` / `DAILY` tracking).
- **Backend Modules**: New `backend/apps/valuation/local_pricing.py`, `backend/apps/valuation/pricing_sync.py`, `backend/apps/catalog/fixtures/reference/pricing/`, management commands `sync_local_pricing` and `recalibrate_vault_valuations`; updates to `backend/apps/valuation/services.py`, `providers.py`, `ai_gate.py`, `appraisal_cache.py`, `tasks.py`, `backend/apps/vision/services.py`, `backend/apps/catalog/models.py`, `weight_and_metal.py`, `fractional_metal.py`, `reference_api.py`, and `backend/config/settings.py`.
- **APIs & Clients**: Zero breaking API/mobile changes; `/api/v1/reference/pricing/lookup` and `/status` added for operators/diagnostics, and existing item valuation breakdowns surface `LOCAL_PRICE_REGISTRY` cleanly across web and mobile.
