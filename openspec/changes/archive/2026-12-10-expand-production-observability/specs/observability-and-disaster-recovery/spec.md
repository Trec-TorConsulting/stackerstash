# Spec Delta

## MODIFIED Requirements

### Requirement: Error tracking, distributed tracing, and Prometheus metrics
The system SHALL report errors to Sentry from the backend, the web app when `VITE_SENTRY_DSN` is set, and the mobile app, and SHALL keep optional OTLP tracing. Web Sentry SHALL scrub authorization headers, cookies, and bodies. An empty web DSN SHALL leave the generic error screen and make no Sentry call. Internal `/metrics` SHALL add request counts, latency, 5xx, Celery failures, vision outcomes, and spot age, and SHALL cache database gauges. `/metrics` SHALL stay off the public Gateway.

#### Scenario: Frontend ErrorBoundary hides raw error details in production
- **WHEN** an unhandled UI error is caught by `ErrorBoundary` in a production build with `VITE_SENTRY_DSN` set
- **THEN** it reports the error to Sentry without the bearer token and displays a generic recovery message instead of raw `error.message`

#### Scenario: Web build without a DSN still renders
- **WHEN** the web app is built with `VITE_SENTRY_DSN` empty
- **THEN** the app starts, `ErrorBoundary` shows the generic recovery message, and it does not call Sentry

#### Scenario: Metrics scrape includes spot age and does not require a public route
- **WHEN** an internal scraper reads `/metrics` and a spot snapshot exists
- **THEN** the body includes the spot-age gauge and the request counter, and the public Gateway still does not route `/metrics`

## ADDED Requirements

### Requirement: Restore drill log
`docs/OPERATIONS_RUNBOOK.md` SHALL include a restore-drill log with columns for date, operator, scope (`postgres`, `media`, or `both`), and result. The committed log SHALL NOT contain a fabricated successful drill. The runbook SHALL keep the existing Postgres and media drill commands.

#### Scenario: Operator looks up how to record a drill
- **WHEN** an operator opens the disaster-recovery runbook
- **THEN** the drill commands and an empty or human-filled log table are present, and no sample row claims a successful production restore that did not happen
