# StackerStash Operations & Disaster Recovery Runbook

## 1. Recovery Objectives
- **PostgreSQL Database:** RPO <= 24 hours (daily automated `pg_dump` + WAL archiving if enabled), RTO <= 2 hours.
- **Media Storage (`/app/media` / S3/R2):** RPO <= 1 hour (S3/R2 versioning or Longhorn snapshot + off-site `rclone` sync), RTO <= 2 hours.
- **Redis Cache & Celery Broker:** Ephemeral cache/queue; RPO = 0 for persistent DB state (`CELERY_TASK_ACKS_LATE=True` replays in-flight tasks on restart), RTO <= 15 minutes.

## 2. Backup Verification & Restore Drills
### PostgreSQL Restore Drill (Quarterly)
1. Provision a scratch PostgreSQL 16 instance.
2. Decrypt and restore the latest `.dump.gz` artifact:
   `gunzip -c stackerstash-YYYYMMDD.dump.gz | pg_restore --clean --if-exists -d "$SCRATCH_DATABASE_URL"`
3. Run `python manage.py migrate --check` and verify row counts for `accounts_user`, `catalog_collectionitem`, and `accounts_auditlog`.

### Media Restore Drill
1. Sync from off-site S3/R2 bucket to target PVC or verify S3 bucket object versioning and presigned URL retrieval via `/media/s/<exp>/<sig>/...`.

## 3. Secret & Key Rotation (`FIELD_ENCRYPTION_KEY`, `JWT_SIGNING_KEYS`, `MEDIA_SIGNING_KEY`)
- **Zero-Downtime Fernet (`FIELD_ENCRYPTION_KEY`) Rotation:**
  1. Prepend the new Fernet key to `FIELD_ENCRYPTION_KEYS` (`<new_key>,<old_key>`).
  2. Deploy the updated secret and run: `python manage.py rotate_provider_credentials`.
  3. After verification, remove the old key from `FIELD_ENCRYPTION_KEYS`.
- **Escrow:** Store a sealed copy of `FIELD_ENCRYPTION_KEY` in the organization password manager/KMS; losing all keys renders stored BYOK `ProviderCredential` rows unrecoverable.

## 4. Incident & Probe Triage
- **Liveness (`/healthz`):** Process health; restarts pod on failure.
- **Readiness (`/readyz`):** Verifies PostgreSQL `SELECT 1` and Redis `PING` (returns generic `{"status": "error", "detail": "service unavailable"}` when `DJANGO_DEBUG=false`).
- **Metrics (`/metrics`):** Internal-only Prometheus exposition endpoint (not exposed via public `HTTPRoute`).
- **Audit Trail:** Inspect `accounts_auditlog` and `security.audit` JSON logs correlated via `X-Request-ID`.
