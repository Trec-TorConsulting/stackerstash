# Tasks

## 1. Public REST API Keys & Rate Limiting
- [x] 1.1 Implement `ApiKey` model (prefix + SHA-256 hash), DRF `ApiKeyAuthentication`, scope permission classes, and per-key rate limiting.
- [x] 1.2 Expose `/api/v1/public/*` endpoints and enforce `UNLIMITED` (read-only) vs `DEALER_PRO`+ (read/write) tier gates.

## 2. Real-Time Signed Webhooks
- [x] 2.1 Implement `WebhookEndpoint` and `WebhookDeliveryLog` models with SSRF-validated URLs and `HMAC-SHA256` signature generation.
- [x] 2.2 Hook domain events (`item.created`, `item.updated`, `item.sold`, `appraisal.completed`, `spot.alert`) to async delivery worker with exponential-backoff retries.

## 3. QuickBooks Online / Xero & Greysheet/CDN Sync
- [x] 3.1 Implement `AccountingConnection` OAuth flow, account mapping config, and idempotent QBO/Xero journal & COGS sync worker.
- [x] 3.2 Implement `CdnExchangeCredential` BYOK dealer integration for Greysheet wholesale Bid/CPG sync and CDN Exchange export.

## 4. Developer & Integrations UI + Verification
- [x] 4.1 Build Developer & Integrations Settings UI (API key management, webhook endpoint + delivery log inspector, QBO/Xero & CDN setup).
- [x] 4.2 Add unit/API tests for API key scopes/rate limits, HMAC webhook signing/retries, SSRF protection, and QBO/Xero COGS math.
