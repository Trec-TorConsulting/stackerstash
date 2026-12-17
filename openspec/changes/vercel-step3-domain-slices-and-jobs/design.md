# Design

## Context

See `proposal.md` for motivation. `backend/config/api.py` mounts `29` routers (`322` endpoints) across `17` Django apps, and `backend/config/settings.py` defines `20` `CELERY_BEAT_SCHEDULE` tasks plus `4` `.delay()` workflows. Running `1-minute` and `5-minute` DB-touching crons naively against Neon Free (`100 CU-hrs/mo`) prevents Neon's 5-minute idle auto-suspend from ever firing (`~720 hrs/mo` active = immediate quota exhaustion). Step 3 resolves both challenges: migrating the 17 apps in 5 safe Strangler Fig slices while preserving 100% of background updates in Inngest without burning Neon/Upstash free tiers.

## Goals / Non-Goals

**Goals:**
- Migrate all `322` API routes across 5 independently verifiable vertical slices (`A` -> `B` -> `C` -> `D` -> `E`), each gated by `100%` test coverage and the Step 2 dual-target contract harness.
- Migrate all `20` scheduled jobs and `4` async `.delay()` task flows to Inngest with zero lost background updates.
- Keep `SCALE_MODE=free` comfortably inside Neon Free (`<=100 CU-hrs/mo`), Upstash Free (`<=500k cmds/mo`), and Inngest Free (`<=50k–100k runs/mo`) during early operation, with one-env-var upgrade to `balanced` / `always_on`.

**Non-Goals:**
- Rewriting OpenCV/RapidOCR algorithms in TypeScript (Step 3 Slice D delegates CV/OCR to the Step 4 Cloud Run Python service, or temporarily falls back to legacy Django vision endpoint until Step 4 lands).
- Decommissioning K3s or removing legacy Django code (Step 5).

## Decisions

1. **Ordered 5-Slice Strangler Fig Sequence**
   - **Slice A (Canary)**: `/api/v1/public/*`, `/healthz`, `/readyz` — validates production Vercel Fluid Compute + Neon + Upstash end-to-end on read-heavy, unauthenticated/low-blast-radius routes.
   - **Slice B (Valuation, Analytics & Alerts)**: `/api/v1/valuation/*`, `/analytics/*`, `/alerts/*` — extracts pure bullion/numismatic math (`packages/domain/valuation`) and pairs directly with the Inngest spot/FX/alert jobs.
   - **Slice C (Accounts, Auth, Billing & Admin)**: `/api/v1/auth/*`, `/settings/*`, `/billing/*`, `/admin/*`, `/feedback/*` — moves identity, 20 BYOK settings, passkeys, OAuth, Stripe/Apple/Google billing, and Global Admin once Slice A/B telemetry is proven.
   - **Slice D (Catalog, Containers, CSV Migration & Vision AI)**: `/api/v1/catalog/*`, `/vision/*` — moves core inventory (22k LOC in Django), CSV importer, Vercel AI SDK 6-provider cascade, and presigned R2 photo pipeline wired to Step 4 Cloud Run CV/OCR.
   - **Slice E (Commercial & Specialist Apps)**: `/api/v1/reports/*`, `/tax/*`, `/registry/*`, `/wantlist/*`, `/dealer/*`, `/pos/*`, `/syndication/*`, `/developer/*`, `/integrations/*`, `/liquidity/*`, `/grading/*`, `/group-grading/*`, `/emergency/*`, and physical verification.

2. **Complete Accounting & Scale-to-Zero Optimization of All 20 Scheduled Jobs**
   | # | Legacy Celery Beat Job | Legacy Cadence | Inngest Replacement & Cost-KPI Optimization | Preserves Full Updates? |
   | :--- | :--- | :--- | :--- | :--- |
   | 1 | `record_heartbeat` | 60s | Upstash Redis timestamp write (`SETEX`) / Inngest telemetry (`SCALE_MODE=free` runs 5m or skips PG; **0 Postgres queries**) | Yes (liveness intact) |
   | 2 | `retry_pending_webhooks` | 60s | Event-driven Inngest `step.sleep` retries on `developer/webhook.deliver` + 15m sweep guarded by Upstash `webhooks:pending` counter (**0 idle PG queries**) | Yes (faster retries!) |
   | 3 | `refresh_spot_prices` | 5m | `free`: 15m during metals market open + stale-while-revalidate on Dashboard/API; `always_on`: 5m cron | Yes (fresh when viewed & open) |
   | 4 | `recover_orphaned_appraisal_jobs` | 5m | Guarded by Upstash `appraisal:inflight` set (`SCARD == 0` -> skip PG wakeup); runs 15m in `free`, 5m in `always_on` | Yes (0 orphan loss) |
   | 5 | `sync_spot_pegged_prices` | 5m | Triggered directly by `valuation/spots.updated` event when spot moves > threshold, only if Upstash `syndication:pegged_count > 0` | Yes (event-driven!) |
   | 6 | `process_deferred_ai_enrichment` | 15m | Guarded by Upstash `enrichment:queued` flag; skips PG wakeup when empty | Yes |
   | 7 | `evaluate_deal_alerts` | 15m | `free`: 30m or triggered on new liquidity listing event; `always_on`: 15m | Yes |
   | 8 | `refresh_fx_rates` | Hourly (`:02`) | Hourly cron (fast Upstash cache update; single Neon upsert) | Yes |
   | 9 | `hourly_spot_melt_if_open` | Hourly (`:08`) | Triggered only when metals market open (early exit before PG if closed) | Yes |
   | 10 | `sync_hourly_market_baselines` | Hourly (`:05`) | Guarded hourly cron (active vaults/listings check) | Yes |
   | 11 | `process_emergency_access_requests` | Hourly (`:10`) | Guarded by Upstash `emergency:pending` counter (**0 idle PG queries** unless active request exists) | Yes |
   | 12 | `check_want_list_targets` | Every 6h (`:20 */6`) | Exact 6h Inngest cron | Yes |
   | 13 | `nightly_vault_uplift` | Daily `02:15 UTC` | Exact daily Inngest cron (batch `step.run` chunks) | Yes |
   | 14 | `reappraise_stale_items` | Daily `02:30 UTC` | Exact daily Inngest cron (fan-out via `valuation/appraisal.requested`) | Yes |
   | 15 | `purge_expired_seller_ids` | Daily `03:45 UTC` | Exact daily Inngest cron (deletes expired R2 + DB seller IDs) | Yes |
   | 16 | `sync_daily_reference_baselines` | Daily `04:00 UTC` | Exact daily Inngest cron | Yes |
   | 17 | `send_dealer_alert_digests` | Daily `13:15 UTC` | Exact daily Inngest cron | Yes |
   | 18 | `snapshot_vault_valuations` | Daily `23:55 UTC` | Exact daily Inngest cron | Yes |
   | 19 | `sync_weekly_static_catalog` | Sun `03:00 UTC` | Exact weekly Inngest cron | Yes |
   | 20 | `capture_annual_tax_snapshots` | Jan 1 `00:00 UTC` | Exact annual Inngest cron | Yes |

   **Cost Math (`SCALE_MODE=free`):**
   - Eliminating 1-minute Postgres wakeups reduces idle cron DB wakeups from **~43,200/mo** down to **< 1,500/mo** grouped during active/market windows — keeping Neon active compute around **~25–45 CU-hrs/mo** (well inside Neon's **100 CU-hrs/mo** free tier) and Upstash under **~150k–250k cmds/mo** (inside **500k/mo** free tier).

3. **Vision AI Cascade & PDF Generation Replacements**
   - **Vision AI**: Use `@ai-sdk/google`, `@ai-sdk/openai`, `@ai-sdk/anthropic`, `@ai-sdk/groq`, and OpenRouter / `safeHttp` Ollama in `packages/domain/vision`, enforcing strict structured JSON schemas, `x-goog-api-key` headers, and log secret redaction.
   - **PDF Reports**: Use `pdf-lib` (zero browser/Chromium binary, `< 2 MB`) or `@react-pdf/renderer` for insurance/estate packets (`apps/reports`), avoiding headless Chromium bloat that would blow Vercel's `250 MB` limit.

## Risks / Trade-offs

- **Risk**: Double-execution during Celery -> Inngest transition (both Celery Beat and Inngest running the same cron simultaneously) → **Mitigation**: Feature-flag each migrated job in Django (`DISABLE_CELERY_JOBS` comma-separated allowlist or per-job flag) and disable each Celery Beat task in the same deploy that enables its Inngest function.
- **Risk**: Inngest step timeout (`10s` Hobby / `300s` Pro) on large CSV batch appraisals (`appraise_csv_batch_task`) → **Mitigation**: Fan out batch appraisals into bounded chunks (e.g., 10 items per `step.run` or per-item `valuation/appraisal.requested` event with concurrency limits) so every Inngest step finishes in `< 15s` even on Hobby/free tiers.
- **Risk**: Upstash Redis pending-flag cache desyncs from Postgres → **Mitigation**: Maintain a low-frequency safety reconciliation sweep (e.g., every 6 hours during an already-awake window) and set Upstash flags defensively on every DB write.

## Migration Plan

1. Deploy Inngest endpoint (`/api/v1/inngest`) inside `api-ts/` and register the app on Inngest Cloud (free tier).
2. Migrate and flip **Slice A** (`vercel.json` -> `api-ts/`), verify 48h in production.
3. Migrate **20 scheduled + 4 async jobs** to Inngest alongside **Slice B**; switch Celery Beat jobs off one-by-one as Inngest counterparts run cleanly and verify Neon CU-hrs drop into free-tier bounds.
4. Migrate, contract-verify, and flip **Slice C**, then **Slice D** (coordinated with Step 4 Cloud Run CV/OCR), then **Slice E**, pausing `48–72h` between production slice flips.
