# Design: Eliminate Daemon Threads and Harden Celery Task Execution

## Context

Audit Pods 2, 4A, and 10 documented three daemon-thread execution paths (`valuation/services.py:1050`, `catalog/importer.py:707`, `catalog/auto_sort.py:694`), unhardened Celery tasks lacking timeouts/retries/idempotency/JSON pinning, a `?sync=true` worker-exhaustion vector, and orphaned `AppraisalJob` lockouts.

## Key Architectural Decisions

### 1. Celery-Only Background Execution & Serializer Pinning
- **`config/settings.py`:** Pin `CELERY_TASK_SERIALIZER = "json"`, `CELERY_ACCEPT_CONTENT = ["json"]`, `CELERY_RESULT_SERIALIZER = "json"`, and `CELERY_TASK_ACKS_LATE = True` globally.
- **Task Hardening Decorator/Defaults:** Every `@shared_task` in `valuation/tasks.py`, `catalog/tasks.py`, and `catalog/auto_sort.py` sets `acks_late=True`, `reject_on_worker_lost=True`, `soft_time_limit=120`, `time_limit=150`, `autoretry_for=(httpx.TransportError, OperationalError)`, `retry_backoff=True`, `retry_jitter=True`, and `max_retries=3`.
- **Remove Daemon Threads:**
  - `valuation/services.py`: `start_appraisal_job` enqueues `appraise_item_task.delay(str(job.id))` inside `transaction.on_commit(...)`.
  - `catalog/importer.py`: `_enqueue_csv_batch_appraisals` enqueues a Celery `appraise_csv_batch_task.delay(...)` instead of spawning `threading.Thread`.
  - `catalog/auto_sort.py`: `_dispatch_background` enqueues Celery tasks unconditionally (no `threading.Thread` fallback; synchronous execution only in explicit `CELERY_TASK_ALWAYS_EAGER=True` test mode).

### 2. Remove `?sync=true` DoS & Cap Per-Workspace Concurrency
- Remove the `sync: bool = False` query parameter from `POST /items/{item_id}/appraise` (`valuation/api.py:59-67`).
- Enforce per-workspace rate limiting (`enforce_rate_limit`) and a maximum concurrent active `AppraisalJob` count per workspace (e.g., 25 active jobs).

### 3. Orphaned `AppraisalJob` Recovery & Idempotency
- Add a partial `UniqueConstraint(fields=["item"], condition=Q(status__in=["PENDING", "RUNNING"]), name="uniq_active_appraisal_per_item")` on `AppraisalJob`.
- Inside `start_appraisal_job`, acquire `CollectionItem.objects.select_for_update()` in `transaction.atomic()`, expire any existing `PENDING`/`RUNNING` job older than 5 minutes (`updated_at < now - 5m`) to `FAILED`, and create/enqueue a new job if none is active.
- Add a periodic `recover_orphaned_appraisal_jobs_task` in `CELERY_BEAT_SCHEDULE` (every 5 minutes) and use Redis `cache.add()` locks in `appraise_item_task` and `reappraise_stale_items_task`.

### 4. Valuation Provider & Spot Refresh Hardening
- Add `require_editor(request)` to `POST /spots/refresh` (`valuation/api.py:32-35`).
- Move `fetch_spot_prices_from_gold_api()` outside `@transaction.atomic` in `refresh_spot_prices`, guard cooldown with atomic `cache.add()`, and bulk-update changed bullion items in chunks.
- Register `reappraise_stale_items_task` in `CELERY_BEAT_SCHEDULE`, exclude `Status.SOLD`, advance attempt timestamp on failure, validate/URL-encode `cert_number` in PCGS/PSA lookups, redact query keys in `providers.py` logs, and pass `update_fields` to `item.save()` in `appraise_item()`.
