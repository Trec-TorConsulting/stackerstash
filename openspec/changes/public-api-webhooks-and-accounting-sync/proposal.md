# Change: Dealer Mode v2 — Public API, Webhooks & Accounting Sync

## Why

High-volume shops and power users need programmatic vault access, signed webhooks, QuickBooks Online / Xero COGS sync, and Greysheet/CDN wholesale workflows. This is **Dealer Mode v2**: it depends on Dealer Mode v1 (`DEALER_PRO`, shop workspaces, buy-desk/POS events) and must use the existing **Django Ninja** API stack (not DRF).

## What Changes

- **Scoped Public REST API & API Keys (Django Ninja):** Workspace-scoped keys (`ss_live_...`) with scopes (`items:read`, `items:write`, `valuations:read`, `pos:write`, `webhooks:manage`), rate limiting, OpenAPI docs under `/api/v1/public/*`.
- **Real-Time Signed Webhooks:** HMAC-SHA256 (`X-Stackers-Signature`), retries, delivery logs for `item.created`, `item.updated`, `item.sold`, `appraisal.completed`, `spot.alert`.
- **QuickBooks Online & Xero:** OAuth sync for purchases, Buy-Desk payouts, POS/channel sales, tax, COGS (shop workspaces).
- **Greysheet / CDN Exchange:** Dealer-credentialed wholesale Bid/CPG sync on `DEALER_PRO`/`DEDICATED` shop workspaces.
- **Tiering:** Read-only API keys on `UNLIMITED` (any workspace); write scopes, webhooks, accounting, and CDN on `DEALER_PRO`/`DEDICATED` and preferably `SHOP` for commercial write/POS scopes.

## Capabilities

### New Capabilities
- `public-api-and-webhooks`: Ninja API keys, HMAC webhooks, QBO/Xero sync, Greysheet/CDN workflows.

### Modified Capabilities
- None (consumes canonical `tiered-access-and-billing` and `identity-tenancy` from Dealer Mode v1).

## Depends On
- `dealer-buy-desk-consignment-and-crm` (v1)
- Prefer after `thermal-label-studio-and-offline-pos` (v1.5) when syncing POS sales into accounting

## Impact

- Backend: `integrations` app with Ninja auth/router for API keys (Bearer), webhook workers, accounting OAuth; **no Django REST Framework**.
- Frontend: Developer & Integrations settings (keys, webhooks, QBO/Xero, CDN).
- Security: Keys hashed at rest; OAuth/CDN secrets Fernet-encrypted; webhook URL SSRF checks.
