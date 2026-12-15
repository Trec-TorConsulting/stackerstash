# Proposal

## Why

Collectors like the What's New dialog, but it is still pinned to `2026.12.10` while December 15 shipped platform vision allowance, 2×2 flip coin scan, and graded-slab photo fixes. Marketing copy is also behind those same user-visible capabilities (2×2 flips, four-image graded slabs, try-without-BYOK scans). Both surfaces need a content refresh now, plus a durable rule so release notes and marketing stay current when features ship.

## What Changes

- Bump the What's New version key so signed-in users see the dialog again, and replace the entry list with the latest user-visible product changes (platform scan allowance, 2×2 flip coin capture/ID, graded-slab holder + coin photo pipeline).
- Update public marketing catalog and page copy (`/`, `/features`, `/pricing` FAQ as needed) so those same capabilities are described accurately—no stale “BYOK-only” framing, and explicit 2×2 / graded-slab capture language.
- Extend specs so What's New entries and marketing feature/pricing copy MUST stay aligned with shipped user-visible capabilities on each release that changes them (not a one-off edit).
- Keep existing dialog UX (once-per-version dismiss in `localStorage`); no CMS or backend changelog API.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `platform-readiness-and-ux-polish`: What's New MUST bump the version key and list current user-visible changes when a release ships them; dismiss behavior unchanged.
- `public-marketing-website`: Marketing feature/pricing/FAQ copy MUST describe current capture and vision offerings (platform allowance, 2×2 flips, graded-slab dual photos) without stale BYOK-only or missing-holder language.

## Impact

- `frontend/src/content/whatsNew.ts` (version + entries) and related What's New tests.
- `frontend/src/data/marketingCatalog.ts` and any MarketingPage / FAQ copy that still omits the new capabilities.
- Marketing/SEO tests that assert catalog parity.
- Out of scope: help-center deep articles (unless a single cross-link is already required), backend APIs, changelog CMS, reprocessing existing vault photos.
