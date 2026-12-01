# Design

## Context

Enterprise coin shops and high-volume stackers require programmatic integration with external ERPs, custom storefronts, Discord/Telegram bots, QuickBooks Online / Xero accounting, and Greysheet/CDN wholesale pricing feeds.

## Goals / Non-Goals

- **Goals:**
  - Clean separation between session-authenticated internal endpoints and Bearer-token `ApiKey` endpoints (`/api/v1/public/*`).
  - Verifiable webhook delivery security (`X-Stackers-Signature: t=<ts>,v1=<hmac_sha256>`).
  - Idempotent accounting sync preventing duplicate journal entries in QuickBooks Online / Xero.
- **Non-Goals:**
  - GraphQL endpoint in v1 (REST + OpenAPI 3.1 schema satisfies all current dealer/developer use cases; GraphQL can layer on later if needed).
  - Unlicensed redistribution of proprietary Greysheet pricing data (requires user-supplied BYOK Greysheet/CDN dealer credentials).

## Decisions

1. **API Key Hashing & Prefixing:** Generate keys as `ss_live_<8-char-prefix>_<32-byte-secret>`. Store `key_prefix` (for UI identification/lookup) and `SHA-256(secret)` in `ApiKey`. Never store or return the raw secret after creation.
2. **Webhook Signing & Replay Protection:** Compute `HMAC-SHA256(webhook_secret, f"{timestamp}.{raw_body}")` and include timestamp `t=` so receivers can reject replays older than 5 minutes. Retry up to 5 times with exponential backoff (`1m, 5m, 15m, 1h, 4h`).
3. **Accounting Sync Idempotency:** Track `external_tx_id` + `sync_hash` on `AccountingSyncEntry` so re-running sync after a partial failure never double-posts COGS or sales invoices to QuickBooks/Xero.

## Data Model & API Surface

- `ApiKey`: `id`, `workspace`, `name`, `key_prefix`, `key_hash`, `scopes`, `rate_limit_rpm`, `last_used_at`, `revoked_at`.
- `WebhookEndpoint` & `WebhookDeliveryLog`: `id`, `workspace`, `url`, `events`, `encrypted_secret`, `is_active`; `delivery_id`, `status_code`, `attempt_count`, `next_retry_at`.
- `AccountingConnection` & `AccountingSyncJob`: `id`, `workspace`, `provider` (`QBO`, `XERO`), `encrypted_tokens`, `account_mapping_json`, `last_synced_at`.
- `CdnExchangeCredential`: `id`, `workspace`, `encrypted_credentials`, `last_sync_at`.
- Endpoints: `/api/v1/developer/api-keys/`, `/api/v1/developer/webhooks/`, `/api/v1/integrations/accounting/`, `/api/v1/integrations/cdn-exchange/`, `/api/v1/public/items/`.

## Risks / Trade-offs

- **Webhook SSRF:** Validate target URLs against private/loopback IP ranges (reusing Stackers Stash's existing SSRF-hardening utilities) before dispatching HTTP requests.
