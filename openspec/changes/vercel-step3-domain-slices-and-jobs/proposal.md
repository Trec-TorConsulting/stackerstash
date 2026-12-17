# Proposal

## Why

Migrating 322 Django routes and 20 Celery Beat jobs all at once is high-risk, and running 1-minute/5-minute DB-polling crons keeps serverless Neon Postgres awake 24/7 (burning free compute hours). Step 3 migrates every one of the 17 Django domain apps across 5 independently verifiable Strangler Fig slices (Slices A–E) while replacing Celery Worker/Beat with idle-aware, event-driven Inngest workflows so all background updates remain active without wasting Neon/Upstash free-tier quotas.

## What Changes

- Migrate all `29` API router mounts (`322` endpoints across `17` Django apps) into `api-ts/` and `packages/domain/` across 5 ordered vertical slices, flipping `vercel.json` path prefixes slice-by-slice after passing `100%` coverage and dual-target contract harness gates:
  - **Slice A**: Public endpoints (`/api/v1/public/*` tools, status, showcase, public items, public emergency), `/healthz`, `/readyz`.
  - **Slice B**: Valuation, Analytics & Alerts (`/api/v1/valuation/*`, `/api/v1/analytics/*`, `/api/v1/alerts/*`).
  - **Slice C**: Accounts, Auth, MFA, Passkeys, OAuth, Vault RBAC, 20 BYOK Settings, Billing (Stripe + Apple/Google IAP), Feedback & Global Admin (`/api/v1/auth/*`, `/settings/*`, `/billing/*`, `/admin/*`, `/feedback/*`).
  - **Slice D**: Catalog, Containers, Multi-Platform CSV Migration, Auto-Sort & Vision AI 6-provider cascade (`/api/v1/catalog/*`, `/api/v1/vision/*`), wiring Step 4 Cloud Run CV/OCR hooks.
  - **Slice E**: Commercial & Collector Domains (`/api/v1/reports/*` PDF generation, `/tax/*`, `/registry/*`, `/wantlist/*`, `/dealer/*`, `/pos/*`, `/syndication/*`, `/developer/*`, `/integrations/*`, `/liquidity/*`, `/grading/*`, `/group-grading/*`, `/emergency/*`, and verification endpoints).
- Migrate all **20 Celery Beat scheduled jobs** and **4 async `.delay()` workflows** (`appraise_item_task`, `deliver_webhook_task`, `appraise_csv_batch_task`, `auto_sort`) from Redis/Celery to **Inngest** with typed events, step retries, and idempotency keys.
- Redesign idle-polling schedules to be **scale-to-zero friendly without losing any background update**: Redis/Inngest-only heartbeats (zero idle Postgres wakeups), event-driven webhook retries + Redis pending-flag sweep, and `SCALE_MODE=free|balanced|always_on` + env-var market-hour cadence controls so Neon can auto-suspend during quiet hours while every spot, appraisal, alert, dealer, tax, and syndication job runs reliably.

## Capabilities

### New Capabilities

- `strangler-domain-migration`: 5-slice incremental migration of all 17 Django domain apps (322 API routes) into `api-ts/` and `packages/domain/` with per-slice contract gates and instant `vercel.json` rollback.
- `serverless-background-jobs`: Complete Inngest migration of all 20 scheduled Beat tasks and 4 async task flows using idle-aware, event-driven, `SCALE_MODE`-configurable orchestration.

### Modified Capabilities

None.

## Impact

- **TypeScript Backend & Domain Logic**: `packages/domain/*`, `api-ts/src/routes/*`, `api-ts/src/inngest/*` (Vercel AI SDK for 6-provider Vision cascade, `@react-pdf/renderer` / `pdf-lib` replacing `reportlab`, Resend/WebPush/Stripe/eBay/Shopify integrations).
- **Routing (`frontend/vercel.json`)**: Per-slice prefix switches from `LEGACY_API_ORIGIN` to Vercel Functions (`api-ts/`).
- **Cost KPI**: Eliminating 1-minute Postgres polling lets Neon Free (`100 CU-hrs/mo`) and Upstash Free (`500k commands/mo`) cover dev/early production at `$0/mo`, paired with Inngest Free (`50k–100k` runs/mo), with one-line `SCALE_MODE` / plan upgrades as active user traffic grows.
