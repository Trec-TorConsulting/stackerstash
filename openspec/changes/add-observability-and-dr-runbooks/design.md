# Design: Observability, Telemetry, Security Audit Trail, and Disaster Recovery Runbooks

## Overview
This change introduces enterprise observability (logs, metrics, traces, error tracking), forensic security auditing, and verifiable backup/restore procedures across backend, frontend, mobile, and Kubernetes manifests.

## Architectural Decisions

### 1. Structured JSON Logging & Request/Tenant Correlation (`P10-OPS-06`)
- Configure `python-json-logger` or `structlog` in `backend/config/settings.py:247-265` when `LOG_FORMAT=json` (default in production).
- Add `RequestCorrelationMiddleware` that reads or generates `X-Request-ID` (echoed in response headers), binds `request_id`, `user_id`, and `workspace_id` into `contextvars` for all Django and Celery logs, and scrubs authorization headers, JWTs, and BYOK secrets.

### 2. Sentry, OpenTelemetry & Prometheus Instrumentation (`P10-OPS-06`, `P5A-RTE-02`)
- **Sentry:** Initialize `sentry-sdk` in Django/Celery (via `SENTRY_DSN`, `traces_sample_rate`, `send_default_pii=False`), `@sentry/react` in `frontend/src/components/ErrorBoundary.tsx` (hiding raw `error.message` when `!import.meta.env.DEV`), and `@sentry/react-native` in `mobile/`.
- **Prometheus:** Expose `/metrics` via `django-prometheus` and Celery worker metrics on an internal-only port/path excluded from public `HTTPRoute` ingress, paired with a Helm `ServiceMonitor` template (gated by `.Values.monitoring.serviceMonitor.enabled`).
- **OpenTelemetry:** Support optional OTLP export (`OTEL_EXPORTER_OTLP_ENDPOINT`) for Django, `httpx` external provider calls, and Celery tasks.
- **Probe Sanitization (`backend/config/health.py:45-53`):** When `settings.DEBUG` is `False`, `/readyz` logs detailed DB/Redis exceptions server-side and returns `{"status": "error", "detail": "service unavailable"}` with HTTP `503`.

### 3. Immutable `SecurityAuditEvent` Trail
- Add `SecurityAuditEvent` (append-only model in `accounts` or `core`) recording `timestamp`, `event_type`, `actor_user_id`, `workspace_id`, `ip_address`, `request_id`, `target_type`, `target_id`, and sanitized `metadata`.
- Emit events on failed/successful logins, password changes, role/member changes, BYOK credential updates, Stripe webhook state transitions, and Global Admin overrides.

### 4. Backup Automation, PVC Protection & DR Runbooks (`P10-OPS-05`, `P10-OPS-06`)
- Add `"helm.sh/resource-policy": "keep"` annotation to `deploy/chart/templates/pvc.yaml`.
- Add Helm `CronJob` templates for:
  - Daily encrypted PostgreSQL logical backup (`pg_dump` | `age`/`gpg` | S3/R2 upload) with retention pruning.
  - Periodic Redis RDB/AOF snapshot + off-site media sync (`rclone`/`aws s3 sync`).
- Create `docs/OPERATIONS_RUNBOOK.md` documenting RPO (`<= 24h` DB, `<= 1h` media), RTO (`<= 2h`), step-by-step Postgres/Redis/Media restore drills, and `FIELD_ENCRYPTION_KEY` (Fernet) escrow and key-rotation procedures.
