# Tasks

## 0. Prerequisites
- [ ] 0.1 Depend on Dealer Mode v1: reuse `DEALER_PRO` gates and `hold_until` enforcement before any export/sync.

## 1. Backend Models & Syndication Core
- [ ] 1.1 Add `ChannelConnection`, `ChannelListingLink`, and `ListingExportJob` models with workspace scoping and migrations.
- [ ] 1.2 Implement `ChannelExportService` adapter registry, CSV formula-injection sanitization, and hold-lock preflight.
- [ ] 1.3 Enforce tier gates (`UNLIMITED` for CSV/`r/pmsforsale`, `DEALER_PRO` for API sync & HiBid ZIP); require `SHOP` for OAuth `ChannelConnection` storage.

## 2. Export Adapters & Proof Generator
- [ ] 2.1 Implement `WhatnotCsvAdapter`, `EbayCsvAdapter`, and `HiBidZipAdapter` (catalog CSV + obverse/reverse JPEG ZIP).
- [ ] 2.2 Implement `RedditPmsforsaleAdapter` Markdown table generator and Pillow proof-watermark image compositor.

## 3. OAuth API Integrations (eBay & Shopify)
- [ ] 3.1 Implement encrypted OAuth connection endpoints and token refresh for eBay Seller API and Shopify Admin API (`DEALER_PRO`+ / `SHOP`).
- [ ] 3.2 Implement `EbayApiAdapter` and `ShopifyAdapter` (metafields + spot-pegged price sync task).

## 4. Frontend Syndication UI & Verification
- [ ] 4.1 Build "Export / List to Channel" modal with channel fee & net-profit previewer and bulk-select action.
- [ ] 4.2 Build `r/pmsforsale` Proof Builder UI (username, shipping/payment presets, Markdown copy, proof PNG).
- [ ] 4.3 Add unit/API tests for adapters, tier/shop gates, hold-lock blocks, and watermark generation.
