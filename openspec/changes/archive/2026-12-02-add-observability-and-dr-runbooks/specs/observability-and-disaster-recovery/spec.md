# observability-and-disaster-recovery Specification

## Purpose
Establishes structured JSON logging with request/tenant correlation, Sentry error tracking, OpenTelemetry tracing, Prometheus metrics, security audit logging, and automated backup/disaster-recovery runbooks for Postgres, Redis, and Media.

## ADDED Requirements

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
The system SHALL integrate Sentry error reporting (backend, frontend `ErrorBoundary`, mobile), optional OpenTelemetry OTLP tracing, and internal Prometheus `/metrics` scraping.

#### Scenario: Frontend ErrorBoundary hides raw error details in production
- **WHEN** an unhandled UI error is caught by `ErrorBoundary` in a production build
- **THEN** it reports the error to telemetry and displays a generic recovery message instead of raw `error.message`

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
