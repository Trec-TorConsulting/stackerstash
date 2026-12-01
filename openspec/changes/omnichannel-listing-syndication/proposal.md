# Proposal

## Why

Flippers, estate liquidators, and coin dealers currently have to re-type item specifics, re-upload cropped photos, and manually format markdown tables when selling across eBay Seller Hub, Whatnot live auctions, HiBid/LiveAuctioneers, Shopify, and Reddit's `r/pmsforsale`. Turning Stackers Stash's existing auto-cropped obverse/reverse photos, AI descriptions, and numismatic/bullion metadata into 1-click omnichannel exports eliminates manual listing friction and captures Whatnot's surging 4% coin-auction market.

## What Changes

- Add an Omnichannel Listing Syndication engine that transforms vault items and lots into channel-ready exports and API sync payloads using existing auto-cropped photos, AI descriptions, and catalog metadata.
- Support **eBay Seller Hub** (File Exchange CSV + optional OAuth Inventory/Offer API push with Coin/Bullion Item Specifics: Year, Mint, Certification, Cert #, Fineness, Composition).
- Support **Whatnot Bulk Auction CSV** export formatted for live-break and Buy-It-Now coin/bullion/card shows.
- Support **HiBid / LiveAuctioneers** lot catalog CSV + structured obverse/reverse photo ZIP bundle.
- Support **Shopify Metafield Sync** for unique graded coins and live spot-pegged bullion product pricing.
- Support **`r/pmsforsale` & Forum Proof Generator** producing formatted Markdown tables with per-item pricing, shipping/payment rules, and a server/client-composited username + date proof photo watermark.
- Gate `r/pmsforsale` & CSV exports to `UNLIMITED`+ and live API sync (eBay API, Shopify, HiBid) to `DEALER_PRO`+.

## Capabilities

### New Capabilities
- `omnichannel-listing-syndication`: 1-click marketplace listing export, API sync, channel fee/margin preview, and `r/pmsforsale` proof Markdown + watermarked photo generator.

### Modified Capabilities
- None.

## Impact

- Backend: New `syndication` module (`ListingTemplate`, `ChannelConnection`, `ListingExportJob`), eBay/Shopify OAuth token storage (Fernet-encrypted), Pillow proof-watermark compositor, and async export/sync Celery or background tasks.
- Frontend: "List / Export to Channel" drawer on Vault items & bulk selection bar, channel fee/net-proceeds previewer, and `r/pmsforsale` Markdown copy + proof image builder.
- Security: OAuth tokens encrypted at rest via existing Fernet key management; CSV cells sanitized against formula injection.
