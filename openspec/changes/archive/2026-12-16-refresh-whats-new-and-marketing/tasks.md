# Tasks

## 1. What's New content refresh

- [x] 1.1 Bump `WHATS_NEW_VERSION` in `frontend/src/content/whatsNew.ts` to `2026.12.15` (or this change's ship date) and replace `WHATS_NEW_ENTRIES` with collector-facing notes for platform scan allowance, 2×2 flip coin capture/ID, and graded-slab holder + coin vault photos; verify the module exports the new version and at least those three themes
- [x] 1.2 Update What's New tests in `frontend/src/__tests__/uxPolish.test.tsx` (and any hard-coded version strings) for the new version key and dismiss-once behavior; verify the frontend test suite for that file passes

## 2. Marketing catalog and page copy

- [x] 2.1 Update `frontend/src/data/marketingCatalog.ts` feature pillars, showcase tab(s), coin/slab highlights, and FAQ so copy covers 2×2 flip coin capture, graded-slab dual photos, and try-without-BYOK platform scans (pricing allowances already present); verify strings appear in catalog exports used by `/` and `/features`
- [x] 2.2 Fix any hardcoded stale BYOK-only or missing-holder prose in `MarketingPage.tsx` if present after the catalog pass; verify `/`, `/features`, and FAQ render the new themes without implying cloud ID requires BYOK only
- [x] 2.3 Extend or adjust `frontend/src/__tests__/marketingSeo.test.tsx` (or sibling marketing tests) to assert catalog/page coverage for platform scans, 2×2, and graded-slab language; verify those tests pass

## 3. Integration check

- [x] 3.1 Run the focused frontend tests for What's New and marketing SEO/parity and confirm a signed-in load with a dismissed `2026.12.10` key would still open the dialog for the new version key (test or manual); verify no regressions in those suites

## Workflow follow-up

- Archive the change after implementation is verified and the PR is merged.
- Apply this change (`/opsx-apply`) is a separate step from this planning PR if only artifacts land first.
