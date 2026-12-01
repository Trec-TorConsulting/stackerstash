# Proposal

## Why

Local Coin Shops (LCS) and full-time numismatic dealers currently pay `$69/mo` to `$399/mo` for legacy desktop/cloud POS tools (SpotPro, CoinDealerPro, CoinManagerPro) to run over-the-counter buy desks, comply with local police holding laws, manage consignments/memos, and track customer want lists. Introducing a commercial `Dealer / Shop Pro` tier (`$59.99/mo`, `$599/yr`) alongside Annual Billing across all paid tiers unlocks high-ARPU B2B revenue while pairing Stackers Stash's superior Vision AI intake with full buy-desk, consignment, and CRM workflows.

## What Changes

- **Tier & Billing Expansion (`tiered-access-and-billing`):**
  - Introduce **`DEALER_PRO`** (`$59.99/mo` or `$599/yr`, unlimited owned vaults & active items) between `UNLIMITED` (`$19.99/mo`) and `DEDICATED` (`$99.99/mo`).
  - Add **Annual Billing** (2 months free: `$99/yr` Plus, `$199/yr` Unlimited, `$599/yr` Dealer Pro, `$999/yr` Dedicated) with Monthly/Annual toggle in Stripe Checkout, Marketing `#tiers`, and Settings Billing.
- **Dealer Buy Desk, Consignment & CRM (`dealer-buy-desk-and-crm`):**
  - **Live-Spot Buy-Desk Calculator:** Configurable payout % of live spot for 10k/14k/18k/24k scrap gold, `.925` sterling, 90%/40%/35% junk silver, generic bullion, and % back of Greysheet/market bid for slabs, with trade-in offset support.
  - **Compliance Intake & Police Hold Lock:** Capture seller ID photo / 2D driver's license barcode metadata, digital signature, and configurable **Secondhand Holding Period Lock** (e.g., 14–30 days) blocking sale/export until hold expiry.
  - **Consignment-In & Dealer Memo-Out Ledgers:** Track consignor ownership, % split or flat fee, memo due dates, and 1-click **Consignor Settlement Statements** (PDF/CSV).
  - **Customer CRM & Want-List Auto-Match:** Manage buyers, sellers, consignors, and wholesale counterparties with **Resale Tax-Exempt Certificate** uploads/expiry alerts and **Want Lists** that trigger instant match alerts when matching items are scanned or imported.

## Capabilities

### New Capabilities
- `dealer-buy-desk-and-crm`: Live-spot Buy-Desk intake calculator, ID/police-hold compliance, Consignment-In & Memo-Out ledgers, Customer CRM, resale certificates, and automated Want-List matching.

### Modified Capabilities
- `tiered-access-and-billing`: Add `DEALER_PRO` (`$59.99/mo`, `$599/yr`) tier and Annual Billing (`monthly` / `annual`) across all paid tiers.

## Impact

- Backend: `billing` tier enum & Stripe price-ID mapping (`monthly` + `annual` + `DEALER_PRO`); new `dealer_desk` app (`CustomerProfile`, `ResaleCertificate`, `BuyTicket`, `ConsignmentAgreement`, `MemoOutRecord`, `CustomerWantListItem`).
- Frontend: Marketing `#tiers` 5-tier + annual toggle, Settings Billing annual/monthly switch, Dealer Desk workspace (Buy Desk, Consignments, Memos, CRM).
- Security & Compliance: Seller ID images stored in private encrypted/signed media storage with strict RBAC; police hold lock enforced at API & POS checkout layers.
