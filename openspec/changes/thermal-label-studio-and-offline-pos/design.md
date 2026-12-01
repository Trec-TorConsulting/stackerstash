# Design

## Context

Coin shows frequently have poor cellular reception, making offline-capable POS essential. At the same time, brick-and-mortar shops need fast thermal label printing (Zebra ZPL + PDF for Rollo/DYMO/Brother), accurate state-by-state bullion tax math, staff PIN accountability on shared counter tablets, and a public-safe TV spot board.

## Goals / Non-Goals

- **Goals:**
  - Reuse the existing Workbox + IndexedDB PWA offline architecture for POS cart, tax calculation, and idempotent transaction sync.
  - Pure-client + server ZPL/PDF label rendering so labels print reliably even when offline at a show.
  - Zero private vault exposure on `/tv-board` (token-scoped public display endpoint returning only spot + configured shop spreads).
- **Non-Goals:**
  - Direct EMV/NFC card-reader hardware SDK integration (POS records card tender + surcharge; external terminal handles swipe/tap).
  - Real-time multi-register cash drawer hardware kick (optional ZPL/ESC-POS hook can be added later).

## Decisions

1. **Cost Cipher Encoding:** Store a 10-unique-character cipher string per workspace (e.g., `BLACKHORSE` -> `1..9,0`). Encode integer/decimal cost deterministically in both Python and TypeScript.
2. **Idempotent Offline POS Sync:** Each offline POS transaction generates a client UUID `client_tx_id`. The sync endpoint (`POST /api/v1/pos/transactions/sync/`) deduplicates on `client_tx_id`, validates police-hold locks, decrements quantities/marks items `SOLD`, and returns conflict flags if an item was already sold online.
3. **US State Bullion Tax Rules:** Ship a seeded, admin-editable `StateBullionTaxRule` table encoding `is_fully_exempt`, `min_threshold_usd`, `applies_to_bullion`, `applies_to_numismatics`, and `applies_to_currency` so shops can apply local tax rates accurately offline and online.

## Data Model & API Surface

- `DealerPosSettings`: `workspace`, `cost_cipher`, `default_state_code`, `local_tax_rate`, `card_surcharge_pct`, `receipt_footer`.
- `StaffPinProfile` & `StaffAuditLog`: `id`, `workspace`, `display_name`, `pin_hash`, `role`, `is_active`; `StaffAuditLog` stores `staff`, `action`, `target_id`, `diff_json`, `created_at`.
- `PosTransaction` & `PosTransactionLine`: `client_tx_id`, `workspace`, `staff`, `customer`, `subtotal`, `tax_amount`, `surcharge_amount`, `trade_in_credit`, `total`, `tenders_json`, `synced_at`.
- `TvBoardConfig`: `id`, `workspace`, `public_token`, `title`, `spread_rules_json`, `theme`.
- Endpoints: `/api/v1/pos/labels/render/`, `/api/v1/pos/transactions/sync/`, `/api/v1/pos/tax-rules/`, `/api/v1/pos/staff/verify-pin/`, `/api/v1/pos/tv-board/{token}/`.

## Risks / Trade-offs

- **Offline Double-Sell Conflict:** Two devices offline could sell the same unique 1-of-1 slab. Mitigated by `client_tx_id` idempotency + server conflict flagging on sync (`CONFLICT_ALREADY_SOLD`) for manager resolution.
- **Tax Law Changes:** State bullion tax thresholds change periodically; mitigated by making `StateBullionTaxRule` editable by Global Admin and overridable per workspace.
