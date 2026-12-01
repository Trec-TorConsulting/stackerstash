# Design: Dealer Mode v2 — Public API, Webhooks & Accounting

## Context

The Stackers Stash HTTP API is **Django Ninja** (`/api/v1/...`, OpenAPI 3.1). Dealer Mode v1 provides `DEALER_PRO`, `SHOP` workspaces, and commercial events (buy tickets, sales). This phase adds external integrations without introducing DRF.

## Goals / Non-Goals

- **Goals:**
  - Bearer `ApiKey` auth implemented as a Ninja `HttpBearer` / auth class on a dedicated public router.
  - Verifiable webhook signatures with replay protection.
  - Idempotent accounting sync (no double COGS posts).
  - Align tier gates with canonical Dealer Mode v1 billing.
- **Non-Goals:**
  - GraphQL.
  - Unlicensed redistribution of Greysheet data (BYOK dealer credentials only).
  - Redefining `PlanTier` or shop/personal tenancy.

## Decisions

1. **Ninja, not DRF:** Implement `ApiKeyAuth` for Django Ninja; mount public routes on `/api/v1/public/`. Management routes under `/api/v1/developer/` remain session/JWT authenticated.
2. **API Key hashing:** `ss_live_<prefix>_<secret>`; store `key_prefix` + `SHA-256(secret)`; show raw secret once.
3. **Webhook signing:** `HMAC-SHA256(secret, f"{t}.{body}")` → `X-Stackers-Signature: t=<ts>,v1=<hex>`; reject skew > 5 minutes on receivers' guidance; retry `1m, 5m, 15m, 1h, 4h`.
4. **Tier & workspace:**
   - `UNLIMITED`+: create read-scoped keys on any owned workspace.
   - `DEALER_PRO`/`DEDICATED`: write scopes, webhooks, accounting, CDN; `pos:write` and commercial accounting require `SHOP` workspace.
5. **Accounting idempotency:** `external_tx_id` + `sync_hash` on sync entries.
6. **SSRF:** Reuse shared safe outbound HTTP utilities for webhook delivery URLs.

## Data Model & API Surface

- `ApiKey`, `WebhookEndpoint`, `WebhookDeliveryLog`, `AccountingConnection`, `AccountingSyncJob`, `CdnExchangeCredential` (workspace-scoped).
- Endpoints: `/api/v1/developer/api-keys/`, `/api/v1/developer/webhooks/`, `/api/v1/integrations/accounting/`, `/api/v1/integrations/cdn-exchange/`, `/api/v1/public/...`.

## Risks / Trade-offs

- **Webhook SSRF:** Private/loopback denial via shared SSRF helper.
- **Key leakage:** Prefix UI + revoke; never log Authorization headers.
