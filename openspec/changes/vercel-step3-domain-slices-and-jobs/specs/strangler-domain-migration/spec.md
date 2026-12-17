# Spec Delta

## Purpose

Defines the 5-slice Strangler Fig migration of all 17 Django apps (29 API router mounts, 322 endpoints) into the TypeScript API with strict per-slice contract parity gates and instant edge rollback.

## ADDED Requirements

### Requirement: Slice A migrates public tools, status, showcase, and health routes
`api-ts/` SHALL implement `/healthz`, `/readyz`, and all `/api/v1/public/*` endpoints (public collector tools, public status, public showcase, public items, and public emergency lookup) with identical response shapes, `/readyz` sanitization when production debug is disabled, and edge caching rules for `/api/v1/public/spots`.

#### Scenario: Canary public endpoints match Django contract
- **WHEN** the contract harness executes Slice A assertions against `CONTRACT_TARGET=ts`
- **THEN** `/api/v1/public/spots`, `/api/v1/public/tools/*`, `/api/v1/public/status`, and `/api/v1/public/showcase/*` match Django responses and sanitized `503` `/readyz` error payloads

### Requirement: Slice B migrates valuation math, analytics, and alert rules
`packages/domain` and `api-ts/` SHALL implement `/api/v1/valuation/*`, `/api/v1/analytics/*`, and `/api/v1/alerts/*`, preserving normalized bullion melt math (including Copper USD/lb-to-ozt conversion, Goldback/Silverback `1/1000 ozt` `.9999` math), GSR/DCA analytics, the 20-provider appraisal waterfall, Upstash appraisal caching, and VAPID Web Push + Resend alert dispatch.

#### Scenario: Bullion melt and multi-source appraisal cache match Django precision
- **WHEN** a client requests valuation or analytics across coins, copper bars, Goldbacks, and graded slabs
- **THEN** `api-ts/` computes identical melt, market, unrealized P&L, and GSR/DCA figures and populates/reads Upstash appraisal cache keys consistently

### Requirement: Slice C migrates identity, tenancy, BYOK settings, billing, and admin
`api-ts/` SHALL implement `/api/v1/auth/*`, `/settings/*`, `/billing/*`, `/admin/*`, and `/feedback/*`, preserving rotating refresh cookies, MFA, Google/Apple OAuth, WebAuthn passkeys, multi-vault RBAC (`OWNER`/`EDITOR`/`VIEWER`) and invites, `MultiFernet` 20-provider BYOK settings, Stripe + Apple/Google IAP (`com.stackerstash.mobile`), `409` rail conflicts, and platform Gemini quotas.

#### Scenario: Passkeys, BYOK inheritance, and billing rail locks preserve parity
- **WHEN** a user authenticates with passkey or password, updates a vault BYOK credential, or triggers a cross-rail billing checkout
- **THEN** `api-ts/` executes the WebAuthn/PBKDF2 ceremony, encrypts via `MultiFernet` without logging plaintext keys, and enforces `402`/`409` billing limits identically to Django

### Requirement: Slice D migrates catalog, containers, CSV migration, and Vision AI
`api-ts/` SHALL implement `/api/v1/catalog/*` and `/api/v1/vision/*`, covering polymorphic items (`COIN`, `PAPER`, `BAR`, `ROUND`, `SLAB`, `CARD`), container rollups, presigned R2 photo upload/finalize, CoinSnap/Numista/PCGS/NGC CSV import/export with SSRF and formula protections, auto-sort, and the 6-provider Vision cascade (`Gemini`, `OpenAI`, `Anthropic`, `Groq`, `OpenRouter`, SSRF-hardened `Ollama`) wired to Step 4 CV/OCR.

#### Scenario: CSV import and 6-provider Vision cascade preserve security and taxonomy
- **WHEN** a user imports a CoinSnap/Numista CSV or scans a coin/slab/card via `/api/v1/vision/identify`
- **THEN** `api-ts/` blocks SSRF photo URLs, catches duplicate `cert_number` as row errors, runs the 6-provider cascade without leaking keys, and neutralizes formula characters on CSV export

### Requirement: Slice E migrates commercial, compliance, reporting, and verification modules
`api-ts/` SHALL implement `/api/v1/reports/*` (PDF insurance/estate packets), `/api/v1/tax/*`, `/api/v1/registry/*`, `/api/v1/wantlist/*`, `/api/v1/dealer/*` (Buy Desk, hold periods, encrypted seller IDs), `/api/v1/pos/*`, `/api/v1/syndication/*` (eBay/Shopify OAuth and sync), `/api/v1/developer/*`, `/api/v1/integrations/*`, `/api/v1/liquidity/*`, `/api/v1/grading/*`, `/api/v1/group-grading/*`, `/api/v1/emergency/*`, and physical verification endpoints.

#### Scenario: Dealer hold locks, PDF packets, and webhook APIs work in TypeScript
- **WHEN** a dealer enforces a hold period (`409 HOLD_PERIOD_ACTIVE`), generates a PDF insurance report, or registers a developer webhook
- **THEN** `api-ts/` enforces hold locks, streams a valid PDF binary, and queues signed webhook delivery via Inngest

### Requirement: Per-slice promotion gate and two-minute edge rollback
Each slice (`A` through `E`) SHALL only be routed in `vercel.json` after achieving `100%` Vitest line/statement/function coverage, passing the dual-target black-box contract harness against Django, and passing a mobile smoke check; reverting a slice MUST require only a `vercel.json` rewrite revert back to `LEGACY_API_ORIGIN`.

#### Scenario: Slice regression triggers instant edge rollback
- **WHEN** an unexpected production error occurs after routing a newly migrated slice in `vercel.json`
- **THEN** reverting that slice's path prefix in `vercel.json` restores `LEGACY_API_ORIGIN` handling within `2` minutes without database rollback
