# Spec Delta

## Purpose

Migrates all 20 scheduled Celery Beat tasks and 4 async Celery workflows to Inngest with typed events, idempotent retries, and idle-aware, scale-to-zero-friendly scheduling that preserves every background update while honoring free/low-cost database and Redis quotas.

## ADDED Requirements

### Requirement: Complete 1:1 migration of all 20 scheduled jobs and 4 async workflows
The system SHALL migrate all `20` scheduled Celery Beat jobs (spot/FX, enrichment, orphan recovery, stale reappraisal, uplift, melt, snapshots, catalog/baseline syncs, dealer digests/purge, tax, syndication, webhooks, deal alerts, want-lists, and emergency access) and all `4` async workflows (`appraise_item`, `deliver_webhook`, `appraise_csv_batch`, `auto_sort`) to Inngest with step retries and idempotency keys.

#### Scenario: Every scheduled and async background task executes on Inngest
- **WHEN** scheduled cron triggers or domain events (`valuation/appraisal.requested`, `developer/webhook.deliver`, `catalog/csv.appraise-batch`, `catalog/auto-sort.requested`) fire
- **THEN** Inngest executes each workflow to completion with step-level retry isolation and records observable status without Celery or Redis broker dependencies

### Requirement: Zero-Postgres-wakeup idle heartbeats and event-driven webhook retries
`record_heartbeat` SHALL record worker/scheduler liveness in Upstash Redis / Inngest telemetry without querying PostgreSQL, and `retry_pending_webhooks` SHALL rely primarily on event-driven Inngest exponential backoff per `developer/webhook.deliver` event plus an Upstash pending-flag check before querying PostgreSQL on fallback sweeps.

#### Scenario: Idle system incurs zero periodic Postgres compute wakeups from 1-minute jobs
- **WHEN** no webhook deliveries are pending and traffic is idle over a `60`-minute overnight window
- **THEN** neither the heartbeat job nor the webhook retry sweep opens a PostgreSQL connection, allowing Neon compute to auto-suspend

#### Scenario: Pending webhook retries execute immediately via event backoff
- **WHEN** a developer webhook endpoint fails transiently with HTTP `503`
- **THEN** Inngest retries that specific webhook delivery with exponential backoff and updates its delivery log without requiring 1-minute full-table polling

### Requirement: Scale-mode and market-hours aware cadence preserves background updates at minimal cost
The scheduler SHALL support `SCALE_MODE` (`free` | `balanced` | `always_on`) and explicit interval env vars (`SPOT_REFRESH_ACTIVE_MIN`, `SPOT_REFRESH_IDLE_MIN`) combining market-hours/active-job scheduling with stale-while-revalidate on-demand spot refresh so all collector alerts, melt rollups, baselines, tax snapshots, dealer digests, and want-list checks continue running while Neon Postgres stays within low-cost/free CU-hour bounds during idle periods.

#### Scenario: Collector loads Dashboard after an idle overnight Neon suspension
- **WHEN** `SCALE_MODE=free` is active, Neon auto-suspended overnight, and spot quotes are older than the freshness threshold when a collector opens the Dashboard
- **THEN** the API serves cached spots immediately and triggers a non-blocking stale-while-revalidate Inngest spot refresh, while scheduled market-hours refreshes and all daily/hourly/weekly/annual jobs still run on schedule

#### Scenario: Operator upgrades cadence without code changes
- **WHEN** traffic grows and the operator sets `SCALE_MODE=always_on` (or tightens `SPOT_REFRESH_ACTIVE_MIN=5`)
- **THEN** spot, melt, and syndication sync jobs execute at full 5-minute production frequency immediately on redeploy
