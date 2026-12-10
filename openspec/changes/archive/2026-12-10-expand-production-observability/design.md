# Design

## Context

See proposal.md. `backend/config/metrics.py` counts users, workspaces, and items on every scrape. Backend Sentry initializes from `SENTRY_DSN`. The web app has `ErrorBoundary` and no `@sentry/react`. Mobile already uses `@sentry/react-native`. `docs/OPERATIONS_RUNBOOK.md` already lists drill commands and has no log table. `/metrics` is specified as internal-only.

## Goals / Non-Goals

**Goals:**

- Report web errors to Sentry when a DSN is configured.
- Expose operational series from Redis so four Gunicorn workers share counters.
- Publish `/status` from a public JSON payload with no tenant data.
- Add a drill log table without inventing a success row.

**Non-Goals:**

- A third-party status vendor.
- Tracing every SQL statement. OTLP stays optional and unchanged.
- Running a restore against the production database from CI.

## Decisions

1. **Redis hashes, hand-rolled text.** Keep the current text exposition. Middleware increments `metrics:http:{status_class}` and histogram buckets `metrics:http_duration_bucket` in Redis. A 15-second cache key stores the inventory gauges. Vision outcomes and Celery failures use the same hashes. Alternative: `prometheus_client` multiprocess directory. Rejected because it needs a shared volume and a new dependency for a small set of series.
2. **Job health is a heartbeat key.** Beat already runs every minute for several tasks. Add one task that sets `metrics:jobs_heartbeat` to the UTC timestamp with a 5-minute TTL. Status reads that key. `operational` under 2 minutes, `degraded` under 5, `outage` if missing.
3. **Public JSON is `/api/v1/public/status`.** The React page at `/status` fetches it. Prerender the shell with the three component names; the live states hydrate. The endpoint is rate limited and listed next to the other public routes that skip session auth. No `COUNT(*)` on that path.
4. **Web Sentry init in `main.tsx`.** `beforeSend` deletes `authorization`, `cookie`, and request data. `ErrorBoundary` calls `Sentry.captureException` when the SDK is initialized. Tests mock the SDK.
5. **Drill log is an empty table.** Columns: date, operator, scope, result. The introductory sentence says a row is added only after a human runs the drill. No example success date.

## Risks / Trade-offs

- [Redis down makes metrics empty] → Exposition still returns `stackerstash_up` and a comment that counters are unavailable. It does not fail the scrape with 500.
- [Status page becomes a probe target] → Rate limit, and do not include dependency error strings.

## Migration Plan

Deploy backend first so `/api/v1/public/status` exists, then the frontend. Missing Redis degrades metrics and the jobs row, not the site. Rollback removes the page and leaves the old four gauges.

## Open Questions

None. The actual drill date is an operator action and is intentionally not a tracked task.
