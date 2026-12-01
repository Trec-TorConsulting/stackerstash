# Change: Dealer Mode v2 — Omnichannel Listing Syndication

## Why

Flippers, estate liquidators, and coin dealers re-type item specifics and re-upload photos when listing across eBay, Whatnot, HiBid/LiveAuctioneers, Shopify, and `r/pmsforsale`. Stackers Stash already has cropped photos, AI copy, and structured metadata—syndication removes that friction. This is **Dealer Mode v2** channel export: it consumes canonical `DEALER_PRO` / shop-workspace rules from v1 and must enforce police-hold locks before listing.

## What Changes

- Omnichannel export/sync engine from vault items/lots using existing photos, AI descriptions, and catalog metadata.
- **eBay** Seller Hub CSV + optional OAuth Inventory/Offer API (Coin/Bullion Item Specifics).
- **Whatnot** Bulk Auction CSV.
- **HiBid / LiveAuctioneers** lot CSV + photo ZIP.
- **Shopify** metafield sync + spot-pegged bullion pricing.
- **`r/pmsforsale`** Markdown + watermarked proof image (copy/paste; no Reddit auto-post).
- **Tiering:** CSV / `r/pmsforsale` on `UNLIMITED`+ (any workspace); live API sync + HiBid ZIP on `DEALER_PRO`+ (prefer `SHOP` for dealer API connections).
- **Holds:** Active `hold_until` items cannot be exported/synced (HTTP `409` `HOLD_PERIOD_ACTIVE`).

## Capabilities

### New Capabilities
- `omnichannel-listing-syndication`: Channel adapters, fee/margin preview, `r/pmsforsale` proof generator, OAuth sync.

### Modified Capabilities
- None (consumes Dealer Mode v1 billing, shop kind, and hold-lock contracts).

## Depends On
- `dealer-buy-desk-consignment-and-crm` (v1 hold locks + `DEALER_PRO`)

## Impact

- Backend: `syndication` module, Fernet-encrypted OAuth tokens, Celery export/sync jobs, formula-injection-safe CSVs.
- Frontend: Export/List drawer, fee preview, proof builder.
- Security: Signed media URLs for CSV image fields; hold-lock enforcement before export.
