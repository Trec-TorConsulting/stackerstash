# multi-source-appraisal-engine Specification

## MODIFIED Requirements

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

## ADDED Requirements

### Requirement: Hardened spot refresh and cert URL construction
The system SHALL require `EDITOR` or higher workspace role on `POST /spots/refresh` and validate/percent-encode `cert_number` before interpolating into PCGS or PSA API URLs.

#### Scenario: Viewer blocked from refreshing spot prices
- **WHEN** a workspace member with `VIEWER` role sends `POST /api/v1/valuation/spots/refresh`
- **THEN** the system rejects the request with HTTP `403`

#### Scenario: Path traversal characters rejected in cert lookup
- **WHEN** a `cert_number` contains `/`, `..`, `?`, or `#`
- **THEN** `lookup_pcgs_cert` and `lookup_psa_cert` reject it before issuing any outbound HTTP request
