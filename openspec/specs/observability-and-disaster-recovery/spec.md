# observability-and-disaster-recovery Specification

## Purpose
Establishes structured JSON logging with request/tenant correlation, Sentry error tracking, OpenTelemetry tracing, Prometheus metrics, security audit logging, and automated backup/disaster-recovery runbooks for Postgres, Redis, and Media.

## Requirements

### Requirement: Structured JSON logging with request and tenant correlation
The system SHALL emit structured JSON logs in production containing `request_id`, `user_id`, and `workspace_id` context while scrubbing credentials, tokens, and BYOK keys.

#### Scenario: Request correlation ID propagated across API and logs
- **WHEN** an API request arrives with or without an `X-Request-ID` header
- **THEN** the middleware assigns or preserves `request_id`, echoes `X-Request-ID` in the response, and includes `request_id` and `workspace_id` in emitted JSON log records

### Requirement: Sanitized readiness probe responses
The system SHALL sanitize `/readyz` failure details when `DEBUG` is `False` and restrict `/healthz`, `/readyz`, and `/metrics` from public internet ingress.

#### Scenario: Database outage during production readiness check
- **WHEN** `/readyz` fails while `DEBUG=False`
- **THEN** the response returns HTTP `503` with a generic `"service unavailable"` detail while the full exception is logged internally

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

### Requirement: Immutable security audit trail
The system SHALL persist append-only `SecurityAuditEvent` records for authentication events, RBAC role changes, BYOK credential updates, billing webhooks, and Global Admin actions.

#### Scenario: BYOK credential update recorded in audit log
- **WHEN** a workspace owner updates or deletes a BYOK provider credential
- **THEN** a `SecurityAuditEvent` record is created with actor, workspace, timestamp, and request ID without storing the plaintext secret

### Requirement: Automated backups and disaster recovery runbooks
The system SHALL protect persistent media PVCs with `helm.sh/resource-policy: keep`, automate encrypted off-site Postgres/Redis/Media backups, and document RPO/RTO restore and `FIELD_ENCRYPTION_KEY` rotation runbooks.

#### Scenario: Helm uninstall preserves uploaded media PVC
- **WHEN** `helm uninstall` is executed on the release
- **THEN** the media `PersistentVolumeClaim` is retained via `"helm.sh/resource-policy": "keep"` and restore procedures are documented in `docs/OPERATIONS_RUNBOOK.md`

### Requirement: Restore drill log
`docs/OPERATIONS_RUNBOOK.md` SHALL include a restore-drill log with columns for date, operator, scope (`postgres`, `media`, or `both`), and result. The committed log SHALL NOT contain a fabricated successful drill. The runbook SHALL keep the existing Postgres and media drill commands.

#### Scenario: Operator looks up how to record a drill
- **WHEN** an operator opens the disaster-recovery runbook
- **THEN** the drill commands and an empty or human-filled log table are present, and no sample row claims a successful production restore that did not happen
