# Design: Dealer Mode v2 — Omnichannel Syndication

## Context

Stackers Stash already produces cropped images, AI titles/descriptions, and structured metadata. Dealer Mode v1 defines `DEALER_PRO`, shop workspaces, and `hold_until`. Syndication adapters must respect those contracts and must not redefine billing.

## Goals / Non-Goals

- **Goals:**
  - Unified `SyndicationChannelAdapter` for CSV/ZIP export and OAuth API push.
  - Channel fee + net-proceeds preview before export.
  - Enforce police-hold locks and formula-injection-safe CSVs.
  - Secure OAuth storage via existing Fernet helpers.
- **Non-Goals:**
  - Two-way order fulfillment / shipping labels.
  - Automated Reddit posting via Reddit API.
  - Inventing new plan tiers.

## Decisions

1. **Adapter registry:** `EbayCsvAdapter`, `EbayApiAdapter`, `WhatnotCsvAdapter`, `HiBidZipAdapter`, `ShopifyAdapter`, `RedditPmsforsaleAdapter` behind `ChannelExportService`.
2. **Hold lock:** Export/sync services call the same hold check as sale paths; blocked items return `HOLD_PERIOD_ACTIVE`.
3. **Tier gates:** `UNLIMITED`+ for CSV/`r/pmsforsale`; `DEALER_PRO`+ for eBay/Shopify API and HiBid ZIP. Shop workspace required for storing dealer OAuth `ChannelConnection`s used in live sync.
4. **Proof watermark:** Pillow (server) with Canvas fallback; stamp `u/<username>` + ISO date.
5. **Spot-pegged Shopify:** `pricing_mode = FIXED | SPOT_PLUS_PREMIUM` with min delta threshold before variant update.

## Data Model & API Surface

- `ChannelConnection`, `ChannelListingLink`, `ListingExportJob` (workspace-scoped).
- Endpoints: `POST /api/v1/syndication/export/`, `POST /api/v1/syndication/pmsforsale/`, OAuth connect/sync routes.

## Risks / Trade-offs

- Marketplace API drift → versioned adapters + CSV fallback.
- Public image URLs → time-limited signed media for export jobs.
