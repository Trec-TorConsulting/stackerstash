# Tasks

## 1. Backend Models & Syndication Core
- [x] 1.1 Add `ChannelConnection`, `ChannelListingLink`, and `ListingExportJob` models with workspace scoping and migrations.
- [x] 1.2 Implement `ChannelExportService` adapter registry and CSV formula-injection sanitization helper.
- [x] 1.3 Enforce tier gates (`UNLIMITED` for CSV/`r/pmsforsale`, `DEALER_PRO` for API sync & HiBid ZIP) respecting `BILLING_ENFORCE_TIERS`.

## 2. Export Adapters & Proof Generator
- [x] 2.1 Implement `WhatnotCsvAdapter`, `EbayCsvAdapter`, and `HiBidZipAdapter` (catalog CSV + obverse/reverse JPEG ZIP).
- [x] 2.2 Implement `RedditPmsforsaleAdapter` Markdown table generator and Pillow proof-watermark image compositor.

## 3. OAuth API Integrations (eBay & Shopify)
- [x] 3.1 Implement encrypted OAuth connection endpoints and token refresh for eBay Seller API and Shopify Admin API.
- [x] 3.2 Implement `EbayApiAdapter` (InventoryItem + Offer with Item Specifics) and `ShopifyAdapter` (Metafields + spot-pegged price sync task).

## 4. Frontend Syndication UI & Verification
- [x] 4.1 Build "Export / List to Channel" modal with channel fee & net-profit previewer and bulk-select action.
- [x] 4.2 Build `r/pmsforsale` Proof Builder UI (username input, shipping/payment presets, Markdown copy, proof PNG download).
- [x] 4.3 Add unit/API tests for all adapters, tier gates, and watermark generation.
