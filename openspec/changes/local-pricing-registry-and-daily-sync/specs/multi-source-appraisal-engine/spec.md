# Spec Delta

## MODIFIED Requirements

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

## ADDED Requirements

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
