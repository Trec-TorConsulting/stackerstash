# public-api-and-webhooks Specification

## Purpose

Defines scoped public REST API keys, HMAC-SHA256 signed real-time webhooks, QuickBooks Online and Xero accounting sync, and Greysheet/CDN Exchange enterprise dealer workflows.

## ADDED Requirements

### Requirement: Scoped public REST API keys and rate limiting
The system SHALL allow `UNLIMITED`+ users to generate workspace-scoped API keys (`items:read`, `items:write`, `valuations:read`, `pos:write`), storing only salted/hashed keys server-side, enforcing per-key rate limits, and restricting write scopes to `DEALER_PRO`+.

#### Scenario: Unlimited user creates read-only API key and queries items
- **WHEN** an `UNLIMITED` user creates an API key with `items:read` and calls `GET /api/v1/public/items/` with `Authorization: Bearer <key>`
- **THEN** the system returns HTTP 200 with paginated workspace items, while rejecting `POST /api/v1/public/items/` with HTTP `403` (`INSUFFICIENT_SCOPE`)

### Requirement: Real-time HMAC-signed webhooks with retries
The system SHALL dispatch `HMAC-SHA256` signed webhook events (`item.created`, `item.updated`, `item.sold`, `appraisal.completed`, `spot.alert`) to `DEALER_PRO`+ registered endpoints with `X-Stackers-Signature`, exponential-backoff retries, and inspectable `WebhookDeliveryLog` records.

#### Scenario: Item sale dispatches signed webhook and retries on 500
- **WHEN** a vault item is marked `SOLD` and the registered webhook endpoint initially returns HTTP `500`
- **THEN** the system signs the payload with `HMAC-SHA256`, records the failed attempt in `WebhookDeliveryLog`, and schedules exponential-backoff retries

### Requirement: QuickBooks Online and Xero accounting sync
The system SHALL integrate via OAuth with QuickBooks Online and Xero for `DEALER_PRO`+ workspaces, mapping inventory purchases, Buy-Desk payouts, sales revenue, collected sales tax, and COGS into scheduled or on-demand journal/invoice syncs.

#### Scenario: POS sale syncs revenue, tax, and COGS to QuickBooks Online
- **WHEN** a `DEALER_PRO` dealer with a mapped QuickBooks Online connection runs accounting sync after a `$1,000` sale (`$600` cost basis, `$60` tax)
- **THEN** the system posts balanced QuickBooks entries crediting Sales Revenue (`$1,000`) and Sales Tax Payable (`$60`) while debiting COGS (`$600`) and crediting Inventory Asset (`$600`)

### Requirement: Greysheet and CDN Exchange enterprise workflows
The system SHALL allow `DEALER_PRO`+ dealers with valid Greysheet/CDN credentials to sync wholesale Bid / CPG Retail benchmarks for margin tracking and export or bid-match inventory against CDN Exchange workflows.

#### Scenario: Dealer syncs Greysheet wholesale Bid vs Retail Ask margins
- **WHEN** a `DEALER_PRO` user with configured Greysheet/CDN credentials triggers a wholesale benchmark sync
- **THEN** the system updates each matching slab's wholesale Bid reference and flags items whose asking price falls below wholesale Bid
