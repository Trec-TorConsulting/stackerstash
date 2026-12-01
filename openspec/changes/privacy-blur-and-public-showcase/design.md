# Design: Coin-Show Privacy Blur & Public Showcase

## Context

`vault-sharing-and-roles` provides authenticated collaboration (`OWNER`/`EDITOR`/`VIEWER`), and `platform-readiness-and-ux-polish` enforces HMAC-signed `/media/s/<exp>/<sig>/...` URLs. Public showcases must work for unauthenticated visitors without weakening private vault media security or leaking sensitive metadata.

## Goals / Non-Goals

- **Goals:**
  - Make Privacy Blur instantaneous (zero API round-trip), toggling via header icon or keyboard shortcut, masking portfolio totals, cost basis, P&L, and container location notes.
  - Enforce all public showcase redactions on the **server serializer** so `purchase_price`, `sold_price`, `location_notes`, `owner_email`, and unmasked `cert_number` are never serialized when redacted.
  - Reuse existing coarse-bucketed HMAC-signed media URLs (`url`, `thumbnail_url`) in public showcase responses so images load securely without exposing raw `/media/workspaces/...` paths.
- **Non-Goals:**
  - Full client-side Zero-Knowledge E2EE vault encryption (covered in P2 `emergency-access-nfc-tags-and-zk-vault`).
  - Public search engine indexing of unlisted showcases (default `noindex, nofollow` unless user explicitly opts into public gallery).

## Decisions

- **Privacy Blur Scope:** Controlled by a React context (`PrivacyBlurProvider`) persisted to `localStorage`. When active, currency totals render as `••••••` (with click-to-peek on a single item's valuation if desired) and container `location_notes` render as `Hidden (Privacy Mode)`.
- **PublicShowcase Model:** `PublicShowcase(id, vault, slug, title, description, scope_type='VAULT'|'CONTAINER'|'TAG', scope_id_or_tag, is_active, show_market_value, show_cost_basis, mask_cert_numbers, allow_inquiries, expires_at, view_count)`. `slug` uses 12+ chars of cryptographically random URL-safe characters (or custom slug on Plus+) to prevent enumeration.
- **Cert Number Masking:** When `mask_cert_numbers=True`, transform `cert_number` (e.g., `48291048`) into `****1048` (last 4 chars visible, or `****` if length <= 4) and suppress direct cert verification URLs that reveal the full number.
- **Safe Location Stripping:** `container_name` and `location_notes` are unconditionally omitted from `PublicShowcaseItemOut` regardless of user flags, preventing accidental doxxing of home safe locations.

## Risks / Trade-offs

- **Accidental Data Leak via Serializer Reuse:** Reusing `ItemOut` for public endpoints risks leaking `purchase_price` or `location_notes`. Mitigated by defining a dedicated, minimal `PublicShowcaseItemOut` allowlist schema.
