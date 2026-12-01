# Design

## Context

Monetizing Free-tier users through transparent bullion deal comparison aligns user incentives (paying lower premiums) with Stackers Stash affiliate revenue. Meanwhile, providing a structured 3-quote liquidation flow solves both collector exit liquidity and heir estate liquidation without forcing users to cold-call pawn shops.

## Goals / Non-Goals

- **Goals:**
  - Normalized `DealerPriceOffer` schema comparing apples-to-apples check/wire vs. card pricing over live spot.
  - Strict PII & physical-location redaction on outbound `LiquidityQuoteRequest` payloads.
  - Seamless onboarding of `DEALER_PRO` shops into the Verified LCS Directory.
- **Non-Goals:**
  - Processing escrow payments or acting as a custodial bullion broker-dealer (Stackers Stash is a software/referral facilitator; transactions settle directly between user and partner).

## Decisions

1. **Feed Adapter Normalization:** Normalize all dealer feeds into canonical product SKUs (`ASE_1OZ`, `AGE_1OZ`, `SILVER_10OZ_BAR`, `JUNK_90_10FV`, etc.) so spot-premium math (`(ask_price - spot_price * fine_ozt) / fine_ozt`) is consistent across dealers.
2. **Privacy-First Quote Relay:** `LiquidityQuoteRequest` copies only `title`, `taxonomy_path`, `grading_service`, `cert_number`, `metal_type`, `weight_ozt`, and cropped item photos. Contact details are shared only after the user clicks **Accept Quote**.

## Data Model & API Surface

- `DealerPriceOffer`: `id`, `dealer_name`, `canonical_sku`, `metal_type`, `fine_ozt`, `ask_price_cash`, `ask_price_card`, `premium_per_ozt`, `in_stock`, `affiliate_url`, `fetched_at`.
- `VerifiedDealerListing`: `id`, `workspace` (nullable), `business_name`, `city`, `state`, `postal_code`, `specialties`, `is_verified`, `accepts_quotes`.
- `LiquidityQuoteRequest` & `LiquidityQuoteResponse`: `id`, `workspace`, `item_snapshot_json`, `quote_type` (`BUYBACK`, `CONSIGNMENT`), `status`, `partner`, `offered_amount`, `fee_terms`, `expires_at`.
- Endpoints: `/api/v1/liquidity/deals/`, `/api/v1/liquidity/deal-alerts/`, `/api/v1/liquidity/dealers/`, `/api/v1/liquidity/quotes/`.

## Risks / Trade-offs

- **Stale Dealer Prices / Out-of-Stock Links:** Mitigated by displaying `fetched_at` timestamps, 15-minute refresh intervals, and hiding offers older than 2 hours.
