# Change: Eliminate Daemon Threads and Harden Celery Task Execution

## Why

Audit Pods 2, 4A, and 10 (`pod2_backend_catalog_importer.md`, `pod4a_backend_valuation.md`, `pod10_devops_deploy_docs_tests.md`) identified critical reliability and DoS vulnerabilities in background job execution:

1. **In-Process Daemon Threads Lose Jobs on Deploy/Recycle (`P4A-REL-01`, `P2-REL-01`, `P10-OPS-08`):** `start_appraisal_job()` (`backend/apps/valuation/services.py:1050`), `_enqueue_csv_batch_appraisals()` (`backend/apps/catalog/importer.py:707`), and `_dispatch_background()` (`backend/apps/catalog/auto_sort.py:686-700`) spawn `threading.Thread(..., daemon=True)` inside Gunicorn web workers. Any container restart, SIGTERM, or worker recycle abruptly kills threads, leaving `AppraisalJob` rows permanently stuck in `PENDING`/`RUNNING` and locking items out of future appraisals (`services.py:1023-1029`).
2. **Synchronous `?sync=true` Worker Exhaustion DoS (`P4A-SEC-04`):** `POST /items/{item_id}/appraise` (`backend/apps/valuation/api.py:59-67`) accepts `?sync=true` without rate limiting or concurrency caps, allowing any editor to hold Gunicorn workers open for 10–30+ seconds across 10 external API/AI calls.
3. **Unhardened Celery Tasks & Missing Beat Schedule (`P4A-REL-05`, `P2-REL-01`):** Existing `@shared_task` definitions in `valuation/tasks.py`, `catalog/tasks.py`, and `catalog/auto_sort.py` lack `acks_late=True`, `soft_time_limit`/`time_limit`, `autoretry_for`/`retry_backoff`/`max_retries`, idempotency guards, and explicit JSON serializer pinning in `config/settings.py`. `reappraise_stale_items_task` is not registered in `CELERY_BEAT_SCHEDULE`, queries `Status.SOLD` items, and suffers head-of-line starvation.
4. **Related Valuation Reliability/Auth Gaps (`P4A-REL-02`, `P4A-SEC-01`, `P4A-SEC-02`, `P4A-SEC-03`):** `refresh_spot_prices` performs external HTTP calls inside `@transaction.atomic` with a `cache.get()` TOCTOU race; `POST /spots/refresh` lacks `require_editor(request)`; `lookup_pcgs_cert`/`lookup_psa_cert` interpolate unvalidated `cert_number`s; `PriceCharting` logs raw `httpx` exceptions containing `?t=<api_key>`.

## What Changes

- Migrate `AppraisalJob`, CSV batch appraisals (`_enqueue_csv_batch_appraisals`), and `auto_sort` background execution exclusively to Celery tasks, eliminating all `threading.Thread(..., daemon=True)` dispatches.
- Pin `CELERY_TASK_SERIALIZER = "json"`, `CELERY_ACCEPT_CONTENT = ["json"]`, and `CELERY_RESULT_SERIALIZER = "json"` in `backend/config/settings.py`, and configure `acks_late=True`, `soft_time_limit`, `time_limit`, `autoretry_for`, `retry_backoff=True`, `max_retries=3`, and Redis idempotency locks on all valuation and catalog Celery tasks.
- Remove `?sync=true` from the public `/items/{item_id}/appraise` endpoint (restricting inline execution to `DEBUG`/test harnesses), enforce per-workspace rate limits and active-job concurrency caps, add a partial unique constraint on active `AppraisalJob(item)` rows, and recover/expire stale orphaned `PENDING`/`RUNNING` jobs older than 5 minutes.
- Register `reappraise_stale_items_task` and an orphan-job recovery task in `CELERY_BEAT_SCHEDULE`, exclude `Status.SOLD`, move `fetch_spot_prices_from_gold_api()` outside `@transaction.atomic` with `cache.add()`, add `require_editor(request)` to `POST /spots/refresh`, and validate/encode `cert_number` + redact `httpx` errors.

## Impact

- **Affected Specs:** `multi-source-appraisal-engine` (MODIFIED), `auto-sort-classification` (MODIFIED)
- **Affected Code:** `backend/config/settings.py`, `backend/apps/valuation/{api.py,models.py,services.py,tasks.py,providers.py}`, `backend/apps/catalog/{importer.py,auto_sort.py,tasks.py}`
- **Migrations:** Partial unique constraint on `AppraisalJob` for active statuses (`PENDING`, `RUNNING`).
