# Proposal

## Why

Free-tier stackers rarely convert to subscriptions unless they see immediate monetary savings on their next bullion purchase, while collectors and estate heirs struggle to find trustworthy local coin shops (LCS) or competitive buyback/consignment bids without getting lowballed. Embedding a **Live Bullion Dealer Premium Comparison Feed** (FindBullionPrices-style), a **Verified LCS Directory**, and a **"Get 3 Buyback/Consignment Quotes"** broker referral flow monetizes Free-tier traffic ethically via affiliate & B2B referral revenue while giving users safe exit liquidity.

## What Changes

- **Live Bullion Dealer Premium Comparison Feed:** Compare live in-stock premiums over spot (`$/ozt` and `%` over spot) across major online bullion dealers (e.g., JM Bullion, SD Bullion, Monument Metals, Bullion Exchanges, APMEX, CollectPure) with "Spot Deal" alerts and inline Want-List deal cards.
- **Verified LCS & Auction Directory:** Searchable directory of verified brick-and-mortar Local Coin Shops and auction houses filtered by city/state/ZIP, specialty (Bullion, US/World Coins, Banknotes, Cards), and published buy/sell spreads.
- **"Get 3 Buyback / Consignment Quotes" Broker Referral Flow:** One-click liquidity request on high-value items, bulk bullion lots, or estate packets that routes anonymized item specs/photos to up to 3 vetted buyers/auction houses (e.g., CollectPure, Heritage, GreatCollections, Stack's Bowers, verified LCS partners) and tracks quote responses & referral status.
- **Tiering:** Deal Finder & LCS Directory open to all tiers (`FREE`+); priority quote routing & dealer directory featured placement tied to canonical `DEALER_PRO` / `DEDICATED` partner profiles (defined in `dealer-buy-desk-consignment-and-crm`). Partner listings SHOULD link to a verified `SHOP` workspace when the partner is a Stackers Stash dealer.

## Capabilities

### New Capabilities
- `bullion-deal-finder-and-liquidity`: Live dealer bullion premium comparison feed, want-list deal alerts, Verified LCS directory, and multi-quote buyback/consignment referral workflow.

### Modified Capabilities
- None.

## Depends On
- Canonical `DEALER_PRO` entitlements from `dealer-buy-desk-consignment-and-crm` (do not redefine plan tiers here).

## Impact

- Backend: `liquidity_network` module (`DealerPriceOffer`, `VerifiedDealerListing`, `LiquidityQuoteRequest`, `LiquidityQuoteResponse`), periodic dealer-feed ingestion worker, and affiliate click/referral tracking.
- Frontend: "Best Premiums" Deal Finder tab, Verified LCS Directory map/list view, and "Get 3 Liquidation Quotes" modal on Vault items & Estate Packets.
- Privacy: Quote requests strip owner PII and container/safe locations until the user explicitly accepts a quote and initiates contact.
