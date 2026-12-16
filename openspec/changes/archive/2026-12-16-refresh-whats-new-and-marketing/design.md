# Design

## Context

See proposal.md for motivation. What's New is a static frontend module (`frontend/src/content/whatsNew.ts`) keyed by `WHATS_NEW_VERSION`, with dismiss keys `stackerstash.whatsnew.<version>` in `localStorage`. Marketing copy is centralized in `frontend/src/data/marketingCatalog.ts` and rendered by `MarketingPage`. Pricing already lists platform scan allowances; feature pillars, showcase, FAQ, and What's New still lag December 15 capture/vision work.

## Goals / Non-Goals

**Goals:**
- Bump the What's New version and ship accurate collector-facing entries for this release cycle.
- Align marketing catalog (pillars, showcase, FAQ, asset highlights as needed) with platform scans, 2×2 flips, and graded-slab dual photos.
- Keep the existing once-per-version dialog and catalog-driven marketing architecture; encode “stay current” as testable spec behavior for future changes.

**Non-Goals:**
- Changelog CMS, RSS, or backend-driven release notes.
- Rewriting help-center articles or `/docs` depth beyond what marketing already links.
- Changing dismiss storage, dialog chrome, or pricing tier numbers already shipped.

## Decisions

1. **Static What's New remains the source of truth.** Keep editing `whatsNew.ts` rather than introducing a CMS. Rationale: matches existing UX polish design, zero backend, and tests already assert version-keyed dismiss. Alternative considered: markdown in `/docs` — rejected for this change because the popup must stay a small, fixed entry list.

2. **Version key format stays `YYYY.MM.DD`.** Use `2026.12.15` (or the ship date of this change) so prior dismissals of `2026.12.10` reopen. Alternative: semantic app version — rejected; no single package version drives the web shell today.

3. **Entry set is the Dec 15 user-visible cluster, not every backend fix.** Include platform scan allowance, 2×2 flip coin scan, and graded-slab vault photos. Omit pure ops/edge/CSP work unless it changes collector UX. Rationale: keep the dialog short and valuable.

4. **Marketing updates go through `marketingCatalog.ts` first.** Prefer pillars, showcase summary/steps, FAQ, and coin highlights over one-off JSX strings so SEO/parity tests keep working. Only touch `MarketingPage.tsx` if hardcoded prose is stale.

5. **Process requirement is spec + checklist in tasks, not CI automation.** Future agents/PRs follow the ADDED “stays current” requirements; no new lint rule in this change. Alternative: CI check for version bump — deferred as overkill until it becomes a recurring miss.

## Risks / Trade-offs

- [Dialog fatigue if version bumps too often] → Only bump when user-visible changes ship; batch related fixes into one version key.
- [Marketing overclaims unfinished work] → Entries and copy only describe behaviors already implemented in the archived/current changes (platform allowance, 2×2, graded dual extract).
- [Tests hardcode old version strings] → Update `uxPolish` / marketing tests alongside content.

## Migration Plan

1. Land content + test updates on a feature branch → PR → merge to `main`.
2. After deploy, users with `stackerstash.whatsnew.2026.12.10` dismissed still see the new version once.
3. Rollback: revert the content commit; old version key returns and users who already dismissed the new key keep it dismissed (acceptable).

## Open Questions

None.
