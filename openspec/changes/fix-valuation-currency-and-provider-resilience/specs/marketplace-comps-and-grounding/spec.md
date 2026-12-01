# marketplace-comps-and-grounding Specification

## MODIFIED Requirements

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
