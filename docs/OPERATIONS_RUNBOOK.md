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

## 8. Tiered Visual Identification Cascade (Stage 2B → 2C → 2A)
For vaults with no vision BYOK credentials, identification runs deterministic tiers (`CACHE`, `zxing-cpp` 1D/2D barcodes, `RapidOCR`, `CERT_LOOKUP`, `LOCAL_CATALOG`, `COLLECTION_LEARNING`) followed by:
1. **Stage 2B — Local CPU Visual Embeddings (`VISUAL_EMBEDDING`, \$0, unmetered):**
   - `VISUAL_EMBEDDING_MODEL_PATH`: path to quantized ONNX encoder (e.g., SigLIP/DINOv2). Leave empty to disable cleanly.
   - `VISUAL_EMBEDDING_MODEL_VERSION`: embedding schema version (default `siglip-base-v1`).
   - `VISUAL_EMBEDDING_USE_PGVECTOR`: `true` on Postgres with `pgvector` installed; defaults to `false` (NumPy cosine fallback with full SQLite/Postgres parity).
   - Build/refresh index: `python manage.py build_visual_reference_index --manifest /path/to/manifest.json` (optional `--include-public-certs` for opted-in `PublicCertIdentity.official_images`).
2. **Stage 2C — Platform Self-Hosted Ollama VLM (`PLATFORM_OLLAMA`, \$0, unmetered):**
   - `OLLAMA_ALLOWED_HOSTS=ollama.ollama.svc.cluster.local` (required by SSRF allowlist in production).
   - `PLATFORM_OLLAMA_URL=http://ollama.ollama.svc.cluster.local:11434` (leave empty to disable).
   - `PLATFORM_OLLAMA_VISION_MODEL=qwen2.5vl:7b`
   - `PLATFORM_OLLAMA_TIMEOUT_SECONDS=18.0` (automatically reserves `>= 8.0s` for Stage 2A when `PLATFORM_GEMINI_API_KEY` is configured).
   - `PLATFORM_OLLAMA_MIN_CONFIDENCE=0.70` (lower confidence escalates to Stage 2A).
   - `PLATFORM_OLLAMA_COOLDOWN_SECONDS=60` (Redis circuit-breaker TTL on timeout/connection/5xx failures).
3. **Stage 2A — Metered Cloud Platform Gemini (`PLATFORM_GEMINI`, last resort):**
   - `PLATFORM_GEMINI_API_KEY`: server-only secret held in `stackerstash-secrets`; only invoked and metered when 2B and 2C do not resolve.

### Enabling on HomeLab K3S
Configure non-secret env vars in `stackerstash-secrets` or chart values (`~/Projects/Personal/HomeLab-Redo/stackerstash/values.yaml`), never `deploy/chart/`, and roll out backend/worker pods:

```bash
kubectl patch secret stackerstash-secrets -n stackerstash --type merge -p '{"stringData":{"OLLAMA_ALLOWED_HOSTS":"ollama.ollama.svc.cluster.local","PLATFORM_OLLAMA_URL":"http://ollama.ollama.svc.cluster.local:11434","PLATFORM_OLLAMA_VISION_MODEL":"qwen2.5vl:7b"}}'
kubectl rollout restart deployment/stackerstash-backend deployment/stackerstash-worker -n stackerstash
```

To roll back instantly, remove/blank `PLATFORM_OLLAMA_URL` and/or `VISUAL_EMBEDDING_MODEL_PATH` and restart deployments.

## 9. Corpus Retraction Sync, Cache Flush & Item Repair

After deploying a corpus retraction release (new `bundle_version` in `data/corpus/manifest.yaml`):

1. **Dry-run static reference seed:**
   ```bash
   python manage.py seed_static_reference --tier=seed --dry-run
   ```
2. **Apply static reference seed (prunes retracted corpus-owned rows, recomputes pack mintage/survival, refreshes collection packs, bumps match cache version):**
   ```bash
   python manage.py seed_static_reference --tier=seed
   ```
   Match, identification, and appraisal caches include the corpus `bundle_version` in their keys, so deploying the new bundle version invalidates stale cached entries automatically.
3. **Dry-run item repair (reports affected unlocked items and unprovenanced matches without writing):**
   ```bash
   python manage.py repair_retracted_corpus_fields --dry-run
   ```
4. **Apply item repair (records `run_id` and prior field values for rollback):**
   ```bash
   python manage.py repair_retracted_corpus_fields
   ```
5. **Rollback a repair run (restores fields still holding the repaired value):**
   ```bash
   python manage.py repair_retracted_corpus_fields --rollback <run_id>
   ```

## Corpus-Grounded Identification Rollout & Telemetry (`kb-foundation-3`)

- **Feature switch**: `CORPUS_GROUNDED_IDENTIFY_ENABLED` (default `false` until eval passes) and `CORPUS_CANDIDATE_LIMIT` (default `8`).
- **Evaluation script**: `python3 scripts/eval_corpus_grounding.py` runs against `data/eval/identification_eval_set.json` and reports `grounded_accuracy`, `grounded_ai_call_rate`, and `legacy_ai_call_rate`.
- **Cache switchover**: Call `invalidate_legacy_identification_cache()` when enabling grounded mode globally so pre-grounding cache hits are purged.
- **Fallback telemetry**: `IdentificationFallbackEvent` excludes images, user/workspace IDs, serial numbers, and cert numbers. Run `rollup_fallback_events()` daily and `purge_expired_fallback_events(180)` for retention.
- **Operator backlog report**: `GET /api/v1/vision/telemetry/backlog?days=7` (requires `is_staff` or `is_superuser`).

## Visual Reference Index Releases (`kb-foundation-4`)

- **Manifest & license policy**: Only `CC0-1.0`, `PUBLIC_DOMAIN`, `PDM-1.0`, and `ORIGINAL_PHOTO` entries are accepted in `data/corpus/visual/manifest.json`. Trading card artwork and certification-lookup images (`--include-public-certs`) are disallowed.
- **Coverage checklist**: Tracked in `data/corpus/visual/coverage_checklist.json` (US coins from 1793, sovereign bullion, small-size US banknotes).
- **Activation & rollback**: `activate_visual_release(release_id)` atomically retires the prior `ACTIVE` release and refuses activation on `model_version` mismatch.
- **Calibration**: Run `python3 scripts/calibrate_visual_thresholds.py --eval-json <heldout.json> --precision-target 0.95`. Any category missing the precision target stays `enabled: false` in `VISUAL_CATEGORY_THRESHOLDS`.
- **Health endpoint**: `GET /api/v1/vision/visual-index/status` (staff/superuser only).

## Knowledge Base Stewardship & Intake (`kb-foundation-6`)

- **Review queue**: User error reports (`POST /api/v1/catalog/reference/stewardship/reports`), learned checklist proposals (`CorpusChangeProposal`), and intake feed items all require operator review before entering published corpus data.
- **Urgent suppression**: Operators can immediately suppress a record or field via `POST /api/v1/catalog/reference/stewardship/suppressions` (takes effect immediately in search/detail responses).
- **Approved export**: `GET /api/v1/catalog/reference/stewardship/proposals/export` outputs approved changes to apply to `data/corpus/` via the standard release pipeline.
- **Freshness tracking**: `GET /api/v1/catalog/reference/stewardship/feeds/overdue` lists feeds past their review interval or with recent errors.
