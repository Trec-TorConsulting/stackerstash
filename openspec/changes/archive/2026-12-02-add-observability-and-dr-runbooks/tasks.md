# Tasks: Add Observability, Telemetry, Security Audit Trail, and Disaster Recovery Runbooks

## 1. Structured Logging & Probe Hardening
- [x] 1.1 Add `RequestCorrelationMiddleware` in `backend/config/` to propagate `X-Request-ID` and bind `request_id`, `user_id`, and `workspace_id` context to logs.
- [x] 1.2 Configure JSON log formatting with secret-scrubbing filters in `backend/config/settings.py:247-265`.
- [x] 1.3 Update `backend/config/health.py:45-53` to return sanitized error messages on `/readyz` when `DEBUG=False` and ensure `/healthz`/`/readyz` are excluded from public `HTTPRoute` exposure.

## 2. Sentry, OpenTelemetry & Prometheus Metrics
- [x] 2.1 Integrate `sentry-sdk` (with `send_default_pii=False`) in Django/Celery and `@sentry/react` in `frontend/src/components/ErrorBoundary.tsx` (gating raw `error.message` behind `import.meta.env.DEV`).
- [x] 2.2 Add Prometheus metrics (`/metrics` on internal-only listener) and optional OpenTelemetry OTLP exporter configuration in `backend/config/settings.py` and `deploy/chart/templates/servicemonitor.yaml`.

## 3. Security Audit Trail
- [x] 3.1 Create immutable `SecurityAuditEvent` model and migration, and emit audit records for auth, RBAC, BYOK, billing webhook, and Global Admin actions.

## 4. Backup Automation & DR Runbooks
- [x] 4.1 Add `"helm.sh/resource-policy": "keep"` to `deploy/chart/templates/pvc.yaml` and add encrypted Postgres/Redis/Media backup `CronJob` templates to `deploy/chart/templates/`.
- [x] 4.2 Author `docs/OPERATIONS_RUNBOOK.md` with RPO/RTO targets, Postgres/Redis/Media backup & restore drill procedures, and `FIELD_ENCRYPTION_KEY` escrow/rotation instructions.

## 5. Verification
- [x] 5.1 Add backend tests verifying `X-Request-ID` propagation, JSON log secret scrubbing, `/readyz` error sanitization when `DEBUG=False`, and `SecurityAuditEvent` creation.
- [x] 5.2 Run `helm lint deploy/chart` and `pytest` to confirm all templates and tests pass.
