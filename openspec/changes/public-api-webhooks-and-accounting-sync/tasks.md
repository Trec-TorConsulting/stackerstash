# Tasks

## 0. Prerequisites
- [ ] 0.1 Confirm Dealer Mode v1 billing/shop contracts; implement auth as **Django Ninja** (do not add DRF).

## 1. Public REST API Keys & Rate Limiting
- [ ] 1.1 Implement `ApiKey` model (prefix + SHA-256 hash), Ninja `ApiKeyAuth` bearer class, scope checks, and per-key rate limiting.
- [ ] 1.2 Expose `/api/v1/public/*` endpoints; enforce `UNLIMITED` read-only vs `DEALER_PRO`+ write; require `SHOP` for `pos:write`.

## 2. Real-Time Signed Webhooks
- [ ] 2.1 Implement `WebhookEndpoint` / `WebhookDeliveryLog` with SSRF-validated URLs and HMAC-SHA256 signatures.
- [ ] 2.2 Hook domain events to Celery delivery worker with exponential-backoff retries (`DEALER_PRO`+).

## 3. QuickBooks Online / Xero & Greysheet/CDN Sync
- [ ] 3.1 Implement `AccountingConnection` OAuth, account mapping, and idempotent QBO/Xero sync for shop purchases/sales/tax/COGS.
- [ ] 3.2 Implement `CdnExchangeCredential` BYOK Greysheet Bid/CPG sync and CDN Exchange export (`DEALER_PRO`+ / `SHOP`).

## 4. Developer UI & Verification
- [ ] 4.1 Build Developer & Integrations Settings UI (keys, webhooks, QBO/Xero, CDN).
- [ ] 4.2 Add tests: Ninja API key scopes/rate limits, HMAC signing/retries, SSRF protection, accounting idempotency, tier/shop gates.
