# Tasks

## 1. Slice A — Public Tools, Status, Showcase & Health

- [ ] 1.1 Port `public_tools`, `public_status`, `public_showcase`, `public_items`, `emergency_public`, `/healthz`, and `/readyz` into `packages/domain/public` and `api-ts/` with `100%` Vitest coverage.
- [ ] 1.2 Run dual-target contract harness (`CONTRACT_TARGET=django|ts`) across Slice A routes, flip `/api/v1/public/*` in `vercel.json` to `api-ts/`, and verify production `/status`, `/tools/melt`, `/tools/junk-silver`, `/tools/gsr`, and sanitized `/readyz`.

## 2. Inngest Serverless Job Platform & 20 Scheduled Tasks

- [ ] 2.1 Wire Inngest SDK (`/api/v1/inngest`) into `api-ts/` with `SCALE_MODE` (`free` | `balanced` | `always_on`), `SPOT_REFRESH_ACTIVE_MIN` / `SPOT_REFRESH_IDLE_MIN`, and Upstash idle-guard helpers (`webhooks:pending`, `appraisal:inflight`, `enrichment:queued`, `emergency:pending`); verify unit tests cover all mode/guard branches at `100%` coverage.
- [ ] 2.2 Implement and unit-test all `20` scheduled Inngest functions and `4` event-driven async workflows (`appraise_item`, `deliver_webhook`, `appraise_csv_batch`, `auto_sort`), including `DISABLE_CELERY_JOBS` coordination flags in Django so no job runs twice; verify Neon CU-hr burn over a `24h` staging soak stays within free-tier projection (`<= 100 CU-hrs/mo`).

## 3. Slice B — Valuation, Analytics & Alerts

- [ ] 3.1 Port `apps/valuation` and `apps/alerts` pure domain logic (5-metal normalized spot/melt math, Copper lb-to-ozt, Goldback/Silverback math, GSR/DCA, 20-provider appraisal waterfall, Upstash appraisal cache, VAPID Web Push, Resend alert emails) into `packages/domain` + `api-ts/` at `100%` Vitest coverage.
- [ ] 3.2 Run dual-target contract suite for `/api/v1/valuation/*`, `/api/v1/analytics/*`, and `/api/v1/alerts/*`, enable Slice B Inngest spot/alert jobs, and flip Slice B prefixes in `vercel.json`.

## 4. Slice C — Identity, Tenancy, BYOK Settings, Billing & Global Admin

- [ ] 4.1 Port `apps/accounts` (`auth`, `social_webauthn`, `settings`, `billing`, `admin`, `feedback`) into `packages/domain` + `api-ts/`: rotating refresh cookies, MFA, Google/Apple OAuth, WebAuthn passkeys, multi-vault RBAC & invites, 20 BYOK encrypted settings, Stripe Checkout/Portal/Webhooks, Apple/Google IAP (`com.stackerstash.mobile`), `409 BILLING_RAIL_CONFLICT`, and platform Gemini quota at `100%` Vitest coverage.
- [ ] 4.2 Run dual-target contract suite + OWASP auth/RBAC/BYOK/webhook regression tests against `CONTRACT_TARGET=ts`, flip Slice C prefixes in `vercel.json`, and verify Web + Mobile login, passkeys, and Stripe test webhooks.

## 5. Slice D — Catalog, Containers, CSV Migration & Vision AI

- [ ] 5.1 Port `apps/catalog` CRUD, hierarchical container rollups, presigned R2 upload/finalize, CoinSnap/Numista/PCGS/NGC CSV importer (SSRF-safe remote photo import, duplicate cert row errors, formula-neutralized CSV export), and auto-sort into `packages/domain` + `api-ts/` at `100%` Vitest coverage.
- [ ] 5.2 Port `apps/vision` 6-provider Vercel AI SDK cascade (`Gemini` -> `OpenAI` -> `Anthropic` -> `Groq` -> `OpenRouter` -> SSRF-hardened `Ollama`) and wire Step 4 Cloud Run CV/OCR client calls into `api-ts/` at `100%` Vitest coverage.
- [ ] 5.3 Run dual-target contract suite for `/api/v1/catalog/*` and `/api/v1/vision/*`, flip Slice D prefixes in `vercel.json` (after Step 4 Cloud Run CV/OCR is live), and verify end-to-end Web + Mobile capture, CSV import, and Vision ID.

## 6. Slice E — Commercial, Collector & Compliance Domains

- [ ] 6.1 Port `reports` (`pdf-lib`/`@react-pdf/renderer` PDF insurance/estate packets), `tax`, `registry`/`wantlist`, `dealer_desk` (holds + encrypted seller IDs), `pos`, `syndication` (eBay/Shopify OAuth & sync), `developer`/`integrations` (API keys + webhooks), `liquidity`, `grading`, `group_grading`, `emergency`, and `verification` into `packages/domain` + `api-ts/` at `100%` Vitest coverage.
- [ ] 6.2 Enable remaining Slice E Inngest jobs (tax snapshots, dealer digests/purge, syndication price sync, wantlist checks, emergency dead-man's-switch), pass full 322-route dual-target contract suite, and flip all Slice E prefixes in `vercel.json`.
