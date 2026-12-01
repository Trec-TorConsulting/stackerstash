# Proposal

## Why

Collectors and stackers frequently open Stackers Stash in public at coin shows or local coin shops, exposing total portfolio dollar balances, cost basis, and sensitive physical safe/container locations (`"Home Safe behind closet"`) to shoulder-surfers. Simultaneously, collectors want to share a completed album, container, or sales tray via an unlisted URL on Reddit or Discord without granting full workspace access (`Shared Vaults`) or leaking purchase prices, safe notes, or full slab cert numbers (which counterfeiters clone).

## What Changes

- Add a **One-Tap Coin-Show Privacy Blur Toggle** in the top navigation bar (persisted in local UI state/storage) that masks total portfolio value, cost basis, P&L, and container `location_notes` across Dashboard, Collection, Containers, and Item Detail while keeping single-item appraisal and cert lookup usable.
- Add **Public / Unlisted Shareable Showcase Links** (`/s/<slug>`) scoped to a vault, container, or filtered tag/set, with strict server-enforced **Granular Privacy Redaction**:
  - `show_cost_basis` (default `false` — stripped from API payload, not just CSS-hidden).
  - `show_market_value` (default `true` or `false` per user choice).
  - `location_notes` and physical container hierarchy **always stripped** from public payloads.
  - `mask_cert_numbers` (default `true` — masks to `****4821` and omits direct cert-clone barcodes).
- Gate Showcase quotas: Free (Privacy Blur + 1 active public showcase), Plus/Unlimited (unlimited custom showcases + optional "Inquire / Make Offer" contact relay).

## Capabilities

### New Capabilities
- `public-showcase`: Unlisted/public read-only showcase links for vaults, containers, or item subsets with server-side field redaction, cert-number masking, HMAC-signed showcase media, and tier limits.

### Modified Capabilities
- `platform-readiness-and-ux-polish`: One-tap Coin-Show Privacy Blur UI mode masking sensitive financial totals and physical storage location notes across authenticated views.

## Impact

- **Backend**: `PublicShowcase` model (slug/token, vault, scope filter, redaction flags, view count, expiry); unauthenticated read-only `/api/v1/public/showcases/<slug>` serializer strictly projecting safe fields only; management endpoints `/api/v1/catalog/showcases/`.
- **Frontend (PWA)**: Header Privacy Blur eye/shield toggle + CSS/text masking utility; Showcase manager modal in Collection/Containers/Settings; public `/s/<slug>` responsive gallery view with OpenGraph/SEO meta tags.
- **Security**: Server-side projection guarantees redacted fields never cross the wire in public responses.
