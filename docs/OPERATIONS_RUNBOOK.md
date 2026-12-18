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

### Restore Drill Log
Add a row only after a human operator runs and verifies a real restore drill against a scratch environment.

| Date | Operator | Scope | Result |
| --- | --- | --- | --- |

## 3. Secret & Key Rotation (`FIELD_ENCRYPTION_KEY`, `JWT_SIGNING_KEYS`, `MEDIA_SIGNING_KEY`)
- **Zero-Downtime Fernet (`FIELD_ENCRYPTION_KEY`) Rotation:**
  1. Prepend the new Fernet key to `FIELD_ENCRYPTION_KEYS` (`<new_key>,<old_key>`).
  2. Deploy the updated secret and run: `python manage.py rotate_provider_credentials`.
  3. After verification, remove the old key from `FIELD_ENCRYPTION_KEYS`.
- **Escrow:** Store a sealed copy of `FIELD_ENCRYPTION_KEY` in the organization password manager/KMS; losing all keys renders stored BYOK `ProviderCredential` rows unrecoverable.

## 4. Transactional Email (Resend)

Stacker Stash sends verification, password-reset, and vault-invite mail through [Resend](https://resend.com).

### One-time domain setup
1. Create a Resend account → **Domains → Add Domain** → `stackerstash.com`.
2. Add the DNS records Resend displays (DKIM, SPF include, domain verification TXT). Optional while testing: DMARC `v=DMARC1; p=none; rua=mailto:you@stackerstash.com`.
3. Wait until the domain status is **Verified**.
4. Create an API key (**API Keys**, send permission).
5. Store it in the cluster secret (never commit):

```bash
kubectl patch secret stackerstash-secrets -n stackerstash --type merge -p "{\"stringData\":{\"RESEND_API_KEY\":\"re_...\",\"EMAIL_FROM\":\"Stacker Stash <noreply@stackerstash.com>\"}}"
kubectl rollout restart deployment/stackerstash-backend deployment/stackerstash-worker -n stackerstash
```

`EMAIL_FROM` must use a mailbox on the verified domain. Until the domain is verified, production sends will fail (register/forgot-password/invite still succeed; mail is logged as failed).

### Local / CI
Leave `RESEND_API_KEY` empty. Sends are skipped (info log in DEBUG).

## 5. Production Media Delivery (S3 vs shared volume)

Production MUST NOT stream media bytes from Gunicorn via `django.views.static.serve`.

**Preferred (split pods / Kubernetes):** set `MEDIA_STORAGE_BACKEND=s3` with `AWS_STORAGE_BUCKET_NAME`, `AWS_S3_ENDPOINT_URL`, `AWS_ACCESS_KEY_ID`, and `AWS_SECRET_ACCESS_KEY`. Signed `/media/s/...` requests redirect to a private object URL. Roll the frontend with matching `MEDIA_IMG_ORIGINS` (space-separated origins) in the same deploy so document CSP `img-src` allows the bucket host.

**Self-hosted shared volume:** mount the same media directory on backend and frontend nginx, set `USE_X_ACCEL_REDIRECT=true` and `MEDIA_ACCEL_VOLUME=true`. Nginx serves files only through the internal `/_internal_media/` location after Django validates the HMAC signature.

Local DEBUG remains exempt. `manage.py` / container startup fails when `DJANGO_DEBUG=false` and neither S3 nor the shared-volume pair is configured.

## 6. Incident & Probe Triage
- **Liveness (`/healthz`):** Process health; restarts pod on failure.
- **Readiness (`/readyz`):** Verifies PostgreSQL `SELECT 1` and Redis `PING` (returns generic `{"status": "error", "detail": "service unavailable"}` when `DJANGO_DEBUG=false`).
- **Metrics (`/metrics`):** Internal-only Prometheus exposition endpoint (not exposed via public `HTTPRoute`).
- **Audit Trail:** Inspect `accounts_auditlog` and `security.audit` JSON logs correlated via `X-Request-ID`.

## 7. Catalog Packs, Local Pricing Sync & Vault Recalibration
- **Seed Collection Completeness Packs:** `python manage.py seed_collection_packs` populates/updates static set checklists for Collection Completeness reports.
- **Local Pricing Registry Sync:** Celery Beat runs the daily local pricing sync; operators can also trigger `python manage.py sync_local_pricing` manually.
- **Vault Valuation Recalibration:** `python manage.py recalibrate_vault_valuations` re-runs completeness, photo weight/identity checks, and spec-guarded valuation recalibration across vaults.
