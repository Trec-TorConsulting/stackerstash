# Spec Delta: omnichannel-listing-syndication

## Purpose

Defines Dealer Mode v2 omnichannel listing export/sync to eBay, Whatnot, HiBid/LiveAuctioneers, Shopify, and `r/pmsforsale`, consuming canonical `DEALER_PRO` billing and police-hold locks from Dealer Mode v1.

## ADDED Requirements

### Requirement: Multi-channel listing export and sync
The system SHALL transform selected vault items into channel-formatted exports or API payloads using existing auto-cropped photos, AI copy, and item specifics, while computing estimated channel fees and net proceeds before export, and SHALL refuse items with an active police hold.

#### Scenario: Bulk selection exports to Whatnot Bulk Auction CSV
- **WHEN** an `UNLIMITED` or higher user selects `15` vault items without active holds and chooses **Export -> Whatnot Bulk CSV**
- **THEN** the system generates a formula-injection-safe CSV matching Whatnot's required columns and records a `ListingExportJob`

#### Scenario: Export blocked for item under police hold
- **WHEN** a user includes an item with future `hold_until` in an export or sync request
- **THEN** the system rejects the operation with HTTP `409` and code `HOLD_PERIOD_ACTIVE`

#### Scenario: HiBid and LiveAuctioneers catalog ZIP export
- **WHEN** a `DEALER_PRO` user exports a lot batch to **HiBid / LiveAuctioneers**
- **THEN** the system produces a downloadable ZIP containing the lot catalog CSV and sequentially named obverse/reverse/slab JPEG images

### Requirement: eBay Seller Hub CSV and API syndication
The system SHALL support eBay Seller Hub File Exchange CSV export and OAuth-authenticated eBay Inventory API listing push with mapped Numismatic & Bullion Item Specifics (Year, Mint, Certification, Cert #, Fineness, Composition). Live API connections SHALL require `DEALER_PRO`+ and a `SHOP` workspace.

#### Scenario: eBay API push maps graded coin specifics
- **WHEN** a `DEALER_PRO` user on a `SHOP` workspace with a connected eBay OAuth account pushes a PCGS-graded Morgan Dollar
- **THEN** the system creates or updates the eBay InventoryItem and Offer with mapped Item Specifics and attaches signed/public listing photos

### Requirement: Shopify Metafield and live spot-pegged sync
The system SHALL sync unique graded items and live spot-pegged bullion products to connected Shopify stores using Shopify Admin API metafields and configurable spot-plus-premium pricing rules for `DEALER_PRO`+ shop workspaces.

#### Scenario: Spot-pegged bullion SKU updates on Shopify
- **WHEN** live spot price changes beyond a dealer's configured threshold for a Shopify-synced 1 oz Silver Eagle SKU
- **THEN** the system recalculates the Shopify variant price (`spot * weight + premium`) and updates the store via Shopify Admin API

### Requirement: Reddit r/pmsforsale proof Markdown and watermark generator
The system SHALL generate a formatted `r/pmsforsale` Markdown post with item table, spot/melt references, payment/shipping boilerplate, and a composited proof photo containing the user's Reddit username and current date.

#### Scenario: User generates r/pmsforsale post with proof overlay
- **WHEN** an `UNLIMITED` user enters their Reddit username, selects `5` bullion items without active holds, and clicks **Generate Proof Post**
- **THEN** the system renders copyable Markdown with per-item prices and outputs a downloadable proof image stamped with `u/<username>` and `YYYY-MM-DD`

### Requirement: Tiered access enforcement for syndication channels
When `BILLING_ENFORCE_TIERS` is enabled, the system SHALL allow `r/pmsforsale` Markdown and CSV exports starting at `UNLIMITED`, restrict live eBay/Shopify API sync and HiBid ZIPs to `DEALER_PRO`+, and return HTTP `402` otherwise.

#### Scenario: Plus user blocked from Whatnot CSV export
- **WHEN** a `PLUS` user attempts to export a Whatnot Bulk Auction CSV while tier enforcement is active
- **THEN** the system rejects the request with HTTP `402` and `PLAN_LIMIT_REACHED` referencing `UNLIMITED`
