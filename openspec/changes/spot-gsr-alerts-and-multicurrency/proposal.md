# Proposal

## Why

Precious metals stackers currently only see live spot prices in USD when the Dashboard is open (5-minute polling), lack background price or Gold-to-Silver Ratio (GSR) threshold alerts, cannot toggle between retail replacement value and realistic wholesale liquidation bid, and lack a fast Constitutional/Junk silver face-value calculator. Addressing these gaps removes the #1 retail-inflation complaint leveled against dealer trackers (e.g., APMEX) and brings Kitco/JM Bullion/CollectPure-grade utility directly into Stackers Stash.

## What Changes

- Add a background **Spot & GSR Alert Rules Engine** evaluating 5-metal spot thresholds (`XAU`, `XAG`, `XPT`, `XPD`, `XCU`) and GSR bounds with cooldowns and delivery via PWA Web Push, Email, and Webhook (Discord/Telegram/custom JSON).
- Add **Multi-Currency Spot & Vault Valuation** across 15+ FX currencies (`USD`, `CAD`, `EUR`, `GBP`, `AUD`, `CHF`, `JPY`, `SGD`, `MXN`, `NZD`, `HKD`, `NOK`, `SEK`, `INR`, `ZAR`) backed by cached FX rates.
- Add a **Dual Valuation View Toggle** switching portfolio and item displays between *Retail Replacement Value* (for insurance/comps) and *Immediate Liquidation / Wholesale Bid* (melt ± configurable dealer buyback spread).
- Add a **Constitutional / Junk Silver Quick Calculator & Intake Preset** converting face value (`$FV`) of 90% US silver (0.715 circ / 0.7234 unc ozt/$1 FV), 40% Kennedys, 35% War Nickels, and 80% Canadian silver into exact fine weight and `X × Face` pricing.
- Enforce tier quotas: Free (up to 2 active alert rules, push/email) and Plus/Unlimited (unlimited alert rules + webhooks).

## Capabilities

### New Capabilities
- `spot-gsr-alerts`: Configurable 5-metal spot, GSR, and portfolio milestone alert rules with background evaluation, cooldown suppression, delivery channels (Web Push, Email, Webhook), and tier-gated rule limits.

### Modified Capabilities
- `valuation-analytics`: Multi-currency FX conversion (15+ currencies), Retail Replacement vs. Wholesale Liquidation Bid valuation mode, and Constitutional/Junk silver face-value fine-weight & `X × Face` calculations.

## Impact

- **Backend**: New `AlertRule`, `AlertDeliveryLog`, and `FxRateSnapshot` models; Celery periodic spot/GSR evaluator task; Web Push VAPID & SSRF-safe webhook dispatcher; `/api/v1/valuation/fx`, `/api/v1/alerts/` endpoints; extended `/api/v1/valuation/summary` and item serializers for `display_currency` and `valuation_mode=RETAIL|LIQUIDATION`.
- **Frontend (PWA)**: Dashboard currency selector, Retail/Liquidation toggle pill, Constitutional Silver FV calculator drawer/intake preset, Alerts management UI, and Service Worker push subscription handler.
- **Billing**: Tier enforcement hook (`FREE` = 2 active alerts, `PLUS`+ = unlimited + webhooks).
