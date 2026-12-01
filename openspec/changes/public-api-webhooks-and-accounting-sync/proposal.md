# Proposal

## Why

High-volume bullion dealers, coin shops, and power-user stackers need programmatic access to their vaults (`Unlimited`+ read API, `Dealer Pro`/`Dedicated` full read/write API), real-time event webhooks (`item.created`, `item.sold`, `appraisal.completed`, `spot.alert`), turnkey **QuickBooks Online / Xero** accounting sync for COGS, inventory valuation, and sales tax, and **Greysheet / CDN Exchange** enterprise wholesale workflows. Locking in these integrations makes Stackers Stash mission-critical infrastructure with near-zero churn.

## What Changes

- **Scoped Public REST API & API Keys:** Issue workspace-scoped API keys (`ss_live_...`) with granular scopes (`items:read`, `items:write`, `valuations:read`, `pos:write`, `webhooks:manage`), rate limiting, and OpenAPI documentation.
- **Real-Time Signed Webhooks:** Configurable webhook endpoints receiving `HMAC-SHA256` signed payloads (`X-Stackers-Signature`) with exponential-backoff retries, delivery logs, and dead-letter status for `item.created`, `item.updated`, `item.sold`, `appraisal.completed`, and `spot.alert`.
- **QuickBooks Online & Xero Accounting Sync:** OAuth-connected accounting sync mapping vault purchases, Buy-Desk payouts, POS/channel sales, sales tax collected, and Cost of Goods Sold (COGS) journal entries to QuickBooks Online or Xero accounts.
- **Greysheet / CDN Exchange Enterprise Workflows:** Support enterprise dealer-credentialed Greysheet wholesale Bid/CPG Retail margin sync and CDN Exchange listing/bid-feed export on `DEALER_PRO` and `DEDICATED` tiers.
- **Tiering:** Read-only API keys on `UNLIMITED`; full read/write API, webhooks, QuickBooks/Xero sync, and Greysheet/CDN workflows on `DEALER_PRO` and `DEDICATED`.

## Capabilities

### New Capabilities
- `public-api-and-webhooks`: Scoped REST API keys, HMAC-signed real-time webhooks, QuickBooks Online / Xero accounting sync, and Greysheet/CDN Exchange enterprise workflows.

### Modified Capabilities
- None.

## Impact

- Backend: `integrations` module (`ApiKey`, `WebhookEndpoint`, `WebhookDeliveryLog`, `AccountingConnection`, `AccountingSyncJob`, `CdnExchangeCredential`), custom DRF API-key authentication & scope permissions, HMAC signer, and Celery/async webhook + accounting workers.
- Frontend: Developer & Integrations settings tab (API key generator, webhook endpoint & delivery log inspector, QuickBooks/Xero account mapping, Greysheet/CDN credential config).
- Security: API keys stored as SHA-256 hashes (shown once on creation); OAuth tokens and CDN credentials encrypted via Fernet.
