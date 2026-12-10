# Proposal

## Why

Operators cannot run a public vault product on four database-count gauges and a backend-only Sentry hook. The web client has an error boundary and no reporter. A status page and a real restore-drill log are the remaining operational gaps before strangers depend on the service.

## What Changes

- Initialize Sentry in the web app when `VITE_SENTRY_DSN` is set, including the React error boundary, with the same PII scrubbing already required for logs. Missing DSN stays a no-op so local dev and self-host builds do not crash.
- Extend internal `/metrics` beyond row counts: request count and latency, 5xx count, Celery queue depth and task failures, vision identification outcome counts, and age of the newest spot snapshot. Scrapes must not run unbounded `COUNT(*)` on every Prometheus poll. `/metrics` stays off the public Gateway.
- Add a public `/status` page that reports API reachability, spot freshness, and whether background jobs are healthy, without stack traces, hostnames, or secret names.
- Extend the operations runbook with a restore-drill log (date, operator, scope, result). The repo must not invent a successful drill. A human records a real Postgres restore before go-live; that step stays outside tracked implementation tasks.

## Capabilities

### New Capabilities

- `public-status`: Anonymous status page for collectors and operators.

### Modified Capabilities

- `observability-and-disaster-recovery`: Web Sentry, useful Prometheus series, and a restore-drill log in the runbook.

## Impact

- `frontend/src/main.tsx`, `frontend/src/components/ErrorBoundary.tsx`, frontend dependency `@sentry/react`.
- `backend/config/metrics.py`, a small request/task metrics recorder using Redis (multi-worker safe), Celery task signals, valuation and vision call sites.
- New public route and prerender/sitemap entries for `/status`.
- `docs/OPERATIONS_RUNBOOK.md`.
