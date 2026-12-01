# bullion-deal-finder-and-liquidity Specification

## Purpose

Defines the live bullion dealer premium comparison feed with want-list deal alerts, the Verified Local Coin Shop (LCS) directory, and the "Get 3 Buyback/Consignment Quotes" liquidity referral workflow.

## ADDED Requirements

### Requirement: Live bullion dealer premium comparison feed
The system SHALL ingest and normalize live bullion dealer offers, compute `premium_usd` and `premium_pct` over current spot per troy ounce, rank offers from lowest to highest premium, and surface inline deal cards on matching user want-list items across all tiers.

#### Scenario: User views lowest-premium 1 oz Silver Eagle offers
- **WHEN** a user opens the Deal Finder and filters by `1 oz American Silver Eagle`
- **THEN** the system returns in-stock dealer offers sorted by lowest `premium_over_spot_usd` with total price, payment-method tier, and affiliate outbound link

### Requirement: Want-list bullion deal alerts
The system SHALL evaluate user-configured bullion deal rules (target product/metal, max `$/ozt` or `%` over spot) against refreshed dealer feeds and dispatch notifications when a dealer offer drops below the target premium.

#### Scenario: Spot-deal drop triggers want-list alert
- **WHEN** a dealer feed refresh records `1 oz Gold Buffalo` at `+2.1%` over spot and a user has an active alert for `<= +2.5%`
- **THEN** the system dispatches a deal alert notification linking to the offer

### Requirement: Verified LCS and auction directory
The system SHALL provide a searchable directory of verified Local Coin Shops and auction partners filterable by location, numismatic/bullion specialty, and published buyback spreads, allowing `DEALER_PRO` shops to claim and maintain their listing.

#### Scenario: User searches for verified LCS near a ZIP code
- **WHEN** a user searches the LCS Directory by city/ZIP and specialty `Bullion & 90% Silver`
- **THEN** the system returns matching verified dealers sorted by distance with specialties, hours, and verification badge

### Requirement: Multi-quote buyback and consignment referral flow
The system SHALL allow users to submit a "Get 3 Buyback/Consignment Quotes" request for selected items or lots, stripping owner PII and container locations by default, and collecting up to 3 itemized cash-buyback or auction-consignment quotes from vetted partners.

#### Scenario: User requests 3 quotes without exposing home location
- **WHEN** a user selects a `$12,000` slabbed gold coin and submits **Get 3 Liquidation Quotes**
- **THEN** the system creates an anonymized `LiquidityQuoteRequest` containing only item specs, cert #, and photos (no safe location or personal address) and notifies matched partners
