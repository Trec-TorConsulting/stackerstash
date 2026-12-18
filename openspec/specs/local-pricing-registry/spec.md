# local-pricing-registry Specification

## Purpose
Maintains a deployment-wide local pricing registry fed by daily automated internet syncs and algorithmic baseline curves so scanned and stored collectibles receive consistent, spot-responsive valuations without per-item AI drift.

## Requirements

### Requirement: Canonical local pricing registry data model
The system SHALL store normalized local valuations in `LocalPriceEntry` keyed uniquely by `(canonical_key, grading_tier, grade_bucket, finish_or_designation, source_name)` and archive daily changes in `LocalPriceHistory`, using strict `Decimal` precision for `low_usd`, `mid_usd`, `high_usd`, and `pricing_basis` (`FIXED_USD`, `SPOT_MULTIPLIER`, `SPOT_PLUS_PREMIUM`, or `FACE_VALUE`).

#### Scenario: Upserting an existing pricing row is idempotent
- **WHEN** a daily sync re-ingests the same `(canonical_key, grading_tier, grade_bucket, finish_or_designation, source_name)`
- **THEN** the existing `LocalPriceEntry` row is updated in place without creating duplicates and a daily `LocalPriceHistory` snapshot is recorded

#### Scenario: Spot-indexed entries coexist with fixed-USD entries
- **WHEN** a bullion item has a `SPOT_PLUS_PREMIUM` entry and a trading card has a `FIXED_USD` entry
- **THEN** the bullion entry stores `premium_pct` / `premium_usd` relative to spot while the card entry stores direct USD bounds

### Requirement: Daily StakTrakr v2 bullion and Goldback sync
The system SHALL sync daily from StakTrakr v2 (`https://api.staktrakr.com/data/v2/`) covering `goldback/latest.json`, `retail/latest.json`, tracked `retail/{slug}/latest.json` feeds, and `spot/latest.json` with bounded HTTP timeouts, retries, and response size caps, retaining prior valid entries on upstream outage.

#### Scenario: StakTrakr daily sync updates Goldback and dealer retail premiums
- **WHEN** the daily StakTrakr sync succeeds
- **THEN** the registry stores the latest official Goldback G1 exchange rate and multi-dealer retail low, median, and high spot-premium curves for tracked sovereign coins, bars, rounds, and copper bullion

#### Scenario: Upstream timeout retains prior valid pricing
- **WHEN** StakTrakr returns HTTP 5xx or times out during daily sync
- **THEN** the failure is logged in `ReferenceSyncLog` and previously synced valid `LocalPriceEntry` rows remain active

### Requirement: Daily trading card bulk pricing sync
The system SHALL sync daily card pricing from TCGCSV (`https://tcgcsv.com/tcgplayer/`) for supported TCG franchises (filtered to synced `StaticCardSpec` sets and active vault cards) and from Scryfall Bulk Data (`https://api.scryfall.com/bulk-data`) for Magic: The Gathering, mapping card finishes into `LocalPriceEntry` via streaming downloads with strict payload size caps.

#### Scenario: Card finishes map to distinct pricing rows
- **WHEN** TCGCSV or Scryfall returns prices for Normal, Holofoil, Reverse Holofoil, 1st Edition, Foil, or Etched finishes
- **THEN** each finish is stored under its own `finish_or_designation` key in `LocalPriceEntry`

#### Scenario: Oversized or truncated feed is rejected safely
- **WHEN** a bulk card pricing response exceeds the configured byte cap or fails JSON/CSV validation
- **THEN** the adapter aborts cleanly without out-of-memory failure and preserves previously persisted card pricing rows

### Requirement: Quota-budgeted daily Numista coin and banknote price sync
The system SHALL support a daily quota-budgeted Numista API v3 sync (`/types/{id}/issues/{id}/prices` and `/sales_records`) using an operator `NUMISTA_SYNC_API_KEY` within a configurable daily request cap, storing grade-stratified (`G`, `VG`, `F`, `VF`, `XF`, `AU`, `UNC`) US and world coin and banknote valuations while keeping workspace BYOK Numista queries tenant-isolated.

#### Scenario: Daily Numista sync respects request budget
- **WHEN** `NUMISTA_SYNC_API_KEY` is configured and daily sync runs
- **THEN** the adapter prioritizes active vault items and CORE catalog issues without exceeding the configured daily request budget

#### Scenario: Workspace BYOK Numista key is never leaked globally
- **WHEN** a vault configures its own workspace `NUMISTA_KEY`
- **THEN** its queries remain workspace-scoped and are not written into deployment-wide `LocalPriceEntry`

### Requirement: Curated versioned local pricing seed packs
The system SHALL load versioned offline-safe pricing seed packs from `backend/apps/catalog/fixtures/reference/pricing/` (with `manifest.json`) covering modern circulating US face-value guardrails, US banknote type/face baselines, refinery fractional vs. micro-novelty vs. 1 oz copper bullion curves, and algorithmic mintage/grade curves without copying commercial Red Book, Greysheet, or CDN price-guide tables.

#### Scenario: Offline seed packs populate deterministic baseline curves
- **WHEN** `sync_local_pricing --offline` runs in an environment without outbound internet access
- **THEN** the curated pricing seed packs load cleanly and provide deterministic lookup baselines for bullion curves, Goldbacks, modern circulating coins, and US paper notes

### Requirement: Deterministic local price resolution engine
The system SHALL provide `lookup_local_price(item, spot_map)` that resolves valuations in deterministic precedence—exact canonical key, grading tier, grade bucket, and finish; interpolated adjacent grade bucket; common-date series baseline; live-synced bullion dealer curve; then curated product-family or face-value curve—enforcing `0 <= melt <= low <= mid <= high` and returning identical values for identical canonical items.

#### Scenario: Identical canonical items resolve to identical local prices
- **WHEN** two items share the same canonical coin identity, grading tier, and grade bucket (such as two `2020 St. Helena NGC MS68` slabs)
- **THEN** `lookup_local_price` returns the exact same `(low_usd, mid_usd, high_usd)` values regardless of scan order or title phrasing

#### Scenario: Spot-indexed bullion entry tracks spot changes dynamically
- **WHEN** silver spot moves from `$40.00/ozt` to `$42.57/ozt`
- **THEN** `lookup_local_price` recomputes `low_usd`, `mid_usd`, and `high_usd` from the stored spot multiplier/premium without invoking an LLM

### Requirement: Local pricing sync CLI, Beat schedule, and read-only API
The system SHALL expose `python manage.py sync_local_pricing` (supporting `--source`, `--offline`, and `--dry-run`), schedule a daily Celery Beat task `sync-daily-local-pricing` guarded by a Redis lock and `ReferenceSyncLog`, and provide rate-limited endpoints `/api/v1/reference/pricing/lookup` and `/api/v1/reference/pricing/status`.

#### Scenario: Operator inspects pricing sync status
- **WHEN** an authenticated user calls `GET /api/v1/reference/pricing/status`
- **THEN** the system returns active entry counts by asset class and source, last sync timestamps, and recent `ReferenceSyncLog` statuses without exposing API keys
