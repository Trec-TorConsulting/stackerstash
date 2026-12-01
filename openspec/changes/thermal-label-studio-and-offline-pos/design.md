# Design: Dealer Mode v1.5 — Labels, Offline POS, Tax & Staff PIN

## Context

Dealer Mode v1 establishes `DEALER_PRO`, `Workspace.workspace_kind = SHOP`, Buy Desk holds (`hold_until`), `ownership_type`, and customer/resale certificates. This phase adds shop-floor tooling on top of that contract. It must not redefine billing tiers or invent PIN-only staff.

## Goals / Non-Goals

- **Goals:**
  - Reuse Workbox + IndexedDB for offline POS cart, tax calc, and idempotent sync.
  - ZPL + PDF label rendering with deterministic cost cipher shared by backend and frontend.
  - Staff PIN bound 1:1 (or many PINs) to existing `WorkspaceMembership` users on the shop vault.
  - `/tv-board` exposes only spot + configured spreads via public token.
  - Sync path reuses v1 hold lock and ownership semantics.
- **Non-Goals:**
  - EMV/NFC hardware SDKs; cash-drawer kick hardware.
  - Redefining `PlanTier` / annual pricing (owned by v1).
  - Ghost staff without user accounts.

## Decisions

1. **Dependency contract:** All `/api/v1/pos/*` routes require dealer tier + `SHOP` workspace (same guards as `/api/v1/dealer/*`). On sync, reject lines whose items have active `hold_until` with `HOLD_PERIOD_ACTIVE` unless an audited owner override is supplied in the sync payload.
2. **Cost cipher:** 10 unique characters per shop workspace; encode integer cents deterministically in Python and TypeScript.
3. **Idempotent offline sync:** Client UUID `client_tx_id`; unique constraint; conflict `CONFLICT_ALREADY_SOLD` for manager resolution. Do not sell `CONSIGNED_IN` without settlement path hooks (mark sale + pending settlement flag for v1 consignment records).
4. **Staff PIN:** `StaffPinProfile.membership` FK → `WorkspaceMembership` (same shop). Verify PIN returns membership user id for audit; logout/login of the device user remains JWT-based. Disabling membership disables PIN.
5. **Tax engine:** Seeded `StateBullionTaxRule` + workspace overrides; honor v1 `ResaleCertificate` validity before applying exemption.

## Data Model & API Surface

- `DealerPosSettings`: `workspace`, `cost_cipher`, `default_state_code`, `local_tax_rate`, `card_surcharge_pct`, `receipt_footer`.
- `StaffPinProfile`: `id`, `membership` (FK), `pin_hash`, `is_active`; `StaffAuditLog`: `membership_user`, `action`, `target_id`, `diff_json`, `created_at`.
- `PosTransaction` / `PosTransactionLine`: `client_tx_id`, `workspace`, `staff_user`, `customer`, money fields, `tenders_json`, `synced_at`.
- `TvBoardConfig`: `workspace`, `public_token`, `title`, `spread_rules_json`, `theme`.
- Endpoints: `/api/v1/pos/labels/render/`, `/api/v1/pos/transactions/sync/`, `/api/v1/pos/tax-rules/`, `/api/v1/pos/staff/verify-pin/`, `/api/v1/pos/tv-board/{token}/`.

## Risks / Trade-offs

- **Offline double-sell:** Mitigated by `client_tx_id` + server conflict flags.
- **Tax law drift:** Admin-editable seeded rules + per-shop overrides.
- **PIN shoulder-surfing:** Short PIN is accountability on a logged-in shared tablet, not a security boundary; rate-limit verify-pin and lock after N failures.
