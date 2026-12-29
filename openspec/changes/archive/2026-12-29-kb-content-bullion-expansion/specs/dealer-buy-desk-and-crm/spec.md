# Spec Delta

## MODIFIED Requirements

### Requirement: Live-spot Buy-Desk calculator and intake ticket
The system SHALL provide a Buy-Desk calculator using live 5-metal spot prices and configurable dealer payout percentages for scrap karat gold (`8k`–`24k`), silver scrap grades from `.800` to `.958` including `.925` sterling, `90%`/`40%`/`35%` junk silver, bullion, and slabbed coins, creating inventory items with exact payout cost basis upon checkout.

#### Scenario: Dealer calculates and commits mixed scrap and bullion buy ticket
- **WHEN** a `DEALER_PRO` user enters `14k` gold scrap (`12.4g` at `82%` of melt) and `$50 FV` 90% silver (at `20.5x` face) on a Buy Ticket and commits payout
- **THEN** the system calculates line-item and total payout, creates a `BuyTicket`, and ingests the items into the vault with `purchase_price` set to each line's payout
