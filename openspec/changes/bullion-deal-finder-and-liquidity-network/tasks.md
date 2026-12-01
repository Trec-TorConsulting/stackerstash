# Tasks

## 1. Bullion Deal Finder & Alerts
- [ ] 1.1 Implement `DealerPriceOffer` model, canonical bullion SKU mapper, and periodic feed-ingestion worker.
- [ ] 1.2 Implement `GET /api/v1/liquidity/deals/` sorted by `premium_per_ozt` and want-list deal-alert evaluator.
- [ ] 1.3 Build "Best Premiums" Deal Finder UI and inline want-list deal cards.

## 2. Verified LCS Directory & 3-Quote Liquidity Network
- [ ] 2.1 Implement `VerifiedDealerListing` model, search/filter API, and `DEALER_PRO` dealer-profile claim flow.
- [ ] 2.2 Implement `LiquidityQuoteRequest` / `LiquidityQuoteResponse` APIs with strict PII/location stripping and partner quote submission.
- [ ] 2.3 Build Verified LCS Directory UI and "Get 3 Liquidation Quotes" modal on Vault items and Estate Packets.
- [ ] 2.4 Add unit/API tests for premium math, deal-alert triggers, PII redaction in quote requests, and quote acceptance.
