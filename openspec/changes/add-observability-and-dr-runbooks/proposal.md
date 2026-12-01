# Change: Add Observability, Telemetry, Security Audit Trail, and Disaster Recovery Runbooks

## Why
Audit Pod 10 (`P10-OPS-06`, `P10-OPS-05`) and Audit Pod 5A (`P5A-RTE-02`) identified a complete absence of production observability, audit logging, and disaster recovery automation:
1. **Unstructured Logging & Missing Correlation (`backend/config/settings.py:247-265`):** Django emits plain text logs (`"%(asctime)s %(levelname)s [%(name)s] %(message)s"`) with no JSON formatter, no `X-Request-ID` correlation middleware, and no `workspace_id`/`user_id` context.
2. **Zero APM, Error Tracking, or Metrics (`backend/pyproject.toml`, `frontend/package.json`, `mobile/package.json`, `deploy/chart/templates/*`):** No Sentry SDK, OpenTelemetry tracing, Prometheus `/metrics` endpoint, `ServiceMonitor`, or alerting rules exist; `frontend/src/components/ErrorBoundary.tsx:19-25` logs crashes only to `console.error` and exposes raw `error.message` in production.
3. **Unauthenticated `/readyz` Exception Disclosure (`backend/config/health.py:45-53`):** `/readyz` returns raw `db_err` exception strings in HTTP 503 JSON responses while `httproute.yaml` exposes it externally.
4. **No Persistent Security Audit Log:** None of the 22 Django models record failed logins, role changes, BYOK key updates, Stripe webhook events, or Global Admin overrides.
5. **Zero Backup/DR Automation & Unprotected PVC (`deploy/chart/templates/pvc.yaml:1-12`):** No automated encrypted Postgres/Redis/Media backup `CronJob`s, no `helm.sh/resource-policy: keep` on the 20Gi Longhorn PVC, no documented RPO/RTO or restore drills, and no Fernet `FIELD_ENCRYPTION_KEY` escrow/rotation procedure.

## What Changes
- **ADDED (`observability-and-disaster-recovery`):**
  - Structured JSON logging with `X-Request-ID`, `user_id`, `workspace_id`, and secret-scrubbing processors across Django and Gunicorn.
  - Sentry error tracking (backend, frontend `ErrorBoundary`, mobile), OpenTelemetry tracing, and Prometheus metrics (`/metrics` on internal-only port + `ServiceMonitor`).
  - Sanitized `/readyz` responses when `DEBUG=False` and internal-only probe routing.
  - Immutable `SecurityAuditEvent` model capturing auth, RBAC, BYOK, billing, and admin events.
  - Automated encrypted Postgres/Redis/Media backup `CronJob`s, `helm.sh/resource-policy: keep` PVC protection, and `docs/OPERATIONS_RUNBOOK.md` covering RPO/RTO, restore drills, and `FIELD_ENCRYPTION_KEY` rotation.

## Impact
- Affected capabilities: `observability-and-disaster-recovery` [NEW]
- Affected files: `backend/config/settings.py`, `backend/config/health.py`, `backend/pyproject.toml`, `frontend/src/components/ErrorBoundary.tsx`, `deploy/chart/templates/*`, `docs/OPERATIONS_RUNBOOK.md`
