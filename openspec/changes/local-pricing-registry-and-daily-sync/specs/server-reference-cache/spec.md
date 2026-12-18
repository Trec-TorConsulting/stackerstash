# Spec Delta

## MODIFIED Requirements

### Requirement: Tiered periodic catalog synchronization
The system SHALL use UTC `timezone.now().date()` for daily FX, EOD GSR, and daily local pricing sync keys, validate non-2xx HTTP responses with retries and size caps, record per-source `ReferenceSyncLog` audit entries, enforce tenant-isolation so workspace BYOK quotes never leak into deployment-wide tables, and invalidate reference and pricing match caches without blocking Redis `KEYS`.

#### Scenario: Weekly static catalog update
- **WHEN** the weekly scheduled sync task executes
- **THEN** the system upserts curated reference fixtures and free public catalog indexes into static tables and records a `ReferenceSyncLog` audit entry

#### Scenario: Daily baselines and population update
- **WHEN** the daily scheduled sync task executes
- **THEN** the system refreshes fiat FX rates, archives EOD historical spot and GSR baselines, indexes newly released sets, and rolls up cached grading population counts

#### Scenario: Daily local pricing sync updates LocalPriceEntry
- **WHEN** the daily local pricing sync task executes
- **THEN** the system syncs open and configured internet pricing feeds into `LocalPriceEntry` while keeping workspace BYOK quotes strictly tenant-isolated

#### Scenario: Hourly volatile benchmark rollup and upstream fault tolerance
- **WHEN** the hourly sync task executes and an upstream network call times out or fails schema validation
- **THEN** the system logs the failure in `ReferenceSyncLog`, retains previously persisted valid static and pricing records without data loss, and serves lookups cleanly from local DB and Redis cache

#### Scenario: Daily FX sync uses UTC date consistently
- **WHEN** `run_daily_reference_sync` executes on a host in a non-UTC timezone
- **THEN** `ref_key` and `as_of_date` use `timezone.now().date()` consistently with `as_of_timestamp`

#### Scenario: Cache invalidation avoids blocking KEYS command
- **WHEN** `run_weekly_static_sync` or `run_daily_local_pricing_sync` invalidates `ref:match:*` or `ref:price:*` entries
- **THEN** it increments a versioned namespace key or uses `delete_pattern` instead of calling blocking `cache.keys()`
