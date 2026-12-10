# Tasks

## 1. Web Sentry

- [x] 1.1 Add `@sentry/react`, initialize it from `VITE_SENTRY_DSN` in `frontend/src/main.tsx` with header and cookie scrubbing, and report `ErrorBoundary` exceptions only when the SDK is on. Verify a frontend test that a set DSN captures the boundary error without an `Authorization` value, and an empty DSN does not call the network.

## 2. Redis metrics

- [x] 2.1 Record request counts, latency buckets, 5xx counts, Celery failures, vision outcomes, and spot age in Redis, cache inventory gauges for 15 seconds, and keep `/metrics` from returning 500 when Redis is down. Verify a backend metrics test that a scrape includes the spot-age series and the request counter after one instrumented request.

## 3. Public status

- [x] 3.1 Add `GET /api/v1/public/status` and a Beat heartbeat key, with the spot and job thresholds from the spec and no tenant fields. Verify an API test for operational, degraded spot age, and a payload that has no user or item counts.
- [x] 3.2 Add the `/status` page, prerender it, and list it in the sitemap and robots allow rules. Verify the marketing SEO test that the prerendered HTML contains the status heading and the sitemap contains `/status`.

## 4. Restore drill log

- [x] 4.1 Add the date, operator, scope, and result table to `docs/OPERATIONS_RUNBOOK.md` without a fabricated success row, and keep the existing restore commands. Verify the file contains the column headings and does not contain a row that claims a completed production drill.

## Workflow follow-up

- An operator runs the Postgres restore drill and writes a real row into the log before public launch. That row is not part of implementation.
