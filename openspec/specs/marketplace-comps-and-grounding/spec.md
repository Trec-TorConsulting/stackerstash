# marketplace-comps-and-grounding Specification

## Purpose
Expands marketplace comparable pricing with eBay Browse API fallback, Gemini Search grounding, bullion dealer premium benchmarks, zero-key comp verification links, and clear BYOK settings guidance.

## Requirements

### Requirement: eBay Browse API fallback for active market asks
The system SHALL fall back to the eBay Browse API (`item_summary/search`) when the eBay Marketplace Insights sold-listings API returns 403 or 404, labeling the resulting range as `EBAY_ACTIVE_ASK` rather than realized sold comps.

#### Scenario: Standard eBay developer account without Marketplace Insights access
- **WHEN** an appraisal runs with valid `EBAY_CLIENT_ID` and `EBAY_CLIENT_SECRET` and the sold-listings endpoint returns 403
- **THEN** the system queries active eBay listings, trims extreme outliers, and records Low, Median, and High active ask prices under `EBAY_ACTIVE_ASK`

### Requirement: Zero-key comp verification links
The system SHALL generate category-appropriate pre-filled search URLs without requiring API keys and display them in the Valuation Breakdown UI: eBay Sold & Completed, Heritage Auctions, GreatCollections, and Stack's Bowers Archive for numismatic/bullion items, and eBay Sold & Completed, TCGplayer, PriceCharting, and 130point for `CARD` and card-slabbed `SLAB` items.

#### Scenario: Viewing comp links for an item with no BYOK keys
- **WHEN** a collector opens a coin or bullion item's Valuation Breakdown card
- **THEN** clickable "Verify Comps" links for eBay Sold, Heritage Auctions, GreatCollections, and Stack's Bowers open pre-filled searches for that item's year, mint mark, title, and grade

#### Scenario: Viewing comp links for a trading or Pokémon card with no BYOK keys
- **WHEN** a collector opens a `CARD` or card-slabbed `SLAB` item's Valuation Breakdown card
- **THEN** clickable "Verify Comps" links for eBay Sold, TCGplayer, PriceCharting, and 130point open pre-filled searches using the card's title, set name, card number, grading service, and grade

### Requirement: Gemini Search grounding for live market citations
The system SHALL support optional `google_search` tool grounding in both BYOK Gemini and Platform Gemini AI appraisals so returned market ranges and drivers can reference live auction and dealer listings, extract `groundingMetadata` into `grounded_comps`, and record `grounding_status` diagnostics in `ValuationHistory.raw_payload`.

#### Scenario: Grounded AI appraisal with Gemini key
- **WHEN** AI appraisal runs with a configured Gemini API key and search grounding enabled
- **THEN** the appraisal payload includes grounded comp citations (titles/URLs when returned) in `ValuationHistory.raw_payload`

#### Scenario: Platform Gemini appraisal supports search grounding
- **WHEN** Platform Gemini runs an appraisal with search grounding enabled and returns `groundingMetadata`
- **THEN** the appraisal extracts `grounded_sources` and `grounded_comps` rather than hardcoding an empty citation list

#### Scenario: Grounding fallback records diagnostic status
- **WHEN** Gemini search grounding returns no price citations or falls back to ungrounded JSON mode
- **THEN** `ValuationHistory.raw_payload` records a structured `grounding_status` diagnostic (`OK`, `NO_CITATIONS`, `FALLBACK`, or `DISABLED`)

### Requirement: Bullion dealer premium benchmark
The system SHALL apply or surface typical dealer retail premium ranges for recognized bullion items (such as American Silver Eagles, Maples, Krugerrands, and standard bars/rounds) when spot melt is the primary anchor.

#### Scenario: Appraising a standard 1 oz Silver Eagle
- **WHEN** an appraisal runs for a bullion coin or bar with no numismatic guide override
- **THEN** the system includes typical dealer premium context in `valuation_drivers` alongside the live melt floor

### Requirement: Organized BYOK provider settings UX
The Settings UI SHALL group BYOK credentials into logical categories (AI Vision, Price Guides & Certs, Marketplaces & Catalogs) with concise descriptions of what each key unlocks.

#### Scenario: Configuring eBay or Numista keys in Settings
- **WHEN** a user opens the Settings & BYOK Vault page
- **THEN** eBay Client ID/Secret, Numista, NumisMedia, PCGS, Greysheet, Gemini, and Ollama fields are clearly grouped and labeled with setup hints

### Requirement: Expanded trading card comp links
The system SHALL generate deep-link comparison URLs for trading cards covering `eBay Sold`, `TCGplayer`, `PriceCharting`, `130point`, `Beckett` (Price Guide / Marketplace), `Card Ladder`, and `Collectr`, plus grading-specific verification links for `PSA` (cert + pop/APR), `BGS`, `TAG` (DIG Report), `CGC`, and `SGC`.

#### Scenario: Trading card item shows expanded comp links
- **WHEN** a user views a trading card item detail page
- **THEN** the comps section includes clickable links for eBay Sold, TCGplayer, PriceCharting, 130point, Beckett, Card Ladder, and Collectr constructed from the card's title, set, card number, grading service, and grade

#### Scenario: TAG-graded card shows DIG Report link
- **WHEN** a trading card has `grading_service = "TAG"` and a non-empty `cert_number`
- **THEN** the verification link points to `https://my.taggrading.com/card/{cert}`

### Requirement: Comp Relevance Filtering and Outlier Trimming
Marketplace comp lookups (including eBay sold and active listings) SHALL filter out irrelevant listings (bulk lots, replicas/copies, empty boxes/slabs, and mismatched grades or card finishes) and apply IQR/median outlier trimming before computing `market_value_unit`, `market_value_low`, and `market_value_high`.

#### Scenario: Lot and replica listings are excluded from comps
- **WHEN** marketplace comps return listings containing keywords such as `lot of`, `bulk`, `replica`, `copy`, `reproduction`, or `empty box` for a single-item query
- **THEN** those listings SHALL be excluded before median and range calculation.

#### Scenario: Active listings are discounted when used as fallback
- **WHEN** sold comps are unavailable and active listings are used as a fallback
- **THEN** the engine SHALL apply a configurable ask-to-sold discount factor and mark `is_estimate = True` with reduced `valuation_confidence`.

### Requirement: Dual-stream eBay comps harvesting and real-world blending
The system SHALL normalize all eBay Marketplace Insights and Browse API comp prices from their reported listing currency to `USD` before outlier trimming and blending, and SHALL cache eBay OAuth2 bearer tokens per `(client_id, scope)`.

#### Scenario: Both sold comps and active asks available
- **WHEN** an appraisal runs for an item and eBay returns both realized sold sales and active asking listings
- **THEN** the system calculates the median of sold items and the mean of active asks, averages them together into a blended real-world comps valuation, and records both sample counts and ranges in the comps payload

#### Scenario: Only realized sold comps available
- **WHEN** eBay returns realized sold listings but active listings return no matching results
- **THEN** the system uses the trimmed median of realized sales as the comps valuation and indicates that active asks were unavailable

#### Scenario: Only active asking listings available
- **WHEN** eBay Marketplace Insights returns no sold records (or 403/404) but active listings are found
- **THEN** the system calculates the mean active asking price, applies a calibrated ask discount factor, and marks the result as active-ask grounded

#### Scenario: Non-USD eBay listing converted before aggregation
- **WHEN** an eBay comp listing reports `price.value = "15000"` and `price.currency = "JPY"`
- **THEN** `_filter_comp_listings` converts the amount to `USD` via `convert_to_usd` before outlier trimming and median calculation

#### Scenario: Unsupported comp currency skipped safely
- **WHEN** a comp listing reports a currency without a known FX rate in `StaticMarketBaseline` or the fallback FX table
- **THEN** `convert_to_usd` returns `None` and `_filter_comp_listings` skips the listing instead of treating the foreign amount as `USD`

#### Scenario: eBay OAuth2 token reused across parallel comp streams
- **WHEN** `lookup_ebay_market_comps` invokes both sold and active eBay streams for the same `client_id` and `scope`
- **THEN** `_get_ebay_token` caches the bearer token in Django cache for `expires_in - 60` seconds and avoids redundant OAuth token minting

### Requirement: Zero-key comps extraction with search grounding fallback
The system SHALL NOT scrape `ebay.com` HTML search result pages in production; when official marketplace API keys are absent, the system SHALL use Gemini Search Grounding (when configured) and return deterministic marketplace verification links.

#### Scenario: Appraisal with unconfigured eBay keys falls back gracefully
- **WHEN** an appraisal runs for an item and workspace eBay credentials are not configured
- **THEN** the system falls back to Gemini Search Grounding (when configured) and returns deterministic verification links without HTML scraping, recording resulting quotes in `ValuationHistory.raw_payload["sources"]`

#### Scenario: Grounded search prices structured into comps quote
- **WHEN** Gemini AI appraisal returns Google Search Grounding citations containing market prices for the item
- **THEN** the system parses the citations into structured high, low, and median market pricing quotes and feeds them into the comps reconciliation pipeline

#### Scenario: Zero-key comp lookup without Gemini grounding
- **WHEN** an appraisal runs without eBay API credentials and without Gemini Search Grounding
- **THEN** the system returns deterministic eBay/marketplace verification links without issuing HTML scraping requests to `www.ebay.com/sch/i.html`
