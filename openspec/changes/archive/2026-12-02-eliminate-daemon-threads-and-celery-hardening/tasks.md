# Tasks: Eliminate Daemon Threads and Harden Celery Task Execution

## 1. Celery Configuration & Task Hardening
- [x] 1.1 Pin `CELERY_TASK_SERIALIZER = "json"`, `CELERY_ACCEPT_CONTENT = ["json"]`, `CELERY_RESULT_SERIALIZER = "json"`, and `CELERY_TASK_ACKS_LATE = True` in `backend/config/settings.py`.
- [x] 1.2 Add `acks_late=True`, `reject_on_worker_lost=True`, `soft_time_limit`, `time_limit`, `autoretry_for`, `retry_backoff=True`, `max_retries=3`, and Redis idempotency locks to all tasks in `valuation/tasks.py`, `catalog/tasks.py`, and `catalog/auto_sort.py`.
- [x] 1.3 Register `reappraise_stale_items_task` and `recover_orphaned_appraisal_jobs_task` in `CELERY_BEAT_SCHEDULE`, exclude `Status.SOLD`, and track attempt timestamps to prevent head-of-line starvation.

## 2. Eliminate Daemon Threads & `?sync=true` DoS
- [x] 2.1 Replace `threading.Thread` in `valuation/services.py:1050` with `transaction.on_commit(lambda: appraise_item_task.delay(str(job.id)))`.
- [x] 2.2 Replace `threading.Thread` in `catalog/importer.py:707` (`_enqueue_csv_batch_appraisals`) and `catalog/auto_sort.py:686-700` (`_dispatch_background`) with Celery task dispatches.
- [x] 2.3 Remove `sync: bool = False` from `POST /items/{item_id}/appraise` (`valuation/api.py:59-67`) and enforce per-workspace rate limits and active-job concurrency caps.

## 3. Orphaned Job Recovery & Valuation Reliability
- [x] 3.1 Add partial `UniqueConstraint` for active `AppraisalJob(item)` rows (`PENDING`/`RUNNING`), use `select_for_update()` in `start_appraisal_job()`, and auto-expire stale jobs older than 5 minutes to `FAILED`.
- [x] 3.2 Add `require_editor(request)` to `POST /spots/refresh`, move `fetch_spot_prices_from_gold_api()` outside `@transaction.atomic` with `cache.add()`, and use chunked `bulk_update` for bullion melt values.
- [x] 3.3 Validate/URL-encode `cert_number` in PCGS/PSA lookups, redact query-string API keys from `providers.py` logs, pass `update_fields` to `item.save()` in `appraise_item()`, and add regression tests.
