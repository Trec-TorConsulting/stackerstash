# Design

## Context

Stackers Stash already produces auto-cropped obverse/reverse/slab images, AI-generated titles/descriptions, and structured numismatic/bullion metadata (`year`, `mint`, `grading_service`, `cert_number`, `metal_type`, `weight_ozt`, `fineness`). Sellers currently copy these manually into eBay, Whatnot, HiBid, Shopify, and `r/pmsforsale`.

## Goals / Non-Goals

- **Goals:**
  - Single unified `SyndicationChannelAdapter` abstraction supporting CSV/ZIP file exports and OAuth API push.
  - Accurate channel fee preview (`eBay ~13.25%`, `Whatnot ~6.9%`, `r/pmsforsale 0%`) alongside cost basis to show projected net profit.
  - Secure OAuth credential storage reusing Stackers Stash's Fernet encryption utilities.
- **Non-Goals:**
  - Real-time two-way order fulfillment or shipping label purchasing (covered by marketplace native hubs or POS).
  - Automated Reddit posting via Reddit API (user copies generated Markdown & proof image to avoid anti-spam/TOS bans).

## Decisions

1. **Adapter Pattern per Channel:** Implement `EbayCsvAdapter`, `EbayApiAdapter`, `WhatnotCsvAdapter`, `HiBidZipAdapter`, `ShopifyAdapter`, and `RedditPmsforsaleAdapter` behind a common `ChannelExportService`.
2. **Proof Watermark Compositor:** Use Pillow server-side (or Canvas fallback offline) to stamp a semi-transparent banner with `u/<username>` and ISO date onto a user-selected group photo or collage of selected items.
3. **Spot-Pegged Shopify Pricing:** Store `pricing_mode = FIXED | SPOT_PLUS_PREMIUM` on `ChannelListingLink` so a periodic background task (every 5 min spot poll) updates Shopify variants only when delta exceeds a configurable `min_price_delta_pct` (default `0.5%`).

## Data Model & API Surface

- `ChannelConnection`: `id`, `workspace`, `channel` (`EBAY`, `SHOPIFY`), `encrypted_tokens`, `shop_domain`, `status`.
- `ChannelListingLink`: `id`, `item`, `connection`, `external_id`, `channel`, `asking_price`, `pricing_mode`, `premium_amount`, `last_synced_at`.
- `ListingExportJob`: `id`, `workspace`, `channel`, `item_ids`, `status`, `artifact_url`, `created_at`.
- Endpoints: `POST /api/v1/syndication/export/`, `POST /api/v1/syndication/pmsforsale/`, `POST /api/v1/syndication/connections/{channel}/oauth/`, `POST /api/v1/syndication/sync/`.

## Risks / Trade-offs

- **eBay/Shopify API Rate Limits & Schema Drift:** Mitigated by versioned adapter mappers, exponential backoff on `429`, and falling back to Seller Hub CSV export.
- **Public Image URLs for CSVs:** Marketplace CSV importers require fetchable image URLs; generate time-limited signed media URLs (e.g., 7-day expiry) for export jobs.
