# multi-source-appraisal-engine Delta Specification

## MODIFIED Requirements

### Requirement: Non-short-circuiting multi-source appraisal
The system SHALL dispatch `AppraisalJob` and CSV batch appraisal execution exclusively to hardened Celery tasks (never spawning in-process `threading.Thread(..., daemon=True)` workers), remove `?sync=true` from the public `POST /items/{item_id}/appraise` endpoint, enforce per-workspace rate limits and active-job concurrency caps, validate/URL-encode `cert_number` in PCGS/PSA calls, redact query-string API keys from `httpx` exception logs, and enforce `require_editor(request)` on `POST /spots/refresh`.

#### Scenario: Appraisal requests dispatch to Celery without sync DoS or daemon threads
- **WHEN** an editor triggers `POST /items/{item_id}/appraise` or imports a CSV batch
- **THEN** the endpoint creates an `AppraisalJob` atomically and enqueues a Celery task without spawning a daemon thread or honoring `?sync=true` in production

#### Scenario: Viewer cannot trigger spot price refresh
- **WHEN** a workspace `VIEWER` calls `POST /spots/refresh`
- **THEN** `require_editor(request)` rejects the request with HTTP 403

#### Scenario: Bullion-weighted numismatic coin without BYOK price guides
- **WHEN** an appraisal runs for a silver coin with non-zero melt value and no PCGS or Greysheet credentials configured
- **THEN** the system computes the live melt floor AND runs realized comp and multimodal AI checks rather than terminating at `SPOT_MELT`

#### Scenario: Certified PCGS coin with melt value
- **WHEN** an appraisal runs for a PCGS-certified coin with a valid cert number and PCGS token
- **THEN** the system records both the live melt value and the PCGS price guide value, and preserves any additional comp or AI context in the appraisal payload

### Requirement: Scheduled Background Re-Appraisal
The system SHALL register `reappraise_stale_items_task` in `CELERY_BEAT_SCHEDULE`, exclude `Status.SOLD` items, prevent head-of-line starvation on failed items, execute `fetch_spot_prices_from_gold_api()` outside `@transaction.atomic` using atomic `cache.add()` cooldown locking, and configure all valuation Celery tasks with `acks_late=True`, `soft_time_limit`, `time_limit`, `autoretry_for` with `retry_backoff=True` and `max_retries=3`, Redis idempotency locks, and pinned JSON serialization.

#### Scenario: Transient provider outage retries safely without duplicate work
- **WHEN** a Celery valuation task encounters a transient `httpx.TransportError` or worker SIGTERM
- **THEN** `acks_late=True` and `autoretry_for` re-queue the task with exponential backoff up to `max_retries=3` using JSON serialization

#### Scenario: Manual user value override is preserved
- **WHEN** an item has a user-locked or `USER`-provenance `market_value_unit`
- **THEN** the scheduled re-appraisal task SHALL skip overwriting `market_value_unit` while still updating `melt_value_unit` and reference metadata.

## ADDED Requirements

### Requirement: Orphaned AppraisalJob recovery and concurrency lock
The system SHALL enforce a partial unique constraint on `AppraisalJob(item)` for `status IN ('PENDING', 'RUNNING')` using `transaction.atomic()` and `select_for_update()`, automatically expire stale `PENDING`/`RUNNING` jobs older than 5 minutes as `FAILED` both on new appraisal requests and via a periodic Celery Beat sweep, and apply `update_fields` on `CollectionItem.save()` to avoid clobbering concurrent user edits.

#### Scenario: Stale orphaned job is recovered so item can be re-appraised
- **WHEN** an `AppraisalJob` remains `PENDING` or `RUNNING` beyond the 5-minute staleness threshold
- **THEN** the recovery check marks it `FAILED` with a timeout reason and allows a new `AppraisalJob` to be created and enqueued
